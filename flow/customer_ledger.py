"""Brief 332: the customer ledger, the link from spec.yaml to it, and the gate that no customer requirement is dropped unseen.

The gates elsewhere check a design against the spec the agent wrote. This module keeps what the customer said and checks the spec
against it:

* ``build_ledger`` / ``write_ledger``: every statement the customer made (the request, and each answer the customer gave to an
  interview question) gets an id ``CUST-nn``, its text, its source (``request`` or ``answer <question id>``) and its kind:
  ``requirement``, ``convention`` (brief 339: a naming or language statement such as the top module's name, a file name or "the files are
  SystemVerilog"; checked against the spec's naming fields, never given a test), ``context`` (a fact about the board or the situation, kept but
  never counted as lost) or ``question``. The ids are stable: the request statements come first, in order; answers are appended as they arrive
  (brief 339: an answer keeps its id when the ledger is refreshed, and a later answer takes the next free id), so a ledger written from the
  request alone and the same ledger later extended with answers agree on every id both have. The statements are split by the
  splitter of brief 327 (``tools.requirement_trace.trace.split_atoms``); there is no second splitter.
* ``link_problems``: a ``spec.yaml`` requirement may carry ``from: [CUST-nn, ...]``. Every ``requirement``-kind ledger entry must be
  named by one, or be listed in ``declined_customer_requirements: [{id, reason}]`` with a reason. A ``from`` that names an id the
  ledger does not have is a problem too (a typo). A ``convention``-kind entry is accounted for the same way, or by the spec itself: every
  name it quotes is in the spec, the top module's name is the spec's ``top``, and the language it names is the spec's ``language``.
  ``link_gaps`` is the same check as records (id, kind, source, text, line).
* ``gate``: the stage-exit gate (stages 2 and 9). It fails when a requirement-kind entry is neither linked nor declined; when a spec
  requirement has no test, proof or analysis (a requirement whose proof is only ``hardware`` is listed for the owner, not failed);
  or when a method linked to a customer requirement did not pass. A method whose evidence a later stage makes (the trace's ``defer``
  list) is not a failure before that stage. It does not apply (``applies: False``, passes) when no ledger exists, as with a given
  specification and no interview.

Every message names the ids, so the role that owns them can fix them: ``customer requirement CUST-nn has no spec requirement ...``
goes back to the spec (stage 0); the other two lines are the stage's own repair.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

SCHEMA = "fpga-design-agent/customer-ledger/v1"
LEDGER = Path("build") / "trace" / "customer_ledger.json"
MIN_REASON = 10

#: a sentence that states a fact about the board or the situation, or is the oracle's own commentary, not behaviour the design must show
_CONTEXT = re.compile(
    r"(?ix)^\s*(?:"
    r"there\s+(?:is|are)\s+(?:no|only|not)\b"
    r"|no\s+\w+(?:\s+\w+){0,3}\s+(?:is|are)\s+(?:fitted|present|available|connected|used)\b"
    r"|(?:this|the)\s+(?:board|design|device|part|kit|card)\s+(?:is|has|uses|provides|carries|runs)\b"
    r"|the\s+(?:clock|oscillator|crystal)\s+(?:is|runs)\b"
    r"|(?:note|background|context|fyi)\b"
    r")"
    r"|(?:the\s+)?(?:spec(?:ification)?|request)\s+(?:does\s+not|doesn't|says\s+nothing|gives\s+no)\b"
    r"|\bnot\s+(?:specified|stated|defined)\b|\bno\s+(?:preference|requirement)\b"
)


#: brief 339: a naming or language statement: it is about the top module, a core or module, or the files, and it quotes a source-file path, says "named" or "called", or names
#: the language; and none of the words that make a sentence behaviour (a read, a write, a count, a clock, an error). A sentence about how the design is reached, a data file
#: (`.hex`) or a register value is not a convention.
_CONV_SUBJECT = re.compile(r"(?ix)^\s*(?:the\s+|all\s+(?:the\s+)?|our\s+)?(?:top(?:[-\s]level)?(?:\s+module)?|(?:[\w-]+\s+){0,3}(?:core|module|entity|wrapper)|(?:\w+\s+)?files?"
                           r"|file\s+names?|sources?|rtl|language|code)\b")
_CONV_BODY = re.compile(r"(?i)`[\w./-]*\.(?:sv|svh|v|vh|vhd|vhdl)`|\b(?:named|called)\b|\b(?:system\s*verilog|verilog|vhdl)\b")
_BEHAVIOUR = re.compile(r"(?i)\b(?:reads?|writes?|written\s+(?:to|when)|returns?|ignored|injects?|injected|counts?|cycles?|clocks?|resets?|when|while|after|before|within|"
                        r"set\s+to|drives?|driven|asserts?|pulses?|errors?|fault|ends?|stored|treated)\b")


def _split(text: str) -> list[str]:
    from tools.requirement_trace import trace as T
    return [a for a in T.split_atoms(text) if a]


def classify_statement(text: str) -> str:
    """``question``, ``convention``, ``context`` or ``requirement`` (deterministic: a trailing ``?``; the naming and language rules above; the context cues
    above; a sentence with no named item and no requirement verb is context)."""
    t = text.strip()
    if t.endswith("?"):
        return "question"
    if _CONTEXT.search(t):
        return "context"
    if _CONV_SUBJECT.match(t) and _CONV_BODY.search(t) and not _BEHAVIOUR.search(t):
        return "convention"
    from tools.requirement_trace import trace as T
    return "requirement" if T._checkable(t) else "context"


def build_ledger(request: str, answers: list[dict] | None = None) -> dict[str, Any]:
    """The ledger of ``request`` (the text of spec.md) plus the answers the customer gave: interview questions with status ``answered`` and
    ``by`` oracle or human. A defaulted question is the agent's own default, not something the customer said."""
    entries: list[dict[str, str]] = []

    def add(text: str, source: str) -> None:
        entries.append({"id": f"CUST-{len(entries) + 1:02d}", "text": text, "source": source, "kind": classify_statement(text)})

    for a in _split(request):
        add(a, "request")
    for q in answers or []:
        if q.get("status") == "answered" and q.get("by") in ("oracle", "human") and q.get("answer"):
            for a in _split(str(q["answer"])) or [str(q["answer"]).strip()]:
                add(a, f"answer {q.get('id', '?')}")
    return {"schema": SCHEMA, "entries": entries}


def write_ledger(design: Path, request: str, answers: list[dict] | None = None) -> Path:
    p = Path(design) / LEDGER
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(build_ledger(request, answers), indent=1) + "\n")
    return p


def extend_ledger(design: Path, answers: list[dict] | None) -> Path:
    """The ledger on disk with the customer's answers added. The request entries already on disk keep their ids and text even if spec.md has changed since (a
    change request, a data-files note); with no ledger on disk yet, it is built from spec.md. Brief 339: an answer already on disk keeps its id (the Clarifier may have
    linked it), an answer that is new takes the next free id, and an answer no longer given (a later round changed it) is dropped. With nothing new the file is
    written again byte for byte, so the stage-2 refresh after the stage-0 one changes nothing."""
    design = Path(design)
    cur = load_ledger(design)
    if not cur:
        sm = design / "spec.md"
        return write_ledger(design, sm.read_text(errors="replace") if sm.is_file() else "", answers)
    want = build_ledger("", answers)["entries"]
    keys = {(e["source"], e["text"]) for e in want}
    entries = [e for e in cur["entries"] if e["source"] == "request" or (e["source"], e["text"]) in keys]
    have = {(e["source"], e["text"]) for e in entries}
    top = max([int(str(e["id"])[5:]) for e in cur["entries"] if str(e["id"])[5:].isdigit()] or [0])
    for e in want:
        if (e["source"], e["text"]) not in have:
            top += 1
            entries.append({**e, "id": f"CUST-{top:02d}"})
            have.add((e["source"], e["text"]))
    p = design / LEDGER
    p.write_text(json.dumps({"schema": SCHEMA, "entries": entries}, indent=1) + "\n")
    return p


def load_ledger(design: Path) -> dict[str, Any] | None:
    try:
        return json.loads((Path(design) / LEDGER).read_text())
    except (OSError, ValueError):
        return None


def _reqs(spec: dict) -> list[dict]:
    return [r for r in (spec.get("requirements") or []) if isinstance(r, dict) and r.get("id")]


def _froms(r: dict) -> list[str]:
    f = r.get("from")
    if f is None:
        return []
    return [str(x) for x in (f if isinstance(f, list) else [f])]


def _declined(spec: dict) -> dict[str, str]:
    out: dict[str, str] = {}
    for d in spec.get("declined_customer_requirements") or []:
        if isinstance(d, dict) and d.get("id"):
            out[str(d["id"])] = str(d.get("reason") or "").strip()
    return out


def _spec_text(spec: dict) -> str:
    return json.dumps(spec, default=str)


def _language(spec: dict) -> str:
    lang = str(spec.get("language") or "systemverilog").strip().lower()
    return "vhdl" if lang.startswith("vhdl") else "systemverilog"


def _convention_misses(text: str, spec: dict) -> list[str]:
    """Why the spec does not carry a naming or language statement (empty: it does). The names are the code-quoted words; the top module's is the spec's ``top``."""
    miss: list[str] = []
    idents: list[str] = []
    for tok in re.findall(r"`([^`]+)`", text):
        stem = Path(tok).stem if ("/" in tok or "." in tok) else tok
        if re.fullmatch(r"[A-Za-z_]\w*", stem) and stem not in idents:
            idents.append(stem)
    top = str(spec.get("top") or "")
    if idents and re.search(r"\btop\b", text, re.I):
        if idents[0] != top:
            miss.append(f"`{idents[0]}` is not the spec's top ({top or 'none'})")
        idents = idents[1:]
    body = _spec_text(spec)
    for i in idents:
        if i != top and not re.search(rf"(?<!\w){re.escape(i)}(?!\w)", body):
            miss.append(f"`{i}` is not named anywhere in the spec")
    m = re.search(r"(?i)\b(vhdl|system\s*verilog|verilog)\b", text)
    if m:
        said = "vhdl" if m.group(1).lower() == "vhdl" else "systemverilog"
        if said != _language(spec):
            miss.append(f"the spec's language is {_language(spec)}, not {said}")
    return miss


def link_gaps(ledger: dict | None, spec: dict) -> list[dict]:
    """The ledger entries the spec does not account for, as records: ``id``, ``kind``, ``source``, ``text`` and ``line`` (the problem line :func:`link_problems` gives)."""
    if not ledger:
        return []
    named: set[str] = set()
    for r in _reqs(spec):
        named.update(c for c in _froms(r))
    declined = _declined(spec)
    gaps: list[dict] = []
    for e in ledger["entries"]:
        if e["kind"] not in ("requirement", "convention") or e["id"] in named:
            continue
        base = {"id": e["id"], "kind": e["kind"], "source": e["source"], "text": e["text"]}
        if e["id"] in declined:
            if len(declined[e["id"]]) < MIN_REASON:
                gaps.append({**base, "line": f"customer requirement {e['id']} is declined without a reason (declined_customer_requirements needs a reason of at least a sentence)"})
            continue
        if e["kind"] == "convention":
            miss = _convention_misses(e["text"], spec)
            if miss:
                gaps.append({**base, "line": f"customer convention {e['id']} ({e['source']}) is not in the spec: {'; '.join(miss)} (add it to the spec, link it with from: [{e['id']}], "
                                             "or decline it in declined_customer_requirements with a reason)"})
            continue
        gaps.append({**base, "line": f"customer requirement {e['id']} has no spec requirement and is not declined: \"{e['text'][:140]}\" "
                                     "(add a requirement with from: [" + e["id"] + "], or list it in declined_customer_requirements with a reason)"})
    return gaps


def link_problems(ledger: dict | None, spec: dict) -> list[str]:
    """The ledger entries the spec does not account for, and the ids it names that do not exist. One line each."""
    if not ledger:
        return []
    ids = {e["id"] for e in ledger["entries"]}
    probs: list[str] = []
    for r in _reqs(spec):
        for c in _froms(r):
            if c not in ids:
                probs.append(f"spec requirement {r['id']} names {c} in 'from', which is not in the customer ledger")
    return probs + [g["line"] for g in link_gaps(ledger, spec)]


def link_problems_for_design(design: Path) -> list[str]:
    """:func:`link_problems` on the files of a design (the ledger and spec.yaml), for the stage-0 exit. Never raises: an unreadable spec has no link problems here
    (the spec's own checks report it)."""
    return [g["line"] for g in link_gaps_for_design(design)] + _unknown_from_for_design(design)


def _spec_of(design: Path) -> dict | None:
    try:
        import yaml
        return yaml.safe_load((Path(design) / "spec.yaml").read_text()) or {}
    except Exception:                                              # noqa: BLE001
        return None


def link_gaps_for_design(design: Path) -> list[dict]:
    spec = _spec_of(design)
    led = load_ledger(design)
    return link_gaps(led, spec) if spec is not None and led else []


def _unknown_from_for_design(design: Path) -> list[str]:
    spec, led = _spec_of(design), load_ledger(design)
    if spec is None or not led:
        return []
    return [p for p in link_problems(led, spec) if p.startswith("spec requirement ")]


def gate(ledger: dict | None, spec: dict, trace: dict | None, stage: int | None = None) -> dict[str, Any]:
    """The stage-exit gate. ``trace`` is the traceability matrix (``flow.traceability.build``); without one only the link check runs.
    Brief 340: ``stage`` is the stage the gate runs at. A method whose only missing evidence is a gate a later stage makes (``awaiting``) is deferred while the
    trace's ``defer`` carries ``awaiting`` and the stage is before 9; at stage 9 nothing awaiting is deferred. A failed or missing method is never deferred.
    Brief 344: a customer-linked requirement the trace lists as stale (``change.stale``: its text or proof list changed since the baseline while its evidence did not) is a
    problem, and at stage 9 a missing traceability record is a problem (before stage 9 it stays a note). Still not checked: that a tagged test can fail (brief 343, P03 and P08)."""
    if not ledger:
        return {"ok": True, "applies": False, "problems": [], "hardware": [], "note": "no customer ledger (a given specification, or no request)"}
    probs = link_problems(ledger, spec)
    hardware: list[str] = []
    linked = {r["id"]: _froms(r) for r in _reqs(spec)}
    if trace is None:
        note = "no traceability record: the test and pass checks did not run"
        if stage is not None and stage >= 9:                       # brief 344: at stage 9 a missing record is a failure, not a pass
            probs.append("no traceability record at stage 9, so the test and pass checks did not run: re-run the stage-9 trace (see the trace_record error in the run log) and fix what stopped it")
    else:
        note = ""
        defer = set(trace.get("defer") or [])
        if stage is not None and stage >= 9:
            defer.discard("awaiting")
        for row in trace.get("requirements") or []:
            rid, ms = row["id"], row.get("methods") or []
            hw_only = bool(ms) and all(m["method"] == "hardware" for m in ms)
            if hw_only:
                hardware.append(rid)
                continue
            if not ms:
                probs.append(f"customer requirement {rid} has no test, proof or analysis (it lists no proof method)")
                continue
            for m in ms:
                if m["method"] == "hardware":
                    continue
                if m["status"] == "missing":
                    probs.append(f"customer requirement {rid} has no test, proof or analysis for {m['method']}")
                elif linked.get(rid) and _effective(m) in ("fail", "pending") and not is_deferred(m, defer):
                    probs.append(f"customer requirement {', '.join(linked[rid])} ({rid}): {m['method']} did not pass ({_effective(m)})")
        for rid in (trace.get("change") or {}).get("stale") or []:   # brief 344: text or proof list changed since the baseline, evidence did not
            if linked.get(rid):
                probs.append(f"customer requirement {', '.join(linked[rid])} ({rid}): the requirement changed since the baseline but its tests and proofs did not; "
                             f"re-run the evidence for {rid}, or restore the text the customer agreed")
    return {"ok": not probs, "applies": True, "problems": probs, "hardware": hardware, "note": note, **({"stage": stage} if stage is not None else {})}


def _effective(m: dict[str, Any]) -> str:
    """Brief 416: the same rule as ``flow.traceability.effective``."""
    return m["replacement"]["result"] if m.get("status") == "replaced" else m["status"]


def is_deferred(m: dict[str, Any], defer: Any) -> bool:
    """Brief 340: the same rule as ``flow.traceability.is_deferred`` (kept here so the ledger needs no import of the matrix builder)."""
    return _effective(m) == "pending" and (m.get("method") in defer or (bool(m.get("awaiting")) and "awaiting" in defer))


def gate_for_design(design: Path, stage: int | None = None) -> dict[str, Any]:
    """``gate`` on the files of a design: the ledger, spec.yaml and ``build/trace/trace.json``. Never raises."""
    design = Path(design)
    try:
        import yaml
        spec = yaml.safe_load((design / "spec.yaml").read_text()) or {}
    except Exception as e:                                         # noqa: BLE001 (a gate record must never stop the run)
        return {"ok": True, "applies": False, "problems": [], "hardware": [], "note": f"spec.yaml unreadable: {type(e).__name__}"}
    try:
        trace = json.loads((design / "build" / "trace" / "trace.json").read_text())
    except (OSError, ValueError):
        trace = None
    return gate(load_ledger(design), spec, trace, stage)
