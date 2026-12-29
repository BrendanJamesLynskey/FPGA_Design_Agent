"""Brief 68 part D: pick up older work again (``python -m agent resume <design-dir> "<change request>"``).

1. Load: read ``AGENT.md`` (the compact handover; its size in tokens, characters / 4, is recorded beside the size of the
   design's own files) and ``flow.handover.freshness(ddir, deep=True)``. A handover with errors is not trusted: resume
   refuses and lists them.
2. Choose the entry stage with :func:`entry_stage`, the rule below. Every later stage runs again, so every gate whose
   inputs changed runs again before sign-off: stale evidence is re-run, never trusted.
3. Rebuild the graph state (:func:`prepare`): a new run whose design directory is a copy of the design (renderings and
   ``build/`` left out; the old directory path in ``build.yaml`` and the test plan rewritten to the run's), the
   architecture approval carried from the handover when the entry is after stage 1, and the change request given as the
   owner's note to the role that owns the entry stage (and as a repair reason to the stage-2 roles it touches).
4. Run the graph from the entry stage (the minimal stage-entry mechanism: the initial state's ``stage``). The document
   node writes the new handover at the end.

The stage-choice rule (:func:`entry_stage`): the entry stage is the earliest of

- the change request's stage (:func:`classify_change`: keyword classes matched as whole words, earliest match wins, so a
  request that names both a behaviour and a signal goes back to the spec (conservative). Brief 149 added the goal
  classes (area, latency, retarget, fmax, power, language, mapping). A request that matches no class is not guessed:
  :func:`entry_stage` returns a question (``stage`` None, ``question`` set) and ``resume`` stops; ``--kind`` overrides
  the classifier, ``--from-stage`` overrides the whole rule). A constraints request reopens the RTL ("add a pipeline stage to meet the input
  delay"), unless every word of it is about constraints (:func:`only_constraints`, brief 477; a new clock period is not). What a request says must stay
  ("do not change the RTL") is not read as a change (:func:`without_kept`);
- each changed or deleted file's stage (:data:`FILE_STAGE`), and each file added since. A file the handover does not list is added only if the run's
  last snapshot does not hold it with the same content (brief 477);
- each stale record's stage (the evidence activity or measurement category that cites it, :data:`ACTIVITY_STAGE`,
  :data:`CATEGORY_STAGE`);
- stage 3 (constraints, the first Vivado build) when the handover's builds used another Vivado release
  (``state.evidence_vivado: earlier`` or ``state.vivado`` differs from today's) or the build ID of today's sources
  differs from the handover's;
- the continuation stage: for an agent handover (gates named by stage) the first stage whose gate did not pass; for any
  other, from ``state.stage`` (:data:`STATE_NEXT`).

A changed knowledge-bank pin is reported, not re-run (it changes advice, not evidence). When nothing applies the entry
is :data:`DOC_ONLY`: nothing to re-run, and resume reports that the handover is current.

Notes for brief 62B (the joint closure loop re-enters at any stage): reuse :func:`prepare`'s state shape
(``stage``, ``owners``, ``note``/``note_role``, ``change_request``, ``resumed_from``) and :data:`STAGE_OF_KIND`; the graph needs no other hook.
"""

from __future__ import annotations

import fnmatch
import json
import re
import shutil
from pathlib import Path
from typing import Any

from agent.graph.document import STAGE_NAMES
from flow import handover as H

DOC_ONLY = 10
#: change-request classes, their entry stage and the words that select them (checked on the lower-cased request).
#: A word starting ``re:`` is a regular expression (matched as it is, no plural suffix). Brief 149 goal classes: area,
#: latency and retarget enter at stage 1 (the resource budget, the pipeline depth and the device plan are architecture);
#: fmax and power at stage 3 (a new clock or power constraint and a new build; closure reopens the RTL if it fails);
#: language and mapping at stage 2 (the same architecture, the RTL written again).
CHANGE_RULES: tuple[tuple[str, int, tuple[str, ...]], ...] = (
    ("spec", 0, ("requirement", "behaviour", "behavior", "register map", "new register", "add a register", "register offset",
                 "new port", "add a port", "feature", "spec", "parameter", "default value", "new mode", "protocol",
                 "interface")),
    ("arch", 1, ("architecture", "clock domain", "block diagram", "datapath", "resource budget", "add a block")),
    ("retarget", 1, ("retarget", "re-target", "kr260", "kv260", "kria", "k26", "zedboard", "de10", "nexys", "artix", "kintex",
                     "ultrascale", "zynq", "new board", "another board", "different board", "change the part", "change the device",
                     "switch the device", "move the design to", r"re:\bxc[0-9][a-z0-9]+")),
    ("latency", 1, ("latency", "shorten the pipeline", "fewer cycles", "fewer clocks", r"re:\b\d+ (clocks?|cycles?|clock cycles?)\b")),
    ("area", 1, (r"re:\bluts?\b(?! ?ram)", "flip-flop", "flip flop", "ff", "lut count", "area", "smaller", "footprint", "fewer",
                 "resource usage", "dsp usage", "the logic", r"re:\b\d+ slices\b")),
    ("language", 2, ("vhdl", "verilog", "systemverilog")),
    ("mapping", 2, ("block ram", "bram", "uram", "ultraram", "lutram", "lut ram", "distributed ram", "dsp48", "dsp slice", "srl",
                    "shift register", "ram style", "ram_style")),
    ("rtl", 2, ("rtl", "bug", "fix", "rename", "refactor", "lint", "comment", "signal", "testbench", "test bench",
                "coverage", "mutant", "assertion")),
    ("constraints", 3, ("pin", "xdc", "constraint", "iostandard", "i/o standard", "input delay", "output delay",
                       "clock uncertainty", "setup uncertainty", "hold uncertainty", "false path", "multicycle path", "clock group", "drive strength", "slew rate")),
    ("fmax", 3, ("fmax", "frequency", "clock period", "faster clock", "clock must be", r"re:\brun (the core|it|the design) at\b",
                 r"re:\b\d+ ?(mhz|ghz)\b")),
    ("power", 3, ("power", "watt", "thermal", "junction temperature", "battery", r"re:\b\d+ ?(mw|w)\b")),
    ("timing", 6, ("timing", "slack", "wns", "closure")),
    ("board", 9, ("bring-up", "bringup", "board test", "ila", "probe", "hardware test")),
    ("docs", DOC_ONLY, ("documentation", "readme", "docs", "handover", "typo")),
)
#: fmax words that only give a number (a frequency in MHz): when a timing-closure word is also present the request is
#: about closing timing (stage 6) at a clock the constraints already carry, so these do not pull it back to stage 3
FMAX_WEAK = r"\b\d+ ?(mhz|ghz)\b"
#: words that do not make a request about documents a change to the design ("fix the typo in the README")
DOC_GENERIC = {"fix", "comment"}
#: the goal classes (brief 149), for the help text and the question
GOAL_KINDS = ("area", "fmax", "power", "latency", "retarget", "language", "mapping")
STAGE_OF_KIND = {k: s for k, s, _ in CHANGE_RULES}
#: words that make a request a change to what is built, so a late class (constraints, timing, board) still reopens the RTL
CHANGE_VERBS = re.compile(r"\b(add|adds|adding|change|changes|increase|decrease|remove|widen|narrow|replace|pipeline|"
                          r"insert|new|extend|reduce|retime|split|merge)\b")
#: Brief 477: the words a constraints-only request is made of, each replaced by its tag, in this order. A word that is in no list means that the request says
#: more than constraints, which enters earlier: a list of forbidden words would always miss some. Used by :func:`only_constraints`, never to pick a class.
_PORT = (r"(?:leds?|buttons?|btn[a-z]?|switch(?:es)?|sw|displays?|anodes?|segments?|uart|txd?|rxd?|sda|scl|mosi|miso|sclk|cs|data|bus|buzzer|speaker|ports?|inputs?|"
         r"outputs?|nets?|pmod|header|connector)")
_SITE = r"(?:a[a-w]|[a-y])\d{1,2}"                                     # a package pin: H17, AB12
CONSTRAINT_WORDS: tuple[tuple[re.Pattern[str], str], ...] = tuple((re.compile(rx), tag) for rx, tag in (
    (r"\b(?:setup |hold )?(?:clock )?uncertainty\b(?: constraints?\b)?(?: (?:for|on) (?:setup|hold)\b)?|\b(?:setup|hold) margin\b|\b(?:input|output) delays?\b(?: constraints?\b)?", "DELAY"),
    (r"\b(?:false|multicycle) paths?\b(?: constraints?\b)?|\bclock groups?\b(?: constraints?\b)?", "PATH"),
    (r"\bdrive strengths?\b", "DRIVE"), (r"\bslew rates?\b", "SLEW"), (r"\b(?:iostandards?|i/o standards?)\b", "STANDARD"),
    (r"\bpins? (?:constraints?|assignments?|locations?)\b", "PINC"), (r"\b(?:xdc|(?:timing )?constraints?)\b(?: file\b)?", "FILE"),
    (r"\b(?:on|for|of) the \d+(?:\.\d+)? ?mhz clock\b(?!\s+(?:FILE|period|frequency))", "CLOCK"),                     # which clock, not a new frequency
    (r"\b\d+(?:\.\d+)? ?[np]s\b", "TIME"), (r"\b\d+ ?ma\b", "CURRENT"), (r"\b(?:lvcmos\d+|lvttl|lvds(?:_25)?|tmds_33|(?:sstl|hstl)\w*)\b", "LEVEL"),
    (rf"\bresets?(?= (?:button|pin|input|port)\b| (?:to|on|at) (?:pin )?{_SITE}\b)|\bclock(?= (?:pin|input|port)\b)", "PORT"),
    (rf"\b(?:{_PORT}(?:_\w+)?|\w+_{_PORT})\d*\b(?:\[\d+(?::\d+)?\])?", "PORT"), (r"\bpins?\b", "PIN"), (rf"\b{_SITE}\b", "SITE"), (r"\b\d+\b", "NUMBER"),
))
CONSTRAINT_FILL = frozenset("the a an of on in for to from by with at as both all each every spare please instead now its".split())
CONSTRAINT_VERBS = frozenset("change set move put place assign reassign swap use apply give update correct adjust specify".split())
AMOUNT_VERBS = frozenset("increase decrease reduce raise lower tighten relax".split())             # of a delay, a margin, a drive strength: not of a pin count
ADD_VERBS = frozenset("add adding remove".split())                                                 # what is added or removed must itself be a constraint
#: a reason ("so that timing keeps some margin") names no behaviour: "so the LEDs are off at start" asks for one
REASON_WORDS = frozenset("so that because since the design timing keeps keep has have some more margin meets meet closes close is easier".split())
#: "Tighten the clock constraint: add 0.5 ns of setup uncertainty": a heading, said again in full after the colon
CONSTRAINT_HEADING = re.compile(r"\b(?:tighten|relax|adjust|change) (?:the )?(?:(?:timing|clock) )?constraints?:")
#: "do not change the RTL", "leave the tests as they are": what a request says stays is not what it asks to change
KEPT = (re.compile(r"\b(?:do not|don't|never|without) (?:chang|touch|edit|modify|alter|mov)\w*\b(?:(?!\b(?:but|and|then|instead)\b)[^.;,:])*"),
        re.compile(r"\b(?:leave|keep)\b(?:(?!\b(?:but|then|instead)\b)[^.;,:])*?\b(?:unchanged|untouched|alone|the same|as (?:it|they) (?:is|are|was|were))\b"),
        re.compile(r"\b(?:no|without) (?:any )?(?:rtl|design|logic|code|behaviou?r) changes?\b"),
        re.compile(r"\b(?:the )?(?:rtl|design|logic|code|behaviou?r|tests?)(?: (?:and|or) (?:the )?(?:rtl|design|logic|code|behaviou?r|tests?))* "
                   r"(?:stays?|remains?|must (?:stay|remain|not change)) ?(?:unchanged|untouched|the same|as (?:it|they) (?:is|are))?"))
#: files never treated as design inputs when looking for added files
NOT_INPUTS = ("handover.yaml", "README.md", "AGENT.md", "docs/*", "build/*", "__pycache__/*", "*.pyc", "BUILD_NOTE.md")
#: the role that owns each entry stage's work (gets the change request as the owner's note)
ROLE_OF_STAGE = {0: "clarify"}
#: stage-2 roles that a change of each kind reopens (repair visits with the request as the reason)
OWNERS_OF_KIND = {"spec": ("model", "tests", "rtl"), "arch": ("rtl",), "rtl": ("rtl",), "area": ("rtl",), "latency": ("rtl",),
                  "retarget": ("rtl",), "language": ("rtl",), "mapping": ("rtl",)}
#: brief 463: on a design with a supplied processor its program's writer is asked too
SOC_OWNERS_OF_KIND = {"spec": ("firmware",), "arch": ("firmware",)}
FILE_STAGE: tuple[tuple[str, int], ...] = (
    ("spec.md", 0), ("spec.yaml", 0), ("architecture.yaml", 1), ("ARCHITECTURE.md", 1),
    ("rtl/*", 2), ("model.py", 2), ("tests/*", 2), ("verif/*", 2), ("lint/*", 2), ("fw/*", 2),
    ("*.xdc", 3), ("*.sdc", 3), ("build.yaml", 3), ("probes.yaml", 9), ("hw_checks.py", 9), ("BRINGUP.md", 9))
ACTIVITY_STAGE = {"review": 0, "model": 2, "simulation": 2, "formal": 2, "faults": 2, "lint": 2, "cdc": 4,
                  "build": 3, "board": 9}
CATEGORY_STAGE = {"verification": 2, "latency": 2, "throughput": 2, "resources": 3, "timing": 3, "power": 3, "board": 9}
STATE_NEXT = {"spec": 0, "rtl": 2, "simulated": 3, "built": 9, "board-verified": DOC_ONLY, "signed-off": DOC_ONLY}
COPY_SKIP = ("handover.yaml", "README.md", "AGENT.md", "docs/handover/*", "build/*", "__pycache__/*", "*.pyc")


class PickupError(Exception):
    """The design cannot be resumed (a handover with errors, or not in the agent's file layout)."""


def _hit(word: str, low: str) -> str | None:
    pat = word[3:] if word.startswith("re:") else r"\b" + re.escape(word) + r"(s|es)?\b"
    m = re.search(pat, low)
    return m.group(0) if m else None


def without_kept(low: str) -> str:
    """The request without the parts that only say what must stay as it is (brief 477): "do not change the RTL" is not an RTL change."""
    for rx in KEPT:
        low = rx.sub(" ", low)
    return low


def _constraint_clause(c: str) -> bool:
    """Does this clause ask for nothing but a constraint? Every word is known, and the shape is one that only a constraint has: "the clock constraint to 20 ns"
    and "the data bus to 16 pins" are made of known words and change the design."""
    for rx, tag in CONSTRAINT_WORDS:
        c = rx.sub(f" {tag} ", c)
    ws = c.split()
    if not ws or (ws[0] in ("so", "because", "since") and set(ws) <= REASON_WORDS):
        return True
    tags = {w for w in ws if w.isupper()}
    verbs = set(ws) & (CONSTRAINT_VERBS | AMOUNT_VERBS | ADD_VERBS)
    if set(ws) - tags - verbs - CONSTRAINT_FILL:
        return False                                                                        # a word it does not know
    needs = (("TIME", {"DELAY"}), ("CLOCK", {"DELAY", "PATH"}), ("CURRENT", {"DRIVE"}), ("NUMBER", {"DRIVE"}))
    if any(tag in tags and not tags & with_ for tag, with_ in needs) or (verbs & AMOUNT_VERBS and not tags & {"DELAY", "DRIVE", "SLEW"}):
        return False                                                                        # a number that is no delay is a clock period or a count
    for i, w in enumerate(ws):
        rest = [x for x in ws[i + 1:] if x not in CONSTRAINT_FILL]
        if w == "to" and (not rest or (rest[0] if rest[0] != "PIN" else (rest[1:] or [""])[0]) not in ("SITE", "LEVEL", "TIME", "CURRENT", "NUMBER")):
            return False                                                                    # "to use ...", "to the switch": it does something else then
        if w in ADD_VERBS and next((x for x in rest if x not in ("TIME", "CURRENT")), "") not in ("DELAY", "PATH", "DRIVE", "SLEW", "STANDARD", "PINC", "FILE"):
            return False
    return bool(tags - {"PORT"}) or not verbs                                               # a bare name carries on a list; "change led1" alone does not say what


def only_constraints(low: str) -> bool:
    """Is everything this request asks for a constraint (brief 477)? Read clause by clause; in doubt the answer is no, which enters earlier."""
    low = re.sub(r"\bslew rate\b(.*?)\bto (?:slow|fast)\b", r"slew rate\1", low)
    low = CONSTRAINT_HEADING.sub(" ", low)
    return all(_constraint_clause(c) for c in re.split(r"[;,:!?](?!\d)|\.(?!\d)|\b(?:and|then|but|also)\b|\b(?=(?:so|because|since)\b)", low))


def classify_change(text: str | None) -> tuple[str | None, int | None, list[str]]:
    """(kind, stage, matched words): the earliest stage any class matches. No request: (None, None, []). A request that
    matches no class (or only the docs class) is also (None, None, []): the caller asks a question (:func:`question_for`)
    instead of guessing stage 0 (brief 149; before it, an unmatched request silently re-ran from the interview)."""
    if not text or not text.strip():
        return None, None, []
    low = without_kept(text.lower())
    hits, docs = [], False
    for k, s, words in CHANGE_RULES:
        ws = [h for h in (_hit(w, low) for w in words) if h]
        if k == "docs":
            docs = bool(ws)
        elif ws:
            hits.append((s, k, ws))
    if docs and all(set(h[2]) <= DOC_GENERIC for h in hits):   # "fix the typo in the README": docs-only is never guessed (--kind docs)
        hits = []
    timing = any(k == "timing" for _, k, _ in hits)
    hits = [h for h in hits if not (h[1] == "fmax" and timing and all(re.fullmatch(FMAX_WEAK, x) for x in h[2]))]
    if not hits:
        return None, None, []
    s, k, words = min(hits, key=lambda h: h[0])
    if k == "constraints" and not only_constraints(low):                                        # brief 477: with or without a change verb
        return "rtl", 2, words + ["(it says more than constraints: the RTL may change too)"]
    if k in ("timing", "board") and CHANGE_VERBS.search(low):                                    # "add a pipeline stage" under a timing word changes the RTL
        return "rtl", 2, words + ["(a change verb: the RTL changes too)"]
    return k, s, words


def question_for(text: str | None) -> str:
    """The question asked when a change request matches no class (brief 149)."""
    low = (text or "").lower()
    docs_words = next(w for k, _, w in CHANGE_RULES if k == "docs")
    docs = [h for h in (_hit(w, low) for w in docs_words) if h]
    if docs:
        return (f"The request reads as a documentation-only change (matched: {', '.join(docs)}), and that is never guessed. "
                "If nothing but the documents change, run it again with --kind docs; otherwise say what the design should do differently.")
    return ("No change class matched this request, so no entry stage is guessed. Say what you want to change: a goal "
            f"({', '.join(GOAL_KINDS)}), a behaviour or interface (spec), the architecture, the RTL, the pins and constraints, "
            "timing closure or the board test; or pass --kind <class> or --from-stage <0-9>.")


def owners_of_kind(kind: str | None, ddir: Path) -> tuple[str, ...]:
    """The stage-2 roles a change of this kind is given to."""
    from flow.softcpu.agent import is_soc
    return OWNERS_OF_KIND.get(kind or "", ()) + (SOC_OWNERS_OF_KIND.get(kind or "", ()) if is_soc(ddir) else ())


def _stage_of_file(path: str, ddir_rel: str) -> int | None:
    sub = path[len(ddir_rel) + 1:] if path.startswith(ddir_rel + "/") else path
    for pat, s in FILE_STAGE:
        if fnmatch.fnmatch(sub, pat):
            return s
    if sub.endswith((".sdc", ".tcl")):
        return 3
    return 2 if sub.endswith((".sv", ".v", ".vhd", ".vhdl", ".svh", ".vh", ".hex", ".mem", ".xci", ".py")) else None


def entry_stage(h: dict, fresh: dict, change: str | None = None, kind: str | None = None,
                from_stage: int | None = None) -> dict[str, Any]:
    """The stage-choice rule (module docstring). Returns {stage, kind, reasons: [(stage, why)]}."""
    reasons: list[tuple[int, str]] = []
    if from_stage is not None:
        if not 0 <= from_stage <= 9:
            raise PickupError(f"--from-stage {from_stage}: a stage is 0 to 9")
        rule = entry_stage(h, fresh, change, kind)
        notes = [f"--from-stage {from_stage} is later than the rule's stage {rule['stage']}: skipped reasons: "
                 + "; ".join(w for s, w in rule["reasons"] if s < from_stage)] if rule["stage"] is not None and rule["stage"] < from_stage else []
        return {"stage": from_stage, "kind": kind or rule["kind"], "reasons": [(from_stage, "--from-stage given by the owner")],
                "notes": notes}
    if kind:
        k, s, words = kind, STAGE_OF_KIND[kind], ["--kind"]
    else:
        k, s, words = classify_change(change)
        if s is None and change and change.strip():          # brief 149: no class matched: ask, do not guess stage 0
            return {"stage": None, "kind": None, "reasons": [], "notes": [], "question": question_for(change)}
    if s is not None:
        reasons.append((s, f"change request is a {k} change" + (f" (matched: {', '.join(words)})" if words else
                                                                  "")))
    drel = fresh.get("design") or H.rel(Path(fresh["ddir"]))
    for f in (fresh.get("changed_files") or []) + (fresh.get("added_files") or []):
        fs = _stage_of_file(f, drel)
        if fs is not None:
            reasons.append((fs, f"file changed since the handover: {f}"))
    byid = {x["id"]: x for x in (h.get("evidence") or []) + (h.get("measurements") or [])}
    recs = {x["record"]: x for x in (h.get("evidence") or [])}
    for line in fresh.get("stale") or []:
        cid = line.split(":", 1)[0]
        c = byid.get(cid)
        if c is None:
            continue
        st = (ACTIVITY_STAGE.get(c["activity"]) if "activity" in c else
              ACTIVITY_STAGE.get((recs.get(c["record"]) or {}).get("activity"), CATEGORY_STAGE.get(c["category"])))
        if st is not None:
            reasons.append((st, f"stale record: {line}"))
    state = h.get("state") or {}
    if state.get("evidence_vivado") == "earlier" or (fresh.get("vivado") or {}).get("handover") not in (None, H.VIVADO):
        reasons.append((3, f"the recorded builds used another Vivado release than {H.VIVADO}: rebuild from constraints"))
    bid = fresh.get("build_id") or {}
    if bid.get("handover") and bid.get("now") and bid["handover"] != bid["now"]:
        reasons.append((3, f"build ID of today's sources {bid['now']} differs from the handover's {bid['handover']}"))
    gates = state.get("gates") or {}
    if gates and set(gates) <= set(STAGE_NAMES):
        cont = next((i for i, n in enumerate(STAGE_NAMES) if gates.get(n) != "pass"), DOC_ONLY)
        if cont < DOC_ONLY:
            reasons.append((cont, f"continuation: stage {STAGE_NAMES[cont]} is {gates.get(STAGE_NAMES[cont])} in the handover"))
    elif state.get("stage") in STATE_NEXT and STATE_NEXT[state["stage"]] < DOC_ONLY:
        reasons.append((STATE_NEXT[state["stage"]], f"continuation: the handover's state is {state['stage']}"))
    kb = fresh.get("kb_pin") or {}
    notes = [f"knowledge-bank pin {kb.get('handover')} -> {kb.get('now')} (advice may differ; not re-run)"] \
        if kb.get("handover") and kb.get("now") and kb["handover"] != kb["now"] else []
    stage = min((r[0] for r in reasons), default=DOC_ONLY)
    return {"stage": stage, "kind": k, "reasons": reasons, "notes": notes}


def _files_tokens(ddir: Path, h: dict) -> int:
    """What an agent would otherwise read first: README.md and every file the handover lists (characters / 4)."""
    n = len((ddir / "README.md").read_text(errors="replace")) if (ddir / "README.md").is_file() else 0
    for f in h.get("files") or []:
        p = H.ROOT / f["path"]
        if p.is_file():
            n += len(p.read_text(errors="replace"))
    return n // 4


def _run_manifest(ddir: Path) -> dict[str, str]:
    """{path in the design: SHA-256} at the end of the last stage of the run that made this design, from the run's own snapshot record; {} without one."""
    try:
        m = json.loads((ddir.parent / "snapshots.json").read_text())[-1]["manifest"]
        return m if isinstance(m, dict) else {}
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return {}


def _was_there(p: Path, ddir: Path, before: dict[str, str]) -> bool:
    """Is a file the handover does not list one that was there, the same, when the handover was written (brief 477)? The handover lists the files a reader
    needs, not every file, so "not listed" alone does not mean "added": the package marker ``__init__.py`` and the supplied files under ``data/`` made every
    finished run look edited. The run's last snapshot decides; without one, only an empty ``__init__.py``, which holds nothing, is let through."""
    rel = p.relative_to(ddir).as_posix()
    if rel in before:
        return before[rel] == H.sha256(p)
    return p.name == "__init__.py" and p.stat().st_size == 0


def load(ddir: Path, deep: bool = True) -> dict[str, Any]:
    """AGENT.md, its token size against the design's files, the handover and the freshness report."""
    ddir = ddir.resolve()
    if not (ddir / "handover.yaml").is_file() or not (ddir / "AGENT.md").is_file():
        raise PickupError(f"{ddir}: no handover.yaml and AGENT.md (write them first: python -m flow.handover write)")
    try:
        h = H.load(ddir)
        fresh = H.freshness(ddir, deep=deep)
    except (Exception, SystemExit) as ex:                    # noqa: BLE001 (a broken handover is refused, not trusted)
        raise PickupError(f"{H.rel(ddir)}: the handover cannot be read or checked: {type(ex).__name__}: {ex}"[:600])
    fresh["ddir"] = str(ddir)
    listed = {f.get("path") for f in h.get("files") or [] if isinstance(f, dict)}
    before = _run_manifest(ddir)
    fresh["added_files"] = sorted(H.rel(p) for p in ddir.rglob("*") if p.is_file() and not p.is_symlink()
                                  and H.rel(p) not in listed and not _was_there(p, ddir, before)
                                  and not any(fnmatch.fnmatch(str(p.relative_to(ddir)), x) for x in NOT_INPUTS))
    return {"agent_md": (ddir / "AGENT.md").read_text(), "agent_tokens": H.agent_tokens(ddir),
            "files_tokens": _files_tokens(ddir, h), "handover": h, "fresh": fresh}


def moved(p: Path, old: str, new: str) -> bytes:
    """The bytes of a design file once its design has moved from the directory ``old`` to ``new``: that path is rewritten in the files that name it."""
    if p.suffix in (".yaml", ".yml", ".py", ".tcl", ".sh", ".md") and old in (t := p.read_text(errors="replace")):
        return re.sub(re.escape(old) + r"(?=[/\s'\",\]]|$)", new, t, flags=re.M).encode()   # the whole path only
    return p.read_bytes()


def copy_design(src: Path, dst: Path) -> list[str]:
    """Copy the design into the run (renderings and build outputs left out); rewrite the old directory path."""
    src, dst = src.resolve(), dst.resolve()
    old, new = H.rel(src), H.rel(dst)
    out = []
    for p in sorted(src.rglob("*")):
        r = str(p.relative_to(src))
        if not p.is_file() or any(fnmatch.fnmatch(r, pat) for pat in COPY_SKIP) or p.is_symlink():
            continue
        q = dst / r
        q.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, q)
        if (b := moved(p, old, new)) != p.read_bytes():
            q.write_bytes(b)
        out.append(r)
    return out


#: brief 275: a file the request's text names is attached automatically only from here (a user's notes), never an RTL, model or test file: the Modeller and the
#: Verifier work blind of the RTL, so a design file reaches them only through an explicit ``--attach``
AUTO_ATTACH_DIR = "docs/notes"
MAX_ATTACH_BYTES = 1_000_000
_PATH_TOKEN = re.compile(r"[A-Za-z0-9_./-]+")


def _attach_name(dst_dir: Path, name: str) -> str:
    """A file name unused in ``dst_dir``: the base name, else ``stem_2.ext``, ``stem_3.ext``..."""
    base = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(name).name).lstrip(".") or "attachment"
    stem, suf = Path(base).stem, Path(base).suffix
    cand, n = base, 1
    while (dst_dir / cand).exists():
        n += 1
        cand = f"{stem}_{n}{suf}"
    return cand


def attach_inputs(design: Path, files: list[Path] | None, change: str | None) -> list[str]:
    """Brief 275: copy the change request's attachments into ``design/docs/change_inputs/`` (every role may read the folder, none may write it; see
    ``roles.CHANGE_INPUTS_DIR``) and return the design-relative paths. The attachments are ``files`` (``resume --attach``, any readable regular file,
    copied by content, so a symlink gives its target's bytes and no link) and each file under ``docs/notes/`` of the design that the change text names.
    Attachments left by an earlier resume are removed first (they were that change's, and the folder is the run's own copy). A missing file, a
    directory or a file over 1 MB is an error: nothing half-attached."""
    from agent.graph.roles import CHANGE_INPUTS_DIR
    design = design.resolve()
    dst = design / CHANGE_INPUTS_DIR
    if dst.exists():
        shutil.rmtree(dst)
    picked: list[Path] = []
    for f in files or []:
        f = Path(f)
        if not f.is_file():
            raise PickupError(f"--attach {f}: not a file")
        if f.stat().st_size > MAX_ATTACH_BYTES:
            raise PickupError(f"--attach {f}: larger than {MAX_ATTACH_BYTES} bytes")
        picked.append(f)
    notes = (design / AUTO_ATTACH_DIR).resolve()
    for tok in dict.fromkeys(_PATH_TOKEN.findall(change or "")):
        cand = (design / tok.strip("./") if tok.strip("./") else None)
        if cand is None or not cand.is_file():
            continue
        real = cand.resolve()
        if notes in real.parents and design in real.parents and real.stat().st_size <= MAX_ATTACH_BYTES and real not in [x.resolve() for x in picked]:
            picked.append(real)
    out = []
    for f in picked:
        dst.mkdir(parents=True, exist_ok=True)
        name = _attach_name(dst, f.name)
        shutil.copyfile(f, dst / name)
        out.append(f"{CHANGE_INPUTS_DIR}/{name}")
    return out


def attachment_note(paths: list[str]) -> str:
    return (" ATTACHED FILES (read-only, inside the design; read them with read_file): " + ", ".join(paths)) if paths else ""


def missing_layout(ddir: Path) -> list[str]:
    """The files of the agent's layout that ``ddir`` lacks: with one missing, :func:`prepare` refuses the design (the Navigator asks this before a start)."""
    return [f for f in ("spec.md", "spec.yaml") if not (Path(ddir) / f).is_file()]


#: Brief 477: said to the role that owns the constraints stage, which could also write the RTL
CONSTRAINTS_ONLY_NOTE = " (This request is about the constraints only: change the constraints file, and leave the RTL, the model and the tests as they are.)"


#: brief 477 C: how a repeat visit of the entry stage is told the request again
CARRIED_REQUEST = "The change request this run was started with. It stands until this stage passes; keep what is already done of it: {}"


def carried_request(state: dict, n: int, role: str, note: str) -> str:
    """``note`` as ``role`` is to read it at a visit of stage ``n``, with the request that started the run while the entry stage has not passed (brief 477 C).
    A visit takes the note out of the state, so after a failed gate the request was in no message. The first visit has it as its note; a later note (an edit,
    a spec return, an architecture change) is kept and leads. No request, another stage or another role: ``note`` as it is."""
    r = state.get("change_request") or {}
    text = r.get("text") or ""
    if (not text or r.get("stage") != n or r.get("role") != role or text in (state.get("note") or "")
            or any(h.get("n") == n and h.get("passed") and h.get("gated", True) for h in state.get("history") or [])):
        return note
    again = CARRIED_REQUEST.format(text)
    return f"{note}\n{again}\nWhere the two differ, follow the note above." if note else again


def prepare(ddir: Path, rt, entry: dict, change: str | None, attach: list[Path] | None = None) -> dict[str, Any]:
    """Rebuild the graph state for ``rt`` (a new run named after the design): copy the design, carry the architecture
    approval when the entry is after stage 1, and build the initial graph state."""
    from flow import architecture as arch_mod
    ddir = ddir.resolve()
    missing = missing_layout(ddir)
    if missing:
        raise PickupError(f"{H.rel(ddir)} is not in the agent's file layout (no {', '.join(missing)}): the graph cannot "
                          "re-run its gates; re-check it with its own commands instead")
    copied = copy_design(ddir, rt.design)
    attached = attach_inputs(rt.design, attach, change)      # brief 275: after the copy (which would carry an older resume's), before the request is worded
    if attached and change:
        change = change + attachment_note(attached)
    gates = (H.load(ddir).get("state") or {}).get("gates") or {}
    n = entry["stage"]
    if n >= 2 and (rt.design / "architecture.yaml").is_file() and (
            gates.get("board-and-device-planning") == "pass" or not set(gates) <= set(STAGE_NAMES) or not gates):
        arch_mod.write_approval(rt.design, "handover", "owner", f"carried from the handover of {H.rel(ddir)} (resume)")
    kind = entry.get("kind")
    if change and kind == "constraints" and n >= STAGE_OF_KIND["constraints"]:
        change += CONSTRAINTS_ONLY_NOTE
    state: dict[str, Any] = {"run_id": rt.run_id, "stage": n, "visits": {}, "history": [], "resumed_from": H.rel(ddir)}
    carried = [s for s in STAGE_NAMES[:n] if gates.get(s) == "pass"]     # passed in the handover; inputs unchanged (rule)
    if carried:
        state["carried"] = carried
    if change:
        state["note"] = change
        state["note_role"] = ROLE_OF_STAGE.get(n, "rtl")
        state["change_request"] = {"stage": n, "role": state["note_role"], "text": change}      # brief 477 C: told again until this stage passes
        owners = {r: [f"CHANGE REQUEST (resume of {H.rel(ddir)}): {change}"] for r in owners_of_kind(kind, ddir)}
        if owners:
            state["owners"] = owners
    (rt.run_dir / "resume_copied.json").write_text(json.dumps(copied, indent=1))
    return state
