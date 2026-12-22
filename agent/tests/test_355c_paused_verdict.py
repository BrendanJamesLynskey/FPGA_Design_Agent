"""Brief 355 C: a run paused for the stage-9 programming approval records what the visit that built the bitstream found, not the visit before it.

The review node interrupts before it appends its history entry, so in one of the December runs ``gates_last`` in the paused record still held an earlier, repaired
stage-9 failure, and in 18 it had no stage-9 entry at all. Run here through a real LangGraph interrupt and resume of the review node, with no board, build or model."""

from __future__ import annotations

import json
import shutil
import uuid

import pytest

from agent.core import permissions as P
from agent.core.runner import RunResult
from agent.core.session import ROOT
from agent.graph import document as D
from agent.graph import run as gr
from agent.graph.stages import MACHINE

T1 = ROOT / "designs" / "t1_dimmer_counter"
AWAIT = ["hardware: awaiting approval before programming"]
REAL = ["bitstream: DRC failed on the final bitstream"]
S9 = MACHINE[9].name


class _Runner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "ok", "", 0.0)


@pytest.fixture
def rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off", review="off")
    r = gr.new_runtime(cfg, lambda *a, **k: None, runner=_Runner())
    r.policy = P.Policy("ask", {}, "test", run_dir=r.run_dir)
    (r.design / "build" / "base").mkdir(parents=True, exist_ok=True)
    (r.design / "build" / "base" / "top.bit").write_bytes(b"bitstream-A")
    r.cfg.docs = "off"
    yield r
    shutil.rmtree(runs, ignore_errors=True)


def _graph(rt, visits):
    """The review node behind a scripted gate: one entry of ``visits`` (a failure list) per stage-9 visit, on a real checkpointer."""
    from langgraph.checkpoint.memory import MemorySaver
    from langgraph.graph import END, START, StateGraph
    left = list(visits)

    def gate(state):
        fails = left.pop(0)
        return {"stage": 9, "visits": {"9": len(visits) - len(left)}, "fails": fails, "fail_gates": ["bitstream"] if fails == REAL else [], "evidence": {}}

    g = StateGraph(gr.State)
    g.add_node("gate", gate)
    g.add_node("review", gr.node_review)
    g.add_edge(START, "gate")
    g.add_edge("gate", "review")
    g.add_conditional_edges("review", lambda s: "gate" if left else END, {"gate": "gate", END: END})
    return g.compile(checkpointer=MemorySaver()), {"configurable": {"thread_id": rt.run_id}}


def _to_the_pause(rt, visits):
    g, cfg = _graph(rt, visits)
    g.invoke({"run_id": rt.run_id, "stage": 9, "history": []}, cfg)
    snap = g.get_state(cfg)
    pending = [i.value for t in snap.tasks for i in (t.interrupts or [])]
    return g, cfg, snap, pending


def _paused_summary(rt, snap, pending):
    gr.write_paused_record(rt, snap.values, pending[0])
    return json.loads((rt.run_dir / "summary.json").read_text())


def test_after_fail_repair_pass_the_paused_record_reads_the_visit_that_built_the_bitstream(rt):
    _, _, snap, pending = _to_the_pause(rt, [REAL, AWAIT])
    assert [h["passed"] for h in snap.values["history"]] == [False]          # the checkpoint still ends at the failed visit
    s = _paused_summary(rt, snap, pending)
    assert s["gates_last"][S9] is True
    assert s["paused"]["kind"] == "hardware approval" and s["paused"]["approval"] == "pending" and s["stop"] == gr.PAUSE_STOP and s["clean_stop"] is False
    assert [a["n"] for a in s["approvals"]] == [9]                           # the failed visit's own review, no entry for the approval that is pending
    assert not (rt.run_dir / P.HW_APPROVAL_FILE).exists()                    # a pause is not an approval


def test_resume_with_approve_makes_exactly_one_entry_for_the_visit(rt):
    from langgraph.types import Command
    g, cfg, snap, pending = _to_the_pause(rt, [REAL, AWAIT])
    _paused_summary(rt, snap, pending)
    g.invoke(Command(resume={"decision": "approve", "by": "owner"}), cfg)
    v = g.get_state(cfg).values
    assert [(h["visit"], h["approval"]["decision"]) for h in v["history"]] == [(1, "approve"), (2, "approve")]
    assert v["hw_approved"] is True and "pending_visit" not in v
    assert json.loads((rt.run_dir / P.HW_APPROVAL_FILE).read_text())["used"] is False


def test_a_stage_9_that_fails_for_a_real_reason_and_stops_still_reads_false(rt):
    g, cfg, snap, pending = _to_the_pause(rt, [REAL])
    assert pending == []
    assert gr.summary(rt, snap.values)["gates_last"][S9] is False


@pytest.mark.parametrize("change", [{"fails": REAL}, {"fails": [*AWAIT, *REAL]}, {"fails": []}, {"stage": 8}, {"stop": "stage 9 visited more than 4 times"}])
def test_only_a_visit_whose_one_open_line_is_the_approval_counts_as_passed(rt, change):
    hist = [{"n": 9, "stage": S9, "passed": False, "fail_gates": ["bitstream"], "approval": {"decision": "approve", "by": "auto"}}]
    state = {"run_id": rt.run_id, "stage": 9, "fails": AWAIT, "history": hist, **change}
    gr.write_paused_record(rt, state, {"kind": "review", "hardware": True, "stage": 9, "stage_name": S9, "fails": state["fails"]})
    assert json.loads((rt.run_dir / "summary.json").read_text())["gates_last"][S9] is False


def test_a_pause_that_is_not_the_hardware_one_adds_nothing():
    assert gr.pending_visit({"stage": 9, "fails": AWAIT}, {"kind": "review", "hardware": False}) is None


def test_the_handover_of_a_paused_run_is_never_signed_off_and_says_what_is_missing(rt):
    """gates_last is true for all ten stages at such a pause; the handover must not read that as a finished run."""
    every = {s.name: True for s in MACHINE}
    h, req = D.draft(rt.design, rt.run_dir, run_id=rt.run_id, board="nexys_a7_100t", gates_last=every, stop=gr.PAUSE_STOP)
    assert h["state"]["stage"] == "built" and h["state"]["gates"][S9] == "not-run"
    text = next(x["text"] for x in h["gaps"] if x["about"] == S9)
    assert S9 in req and "approval to program the board is pending" in text
    done, _ = D.draft(rt.design, rt.run_dir, run_id=rt.run_id, board="nexys_a7_100t", gates_last=every, stop="done")
    assert done["state"]["stage"] == "signed-off"                            # unchanged for a run that ended
