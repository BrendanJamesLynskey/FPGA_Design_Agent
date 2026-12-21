"""Brief 348: a stage-9 hardware approval given on ``resume --reply`` must reach the board (333-rate, 21 Dec: the paused-run record's own
files were read as the owner's hand edits, the approval became "asked for changes", hw_approval.json was never written)."""

from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import pytest

from agent.core import permissions as P
from agent.core.runner import RunResult
from agent.core.session import ROOT
from agent.graph import ownership
from agent.graph import run as gr

T1 = ROOT / "designs" / "t1_dimmer_counter"
FAILS = ["hardware: awaiting approval before programming"]


class _Runner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "ok", "", 0.0)


@pytest.fixture
def rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off", review="on")
    r = gr.new_runtime(cfg, lambda *a, **k: None, runner=_Runner())
    r.policy = P.Policy("ask", {}, "test", run_dir=r.run_dir)
    (r.design / "build" / "base").mkdir(parents=True, exist_ok=True)
    (r.design / "build" / "base" / "top.bit").write_bytes(b"bitstream-A")
    yield r
    shutil.rmtree(runs, ignore_errors=True)


def _state(rt):
    return {"run_id": rt.run_id, "stage": 9, "visits": {"9": 1}, "fails": FAILS, "history": []}


def _pause_then_reply(monkeypatch, rt, owner_edit: str | None = None):
    """``interrupt`` as the graph runs it: the first call is the pause, the driver writes the paused-run record (the DOC step writes files into
    the design), the owner may edit a file, then the reply comes back."""
    from langgraph import types

    def fake_doc(rt_, state, stop, paused):
        (rt_.design / "README.md").write_text("paused record\n")
        (rt_.design / "docs").mkdir(exist_ok=True)
        (rt_.design / "docs" / "DESIGN_SPEC.md").write_text("spec at the pause\n")

    monkeypatch.setattr(gr, "_doc_step", fake_doc)
    rt.cfg.docs = "on"

    def fake_interrupt(payload):
        assert payload["hardware"] is True
        gr.write_paused_record(rt, _state(rt), payload)
        if owner_edit:
            (rt.design / owner_edit).write_text("owner changed this\n")
        return {"decision": "approve", "by": "owner", "note": "KR260 bring-up"}
    monkeypatch.setattr(types, "interrupt", fake_interrupt)


def test_the_approval_is_written_bound_to_the_hashes_and_not_turned_into_an_edit(rt, monkeypatch):
    _pause_then_reply(monkeypatch, rt)
    out = gr.node_review(_state(rt))
    assert out["hw_approved"] is True and out["history"][-1]["approval"]["decision"] == "approve"
    rec = json.loads((rt.run_dir / P.HW_APPROVAL_FILE).read_text())
    assert rec["bitstreams"].keys() == {"base/top.bit"} and rec["used"] is False and rec["by_status"] == "stated, not authenticated"
    assert P.hw_approval_problem(rt.run_dir, rt.design) is None
    assert gr.hw_authorised(rt, {"hw_approved": True}) is True


def test_the_approval_is_used_once_by_the_bringup_tool(rt, monkeypatch):
    import types as T
    _pause_then_reply(monkeypatch, rt)
    gr.node_review(_state(rt))
    s = T.SimpleNamespace(stage="configuration-and-debug", permissions_run_dir=rt.run_dir, design=rt.design)
    P.tool_gate(s, "program", {"variant": "base"})                      # the (mocked) board is offered: no refusal
    assert json.loads((rt.run_dir / P.HW_APPROVAL_FILE).read_text())["used"] is True
    from agent.core.security import SecurityError
    with pytest.raises(SecurityError):
        P.tool_gate(s, "program", {"variant": "base"})                  # used once


def test_a_real_owner_edit_during_the_pause_still_turns_the_approval_into_an_edit(rt, monkeypatch):
    _pause_then_reply(monkeypatch, rt, owner_edit="spec.md")
    out = gr.node_review(_state(rt))
    assert out["fails"] == ["reviewer asked for changes"] and not out.get("hw_approved")
    assert not (rt.run_dir / P.HW_APPROVAL_FILE).exists()


def test_an_owner_edit_of_a_file_the_record_wrote_is_still_seen(rt, monkeypatch):
    _pause_then_reply(monkeypatch, rt, owner_edit="README.md")
    out = gr.node_review(_state(rt))
    assert out["fails"] == ["reviewer asked for changes"]


def test_hand_edits_skips_only_files_still_at_the_harness_hash(tmp_path):
    (tmp_path / "a.md").write_text("x")
    (tmp_path / "b.md").write_text("y")
    now = ownership.manifest(tmp_path)
    assert ownership.hand_edits(tmp_path, {}, harness={"a.md": now["a.md"]}) == ["b.md"]
    assert ownership.hand_edits(tmp_path, {}, harness={"a.md": "other"}) == ["a.md", "b.md"]


# ---- the driver: a reply that nothing took is said, not silently dropped ----------------------------------------------------------

class _Snap:
    def __init__(self, interrupts, values=None):
        from types import SimpleNamespace as N
        self.tasks = [N(interrupts=[N(value=v) for v in interrupts])] if interrupts else []
        self.values = values or {}


class _Graph:
    def __init__(self, states):
        self.states = list(states)
        self.invoked = 0

    def invoke(self, inp, cfg):
        self.invoked += 1

    def get_state(self, cfg):
        return self.states.pop(0) if len(self.states) > 1 else self.states[0]


def test_a_reply_with_no_waiting_question_exits_non_zero_and_runs_nothing(rt, capsys):
    from langgraph.types import Command
    from agent import __main__ as m
    g = _Graph([_Snap([])])
    res = m._drive(g, rt, {"configurable": {"thread_id": rt.run_id}}, Command(resume={"decision": "approve"}), [])
    assert res["status"] == m.REPLY_NOT_APPLIED and g.invoked == 0
    assert m.drive_exit(res) == m.EXIT_REPLY_NOT_APPLIED != 0
    assert "no question is waiting" in capsys.readouterr().err


def test_an_approval_that_comes_back_as_the_same_hardware_pause_exits_non_zero(rt, capsys, monkeypatch):
    monkeypatch.setattr(gr, "write_paused_record", lambda *a, **k: {})
    from langgraph.types import Command
    from agent import __main__ as m
    q = {"kind": "review", "stage": 9, "hardware": True, "fails": FAILS}
    hist = [{"approval": {"decision": "edit", "note": "owner hand edit: README.md"}}]
    g = _Graph([_Snap([q]), _Snap([q], {"history": hist, "run_id": rt.run_id})])
    res = m._drive(g, rt, {"configurable": {"thread_id": rt.run_id}}, Command(resume={"decision": "approve"}), [])
    err = capsys.readouterr().err
    assert res["status"] == m.REPLY_NOT_APPLIED and m.drive_exit(res) == 6
    assert "recorded 'edit'" in err and "No board action was offered" in err
