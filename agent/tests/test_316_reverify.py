"""Brief 316 (review 315 F1): RTL changed after the last passing stage 2 gate is checked again, with stage 2's own checks, before a later gate can pass
or the run can pause for the board. No model, no Vivado: a fake runner and canned stage 2 results."""
from __future__ import annotations

import json
import shutil
import uuid

import pytest

pytest.importorskip("langgraph")
pytest.importorskip("deepagents")

from agent.core.session import ROOT  # noqa: E402
from agent.graph import run as gr  # noqa: E402
from agent.tests.test_episode import FakeRunner, T1  # noqa: E402


@pytest.fixture
def rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", review="off")
    r = gr.new_runtime(cfg, lambda *a, **k: None, run_id="rv", runner=FakeRunner())
    shutil.copytree(T1 / "rtl", r.design / "rtl", dirs_exist_ok=True)
    (r.design / "build.yaml").write_text((T1 / "build.yaml").read_text())
    try:
        yield r
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def _passing_stage2_record(rt):
    try:
        from agent.graph import built_check as bc
    except ImportError:                                  # main before brief 316: the record the gate would write, by hand, so the test fails on behaviour
        (rt.design / "build").mkdir(exist_ok=True)
        (rt.design / "build" / "verified_sources.json").write_text(json.dumps({"sha256": "x", "files": {}}))
        return
    bc.record_pass(rt.design, visit=1)


def _stub_builds(monkeypatch, calls):
    ok_gates = {"stages": {}}
    monkeypatch.setattr(gr, "_build", lambda rt, until, *a, **k: calls.append(until) or {"gates": ok_gates})
    monkeypatch.setattr(gr, "report_gates_eval", lambda rt: {})
    monkeypatch.setattr(gr, "requirements_conflict_gate", lambda *a, **k: None)


def test_unchanged_sources_are_not_checked_again(rt, monkeypatch):
    _passing_stage2_record(rt)
    sims = []
    monkeypatch.setattr(gr, "simulate_gate", lambda *a, **k: sims.append(1) or {"ok": True})
    calls: list = []
    _stub_builds(monkeypatch, calls)
    gr.node_gate({"run_id": "rv", "stage": 3, "visits": {"2": 1, "3": 1}, "history": [], "evidence": {}})
    assert sims == [] and calls                         # no re-run, the stage's own build ran


def test_rtl_changed_after_stage_2_is_simulated_again_and_a_failure_routes_to_stage_2(rt, monkeypatch):
    from agent.graph.stages import MACHINE, classify, route_failure
    _passing_stage2_record(rt)
    top = next((rt.design / "rtl").glob("*.sv"))
    top.write_text(top.read_text() + "\n// changed at stage 3\nwire late_edit;\n")
    monkeypatch.setattr(gr, "simulate_gate", lambda *a, **k: {"ok": False, "first_failure": {"test": "t", "message": ["boom"]}, "text": "FAIL"})
    calls: list = []
    _stub_builds(monkeypatch, calls)
    out = gr.node_gate({"run_id": "rv", "stage": 3, "visits": {"2": 1, "3": 1}, "history": [], "evidence": {}})
    assert out["fails"], "a design whose changed RTL fails its simulation must not pass the constraints gate"
    assert any("changed since its last passing gate" in f for f in out["fails"]), out["fails"]
    assert route_failure(MACHINE[3], classify(MACHINE[3], out["fails"])) == 2
    assert calls == []                                  # no Vivado time on a design that no longer passes
    assert f"rtl/{top.name}" in out["detail"]                    # the Designer is told which file changed


def test_a_passing_recheck_is_recorded_and_the_stage_goes_on(rt, monkeypatch):
    _passing_stage2_record(rt)
    top = next((rt.design / "rtl").glob("*.sv"))
    top.write_text(top.read_text() + "\nwire late_edit;\n")
    monkeypatch.setattr(gr, "simulate_gate", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(gr, "_contract", lambda rt, detail: {"ok": True})
    real = gr.exit_check
    monkeypatch.setattr(gr, "exit_check", lambda stage, ev: (True, []) if stage.n == 2 else real(stage, ev))      # the T1 fixture's own lint and standards are not the point here
    calls: list = []
    _stub_builds(monkeypatch, calls)
    out = gr.node_gate({"run_id": "rv", "stage": 3, "visits": {"2": 1, "3": 1}, "history": [], "evidence": {}})
    assert calls                                        # the stage's build ran after the re-check
    rows = [json.loads(l) for l in (rt.run_dir / "reverify_built.jsonl").read_text().splitlines()]
    assert rows[-1]["ok"] is True and f"rtl/{top.name}" in rows[-1]["changed"] and rows[-1]["stage"] == 3
    again = gr.node_gate({"run_id": "rv", "stage": 4, "visits": {"2": 1, "3": 1, "4": 1}, "history": [], "evidence": out["evidence"]})
    assert len((rt.run_dir / "reverify_built.jsonl").read_text().splitlines()) == len(rows)      # the new baseline: not re-run for the same files


def test_the_pause_for_the_board_needs_the_recheck_too(rt, monkeypatch):
    _passing_stage2_record(rt)
    (rt.design / "rtl" / "late.sv").write_text("module late; endmodule\n")
    monkeypatch.setattr(gr, "simulate_gate", lambda *a, **k: {"ok": False, "text": "FAIL"})
    from agent.tests.test_05d_bringup_ready import _copy_hw
    _copy_hw(rt.design)
    out = gr.node_gate({"run_id": "rv", "stage": 9, "visits": {"2": 1}, "history": [], "evidence": {}})
    assert out["fails"] != ["hardware: awaiting approval before programming"] and out["fails"]


def test_the_digest_is_by_content_and_ignores_build_output(tmp_path):
    from agent.graph import built_check as bc
    d = tmp_path / "d"
    (d / "rtl").mkdir(parents=True)
    (d / "build").mkdir()
    (d / "rtl" / "a.sv").write_text("module a; endmodule\n")
    (d / "build.yaml").write_text("top: a\n")
    rec = bc.record_pass(d, visit=2)
    assert bc.changed_since(d, bc.load_record(d)) == []
    (d / "rtl" / "a.sv").write_text("module a; endmodule\n")            # same bytes, new file time: no change (the review's count used file times)
    (d / "build" / "x.json").write_text("{}")
    (d / "design.xdc").write_text("# not read by stage 2\n")
    assert bc.changed_since(d, rec) == []
    (d / "rtl" / "a.sv").write_text("module a; wire x; endmodule\n")
    (d / "rtl" / "b.sv").write_text("module b; endmodule\n")
    assert bc.changed_since(d, rec) == ["rtl/a.sv", "rtl/b.sv"]
