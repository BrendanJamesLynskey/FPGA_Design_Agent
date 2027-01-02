"""The end page of a run (brief 388): what was built, which checks passed, which were not run, what the agent assumed and where the files are.

Read from the run's own files by code; **no model call** and nothing is written. A check is "passed" only when a record of the run says it passed; a
check with no record is "not run", never passed. The page never says "verified" without naming what did the checking.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agent.graph import requirement_record as RQ
from navigator import bitstream as BS
from navigator import change as CH
from navigator import progress as PG
from navigator import redact

#: what each stage's gate checks, in plain words
STAGE_PLAIN = {
    "clarify": "the request was turned into a specification (spec.yaml) with every open point settled",
    "board-and-device-planning": "the clocks, pins and device in the plan fit the board",
    "rtl-design-creation": "lint, and simulation of the agent's own test bench (written from the specification, not from the RTL)",
    "constraints": "the timing and pin constraints are complete and agree with the specification",
    "synthesis": "Vivado synthesis, with its report checks",
    "implementation": "Vivado place and route",
    "timing-closure": "post-route timing against the constraints",
    "power-closure": "post-route power estimate against the limit",
    "drc-closure": "Vivado design-rule checks",
    "configuration-and-debug": "bitstream checks and bring-up on a board",
}
LEVEL_PLAIN = {
    "V0": "there is a test plan, a model and a bench",
    "V1": "directed tests of every requirement pass",
    "V2": "random tests with coverage targets pass",
    "V3": "mutation testing and formal checks: the tests catch planted faults",
}
NEVER_CHECKED = [
    "Nothing was run on a board: no bitstream was loaded and no pin was measured.",
    "The tests are the agent's own, written from the specification it captured. A misreading of your request can be in both the design and its tests: "
    "read the assumptions below and try the behaviour you care about yourself.",
    "That the pin choices match your wiring, your parts' voltages and their timing: check them against your board before loading anything.",
]


def _json(p: Path) -> Any:
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def _design_dir(rd: Path, name: str | None) -> Path | None:
    d = rd / name if name and PG.RUN_ID.match(name) else None
    return d if d and d.is_dir() and not d.is_symlink() else None


def _kept(summary: dict[str, Any] | None, rd: Path, design: Path | None) -> tuple[list[str], list[str]]:
    """(stages kept from an earlier run, stages before the start of which this run's records say nothing). Brief 477: kept means passed earlier and not run again.
    Brief 481: a summary made before it was written on both routes has no ``gates_carried``; the run's own handover then says which stages before its entry passed."""
    from agent.core.session import STAGES
    if summary and isinstance(summary.get("gates_carried"), list):
        return summary["gates_carried"], []
    rec = _json(rd / "resume.json")
    n = ((rec or {}).get("entry") or {}).get("stage") if isinstance(rec, dict) else None
    if not isinstance(n, int):
        return [], []
    before, gates = list(STAGES[:n]), {}
    try:
        import yaml
        h = yaml.safe_load((design / "handover.yaml").read_text()) if design else None
        if h["agent_run"]["run_id"] == rd.name:            # the earlier run's handover, or another's, is not this run's record
            gates = h["state"]["gates"]
    except Exception:                                      # noqa: BLE001  (no handover, or an odd one: nothing is recorded)
        gates = {}
    kept = [s for s in before if gates.get(s) == "pass"]
    return kept, [s for s in before if s not in kept]


def _stages(summary: dict[str, Any] | None, rd: Path, design: Path | None = None) -> list[dict[str, Any]]:
    from agent.core.session import STAGES
    passed: dict[str, bool] = {}
    if summary and isinstance(summary.get("gates_last"), dict):
        passed = {k: bool(v) for k, v in summary["gates_last"].items()}
    else:
        for e in PG._rows(rd / "trace.jsonl"):
            if e.get("kind") == "event" and e.get("event") == "stage_end" and isinstance(e.get("stage"), str):
                passed[e["stage"]] = bool(e.get("passed"))
    kept, unknown = _kept(summary, rd, design)
    return [{"n": i, "stage": s, "checks": STAGE_PLAIN.get(s, ""),
             "state": "passed" if passed.get(s) else "failed" if s in passed else "kept" if s in kept else "not recorded" if s in unknown else "not run"}
            for i, s in enumerate(STAGES)]


def _verif(design: Path, asked: str | None = None) -> dict[str, Any] | None:
    v = _json(design / "build" / "verif" / "verif_gates.json")
    if not isinstance(v, dict):
        return None
    levels = []
    for name, plain in LEVEL_PLAIN.items():
        st = (v.get("stages") or {}).get(name)
        if asked and name > asked:           # a level above the one asked for was not asked, so it is "not run", never a failure
            st = None
        levels.append({"level": name, "means": plain, "state": "not run" if not st else "passed" if st.get("pass") else "not passed",
                       "failing": [k for k, c in (st or {}).get("checks", {}).items() if not c.get("pass")][:8]})
    req = [{"requirement": str(r.get("requirement"))[:20], "says": redact.text(str(r.get("text") or ""))[:300], "method": str(r.get("method"))[:20],
            "result": str(r.get("result"))[:30]} for r in v.get("traceability") or [] if isinstance(r, dict)][:80]
    return {"reached": v.get("reached"), "asked": asked, "levels": levels, "requirements": req}


def _vivado(design: Path) -> dict[str, Any] | None:
    g = _json(design / "build" / "base" / "gates.json")
    if not isinstance(g, dict):
        return None
    st = g.get("stages") or {}
    routed = (st.get("post_route") or {}).get("ran") is True      # the routed figures are at the top of gates.json; a stage's own are estimates made on the way
    places = [("after routing", g if routed else {}), ("an estimate after placement", st.get("post_place") or {}), ("an estimate after synthesis", st.get("post_synth") or {})]
    where, timing = next(((w, x["timing"]) for w, x in places if isinstance(x.get("timing"), dict)), (None, None))
    chk = next((x["check_timing"] for _, x in places if isinstance(x.get("check_timing"), dict)), {})
    return {"gates": [{"check": str(k)[:60], "state": "passed" if v is True else "failed"} for k, v in (g.get("gates") or {}).items()],
            "timing": {"at": where, "wns_ns": timing.get("wns_ns"), "whs_ns": timing.get("whs_ns"), "met": timing.get("timing_met")} if timing else None,
            "not_timed": {k: chk[k] for k in ("no_input_delay", "no_output_delay") if chk.get(k)}}


def _asked(summary: dict[str, Any] | None, design: Path | None) -> list[dict[str, Any]]:
    """Every point the interview settled: what was asked, the value used and who gave it."""
    rows = ((summary or {}).get("questions") or {}).get("questions") if summary else None
    if not rows and design is not None:
        try:
            import yaml
            rows = (yaml.safe_load((design / "spec.yaml").read_text()) or {}).get("resolved_questions")
        except Exception:                      # noqa: BLE001  (a missing or odd spec only means there is nothing to list)
            rows = None
    out = []
    for q in rows or []:
        if not isinstance(q, dict):
            continue
        out.append({"asked": _short(q.get("text") or q.get("question"), 500), "used": _short(q.get("answer") or q.get("default"), 400),
                    "by_you": q.get("by") == "human" and q.get("status") == "answered" and not q.get("unsettled"), **({"unconfirmed": True} if RQ.unconfirmed_point(q) else {}),
                    **({"open": True} if q.get("status") in ("open", "unresolved") else {})})
    return out


def _short(x: Any, n: int) -> str:
    """Brief 532: a text cut for the page says that it was cut."""
    t = redact.text(str(x or ""))
    return t if len(t) <= n else t[:n] + " [cut]"


def _unconfirmed(summary: dict[str, Any], rd: Path, design: Path | None) -> dict[str, Any]:
    """Brief 532: the count and its list, the summary's own field where there is one. A change run that asked nothing is read from the run that asked."""
    u = RQ.of_run(summary if "unconfirmed" in summary else CH.first_interview(rd, summary), design)
    return {**u, "note": RQ.ONLY_ASKED, "points": [{**p, "question": redact.text(p["question"]), "used": redact.text(p["used"]), "how": redact.text(p["how"])}
                                                  for p in u["points"]]}


def _why(detail: Any) -> str:
    """The stop record in words: the check that failed and what it last said, never the record itself."""
    if not isinstance(detail, dict):
        return redact.text(str(detail or ""))[:1200]
    lines = [str(detail.get("failing_line") or detail.get("last_failing_assertion") or "")]
    fails = detail.get("last_fails") if isinstance(detail.get("last_fails"), list) else []
    lines += [str(x) for x in fails if str(x) not in lines][:5]
    if detail.get("owners_last_visit"):
        lines.append("The part of the agent that had to fix it: " + ", ".join(str(x) for x in detail["owners_last_visit"]) + ".")
    return redact.text("\n".join(x for x in lines if x))[:1200]


def view(runs_dir: Path, run_id: str) -> dict[str, Any] | None:
    if not PG.RUN_ID.match(run_id or ""):
        return None
    rd = Path(runs_dir) / run_id
    if not rd.is_dir() or rd.is_symlink():
        return None
    cfg = _json(rd / "config.json") or {}
    summary = _json(rd / "summary.json")
    design = _design_dir(rd, cfg.get("name"))
    pend = (_json(rd / "pending.json") or {}).get("paused")
    bit = _json(rd / BS.RECORD)
    stages = _stages(summary, rd, design)
    stop = str(summary.get("stop") or "") if summary else ""
    drc = next(s for s in stages if s["stage"] == "drc-closure")["state"] == "passed"
    failed = [s for s in stages if s["state"] == "failed"]
    if pend:
        headline = "Not finished: the run is waiting for you (see the Live page)."
    elif not summary:
        headline = "Not finished: there is no end record. It is still running, or it was stopped or crashed."
    elif stop == "done" and drc and bit and bit.get("ok"):
        headline = "Finished: every check the run makes up to the design-rule checks passed, and a bitstream was written. Not tried on a board."
    elif stop == "done" and drc:
        headline = "Finished: every check the run makes up to the design-rule checks passed. " + (
            "The bitstream is being written now." if bit and bit.get("building") else "Writing the bitstream failed (see its log)." if bit else "No bitstream was written.") + " Not tried on a board."
    elif stop == "done":
        headline = "Stopped early, by design: the stages this kind of run reaches passed; later stages were not run."
    else:
        headline = "Stopped without finishing: " + redact.text(stop)[:300]
    note = str((summary or {}).get("outcome_note") or "")          # brief 396: never shown as a plain pass
    if note:
        headline = f"{note[0].upper()}{note[1:]} (see the second read's page). {headline}"
    unsaid = _unconfirmed(summary, rd, design) if summary and not pend else None
    if unsaid and stop == "done" and (first := RQ.first_line(unsaid)):     # brief 532: a finished run says first how much of it nobody confirmed
        headline = f"{first} {headline}"
    detail = _why((summary or {}).get("stop_detail")) if summary and stop != "done" else ""
    files: list[dict[str, str]] = []
    if design is not None:
        files.append({"what": "design folder (everything the run wrote)", "where": str(design)})
        for rel, what in (("spec.md", "your request, as the run read it"), ("spec.yaml", "the specification the run captured"), ("rtl", "the RTL"),
                          ("tests", "the test bench"), ("build/verif/verif_gates.json", "verification results"), ("build/base", "Vivado reports, logs and checkpoints")):
            if (design / rel).exists():
                files.append({"what": what, "where": str(design / rel)})
        if bit and bit.get("ok"):
            files.append({"what": "bitstream", "where": str(bit["file"])})
    return {"id": run_id, "design": cfg.get("name"), "board": cfg.get("board"), "stop": redact.text(stop)[:300], "headline": headline, "why_stopped": detail,
            "failed_stages": [s["stage"] for s in failed], "stages": stages, "verification": _verif(design, cfg.get("verif_level")) if design else None, "vivado": _vivado(design) if design else None,
            "bitstream": {"ok": bool(bit and bit.get("ok")), "sha256": (bit or {}).get("sha256"), "file": (bit or {}).get("file")} if bit else None,
            "changed": CH.changed(rd, design),
            "unconfirmed": unsaid, "assumed": _asked(CH.first_interview(rd, summary), design), "not_checked": NEVER_CHECKED, "files": files}
