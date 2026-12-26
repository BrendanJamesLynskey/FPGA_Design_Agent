"""Brief 229: return to the specification from any stage when a requirement gap is found, instead of failing.

A role at any stage may raise a **gap report** (``GAP_REPORT.yaml`` in the design directory). It is not a failure and does not use the stage's
repair visit. A fresh-context checker that is not the raising role reads the frozen requirements and either finds the situation covered by a
requirement (the claim is rejected, recorded, and the stage carries on as a normal repair: the "never the model's choice" rule of
``stages.route_failure`` still holds) or confirms a real gap or conflict. A cause the tools found themselves (``stages.classify`` returning ``spec``,
brief 227's mechanical consistency checks) needs no checker. A confirmed gap becomes **one question** with the role's proposed reading as the
default; the answer amends or adds requirements, which are validated and re-frozen as a new version with the gap as the reason. The change is then
traced to the artefacts that cite a changed requirement and the run rewinds only as far as the earliest of them, with every other file locked by
hash. With nobody to answer the run pauses (``REQUIREMENTS_NEEDED.md``, exit status 3) and resumes from its saved state; it never fails and never
guesses (``--requirements loose`` takes the proposed reading as a recorded, derived default).

The model calls (the checker and the amender) are passed in as ``(system, user) -> text`` callables, so every rule here is tested with fakes.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

import yaml

from agent.core import cut
from flow import readiness as R
from flow import spec_read

SCHEMA = "fpga-design-agent/spec-return/v1"
GAP_FILE = "GAP_REPORT.yaml"
STATE_DIR = ("build", "requirements")
RETURNS_FILE = "spec_returns.json"
LOCK_FILE = "locked_files.json"
LAPSED_FILE = "locked_files.lapsed.json"       # brief 257 (tt): the lock after it lapsed (kept for the record; the role jail reads only LOCK_FILE)
#: the verdicts of a claim that was rejected: the situation is covered, the checker could not be read, the case cannot occur, or the answer said the requirements stand
REJECTED_VERDICTS = ("covered", "unreadable", "impossible", "answered_no_change")
GAPS_DIR = "gaps"
DEFAULT_CAP = 3                       # spec returns per run
DEFAULT_CALLS = 12                    # model calls spec returns may use per run (checker + amender): their own share, not the stage's
KINDS = ("not_covered", "conflict", "missing_value")
STOP_PREFIX = "requirements:"          # exit status 3 (agent.graph.requirements.EXIT_REQUIREMENTS)
CAP_STOP = "requirements: still changing after {cap} spec returns"

LLM = Callable[[str, str], str]

GAP_NOTE = (
    "\n\nIf you find that the requirements themselves are the problem (a case none of them covers, two that conflict, a value the design needs "
    "that nobody gave), do not work around it silently: write `GAP_REPORT.yaml` in the design directory, a list of entries with the keys "
    "`kind` (not_covered | conflict | missing_value), `ids` (the requirement ids concerned, or []), `situation`, `why_blocks` (why the design "
    "cannot proceed without an answer), `proposed` (the reading you would choose) and `evidence` (file and line, failing check or trace). "
    "A checker who has not seen your work reads the requirements and may reject the claim if a requirement already covers it; then you carry on "
    "as before. Raising a gap costs no repair visit. Do not raise one for a fault in your own work.")

CHECK_SYSTEM = (
    "You are the checker of a requirements gap report. You have not seen the design or the work that led to the report. You are given the frozen "
    "requirements and the report. Decide from the requirements alone. Reply with one JSON object: "
    '{"verdict": "covered" | "gap", "by": "<requirement id that covers the situation, when covered>", "why": "<one or two sentences>"}. '
    "Say covered only when a named requirement, read as written, settles the situation the report describes, including which behaviour the design must "
    "show. Say gap when no requirement settles it, when two requirements give different answers, or when a value the design needs is in none of them. "
    "A reading that a requirement could be stretched to cover is a gap.")

AMEND_NOTE = ("A spec return: the gap below was confirmed and the user (or the oracle) answered it. Change only the requirements the answer settles; "
              "keep every other row as it is.")


# ---- the gap report ------------------------------------------------------------------------------------------------------------------
@dataclass
class Gap:
    id: str
    stage: int
    raised_by: str                 # a role name, or "tools" for a cause the tools found
    kind: str
    ids: list[str]
    situation: str
    why_blocks: str
    proposed: str
    evidence: str
    origin: str = "role"           # role | tool

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def gap_problems(d: Any) -> list[str]:
    """What is wrong with one raw gap entry (empty when it is a valid report). The schema: the requirement ids concerned (a list, maybe empty), the
    situation, why the design cannot proceed, the reading the role would choose and the evidence; each a non-empty text."""
    if not isinstance(d, dict):
        return ["a gap entry must be a mapping"]
    out: list[str] = []
    if d.get("kind") not in KINDS:
        out.append(f"kind must be one of {', '.join(KINDS)} (got {d.get('kind')!r})")
    ids = d.get("ids")
    if not isinstance(ids, list) or not all(isinstance(i, (str, int)) for i in ids):
        out.append("ids must be a list of requirement ids (an empty list when none is concerned)")
    for k in ("situation", "why_blocks", "proposed", "evidence"):
        if not R.norm(d.get(k)):
            out.append(f"{k} is missing or empty")
    return out


def load_gap_file(design: Path, *, stage: int = 0, raised_by: str = "role", start: int = 1) -> tuple[list[Gap], list[str]]:
    """The valid gap reports in ``GAP_REPORT.yaml`` and the problems of the invalid ones. A file that cannot be read is one problem, not an error."""
    p = Path(design) / GAP_FILE
    if not p.is_file():
        return [], []
    try:
        doc = yaml.safe_load(p.read_text())
    except (OSError, yaml.YAMLError) as e:
        return [], [f"{GAP_FILE} cannot be read: {type(e).__name__}: {str(e)[:120]}"]
    items = doc.get("gaps", doc) if isinstance(doc, dict) and "gaps" in doc else doc
    if isinstance(items, dict):
        items = [items]
    if not isinstance(items, list):
        return [], [f"{GAP_FILE} must be a list of gap entries"]
    gaps, probs = [], []
    for i, d in enumerate(items):
        bad = gap_problems(d)
        if bad:
            probs.append(f"entry {i + 1}: " + "; ".join(bad))
            continue
        gaps.append(Gap(id=f"G{start + len(gaps)}", stage=stage, raised_by=raised_by, kind=d["kind"], ids=[str(x) for x in d["ids"]],
                        situation=R.norm(d["situation"]), why_blocks=R.norm(d["why_blocks"]), proposed=R.norm(d["proposed"]),
                        evidence=R.norm(d["evidence"])))
    return gaps, probs


PLANT_ENV = "FDA_SPEC_RETURN_PLANT"               # brief 253: path of a hand-written gap report to place in the design directory (a test hook)
PLANT_STAGE_ENV = "FDA_SPEC_RETURN_PLANT_STAGE"   # the stage boundary at which to place it (default 2)


def plant_from_env(design: Path, stage: int, env: dict[str, str] | None = None) -> str | None:
    """A test hook for the live check of the return path (brief 253): when ``FDA_SPEC_RETURN_PLANT`` names a file, copy it to ``GAP_REPORT.yaml`` in the design
    directory once, at the end of stage ``FDA_SPEC_RETURN_PLANT_STAGE`` (default 2), unless the design already has a report. The run's record says it was planted
    (``planted`` in ``spec_returns.json``, the summary's ``spec_return`` block), so a planted report is never reported as one a role found. Off when unset."""
    import os
    e = os.environ if env is None else env
    src = (e.get(PLANT_ENV) or "").strip()
    if not src:
        return None
    try:
        at = int(e.get(PLANT_STAGE_ENV) or 2)
    except ValueError:
        at = 2
    st = read_state(design)
    if stage != at or st.get("planted") or (Path(design) / GAP_FILE).is_file() or not Path(src).is_file():
        return None
    (Path(design) / GAP_FILE).write_text(Path(src).read_text())
    st["planted"] = {"file": Path(src).name, "stage": stage, "when": R.now()}
    write_state(design, st)
    return Path(src).name


def archive_gap_file(design: Path, gap_id: str) -> None:
    """Move the raised file out of the design so it is not read twice (kept under build/requirements/gaps/)."""
    p = Path(design) / GAP_FILE
    if p.is_file():
        d = Path(design).joinpath(*STATE_DIR, GAPS_DIR)
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{gap_id}_{R.now().replace(':', '')}.yaml").write_text(p.read_text())
        p.unlink()


_SPEC_CAUSES = {"constants CONST-ID-01": "a design id bound to a value that the spec quotes differently, and spec.yaml holds the wrong value",
                "model": "the model and the spec disagree"}


def gap_from_failure(stage: int, fails: list[str], gid: str = "G1") -> Gap | None:
    """A tool-derived spec cause (``stages.classify`` returned ``spec``): a gap report built from the failing gate text. No checker reads it."""
    text = " ".join(fails)
    ids = sorted(set(re.findall(r"\bREQ-[A-Za-z0-9_.]*[A-Za-z0-9_]", text)))
    if not text.strip():
        return None
    kind = "conflict" if ("held by spec.yaml" in text or "disagree" in text or "mismatch" in text) else "not_covered"
    return Gap(id=gid, stage=stage, raised_by="tools", kind=kind, ids=ids, origin="tool",
               situation="a gate found a cause in the specification: " + cut.listed(fails, cut.LOG_CHARS, "; "),
               why_blocks="the gate that failed reads the specification as written and the design cannot satisfy both it and the gate",
               proposed="keep the design as built and correct the specification to the value the gate shows",
               evidence=cut.listed(fails, cut.LOG_CHARS, "; "))


# ---- the checker ---------------------------------------------------------------------------------------------------------------------
@dataclass
class Verdict:
    verdict: str                   # covered | gap | unreadable
    by: str | None = None
    why: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def rows_for_checker(spec: dict[str, Any]) -> str:
    return yaml.safe_dump([{"id": str(r["id"]), "text": R.norm(r.get("text"))} for r in R.reqs_of(spec)], sort_keys=False)


def check_gap(llm: LLM, gap: Gap, spec: dict[str, Any], *, retries: int = 1) -> Verdict:
    """A fresh-context reading (no history of the raising role). ``covered`` must name a requirement that exists, else the reply is unusable; an unusable
    reply twice is ``unreadable``, which the caller treats as a rejected claim (a checker fault never opens the specification)."""
    known = {str(r["id"]) for r in R.reqs_of(spec)}
    user = f"Requirements:\n{rows_for_checker(spec)}\nGap report:\n{yaml.safe_dump({k: v for k, v in gap.as_dict().items() if k in ('kind', 'ids', 'situation', 'why_blocks', 'proposed')}, sort_keys=False)}"
    for _ in range(retries + 1):
        d = _parse(llm(CHECK_SYSTEM, user))
        if not d:
            continue
        v = str(d.get("verdict", "")).strip().lower()
        if v == "gap":
            return Verdict("gap", None, R.norm(d.get("why")))
        if v == "covered" and str(d.get("by", "")) in known:
            return Verdict("covered", str(d["by"]), R.norm(d.get("why")))
    return Verdict("unreadable", None, "the checker gave no usable verdict twice")


# ---- a corner that cannot occur (brief 256) -------------------------------------------------------------------------------------------
_WE_PORT = re.compile(r"(^|_)(we|wen|wr_en|write_en|write_enable)$", re.I)
_SAME_CLOCK = re.compile(r"\b(same|simultaneous)\s+(clock|cycle)\b|\bat the same time\b", re.I)


def _write_targets(spec: dict[str, Any]) -> dict[str, str]:
    """Token (a writable register name, or a field named in its ``bits`` text in capitals) to the register's offset."""
    out: dict[str, str] = {}
    for r in spec_read.register_rows(spec):
        if re.sub(r"[^A-Z]", "", str(r.get("access", "")).upper()) in ("RO", "R", "READONLY", ""):
            continue
        off = str(r.get("offset"))
        out[str(r.get("name"))] = off
        for m in re.finditer(r"\b\d+(?::\d+)?\s+([A-Z][A-Z0-9_]{2,})\b", str(r.get("bits", ""))):
            out.setdefault(m.group(1), off)
    return out


def unobservable_coincidence(gap: Gap, spec: dict[str, Any]) -> str | None:
    """Brief 256: why a report cannot be about a real case, or None. The corner is two register writes in one clock (a cited requirement says
    "in the same clock" and names two writes to different registers) on a port with one write strobe and one write latency
    (``timing.latency.write_effect``): at most one register is written per clock and every write takes effect the clock after ``h_we``, so two writes
    cannot take effect in the same clock. A role (and a checker that reads only the requirement rows) can still see an ambiguity in such a clause
    (brief 255, arm C); the port facts settle it. Only this exact shape is refused; two bits of one register, or a port with two strobes, are not."""
    ports = [p for p in spec.get("ports") or [] if isinstance(p, dict) and spec_read.direction(p) in ("in", "internal") and _WE_PORT.search(str(p.get("name", "")))]
    lat = (((spec.get("timing") or {}).get("latency")) or {}).get("write_effect")
    if len(ports) != 1 or not lat:
        return None
    targets = _write_targets(spec)
    for r in R.reqs_of(spec):
        if str(r["id"]) not in {str(i) for i in gap.ids}:
            continue
        text = R.norm(r.get("text"))
        if not _SAME_CLOCK.search(text):
            continue
        hit = {t: o for t, o in targets.items() if re.search(rf"\b{re.escape(t)}\b", text)}
        offs = sorted(set(hit.values()))
        if len(offs) >= 2:
            return (f"{r['id']} puts writes to {', '.join(sorted(hit))} in the same clock, but the register port has one write strobe ({ports[0]['name']}), so at most one "
                    f"register is written per clock, and every write takes effect {lat}: two writes cannot take effect in the same clock, so the case cannot occur "
                    "(a write in the next clock is a later write with the same latency, not the same clock).")
    return None



def _parse(text: Any) -> dict[str, Any] | None:
    from agent.graph.readiness import parse_json
    return parse_json(text)


# ---- the ledger of returns -----------------------------------------------------------------------------------------------------------
def returns_path(design: Path) -> Path:
    return Path(design).joinpath(*STATE_DIR, RETURNS_FILE)


def read_state(design: Path) -> dict[str, Any]:
    try:
        d = json.loads(returns_path(design).read_text())
        if isinstance(d, dict):
            return d
    except (OSError, ValueError):
        pass
    return {"schema": SCHEMA, "cap": DEFAULT_CAP, "calls_cap": DEFAULT_CALLS, "returns": 0, "calls": 0, "events": [], "pending": None}


def write_state(design: Path, st: dict[str, Any]) -> None:
    p = returns_path(design)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st, indent=1, default=str) + "\n")


def configure(design: Path, *, cap: int | None = None, calls: int | None = None) -> dict[str, Any]:
    st = read_state(design)
    if cap is not None:
        st["cap"] = int(cap)
    if calls is not None:
        st["calls_cap"] = int(calls)
    write_state(design, st)
    return st


def cap_reached(st: dict[str, Any]) -> bool:
    return int(st.get("returns", 0)) >= int(st.get("cap", DEFAULT_CAP))


def calls_left(st: dict[str, Any], extra: int = 0) -> bool:
    """Whether one more model call fits in the spec returns' own budget; ``extra`` counts calls made in this pass and not yet recorded."""
    return int(st.get("calls", 0)) + extra < int(st.get("calls_cap", DEFAULT_CALLS))


def next_gap_id(st: dict[str, Any]) -> str:
    return f"G{len(st.get('events') or []) + 1}"


def pause_count(st: dict[str, Any]) -> int:
    """How many times the run paused for an answer (brief 257, uu): the number of ``set_pending`` calls, not the end state, so a run that paused and was
    resumed still shows it and an answer refused as conflicting counts as a second pause. A record written before 257 has no ``pause_log``; its pauses are
    read from the events: a gap answered by a person (no quote from an oracle, not the derived default) was paused once for the answer, and a gap whose
    answer was refused (``why`` starts "the answer was refused") once more per refusal; a gap still pending counts one. ``paused`` stays the end state."""
    log = st.get("pause_log")
    if log is not None:
        return len(log)
    n = 1 if st.get("pending") else 0
    for e in st.get("events") or []:
        if e.get("answer") and not e.get("quote") and e.get("answered_by") != "default":
            n += 1
        if str(e.get("why") or "").startswith("the answer was refused"):
            n += 1
    return n


def summary(design: Path) -> dict[str, Any]:
    """What goes in the run record, the handover and 227's requirements-quality score: returns, confirmed against rejected, the stage each was found
    at, and what was kept and redone."""
    st = read_state(design)
    ev = st.get("events") or []
    conf = [e for e in ev if e.get("verdict") in ("gap", "tool")]
    edited = set(locked_edits(design)) | set(st.get("locked_edits_flagged") or [])      # (257: after the lock lapsed the flagged list is what remains) # brief 253: a file the return said was kept but a role changed anyway counts as rewritten, not kept (a new requirement no file cites locks every file)
    return {"returns": int(st.get("returns", 0)), "cap": st.get("cap"), "gaps_confirmed": len(conf),
            "claims_rejected": sum(1 for e in ev if e.get("verdict") in REJECTED_VERDICTS),
            "found_at_stage": [e["gap"]["stage"] for e in conf], "model_calls": int(st.get("calls", 0)),
            "paused": bool(st.get("pending")), "pauses": pause_count(st), "lock_lapses": len(st.get("lock_lapses") or []), "planted": st.get("planted"), "locked_edits_flagged": list(st.get("locked_edits_flagged") or []),
            "redone": [{"gap": e["gap"]["id"], "rewound_to": (e.get("impact") or {}).get("rewind_to"),
                        "kept_files": len(set((e.get("impact") or {}).get("keep") or []) - edited),
                        "rewritten_files": len((e.get("impact") or {}).get("redo") or []) + len(set((e.get("impact") or {}).get("keep") or []) & edited),
                        "kept_files_edited_anyway": len(set((e.get("impact") or {}).get("keep") or []) & edited),
                        "tests_rerun": len((e.get("impact") or {}).get("tests_rerun") or []), "tests_kept": len((e.get("impact") or {}).get("tests_kept") or [])}
                       for e in conf if e.get("impact")]}


def checklist_candidates(design: Path) -> list[dict[str, Any]]:
    """Brief 227's reviewer: the question it should have asked, one per confirmed gap. Proposed candidates only; never merged automatically (brief 223)."""
    out = []
    for e in read_state(design).get("events") or []:
        if e.get("verdict") in ("gap", "tool") and e.get("answer"):
            g = e["gap"]
            out.append({"proposed": True, "found_at_stage": g["stage"], "kind": g["kind"], "topic": "found late",
                        "question": g["situation"][:240], "ids": g["ids"], "source": f"spec return {g['id']}"})
    return out


# ---- the question and the answer -----------------------------------------------------------------------------------------------------
def question_for(gap: Gap):
    """One question for the interview answerer (the user, or the oracle in benchmarks), with the proposed reading as the default."""
    from agent.graph.interview import Question
    ids = (" (requirements " + ", ".join(gap.ids) + ")") if gap.ids else ""
    kind = {"not_covered": "A case the requirements do not cover", "conflict": "Two requirements that conflict", "missing_value": "A value the design needs"}[gap.kind]
    return Question(id=gap.id, text=f"{kind}{ids}: {gap.situation} What should the design do?", default=gap.proposed, reason=gap.why_blocks)


def needed_markdown(gap: Gap, why: str) -> str:
    return "\n".join(["# Requirements needed before this design can go on", "",
                      f"A {gap.kind.replace('_', ' ')} was found at stage {gap.stage} ({gap.raised_by}) and confirmed ({why}). The run is paused, not failed. "
                      f"Answer in `{R.ANSWERS_FILE}` (`{gap.id}: <your answer>`), then `python -m agent resume <run-id>`.", "",
                      f"- Question {gap.id}: {gap.situation}", f"- Why the design cannot proceed: {gap.why_blocks}", f"- Proposed reading (the default): {gap.proposed}",
                      f"- Requirements concerned: {', '.join(gap.ids) or '(none yet)'}", f"- Evidence: {gap.evidence}", ""])


def answer_conflicts(st: dict[str, Any], gap: Gap, changed: list[str], spec_after: dict[str, Any]) -> list[str]:
    """The consistency check on an answer: problems with the amended set itself (brief 227's checks) and any row an *earlier* answer set that this
    answer changes again. A user could otherwise answer a later question in a way that silently contradicts an earlier answer."""
    probs = [p.text for p in R.consistency_problems(spec_after) if p.blocks("standard")]
    for e in st.get("events") or []:
        if e.get("answer") and e["gap"]["id"] != gap.id:
            clash = sorted(set(e.get("changed_ids") or []) & set(changed))
            if clash:
                probs.append(f"this answer changes {', '.join(clash)}, which the answer to {e['gap']['id']} set: " + R.norm(e.get("answer"))[:160])
    return probs


def apply_answer(design: Path, spec: dict[str, Any], gap: Gap, answer: str, llm: LLM, *, by: str, level: str = "standard", derived: bool = False,
                 ) -> tuple[dict[str, Any], dict[str, Any]]:
    """Amend or add requirements from the answer, validate, re-freeze as a new version with the gap as the reason. Returns ``(spec, record)``;
    ``record['problems']`` non-empty means nothing was frozen (the caller pauses with the problem as the question). ``record['no_change']``
    (brief 257): the answer says the requirements stand as written (the amender returned a readable reply that changes nothing and refused nothing); nothing
    is frozen and that is not a problem. An unreadable reply, or one whose every change was refused, still is."""
    from agent.graph.readiness import Q, amend, apply_amendment
    design = Path(design)
    st = read_state(design)
    if not R.read_frozen(design):                                   # no freeze yet (readiness off): the set before the answer is version 1
        R.freeze(design, spec, level=level, rounds=0, why="baseline before the first spec return")
    before = {str(r["id"]): R.norm(r.get("text")) for r in R.reqs_of(spec)}
    led = R.read_ledger(design)
    q = Q(id=gap.id, text=gap.situation, ids=list(gap.ids), answer=answer, by=by)
    am = amend(llm, spec, [q], [AMEND_NOTE], list((led.get("ids") or {}).keys()))
    spec2, revised, refused = apply_amendment(spec, led, am)
    after = {str(r["id"]): R.norm(r.get("text")) for r in R.reqs_of(spec2)}
    changed = sorted({i for i in set(before) | set(after) if before.get(i) != after.get(i)})
    rec: dict[str, Any] = {"changed_ids": changed, "revised": revised, "refused": refused, "problems": [], "no_change": False}
    if not changed and am and not refused:          # brief 257 (ss): the amender read the answer and found nothing to change: the requirements stand as written
        rec["no_change"] = True
        return spec, rec
    if not changed:
        rec["problems"] = ["the answer changed no requirement (the amender returned no usable change)" + (": " + "; ".join(refused) if refused else "")]
        return spec, rec
    if derived:                                                      # the proposed reading taken with nobody to answer: recorded, never validated by the user
        for r in R.reqs_of(spec2):
            if str(r["id"]) in changed:
                r["derived"] = True
                r["source"] = f"derived default of spec return {gap.id}: the proposed reading, nobody answered"
    rec["problems"] = answer_conflicts(st, gap, changed, spec2)
    if rec["problems"]:
        return spec, rec
    R.update_ledger(design, spec2, revised=revised)
    fr = R.freeze(design, spec2, level=level, rounds=0, why=f"spec return {gap.id} (stage {gap.stage}): {gap.situation[:120]}")
    (design / "spec.yaml").write_text(yaml.safe_dump(spec2, sort_keys=False))
    rec.update(version=fr["version"], old_text={i: before.get(i) for i in changed}, new_text={i: after.get(i) for i in changed})
    return spec2, rec


# ---- impact, the incremental rewind, the locks ---------------------------------------------------------------------------------------
_TESTS = ("tests", "test", "verif", "tb", "formal", "chk", "checkers", "bench")


def kind_of(rel: str) -> tuple[str, int] | None:
    """(artefact kind, the earliest stage that owns it) for a design file; None for a file that is not a design artefact."""
    parts = Path(rel).parts
    name = parts[-1].lower()
    if parts[0] == "build":
        return None
    if name in ("architecture.md", "architecture.yaml"):
        return "architecture", 1
    if name.endswith(".xdc") or name.endswith(".sdc") or name == "build.yaml":
        return "constraint", 3
    if any(p in _TESTS for p in parts[:-1]) or name.startswith("test_") or name.endswith(("_tb.sv", "_tb.v", "_tb.vhd")) or name.endswith(".sby"):
        return ("assertion" if name.endswith((".sv", ".sby")) and any(p in ("formal", "chk", "checkers") for p in parts) else "test"), 2
    if name == "model.py":
        return "model", 2
    if name.endswith((".sv", ".v", ".vhd", ".vhdl", ".svh")):
        return "rtl", 2
    return None


def _cites(text: str, rid: str) -> bool:
    return re.search(r"(?<![A-Za-z0-9_.-])" + re.escape(rid) + r"(?![A-Za-z0-9_])", text) is not None


def design_files(design: Path) -> dict[str, tuple[str, int]]:
    out = {}
    for p in sorted(Path(design).rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            rel = str(p.relative_to(design))
            k = kind_of(rel)
            if k:
                out[rel] = k
    return out


def impact(design: Path, changed_ids: list[str], *, new_ids: list[str] | None = None, found_at: int = 2, related_ids: list[str] | None = None) -> dict[str, Any]:
    """Trace each changed requirement to the artefacts that cite it (architecture item, RTL module, test, assertion, constraint) and rewind to the
    earliest stage that owns one; every other file is kept. A requirement with no artefact yet (new) rewinds to the architecture when the gap was found
    after it, so a structural consequence is not missed (recorded as the reason). The verification re-run set: tests and assertions that cite a changed
    requirement, or that mention an impacted RTL module; the rest keep their earlier passes."""
    design = Path(design)
    files = design_files(design)
    texts = {}
    for rel in files:
        try:
            texts[rel] = (design / rel).read_text(errors="replace")
        except OSError:
            texts[rel] = ""
    hit: dict[str, list[str]] = {}
    for rid in changed_ids:
        hit[rid] = [rel for rel in files if _cites(texts[rel], rid)]
    untraced = [rid for rid in changed_ids if not hit[rid]]
    reason = "earliest stage owning an artefact that cites a changed requirement"
    related: dict[str, list[str]] = {}
    for rid in untraced:                       # brief 253: a NEW requirement refines the ones the gap concerned: the artefacts that cite those are what it can change
        if rid in (new_ids or []):
            for rel_id in related_ids or []:
                if rel_id not in changed_ids:
                    related.setdefault(rid, []).extend(rel for rel in files if rel not in related.get(rid, []) and _cites(texts[rel], rel_id))
    for rid, rels in related.items():
        hit[rid] = sorted(set(rels))
    if related:
        reason = "a new requirement refines " + ", ".join(related_ids or []) + ": the artefacts that cite those are redone, the architecture is re-checked only if one of them is in it"
    redo = sorted({rel for v in hit.values() for rel in v})
    stages = [files[rel][1] for rel in redo]
    untraced = [rid for rid in changed_ids if not hit[rid]]
    if untraced and (not stages or set(untraced) & set(new_ids or [])):
        stages.append(1 if found_at >= 1 else 2)
        reason = "a changed requirement no artefact cites yet (new or untraced): the architecture is re-checked, the rest is kept"
    rewind = min(stages) if stages else 1
    modules = set()
    for rel in redo:
        if files[rel][0] == "rtl":
            modules |= set(re.findall(r"(?m)^\s*module\s+(\w+)", texts[rel])) | set(re.findall(r"(?im)^\s*entity\s+(\w+)\s+is", texts[rel]))
    cone = set(modules)                         # the cone of influence: every module that instantiates an impacted one, and so on up
    defs = {rel: set(re.findall(r"(?m)^\s*module\s+(\w+)", texts[rel])) | set(re.findall(r"(?im)^\s*entity\s+(\w+)\s+is", texts[rel])) for rel in files if files[rel][0] == "rtl"}
    grew = True
    while grew:
        grew = False
        for rel, mods in defs.items():
            if not mods <= cone and any(re.search(r"\b" + re.escape(m) + r"\b", re.sub(r"(?m)^\s*module\s+\w+", "", texts[rel])) for m in cone):
                cone |= mods
                grew = True
    rerun, kept_tests = [], []
    for rel, (kind, _) in files.items():
        if kind in ("test", "assertion"):
            if rel in redo or any(re.search(r"\b" + re.escape(m) + r"\b", texts[rel]) for m in cone):
                rerun.append(rel)
            else:
                kept_tests.append(rel)
    keep = sorted(rel for rel in files if rel not in redo)
    return {"changed": sorted(changed_ids), "artefacts": hit, "rewind_to": rewind, "reason": reason, "redo": redo, "keep": keep,
            "tests_rerun": sorted(set(rerun) | {r for r in redo if files[r][0] in ("test", "assertion")}), "tests_kept": sorted(kept_tests),
            "final_gate": "the full regression runs once on the final RTL"}


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def lock_files(design: Path, keep: list[str], *, rewind_to: int | None = None, gap: str | None = None) -> dict[str, str]:
    """Record the hash of every kept file; an edit to one is flagged by :func:`locked_edits`. ``rewind_to`` (brief 257, tt) is the stage the rewind went back
    to: the lock lapses once that stage has passed its gate again (:func:`lapse_lock`)."""
    m = {rel: sha(Path(design) / rel) for rel in keep if (Path(design) / rel).is_file()}
    p = Path(design).joinpath(*STATE_DIR, LOCK_FILE)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(m, indent=1, sort_keys=True) + "\n")
    if rewind_to is not None:
        st = read_state(design)
        if st.get("locked_edits_flagged"):                       # the earlier lock's edits stay on record; the new lock starts clean
            st["locked_edits_flagged_earlier"] = sorted(set(st.get("locked_edits_flagged_earlier") or []) | set(st["locked_edits_flagged"]))
            st["locked_edits_flagged"] = []
        st["lock"] = {"gap": gap, "rewind_to": int(rewind_to), "files": len(m), "active": True, "since": R.now()}
        write_state(design, st)
    return m


def lapse_lock(design: Path, stage: int, passed: bool) -> bool:
    """Brief 257 (tt): the kept-file lock lapses once the stage the rewind went back to has passed its gate again (``passed``: the visit just ended with no
    failure). From then on a later failure that is not about the specification (a latency report, say) may edit those files; a new rewind locks again.
    Edits made while the lock held are flagged first (``locked_edits_flagged``), then the lock file is renamed to ``locked_files.lapsed.json`` (the role
    jail reads only ``locked_files.json``). Returns whether a lock lapsed."""
    st = read_state(design)
    lk = st.get("lock")
    if not passed or not isinstance(lk, dict) or not lk.get("active") or int(stage) < int(lk.get("rewind_to", 0)):
        return False
    p = Path(design).joinpath(*STATE_DIR, LOCK_FILE)
    edited = locked_edits(design)
    if edited:
        st["locked_edits_flagged"] = sorted(set(st.get("locked_edits_flagged") or []) | set(edited))
    if p.is_file():
        p.replace(p.with_name(LAPSED_FILE))
    st["lock"] = {**lk, "active": False, "lapsed_at_stage": int(stage), "lapsed": R.now()}
    st.setdefault("lock_lapses", []).append({"gap": lk.get("gap"), "rewind_to": lk.get("rewind_to"), "at_stage": int(stage)})
    write_state(design, st)
    return True


def locked_edits(design: Path) -> list[str]:
    """The locked files whose content changed (or that were deleted) since the lock was written."""
    p = Path(design).joinpath(*STATE_DIR, LOCK_FILE)
    try:
        m = json.loads(p.read_text())
    except (OSError, ValueError):
        return []
    return sorted(rel for rel, h in m.items() if not (Path(design) / rel).is_file() or sha(Path(design) / rel) != h)


def diff_task(gap: Gap, rec: dict[str, Any], imp: dict[str, Any]) -> dict[str, list[str]]:
    """The repair reasons per stage-2 role: a diff task (change X so that R7 v2 holds), never a rewrite; the files that are locked are named."""
    lines = [f"{i}: was \"{rec['old_text'].get(i) or '(new)'}\" now \"{rec['new_text'].get(i) or '(removed)'}\"" for i in imp["changed"]]
    head = (f"Spec return {gap.id}: the requirements changed (version {rec.get('version')}). Make the smallest change so that each of these holds, "
            "editing only the files listed; do not rewrite files that already satisfy the rest.\n" + "\n".join(lines))
    owners: dict[str, list[str]] = {}
    for rel in imp["redo"]:
        kind = kind_of(rel)[0] if kind_of(rel) else ""
        role = {"rtl": "rtl", "test": "tests", "assertion": "tests", "model": "model"}.get(kind)
        if role:
            owners.setdefault(role, [head])
            owners[role][0] += f"\n  change: {rel}"
    if imp["keep"]:
        for r in owners:
            owners[r][0] += f"\nLocked (their hashes are recorded and a write to one is refused; if one must change, write GAP_REPORT.yaml): {len(imp['keep'])} other files, among them " + ", ".join(imp["keep"][:6])
    return owners


def record_event(design: Path, ev: dict[str, Any], *, count_return: bool, calls: int = 0) -> dict[str, Any]:
    st = read_state(design)
    st.setdefault("events", []).append(ev)
    st["calls"] = int(st.get("calls", 0)) + calls
    if count_return:
        st["returns"] = int(st.get("returns", 0)) + 1
    st["pending"] = None
    write_state(design, st)
    return st


def set_pending(design: Path, gap: Gap, why: str) -> None:
    st = read_state(design)
    st["pending"] = {"gap": gap.as_dict(), "why": why, "since": R.now()}
    st.setdefault("pause_log", []).append({"gap": gap.id, "stage": gap.stage, "why": why[:200], "when": st["pending"]["since"]})     # brief 257 (uu)
    write_state(design, st)
    (Path(design) / "REQUIREMENTS_NEEDED.md").write_text(needed_markdown(gap, why))


# ---- one spec return -----------------------------------------------------------------------------------------------------------------
@dataclass
class Outcome:
    action: str                                  # none | rejected | no_change | rewind | pause | cap
    stop: str | None = None
    rewind_to: int | None = None
    owners: dict[str, list[str]] = field(default_factory=dict)
    note: str = ""
    record: dict[str, Any] = field(default_factory=dict)


def handle(design: Path, spec: dict[str, Any], stage: int, fails: list[str], cause: str | None, *, llm: LLM, answerer: Any | None = None,
           answers: dict[str, Any] | None = None, loose: bool = False, level: str = "standard", raised_by: str = "role") -> Outcome:
    """One pass of the spec return at the end of a stage visit. Takes a pending gap (a paused run being resumed), else the role's report, else a
    tool-derived spec cause. Never raises on a model fault: a checker that cannot be read rejects the claim."""
    design = Path(design)
    st = read_state(design)
    gap: Gap | None = None
    verdict: Verdict | None = None
    calls = 0
    if st.get("pending"):                                            # resumed after a pause: the question is already confirmed
        gap = Gap(**st["pending"]["gap"])
        verdict = Verdict("tool" if gap.origin == "tool" else "gap", None, st["pending"].get("why", ""))
    else:
        gaps, probs = load_gap_file(design, stage=stage, raised_by=raised_by, start=len(st.get("events") or []) + 1)
        if gaps:
            gap = gaps[0]
        elif cause == "spec":
            gap = gap_from_failure(stage, fails, next_gap_id(st))
        if probs and gap is None:
            record_event(design, {"gap": {"id": next_gap_id(st), "stage": stage, "raised_by": raised_by, "kind": "invalid", "ids": [], "situation": "; ".join(probs)[:300]},
                                  "verdict": "invalid", "when": R.now()}, count_return=False)
            archive_gap_file(design, "invalid")
            return Outcome("rejected", note="your gap report was not valid and was ignored: " + "; ".join(probs))
        if gap is None:
            return Outcome("none")
        if cap_reached(st):
            archive_gap_file(design, gap.id)
            return Outcome("cap", stop=CAP_STOP.format(cap=st.get("cap", DEFAULT_CAP)), record={"gap": gap.as_dict()})
        if gap.origin == "role":
            why_not = unobservable_coincidence(gap, spec)
            if why_not:                                                # brief 256: no model call; the claim stands rejected and the run carries on
                archive_gap_file(design, gap.id)
                record_event(design, {"gap": gap.as_dict(), "verdict": "impossible", "by": None, "why": why_not, "when": R.now()}, count_return=False, calls=0)
                return Outcome("rejected", note=f"A gap you raised ({gap.id}) was checked and rejected: the case cannot occur. {why_not} Carry on as a normal repair.",
                               record={"gap": gap.as_dict(), "verdict": {"verdict": "impossible", "by": None, "why": why_not}})
            if not calls_left(st, calls):
                archive_gap_file(design, gap.id)
                return Outcome("cap", stop=f"requirements: the model calls for spec returns ({st.get('calls_cap')}) are used up", record={"gap": gap.as_dict()})
            verdict = check_gap(llm, gap, spec)
            calls += 1
            if verdict.verdict != "gap":                              # covered, or the checker could not be read: the claim stands rejected
                archive_gap_file(design, gap.id)
                by = f" by {verdict.by}" if verdict.by else ""
                record_event(design, {"gap": gap.as_dict(), "verdict": verdict.verdict, "by": verdict.by, "why": verdict.why, "when": R.now()}, count_return=False, calls=calls)
                return Outcome("rejected", note=(f"A gap you raised ({gap.id}) was checked and rejected: the situation is covered{by}. {verdict.why} Carry on as a normal repair, "
                                                 "reading that requirement as written." if verdict.verdict == "covered" else f"A gap you raised ({gap.id}) could not be confirmed. Carry on as a normal repair."),
                               record={"gap": gap.as_dict(), "verdict": verdict.as_dict()})
        else:
            verdict = Verdict("tool", None, "a cause the tools found; no checker")
        archive_gap_file(design, gap.id)
    q = question_for(gap)
    ans, by, quote = None, None, None
    given = (answers or {}).get(gap.id)
    if isinstance(given, dict) and given.get("answer"):
        ans, by = str(given["answer"]), str(given.get("who") or "user")
    elif given:
        ans, by = str(given), "user"
    elif answerer is not None:
        a, quote = answerer.answer(q)
        if str(a).strip() and str(a).strip().lower() != "not specified":
            ans, by = str(a), getattr(answerer, "name", "answerer")
    derived = False
    if ans is None and loose:
        ans, by, derived = gap.proposed, "default", True
    if ans is None:
        why = verdict.why if verdict else ""
        set_pending(design, gap, why or verdict.verdict)
        return Outcome("pause", stop=f"{STOP_PREFIX} spec return {gap.id} needs an answer: {gap.situation[:140]} (see REQUIREMENTS_NEEDED.md)",
                       record={"gap": gap.as_dict(), "question": q.text})
    if not calls_left(read_state(design), calls):
        return Outcome("cap", stop=f"requirements: the model calls for spec returns ({read_state(design).get('calls_cap')}) are used up", record={"gap": gap.as_dict()})
    spec2, rec = apply_answer(design, spec, gap, ans, llm, by=by or "user", level=level, derived=derived)
    calls += 1
    if rec["problems"]:                                               # the answer does not hold together: it is asked again, never applied
        gap2 = Gap(**{**gap.as_dict(), "situation": gap.situation + " (your answer conflicted: " + "; ".join(rec["problems"])[:240] + ")"})
        set_pending(design, gap2, "the answer was refused: " + "; ".join(rec["problems"])[:200])
        return Outcome("pause", stop=f"{STOP_PREFIX} spec return {gap.id}: the answer conflicts with the requirements (see REQUIREMENTS_NEEDED.md)",
                       record={"gap": gap.as_dict(), "problems": rec["problems"]})
    if rec["no_change"]:                                              # brief 257 (ss): the requirements stand as written; a rejected claim, no rewind
        ev = {"gap": gap.as_dict(), "verdict": "answered_no_change", "by": None, "why": (verdict.why if verdict else "") or "the answer leaves the requirements as written",
              "question": q.text, "answer": ans, "answered_by": by, "quote": quote, "derived": derived, "when": R.now()}
        record_event(design, ev, count_return=False, calls=calls)
        (design / "REQUIREMENTS_NEEDED.md").unlink(missing_ok=True)
        return Outcome("no_change", note=f"Spec return {gap.id} was answered ({by}): the requirements stand as written. Carry on as a normal repair, reading them as written.", record=ev)
    imp = impact(design, rec["changed_ids"], new_ids=[i for i, t in rec["old_text"].items() if t is None], found_at=stage, related_ids=gap.ids)
    lock_files(design, imp["keep"], rewind_to=imp["rewind_to"], gap=gap.id)
    owners = diff_task(gap, rec, imp)
    ev = {"gap": gap.as_dict(), "verdict": verdict.verdict if verdict else "gap", "why": verdict.why if verdict else "", "question": q.text, "default": q.default,
          "answer": ans, "answered_by": by, "quote": quote, "derived": derived, "version": rec["version"], "changed_ids": rec["changed_ids"], "impact": imp,
          "when": R.now()}
    record_event(design, ev, count_return=True, calls=calls)
    note = f"Spec return {gap.id} answered ({by}): requirements {', '.join(rec['changed_ids'])} changed (version {rec['version']}). Rewound to stage {imp['rewind_to']}; {len(imp['keep'])} files kept."
    return Outcome("rewind", rewind_to=imp["rewind_to"], owners=owners, note=note, record=ev)
