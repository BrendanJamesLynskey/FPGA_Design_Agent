"""Brief 314: a build refused because Vivado is busy is reported as refused, never as the previous build's result, and it is not a stage visit.
No model, no Vivado: a fake runner that answers the way flow/run_vivado.sh does when FDA_VIVADO_MAX is reached (the 310 runs p5 r3 and p6 r3)."""
from __future__ import annotations

import json
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from agent.core import permissions as P
from agent.core import dispatch
from agent.core.runner import RunResult
from agent.core.session import ROOT
from agent.graph import run as gr
from agent.graph.stages import MACHINE

T1 = ROOT / "designs" / "t1_dimmer_counter"
BUSY_TEXT = "run_vivado: 1 Vivado job(s) running (PIDs 3925564), limit FDA_VIVADO_MAX=1 on this PC"


class BusyRunner:
    """Refuses the first ``busy`` builds the way run_vivado.sh does (exit 1 on main, its own busy code after the fix), then builds."""

    def __init__(self, busy: int, rc: int = 1):
        self.busy, self.rc, self.builds = busy, rc, 0

    def run(self, kind, argv, cwd, env=None, timeout=600):
        if kind != "build":
            return RunResult(0, f"{kind} ok", "", 0.1)
        self.builds += 1
        if self.builds <= self.busy:
            return RunResult(self.rc, "", BUSY_TEXT, 0.4)
        return RunResult(0, "build ok", "", 0.1)


def _old_build(design: Path) -> None:
    """The earlier build that run_vivado.sh puts back when it refuses: a run.json with exit 0 and the earlier stamp."""
    b = design / "build" / "base"
    b.mkdir(parents=True, exist_ok=True)
    (b / "run.json").write_text(json.dumps({"exit_code": 0, "wall_s": 136.7, "build_stamp": "0ceed3fe", "vivado_version": "2025.2"}))


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    import agent.core.tools as T
    monkeypatch.setattr(T.time, "sleep", lambda s: None, raising=False)


def test_a_refused_build_is_not_the_old_result(session, monkeypatch):
    """310 p5 r3: three builds in a row came back as stamp 0ceed3fe, 136.7 s: the refused build read as the old one, with ok true for a synth build."""
    monkeypatch.setenv("FDA_VIVADO_WAIT_S", "0")
    _old_build(session.design)
    session.runner = BusyRunner(busy=99)
    r = dispatch(session, "build", {"until": "synth"})
    assert r["ok"] is False
    assert r["status"] == "refused: Vivado busy" and r["vivado_busy"] is True and r["refused"] is False     # "refused" stays the security flag
    assert r["output"].startswith("refused: Vivado busy")
    assert "build_stamp" not in r and "wall_s" not in r            # nothing of the earlier build is passed on as this one's


def test_a_busy_build_waits_and_then_runs(session, monkeypatch):
    monkeypatch.setenv("FDA_VIVADO_WAIT_S", "600")
    monkeypatch.setenv("FDA_VIVADO_POLL_S", "30")
    run_dir = session.design.parent / "rundir"
    run_dir.mkdir()
    P.Policy(P.DEFAULT_MODE, run_dir=run_dir).save()         # brief 395: a run has its permission record, or nothing is allowed
    session.permissions_run_dir = run_dir
    session.runner = BusyRunner(busy=2)
    r = dispatch(session, "build", {"until": "synth"})
    assert r["ok"] is True and "vivado_busy" not in r
    assert session.runner.builds == 3
    ev = [json.loads(x) for x in (run_dir / "vivado_busy.jsonl").read_text().splitlines()]
    assert [e["event"] for e in ev] == ["refused", "refused", "ran_after_wait"]
    assert ev[-1]["refusals"] == 2 and ev[-1]["waited_s"] == 60


def test_the_wait_is_bounded(session, monkeypatch):
    monkeypatch.setenv("FDA_VIVADO_WAIT_S", "90")
    monkeypatch.setenv("FDA_VIVADO_POLL_S", "30")
    run_dir = session.design.parent / "rundir"
    run_dir.mkdir()
    P.Policy(P.DEFAULT_MODE, run_dir=run_dir).save()         # brief 395: a run has its permission record, or nothing is allowed
    session.permissions_run_dir = run_dir
    session.runner = BusyRunner(busy=99)
    r = dispatch(session, "build", {"until": "synth"})
    assert r["status"] == "refused: Vivado busy" and r["ok"] is False
    assert session.runner.builds == 4                               # the first try and one after each of three waits of 30 s
    ev = [json.loads(x) for x in (run_dir / "vivado_busy.jsonl").read_text().splitlines()]
    assert ev[-1]["event"] == "gave_up" and ev[-1]["waited_s"] == 90 and ev[-1]["pids"] == "3925564"


def test_a_failed_build_that_is_not_a_refusal_is_unchanged(session, monkeypatch):
    class Fail:
        def run(self, kind, argv, cwd, env=None, timeout=600):
            return RunResult(1, "", "run_vivado: Vivado failed for designs/x (base), exit 2", 1.0)
    session.runner = Fail()
    r = dispatch(session, "build", {"until": "synth"})
    assert r["ok"] is False and "vivado_busy" not in r and r["returncode"] == 1


@pytest.fixture
def rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", harness="claude_code", cc_model="claude-haiku-5-5")
    r = gr.new_runtime(cfg, lambda *a, **k: None, runner=BusyRunner(busy=99))
    (r.design / "spec.yaml").write_text("name: x\n")
    yield r
    import shutil
    shutil.rmtree(runs, ignore_errors=True)


def test_a_refusal_that_outlasts_the_wait_stops_the_run_and_is_not_a_visit(rt, session, monkeypatch):
    """The visit that met the busy machine is not counted, and the stop is a harness fault with its own cause, not an agent stop."""
    monkeypatch.setenv("FDA_VIVADO_WAIT_S", "0")
    rt.meter.start_stage(MACHINE[3].limits)
    rt.session.stage = MACHINE[3].name

    session.runner = BusyRunner(busy=99)
    session.permissions_run_dir = rt.run_dir                       # the run's directory, as the arm's tool server gets it in FDA_RUN_DIR

    def role_that_builds(rt_, role, prompt, allowed=(), repair=False):
        r = dispatch(session, "build", {"until": "synth"})
        assert r.get("status") == "refused: Vivado busy", r
        return {}
    monkeypatch.setattr(gr, "run_role", role_that_builds)
    out = gr.node_work({"run_id": rt.run_id, "stage": 3, "visits": {"3": 2}})
    assert out["stop"].startswith("harness fault:") and "Vivado busy" in out["stop"]
    assert out["visits"] == {"3": 2}                                # the entry into the visit was given back
    d = out["stop_detail"]
    assert d["kind"] == "harness_fault" and d["cause"] == "vivado_busy" and d["visits_charged"] == 0


def test_the_summary_counts_refusals_apart_from_agent_failures(tmp_path):
    from types import SimpleNamespace as NS
    (tmp_path / "claude_code_calls.jsonl").write_text("")
    (tmp_path / "vivado_busy.jsonl").write_text("\n".join(json.dumps(e) for e in [
        {"event": "refused", "pids": "1"}, {"event": "refused", "pids": "1"}, {"event": "ran_after_wait", "refusals": 2, "waited_s": 60},
        {"event": "refused", "pids": "2"}, {"event": "gave_up", "refusals": 1, "waited_s": 0}]) + "\n")
    rt = NS(run_id="r", run_dir=tmp_path, design=tmp_path, cfg=gr.Config(spec_md=T1 / "spec.md", name="d", cc_model="claude-haiku-5-5",
            harness="claude_code", review="off"), meter=NS(run={"tokens": 0, "usd": 0.0, "turns": 0, "seconds": 1.0}, unreported=0),
            resolver=NS(table=NS(hash="h")))
    s = gr.summary(rt, {"history": [], "stop": "done"})
    assert s["vivado_busy"] == {"refusals": 3, "low_memory": 0, "waited_s": 60, "gave_up": 1, "distinct_pids": 2}


def test_the_flow_scripts_refuse_with_exit_75_and_put_the_earlier_build_back(tmp_path):
    """The real flow/run_vivado.sh with the busy count forced (no Vivado runs): exit 75, the message the build tool reads, the earlier build restored."""
    import shutil
    fake = tmp_path / "vivado"
    fake.write_text("#!/bin/sh\nexit 1\n")
    fake.chmod(0o755)
    if not shutil.which("systemd-run"):
        pytest.skip("needs systemd-run (the build PC)")
    design = ROOT / "designs" / "t1_dimmer_counter"
    build = design / "build"
    keep = tmp_path / "kept_build"
    if build.exists():
        shutil.move(str(build), keep)
    try:
        (build / "base").mkdir(parents=True)
        (build / "base" / "run.json").write_text(json.dumps({"exit_code": 0, "build_stamp": "0ceed3fe"}))
        env = {**__import__("os").environ, "VIVADO": str(fake), "MIN_AVAIL_GB": "0", "FDA_VIVADO_MAX": "1", "FDA_TEST_VIVADO_RUNNING": "1"}
        r = subprocess.run([str(ROOT / "flow" / "run_vivado.sh"), str(design), "base"], cwd=ROOT, env=env, capture_output=True, text=True)
        assert r.returncode == 75, (r.returncode, r.stdout[-300:], r.stderr[-300:])
        from agent.core import vivado_busy as VB
        assert VB.refusal(r.returncode, r.stderr)["limit"] == 1
        assert json.loads((build / "base" / "run.json").read_text())["build_stamp"] == "0ceed3fe"        # put back, as before
    finally:
        if build.exists():
            shutil.rmtree(build)
        if keep.exists():
            shutil.move(str(keep), build)


def test_the_replay_over_the_310_records_gives_the_recorded_counts():
    """The replay is deterministic over committed records: recorded visits are the 310 run records', the fixed counts give back the refused visit."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("replay314", ROOT / "results" / "314_refused_build" / "replay.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    p5, p6 = m.replay("p5_async_fifo"), m.replay("p6_glitchfree_mux")
    assert p5["visits_recorded"] == {"0": 2, "1": 2, "2": 1, "3": 5} and p5["visits_under_the_fix_at_most"] == {"0": 2, "1": 2, "2": 1, "3": 3}
    assert p6["visits_recorded"] == {"0": 2, "1": 4, "2": 7, "3": 2} and p6["visits_under_the_fix_at_most"] == {"0": 2, "1": 4, "2": 6, "3": 1}


class RealScriptBusy:
    """The real flow/run_vivado.sh with the busy count forced to 1 (no Vivado starts): its real refusal branch, exit code and message."""

    def __init__(self, fake: Path):
        self.extra = {"VIVADO": str(fake), "MIN_AVAIL_GB": "0", "FDA_VIVADO_MAX": "1", "FDA_TEST_VIVADO_RUNNING": "1"}
        self.builds = 0

    def run(self, kind, argv, cwd, env=None, timeout=600):
        from agent.core.runner import LocalRunner
        self.builds += kind == "build"
        return LocalRunner().run(kind, argv, cwd, {**(env or {}), **self.extra}, timeout)


def _real_refusal_session(session, tmp_path):
    import shutil
    if not shutil.which("systemd-run"):
        pytest.skip("needs systemd-run (the build PC)")
    fake = tmp_path / "vivado"
    fake.write_text("#!/bin/sh\nexit 1\n")
    fake.chmod(0o755)
    session.runner = RealScriptBusy(fake)
    # brief 399: the root's own flow/, not a link to the checkout's: through a link flow/prepare.py takes the checkout for the repository, refuses a
    # design outside it, and the script now stops there (before, it passed that and three more failed steps over and reached the busy check)
    (session.root / "flow").unlink()
    shutil.copytree(ROOT / "flow", session.root / "flow", ignore=shutil.ignore_patterns("tests", "__pycache__"))
    assert (session.root / "flow" / "run_vivado.sh").is_file()
    _old_build(session.design)                                       # the earlier build the script puts back: exit_code 0
    return session


def test_the_real_refusal_branch_is_never_ok_never_stamped(session, tmp_path, monkeypatch):
    """Planner's note: drive the real run_vivado.sh refusal (preflight fails, earlier build put back, exit), not a hand-written result."""
    monkeypatch.setenv("FDA_VIVADO_WAIT_S", "0")
    s = _real_refusal_session(session, tmp_path)
    r = dispatch(s, "build", {"until": "synth"})
    assert r["ok"] is False and r["status"] == "refused: Vivado busy" and "build_stamp" not in r
    lin = s.design / "build" / "lineage.json"
    assert not lin.exists() or "build:base" not in json.loads(lin.read_text()).get("stamps", {})          # the new sources were not stamped as built
    assert json.loads((s.design / "build" / "base" / "run.json").read_text())["build_stamp"] == "0ceed3fe"   # the earlier build is back, untouched


def test_the_gates_build_stops_the_run_and_is_not_a_visit(rt, session, tmp_path, monkeypatch):
    """The gate's own build (agent.graph.run._build) meets the real refusal: no gate on old reports, a harness fault, the visit given back."""
    monkeypatch.setenv("FDA_VIVADO_WAIT_S", "0")
    s = _real_refusal_session(session, tmp_path)
    s.permissions_run_dir = rt.run_dir
    rt.session = s
    with pytest.raises(gr.VivadoBusy):
        gr._build(rt, "synth")
    assert not (rt.run_dir / "build_cache_base.json").exists()       # a refusal is not cached as a build result
    monkeypatch.setattr(gr, "_node_gate", lambda state: gr._build(rt, "synth"))
    out = gr.node_gate({"run_id": rt.run_id, "stage": 3, "visits": {"3": 3}})
    assert out["stop"].startswith("harness fault:") and out["visits"] == {"3": 2}
    assert out["stop_detail"]["cause"] == "vivado_busy" and out["stop_detail"]["visits_charged"] == 0
