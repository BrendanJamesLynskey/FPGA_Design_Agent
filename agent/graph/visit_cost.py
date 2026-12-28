"""What a failed visit costs (brief 395, PR 2). The failure is sorted first (``flow/failure_kind.py``), then charged.

* A fault of the flow or of a tool (``our_flow``, ``tool_infrastructure``, nothing else seen on the visit) costs no visit. At most two such
  visits in a row on one stage; the third stops the run. ``FDA_VISIT_COST=0`` charges every visit again. A simulator crash in a real pytest log
  is not recognised (the log names the wrapper test as the first failure), so it is ``unknown`` and charged.
* Missing evidence (the tool ran and its output does not settle the question): one visit may supply it; the same gap on the next visit of the
  stage stops the run safely. ``FDA_MISSING_EVIDENCE_STOP=0`` turns that stop off.
* A gate that says only "did not run", with no step that failed before it, is evaluated once more. ``FDA_RERUN_NOT_RUN=0`` turns that off.

Every visit is found by its place in the run's history, never by (stage, visit number): the numbers start again after a route back, and a
visit that is not charged leaves its number to the next one. Typed reasons of the simulation step are set here (``FDA_SIM_REASONS=0``).

A test written by the judge (brief 390) that fails is judged like any failing test: it is never a fault of the flow here. What happens when
such a test is itself wrong is not decided here; that rule belongs in :func:`sim_reason`."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Callable

from agent.graph import history as hist_mod
from flow import failure_kind as FK

UNCHARGED = ("our_flow", "tool_infrastructure")
UNCHARGED_IN_A_ROW = 2

_CRASH = re.compile(r"Segmentation fault|Abnormal program termination|\bout of memory\b|core dumped")
_NOT_RUN = re.compile(r"^[\w ]+(?:\([^)]*\))?: did not run\b")
#: the simulation gate's own lines
_SIM_LINE = re.compile(r"^simulate\b")
#: the verification check that lists the failing tests of the run's results, as ``repair.verif_failures`` writes it, and the check that only points to it
_FAILING = re.compile(r"^(V\d) failing_tests: \[(\d+)\] (.*) \(need \[\]\)$")
_POINTS_AT_FAILING = re.compile(r"^(V\d) assertions_bound_zero_failures: a test failed in some seed: see failing_tests ")


def on(name: str) -> bool:
    return os.environ.get(name) != "0"


def reason(kind: str, message: str, place: str, **details: Any) -> dict[str, Any]:
    return {"kind": kind, "message": message[:600], "place": place, "details": details}


def too_slow(sim: dict[str, Any] | None) -> bool:
    """The simulation was cut at its wall-clock limit while still getting on, with no test failed: nothing is known except that it is long."""
    from agent.core.cross_check import hung
    cut = (sim or {}).get("cut") or {}
    return cut.get("reason") == "cap" and not cut.get("failed") and not hung(cut)


def cut_while_running(cut: dict[str, Any] | None) -> bool:
    """Brief 463: the watchdog stopped the simulation at its wall-clock limit and it was still getting on (whatever had failed by then)."""
    from agent.core.cross_check import hung
    return bool(cut) and cut.get("reason") == "cap" and on("FDA_SIM_REASONS") and not hung(cut)


def cut_evidence(cut: dict[str, Any], sim: str) -> dict[str, Any]:
    """Brief 463: the simulation gate's result for such a run of a design with a supplied processor: a time limit, as a cut cross-check is, with everything the
    run had shown. What failed before the cut is judged when a bench finishes."""
    out = {"ok": False, "kind": "time_limit", "first_failure": None, "sim": sim, "cut": cut}
    text = cut_note(out)
    return {**out, "text": text, "log": text}


def failed_in(sim: dict[str, Any]) -> set[str]:
    """The tests the simulation step itself recorded as failed: before a cut, in the log, or as the first failure."""
    from flow.sim_watchdog import failed_tests
    named = [*((sim.get("cut") or {}).get("failed") or []), *failed_tests(str(sim.get("text") or ""))[0], (sim.get("first_failure") or {}).get("test")]
    return {str(t) for t in named if t}


def following(fails: list[str], sim: dict[str, Any], crashed: bool = False) -> set[str]:
    """The lines of a failed visit that code can show follow from its simulation and cite nothing else: the gate's own, a list of failing tests that
    names only tests the simulation recorded as failed, and the check that only points to that list. Every other line stays: a requirement line names
    a method and no run, and nothing is shown to follow from a simulator that crashed."""
    out = {x for x in fails if _SIM_LINE.match(x)}
    if crashed:
        return out
    failed, stages = failed_in(sim), set()
    for x in fails:
        if m := _FAILING.match(x):
            listed = [re.fullmatch(r"seed\d+:(.+)", t) for t in m.group(3).split(", ")]
            if len(listed) == int(m.group(2)) and all(t and t.group(1) in failed for t in listed):
                out.add(x)
                stages.add(m.group(1))
    return out | {x for x in fails if (m := _POINTS_AT_FAILING.match(x)) and m.group(1) in stages}


def sim_reason(sim: dict[str, Any] | None) -> dict[str, Any] | None:
    """The typed reason of a failed stage-2 simulation, from what the simulation step itself recorded; None when it passed."""
    if not sim or sim.get("ok") or not on("FDA_SIM_REASONS"):
        return None
    if names := sim.get("no_parameter"):
        return reason("agent_bench", "the bench passes parameters the top module does not have", "simulate: bench parameters", parameters=names)
    cut = sim.get("cut") or {}
    if too_slow(sim):
        return reason("missing_evidence", f"the simulation was cut at its {cut.get('limit_s', 0):.0f} s limit with no test failed", "simulate: time limit",
                      limit_s=cut.get("limit_s"))
    if sim.get("kind") == "time_limit" and cut.get("failed"):         # brief 463
        return reason("agent_bench", f"the bench was cut at its {cut.get('limit_s', 0):.0f} s limit with {len(cut['failed'])} test(s) failed", "simulate: time limit with failures",
                      limit_s=cut.get("limit_s"), failed=len(cut["failed"]))
    if sim.get("kind") == "time_limit":
        return reason("missing_evidence", "the second simulator finished no seed in its time limit", "simulate: cross-check time limit")
    if _CRASH.search(str(sim.get("text") or "")) and not failed_in(sim):
        return reason("tool_infrastructure", "the simulator itself failed", "simulate: tool crash")
    if sim.get("not_run"):                        # brief 412
        return reason("unknown", "the simulation did not run", "simulate: did not run")
    ff = sim.get("first_failure") or {}
    return reason("unknown", "a simulation failed; the design, the model or the bench may be wrong", "simulate", test=ff.get("test"))


def visit_reasons(fails: list[str], evidence: dict[str, Any], named: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The typed reasons of one failed visit, or none (then ``failure_kind`` reads the gate lines). When the simulation step gives one, the
    lines shown to follow from it (:func:`following`) are left out and every other failing line keeps the kind the line rules give it, so that a
    visit with anything else beside the simulation is mixed, and charged. ``named`` is a closer reading of the same simulation (brief 396,
    ``judge_settle.reasons``): it takes the place of the simulation's own reason and of nothing else."""
    sim = (evidence or {}).get("simulate")
    got = named or sim_reason(sim)
    if got is None:
        return []
    out = [got]
    dropped = following(fails, sim, crashed=got["kind"] == "tool_infrastructure")
    for x in fails:
        if x not in dropped:
            kind, rule = FK.line_kind(x, fails)
            out.append(reason(kind, "", f"gate line: {rule} {FK.code(x)}"))        # identifiers only: two different gaps are not the same place
    return out


def cut_note(sim: dict[str, Any]) -> str:
    """What the bench's writer is told of a simulation that was cut."""
    cut = (sim or {}).get("cut") or {}
    if not cut or cut.get("reason") != "cap" or not on("FDA_SIM_REASONS"):
        return ""
    failed, test = cut.get("failed") or [], cut.get("test") or {}
    at = f" It was cut in test {test.get('index')} of {test.get('of')}, {test.get('name')}." if test.get("name") else ""
    said = (f" {len(failed)} test(s) had already failed: {', '.join(t.rsplit('.', 1)[-1] for t in failed[:20])}." if failed else " No test had failed.")
    if sim.get("kind") == "time_limit":                      # brief 463: a design with a processor, whose program and RTL are not asked before a bench has finished
        return _whole_cut_note(cut, at)
    return (f"[time limit] the simulation was cut at its {cut.get('limit_s', 0):.0f} s wall-clock limit before it finished.{at}{said} A bench must finish "
            "inside the limit: fewer cycles per test, smaller timing parameters, fewer seeds.")


def _whole_cut_note(cut: dict[str, Any], at: str) -> str:
    """The limit, how far the run came and every failure with its reason, whole."""
    why = {f.get("test"): f.get("why") for f in cut.get("each_failure") or []}
    failed = cut.get("failed") or []
    ns = cut.get("sim_time_ns")
    far = f" It had simulated {ns / 1e6:.3f} ms." if isinstance(ns, (int, float)) else ""
    head = (f"[time limit] the simulation was cut at its {cut.get('limit_s', 0):.0f} s wall-clock limit before it finished.{at}{far} Nobody but the bench's writer is asked to "
            "act on this: a bench must finish inside the limit (fewer cycles per test, smaller waits, fewer seeds). Pass only parameters the top has.")
    if not failed:
        return head + " No test had failed."
    rows = [f"* {t.rsplit('.', 1)[-1]}" + (f": {why[t]}" if why.get(t) else "") for t in failed]
    if not why and cut.get("failed_text"):                     # a record made before each failure was kept
        rows.append("The log after the first failure:\n" + str(cut["failed_text"]))
    return (f"{head}\n{len(failed)} test(s) had already failed:\n" + "\n".join(rows) + "\nThey go to the program's or the RTL's writer when a bench finishes and they still "
            "fail. Until then check each against the requirements and the interface sheet: a limit that the requirements do not state may be the bench's own fault. Do not "
            "remove or loosen a check the requirements ask for.")


def only_did_not_run(fails: list[str], evidence: dict[str, Any]) -> bool:
    """Every failing line says a step did not run, and no earlier step of this visit is on record as failed."""
    if not on("FDA_RERUN_NOT_RUN") or not fails or not all(_NOT_RUN.match(x) for x in fails):
        return False
    ev = evidence or {}
    earlier = any((ev.get(k) or {}).get("ok") is False for k in ("lint", "contract", "simulate"))
    return not earlier and not ev.get("build_output")


#: brief 396: the places of a reason for a simulation that was cut, and the mark that a judge test may be what was cut
_CUT_PLACES = ("simulate: time limit", "simulate: cross-check time limit")
_JUDGE_CUT = "judge_test_in_cut"


def mark_judge_cut(reasons: list[dict], design: Path, sim: dict[str, Any]) -> list[dict]:
    """``reasons``, with a cut simulation's marked when a judge test was part of the run and the record does not name a test that is not the
    judge's. Such a cut may be the judge's test hanging, so it is no gap the missing-evidence stop may act on."""
    judged = sorted((design / "tests").glob("test_judge_*.py"))
    name = str((((sim or {}).get("cut") or {}).get("test") or {}).get("name") or "")
    if not judged:
        return reasons
    if "." in name:                                               # module.test
        others = "test_judge_" not in name
    else:                                                         # a test alone, or nothing
        others = bool(name) and not any(re.search(rf"\bdef {re.escape(name)}\b", p.read_text(errors="replace")) for p in judged)
    for r in reasons if not others else []:
        if r["place"] in _CUT_PLACES:
            r["details"][_JUDGE_CUT] = True
    return reasons


#: brief 396: a judge test that still fails is missing evidence about the test or the design; asking again cannot settle it, so it never stops a run
JUDGE_PLACE = "judge_test:"


def _gap(entry: dict) -> list[str]:
    """What an entry's missing evidence is about, as identifiers; a judge test is not one of them (brief 396), and a cut that may be a judge
    test's leaves nothing to compare."""
    if any((r.get("details") or {}).get(_JUDGE_CUT) for r in entry.get("reasons") or []):
        return []
    typed = [str(r.get("place")) for r in entry.get("reasons") or [] if r.get("kind") == "missing_evidence"]
    typed = [p.rsplit(" ", 1)[-1] if p.startswith("gate line: ") else p for p in typed if not p.startswith(JUDGE_PLACE)]    # one name for a line
    return sorted(set(typed or (FK.code(x) for x in entry.get("fails") or [] if FK.line_kind(x, entry.get("fails") or [])[0] == "missing_evidence")))


def earlier_visits(history: list[dict], n: int) -> list[dict]:
    """The gated visits of stage ``n`` before the last entry, newest first."""
    return [h for h in reversed(history[:-1]) if h.get("n") == n and h.get("gated", True)]


def decide(state: dict, n: int, fails: list[str]) -> dict[str, Any]:
    """For the failed visit that is the last history entry: ``{"kind", "charged", "stop", "stop_detail"}``. ``stop`` is None unless the run
    must end here."""
    history = hist_mod.view(state)
    entry = history[-1] if history else {}
    block = FK.of_visit(fails, entry.get("reasons") or [])
    kind, also = block["kind"], block["also"]
    out: dict[str, Any] = {"kind": kind, "also": also, "charged": True, "stop": None, "stop_detail": None}
    if n == 0 and state.get("free0"):                  # brief 396 has freed this visit (it waits on answers): one visit, one rule
        out["freed"] = "answers"
        return out
    if also or not history or not entry.get("gated", True):
        return out
    before = earlier_visits(history, n)
    if kind in UNCHARGED and on("FDA_VISIT_COST"):
        out["charged"] = False
        run = 0
        for h in before:                                 # a visit freed for answers neither counts nor breaks the row
            cost = h.get("cost") or {}
            if cost.get("by") == "answers":
                continue
            if cost.get("charged") is not False:
                break
            run += 1
        if run >= UNCHARGED_IN_A_ROW:
            what = "the flow itself" if kind == "our_flow" else "a tool or the machine"
            why = (f"harness fault: {run + 1} visits of stage {n} in a row failed through a fault of {what}; at most {UNCHARGED_IN_A_ROW} are not charged, "
                   "so the run stops. Nothing about the design is decided")
            out.update(stop=why, stop_detail={"kind": "uncharged_limit", "stage": n, "visits_charged": 0, "failing_lines": [x[:200] for x in fails[:4]],
                                              "reason": reason(kind, why, f"stage {n}: uncharged visits")})
    elif kind == "missing_evidence" and on("FDA_MISSING_EVIDENCE_STOP") and before and not before[0].get("passed", True):
        gap = _gap(entry)
        if gap and gap == _gap(before[0]):
            why = (f"missing evidence: stage {n} has no result for {'; '.join(gap)[:400]} and the visit since the last one did not supply it, so the run "
                   "stops. This is a stop for want of evidence, not a finding against the design")
            out.update(stop=why, stop_detail={"kind": "missing_evidence", "stage": n, "missing": gap[:12],
                                              "reason": reason("safe_stop", why, f"stage {n}: missing evidence", missing=gap[:12])})
    return out


def refunded(state: dict) -> bool:
    """The last visit on record was given back for a fault of ours (not freed by brief 396, and not merely uncharged in a stopped run)."""
    history = hist_mod.view(state)
    cost = (history[-1].get("cost") if history else None) or {}
    return cost.get("charged") is False and not cost.get("by")


def refund(visits: dict, n: int) -> dict:
    """``visits`` with stage ``n``'s last visit given back."""
    out = dict(visits)
    left = int(out.get(str(n), 0)) - 1
    if left > 0:
        out[str(n)] = left
    else:
        out.pop(str(n), None)
    return out


def gate_again(run_gate: Callable[[dict], dict], state: dict, out: dict) -> dict:
    """``out``, or the gate's second evaluation when the first said only that something did not run."""
    if out.get("stop") or not only_did_not_run(out.get("fails") or [], out.get("evidence") or {}):
        return out
    again = run_gate(state)
    return {**again, "evidence": {**(again.get("evidence") or {}), "gate_rerun": {"first": [x[:200] for x in out["fails"][:6]]}}}
