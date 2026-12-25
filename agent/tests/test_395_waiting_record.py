"""Brief 395: a run that waits for the programming approval survives a process kill at any point of the pause.

The review node runs on the run's real SQLite checkpointer in a child process that kills itself (``os._exit``: no handler, no ``finally``) at a
planted place. The record left behind is whole or absent, never half, and resuming asks the same question, binds the same bitstream and makes
one history entry. The planted fault: the bitstream is replaced while the run waits, and the approval stays bound to what was shown."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from agent.core import permissions as P
from agent.core.runner import RunResult
from agent.core.session import ROOT
from agent.graph import run as gr
from agent.graph import waiting

T1 = ROOT / "designs" / "t1_dimmer_counter"
AWAIT = ["hardware: awaiting approval before programming"]

CHILD = """
import os, sys
from pathlib import Path
import langgraph.types
import agent.access
agent.access.require_or_exit = lambda *a, **k: None       # the test bypass the parent has (no key in tests)
from agent.tests import test_395_waiting_record as T
from agent.graph import run as gr
point, runs, run_id = sys.argv[1:]
gr.RUNS = Path(runs)
rt = T.runtime(run_id)
if point == "before_rename":                    # the waiting record is written but not yet renamed into place
    real = os.replace
    os.replace = lambda a, b: os._exit(9) if str(b).endswith("waiting.json") else real(a, b)
if point == "before_interrupt":                 # the record is in place; LangGraph has not saved the pause
    langgraph.types.interrupt = lambda *a, **k: os._exit(9)
g, cfg = T.graph(rt)
g.invoke({"run_id": rt.run_id, "stage": 9, "history": []}, cfg)
if point == "after_checkpoint":                 # the pause is saved; the run record and pending.json are not
    os._exit(9)
"""


class _Runner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "ok", "", 0.0)


def runtime(run_id: str | None = None):
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off", review="off", docs="off")
    r = gr.new_runtime(cfg, lambda *a, **k: None, runner=_Runner(), run_id=run_id)
    r.policy = P.Policy("ask", {}, "test", run_dir=r.run_dir)
    r.cfg.docs = "off"
    return r


def graph(rt):
    from langgraph.graph import END, START, StateGraph

    def gate(state):
        return {"stage": 9, "visits": {"9": 1}, "fails": AWAIT, "fail_gates": [], "evidence": {}}

    g = StateGraph(gr.State)
    g.add_node("gate", gate)
    g.add_node("review", gr.node_review)
    g.add_edge(START, "gate")
    g.add_edge("gate", "review")
    g.add_edge("review", END)
    return g.compile(checkpointer=gr.checkpointer_for(rt.run_dir)), {"configurable": {"thread_id": rt.run_id}}


@pytest.fixture
def runs(monkeypatch):
    d = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", d)
    yield d
    shutil.rmtree(d, ignore_errors=True)


def _bit(rt) -> Path:
    b = rt.design / "build" / "base" / "top.bit"
    b.parent.mkdir(parents=True, exist_ok=True)
    return b


def _killed_at(point: str, runs: Path):
    rt = runtime()
    _bit(rt).write_bytes(b"bitstream-A")
    shown = P.bitstream_hashes(rt.design)
    p = subprocess.run([sys.executable, "-c", CHILD, point, str(runs), rt.run_id], cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert p.returncode == 9, p.stdout + p.stderr
    return rt, shown


def _resume_and_approve(rt):
    from langgraph.types import Command
    rt2 = runtime(rt.run_id)                     # as a new process would: from the run folder alone
    g, cfg = graph(rt2)
    snap = g.get_state(cfg)
    pending = [i.value for t in snap.tasks for i in (t.interrupts or [])]
    if not pending:                              # killed before the pause was saved: a plain resume runs the node again and asks
        g.invoke(None, cfg)
        pending = [i.value for t in g.get_state(cfg).tasks for i in (t.interrupts or [])]
    assert len(pending) == 1 and pending[0]["hardware"] is True
    g.invoke(Command(resume={"decision": "approve", "by": "owner"}), cfg)
    return rt2, pending[0], g.get_state(cfg).values


@pytest.mark.parametrize("point", ["before_rename", "before_interrupt", "after_checkpoint"])
def test_a_kill_at_the_approval_pause_resumes_to_one_entry_and_one_approval(point, runs):
    rt, shown = _killed_at(point, runs)
    rec = waiting.read(rt.run_dir)
    if point == "before_rename":
        assert rec is None                       # not half a record: none
    else:
        assert rec["status"] == "waiting" and rec["history_entry"]["n"] == 9 and rec["bitstream_sha256"] == shown
    rt2, asked, v = _resume_and_approve(rt)
    assert asked["bitstream_sha256"] == shown
    assert [(h["n"], h["approval"]["decision"]) for h in v["history"]] == [(9, "approve")] and v["hw_approved"] is True
    assert json.loads((rt2.run_dir / P.HW_APPROVAL_FILE).read_text())["bitstreams"] == shown


@pytest.mark.parametrize("switch", ["1", "0"])
def test_a_bitstream_replaced_while_the_run_waits_is_not_what_gets_approved(switch, runs, monkeypatch):
    monkeypatch.setenv(waiting.SWITCH, switch)
    rt, shown = _killed_at("after_checkpoint", runs)
    _bit(rt).write_bytes(b"bitstream-B")
    swapped = P.bitstream_hashes(rt.design)
    assert swapped != shown
    rt2, asked, _ = _resume_and_approve(rt)
    bound = json.loads((rt2.run_dir / P.HW_APPROVAL_FILE).read_text())["bitstreams"]
    if switch == "1":
        assert asked["bitstream_sha256"] == shown and bound == shown
    else:
        assert bound == swapped                  # what happens with the change taken out
