"""spec.yaml loading and the minimal schema the clarify gate requires (brief 05c, fixes 1 and 3).

``load_spec`` never turns a parse error into an empty spec: it raises :class:`SpecError` carrying the parser's
message (line and column), which the clarify gate feeds back to the work agent. ``validate`` lists what a spec
must have before it can be signed off (ports, clocks, reset, registers, timing, a name and a top), and rejects
timing parameters given as rates or fractions: they must be integer cycle counts, so the reference model and the RTL
cannot round a divider differently (05b diagnosis, run 1: ``an: rtl=0xfd model=0xfe``).

``rate_params`` finds rate-style parameters (``PWM_HZ``, ``DEBOUNCE_MS``...) with the integer cycle count the
interview offers as the default for each.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from flow import spec_read

REQUIRED = ("name", "top", "ports", "clocks", "reset", "behaviour", "registers", "timing", "requirements")
#: how a requirement can be shown to hold (brief 05d, Taylor addition 1): a cocotb test against the reference model, a
#: formal property, a check on the board, or an analysis (a flow gate or a report)
PROOF_METHODS = ("simulation", "formal", "hardware", "analysis")
#: parameter-name suffix -> seconds per unit (a rate is a frequency: 1/value)
_RATE = {"HZ": ("rate", 1.0), "KHZ": ("rate", 1e3), "MHZ": ("rate", 1e6), "BAUD": ("rate", 1.0),
         "MS": ("period", 1e-3), "US": ("period", 1e-6), "NS": ("period", 1e-9)}
#: not ``CLKS_PER_MS``: a count for each unit of time is a whole number already, and no duration (brief 473)
_SUFFIX = re.compile(r"(?<!_PER)_(" + "|".join(_RATE) + r")$")


class SpecError(Exception):
    """spec.yaml is not valid YAML (the message is the parser's own, with line and column)."""


def load_spec(path: Path) -> dict[str, Any]:
    """The parsed spec; ``{}`` only if the file is absent or empty. A parse error raises :class:`SpecError`."""
    if not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text())
    except yaml.YAMLError as e:
        raise SpecError(f"spec.yaml is not valid YAML: {' '.join(str(e).split())}") from None
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise SpecError(f"spec.yaml must be a mapping at the top level, not {type(data).__name__}")
    return data


def clock_hz(spec: dict[str, Any]) -> float | None:
    """The first clock whose frequency the spec states, in any of the spellings :func:`flow.spec_read.clock_mhz` accepts."""
    mhz = next((c["freq_mhz"] for c in spec_read.clock_entries(spec) if c["freq_mhz"]), None)
    return mhz * 1e6 if mhz else None


def rate_params(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Parameters given as rates or durations, each with the cycle count at the spec's clock (None if unknown)."""
    hz, out = clock_hz(spec), []
    for k, v in (spec.get("parameters") or {}).items():
        m = _SUFFIX.search(str(k))
        if not m or isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
            continue
        kind, scale = _RATE[m.group(1)]
        cycles = None
        if hz:
            cycles = max(1, round(hz / (v * scale))) if kind == "rate" else max(1, round(v * scale * hz))
        out.append({"name": k, "value": v, "unit": m.group(1), "cycles": cycles,
                    "new_name": _SUFFIX.sub("_CYCLES", str(k))})
    return out


def shape_errors(spec: dict[str, Any]) -> list[str]:
    """The ONE canonical shape the gates read (``flow/verif_gates.spec_items``): ``behaviour`` is a mapping of
    lists, ``registers`` is a mapping whose ``map`` is a list of mappings each with a ``name``, ``timing`` is a
    mapping (its ``latency``, if given, a mapping), ``goals`` (brief 159) a list of typed goals. Anything else is rejected here, with the shape named, instead of
    crashing the gates later."""
    errs, b, r, t = [], spec.get("behaviour"), spec.get("registers"), spec.get("timing")
    rm = spec.get("reset").get("model") if isinstance(spec.get("reset"), dict) else None
    if rm is not None and str(rm) not in ("reset", "reprogram"):            # brief 231: the reset model (STD-INIT-02)
        errs.append("'reset.model' must be 'reset' (a reset input restarts the running design) or 'reprogram' (every reset reconfigures the FPGA)")
    if b and not (isinstance(b, dict) and all(isinstance(v, list) for v in b.values())):
        errs.append("'behaviour' must be a mapping of lists (group name -> list of statements)")
    if r:
        m = r.get("map") if isinstance(r, dict) else None
        if not isinstance(m, list) or not m or not all(isinstance(x, dict) and x.get("name") for x in m):
            errs.append("'registers' must be a mapping with a non-empty 'map' list; each entry a mapping with a "
                        "'name' (offset, access, reset, bits)")
    if t:
        if not isinstance(t, dict):
            errs.append("'timing' must be a mapping (for example clock_constraint, latency: {name: text})")
        elif t.get("latency") is not None and not isinstance(t["latency"], dict):
            errs.append("'timing.latency' must be a mapping of name -> text")
    from flow import goals as _goals               # brief 159: the typed goals block
    errs += _goals.errors(spec)
    vp = spec.get("verif_profile")
    if vp is not None:
        from agent.graph import profiles
        if vp not in profiles.PROFILES:
            errs.append(f"'verif_profile' must be one of {', '.join(profiles.PROFILES)} (got {vp!r})")
    if spec.get("timing_sim") is not None and not isinstance(spec["timing_sim"], bool):
        errs.append("'timing_sim' must be true or false (true asks the thorough profiles for a post-route timing simulation)")
    return errs


def requirement_errors(spec: dict[str, Any], need_proof: bool = True) -> list[str]:
    """``requirements`` is a list of mappings ``{id, text, proof: [method, ...]}``: ids unique, ``proof`` a non-empty
    list from :data:`PROOF_METHODS`. With ``need_proof=False`` (before the interview has proposed a method for each)
    a missing ``proof`` is allowed, a wrong one is not."""
    reqs = spec.get("requirements")
    if reqs is None:
        return []
    if not isinstance(reqs, list) or not all(isinstance(r, dict) for r in reqs):
        return ["'requirements' must be a list of mappings: {id, text, proof: [simulation|formal|hardware|analysis]}"]
    errs, seen = [], set()
    for i, r in enumerate(reqs):
        rid = r.get("id")
        if not rid or not r.get("text"):
            errs.append(f"requirements[{i}] needs an 'id' and a 'text'")
            continue
        if rid in seen:
            errs.append(f"requirement id {rid} is used twice")
        seen.add(rid)
        p = r.get("proof")
        if p is None:
            if need_proof:
                errs.append(f"requirement {rid} has no proof method (proof: a list from {', '.join(PROOF_METHODS)})")
        elif not isinstance(p, list) or not p or any(m not in PROOF_METHODS for m in p):
            errs.append(f"requirement {rid}: proof must be a non-empty list from {', '.join(PROOF_METHODS)} (got {p!r})")
    return errs


#: words that make a requirement unverifiable as written (brief 53): a check cannot measure "fast" or "should"
VAGUE = ("should", "could", "might", "may", "fast", "quickly", "slow", "efficient", "efficiently", "robust", "robustly",
         "user-friendly", "appropriate", "appropriately", "adequate", "adequately", "reasonable", "reasonably",
         "sufficient", "properly", "suitable", "flexible", "easy", "easily", "optimal", "optimised", "optimized",
         "minimal", "approximately", "approx", "roughly", "etc", "and/or", "as needed", "as appropriate", "if possible",
         "where possible", "tbd", "tbc", "support", "supports", "handle", "handles")
_VAGUE_RX = re.compile(r"(?<![\w/-])(" + "|".join(re.escape(w) for w in sorted(VAGUE, key=len, reverse=True)) + r")(?![\w/-])", re.I)
#: words that make a clause a statement of its own: after "and"/"but" one of these means a second requirement
_VERBS = set("""is are was be been has have must shall will can cannot never always stays holds returns reads writes counts
sets clears makes wins drives goes runs takes gives shows lights closes uses wraps toggles asserts rises falls changes answers
stops starts remains keeps sends receives appears produces outputs updates resets latches show drive hold stay return wrap
toggle rise fall answer remain keep send receive appear produce""".split())


def _compound(text: str) -> str | None:
    """The join that makes ``text`` two requirements, or None. A ';', a second sentence (a trailing 'See ...' reference is
    allowed), 'as well as' and 'and also' always count; 'and'/'but' count when the clause after them has its own verb,
    except inside a condition (after when, while, if, unless or until in the same clause) and at the end of a list ('R, G, and B are driven ...': the item before 'and' is a short list item)."""
    if ";" in text:
        return ";"
    for m in re.finditer(r"(?<=[a-z0-9)%])\.\s+([A-Z]\w*)", text):
        if m.group(1).lower() not in ("see", "ref", "refer"):
            return "a second sentence"
    m = re.search(r"\b(as well as|and also)\b", text, re.I)
    if m:
        return m.group(1)
    lead = re.match(r"With\b[^,;]*,\s*", text)      # brief 379: a leading "With <condition>," is a condition; the statement is what follows it
    text = text[lead.end():] if lead else text
    for m in re.finditer(r"(,\s*)?\b(and|but)\b", text):
        right = re.split(r"[,;]", text[m.end():], maxsplit=1)[0]
        if not _VERBS & {w.lower().strip(".()") for w in right.split()}:
            continue
        before = text[:m.start()]
        cond = r"\b(when|while|if|unless|until|whenever)\b"
        if not m.group(1) and re.search(cond, before.rsplit(",", 1)[-1], re.I) and not re.search(cond, right, re.I):
            continue                                   # inside one condition: 'high when A is high and B is low'; but 'up
                                                       # when UP ... and down when DOWN ...' (a second condition) still counts
        item = before.rsplit(",", 1)[-1] if "," in before else None
        if item is not None and len(item.split()) <= 3:
            continue                                   # the last item of a list: 'X, Y, and Z are ...'
        return (m.group(1) or "").strip() + (" " if m.group(1) else "") + m.group(2) if m.group(1) else m.group(2)
    return None


def requirement_quality_errors(spec: dict[str, Any]) -> list[str]:
    """Applied by the clarify gate to the agent's spec (not part of :func:`validate`, which also checks the benchmark's
    frozen hidden specs): each requirement is atomic (one checkable statement), verifiable (no vague word; at least three
    words) and uniquely identified (requirement_errors checks the ids). Returns one message per problem, naming the id."""
    errs = []
    for r in spec.get("requirements") or []:
        if not isinstance(r, dict) or not r.get("id") or not r.get("text"):
            continue
        rid, text = r["id"], " ".join(str(r["text"]).split())
        v = sorted({m.group(1).lower() for m in _VAGUE_RX.finditer(text)
                    if not (m.group(1).lower() == "may" and re.match(r"\s+not\b", text[m.end():]))})   # "may not" is a rule
        if v:
            errs.append(f"requirement {rid} is vague ({', '.join(repr(w) for w in v)}): say what a check can measure, "
                        f"for example a value, a count of clocks or an exact behaviour")
        c = _compound(text)
        if c:
            errs.append(f"requirement {rid} is compound ({c!r} joins two statements): split it into one "
                        f"requirement per checkable statement, each with its own id and proof method")
        if len(text.split()) < 3:
            errs.append(f"requirement {rid} is too short to check ({text!r}): state the behaviour or the figure")
    return errs


def propose_proof(text: str) -> tuple[list[str], str]:
    """A default proof method for a requirement, from its wording (the interview offers it with its reason)."""
    low = text.lower()
    if re.search(r"\b(never|always|at most one|mutually exclusive|invariant|no more than)\b", low):
        return ["simulation", "formal"], "an invariant over all states: a bounded formal proof backs the simulation"
    if re.search(r"\b(mhz|ns\b|timing|slack|clock rate|resource|lut|bram|dsp|power|temperature)\b", low):
        return ["analysis"], "a timing, resource or power figure is read from the flow's reports, not simulated"
    if re.search(r"\b(board|led|button|switch|display|uart|pin|visible)\b", low) and "simulat" in low:
        return ["simulation", "hardware"], "board-visible behaviour: simulated, then checked on the board"
    return ["simulation"], "behaviour of the design: a cocotb test against the reference model"


#: brief 55: the values of the optional ``language`` key (absent = SystemVerilog)
LANGUAGES = {"systemverilog", "sv", "vhdl", "vhdl-2008", "vhdl2008"}


def validate(spec: dict[str, Any], allow_rates: bool = False, need_proof: bool = True) -> list[str]:
    """Why this spec cannot be signed off (empty list: it can). ``need_proof=False``: the first pass, before the
    interview has settled each requirement's proof method."""
    if not spec:
        return ["spec.yaml is empty"]
    errs = [f"spec.yaml has no {k!r} (required, non-empty)" for k in REQUIRED if not spec.get(k)]
    errs += requirement_errors(spec, need_proof)
    for k in ("ports", "clocks"):
        if spec.get(k) and not isinstance(spec[k], (list, dict)):
            errs.append(f"{k!r} must be a list or mapping")
    errs += shape_errors(spec)
    lang = spec.get("language")                      # brief 55: optional design language
    if lang is not None and str(lang).strip().lower() not in LANGUAGES:
        errs.append(f"'language' must be one of {', '.join(sorted(LANGUAGES))} (or absent: SystemVerilog), not {lang!r}")
    if "link" in spec:                               # brief 56A: an optional transceiver link (flow/gt_plan.py)
        try:
            from flow.gt_plan import link_errors
        except ImportError:
            from gt_plan import link_errors      # run as a script: flow/ is on sys.path
        errs += [f"spec.yaml {e}" for e in link_errors(spec["link"])]
    if "interfaces" in spec:                         # brief 73: the AXI4-Lite interface profile (hwsw/regmap.py)
        try:
            from hwsw.regmap import interfaces_errors
        except ImportError:
            interfaces_errors = None
        if interfaces_errors is not None:
            errs += [f"spec.yaml interfaces: {e}" for e in interfaces_errors(spec["interfaces"])]
    if "off_chip" in spec:                           # brief 155: optional off-chip load and line per port group (flow/offchip_check.py)
        try:
            from flow.offchip_check import off_chip_errors
        except ImportError:
            from offchip_check import off_chip_errors      # run as a script: flow/ is on sys.path
        errs += [f"spec.yaml {e}" for e in off_chip_errors(spec["off_chip"])]
    params = spec.get("parameters") or {}
    if not isinstance(params, dict):
        errs.append("'parameters' must be a mapping")
        return errs
    for k, v in params.items():
        if isinstance(v, float):
            errs.append(f"parameter {k} = {v} is fractional: timing parameters must be integer cycle counts")
    if not allow_rates:
        for r in rate_params(spec):
            errs.append(f"parameter {r['name']} is a {r['unit']} rate or duration: give an integer cycle count "
                        f"(for example {r['new_name']})")
    return errs
