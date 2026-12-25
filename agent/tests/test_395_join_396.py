"""Briefs 395 and 396 meet in the gate's typed reasons and in what a visit costs. Each join rule has a planted case and a twin. No model, no Vivado."""
from __future__ import annotations

import shutil
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agent.core.runner import RunResult  # noqa: E402
from agent.graph import history, judge, judge_settle, stage0_wait, visit_cost  # noqa: E402
from agent.graph import run as gr  # noqa: E402
from agent.graph.repair import stage2_owners  # noqa: E402
from agent.graph.stages import MACHINE, entry_limit  # noqa: E402

T1 = ROOT / "designs" / "t1_dimmer_counter"
OURS = ('post_synth:post_synth_exceptions_clean (EXC-XDC-MSG known_post.xdc:14 set_max_delay -datapath_only -from [get_clocks a] '
        '-to [get_clocks b] [expr {min(1, 2)}])')
GAP = "gates: inconclusive: did not pass (pending)"
OTHER = "V0 model_present: False (need True)"
SIM = "simulate not passing"
JUDGE_TEST = "tests/test_judge_j1.py"


class _Runner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "ok", "", 0.0)


@pytest.fixture
def rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off", judge="on")
    yield gr.new_runtime(cfg, lambda *a, **k: None, runner=_Runner())
    shutil.rmtree(runs, ignore_errors=True)


def wrong_judge_test(rt):
    """A judge test that fails on a right design, one repair already tried."""
    (rt.design / "tests").mkdir(parents=True, exist_ok=True)
    (rt.design / JUDGE_TEST).write_text("# a wrong test\n")
    st = judge.load_state(rt)
    st["findings"] = [{"id": "J1", "round": 1, "test": JUDGE_TEST, "status": judge.FAILS, "at": 0, "statement": "s", "file": "rtl/top.sv", "line": 1}]
    judge.save_state(rt, st)


def judged_sim():
    return {"ok": False, "sim": "verilator", "first_failure": {"test": "test_judge_j1.test_x", "message": ["AssertionError: x"]},
            "text": "test_judge_j1.test_x failed"}


def visit(rt, state, n, fails, sim=None, **extra):
    """One gated visit of stage ``n`` taken through the gate's reasons and the advance step; returns the update."""
    visits = {**state["visits"], str(n): state["visits"].get(str(n), 0) + 1}
    reasons = gr.gate_reasons(rt, state, {"simulate": sim or {"ok": True}}, list(fails)) if n == 2 else []
    row = {"n": n, "stage": MACHINE[n].name, "passed": False, "visit": visits[str(n)], "fails": list(fails), **({"reasons": reasons} if reasons else {})}
    state.update(stage=n, visits=visits, fails=list(fails), history=[*state["history"], row], **extra)
    out = gr._advance_core(rt, n, state)
    state.update({k: v for k, v in out.items() if k in ("visits", "routes", "stop")})
    return out, reasons


def start(rt):
    # one earlier row, so that the judge test made at place 0 counts as repaired
    return {"run_id": rt.run_id, "visits": {}, "routes": [], "history": [{"n": 1, "stage": MACHINE[1].name, "passed": True, "visit": 1}]}


def test_a_wrong_judge_test_with_set_aside_off_is_charged_and_never_stops_for_missing_evidence(rt):
    wrong_judge_test(rt)
    rt.cfg.checks_off = ("set_aside",)
    state = start(rt)
    for _ in range(3):
        out, reasons = visit(rt, state, 2, [SIM], judged_sim())
        assert [r["place"] for r in reasons] == ["judge_test:J1"] and "stop" not in out, out.get("stop")
    assert state["visits"]["2"] == 3


def test_a_wrong_judge_test_with_set_aside_on_leaves_the_gate(rt, monkeypatch):
    wrong_judge_test(rt)
    monkeypatch.setattr(judge, "run_test", lambda r, t: ("fail", {"message": ["AssertionError: x"]}, "failed"))
    state = start(rt)
    sim = judge_settle.settle(rt, state, judged_sim(), lambda: {"ok": True, "sim": "verilator"})
    assert sim["ok"] and not (rt.design / JUDGE_TEST).exists()
    assert judge.load_state(rt)["findings"][0]["status"] == judge.OPEN_FAILS


@pytest.mark.parametrize("beside", [OTHER, "customer requirement REQ-07 (CUST-02): test did not pass (fail)"])
def test_a_judge_test_beside_another_failing_line_is_a_mixed_visit_and_charged(rt, beside):
    wrong_judge_test(rt)
    state = start(rt)
    out, reasons = visit(rt, state, 2, [SIM, beside], judged_sim())
    # 396 names the judge's test only when what stands beside it follows from the simulation; either way the other line stays
    assert [r["place"] for r in reasons][0] == ("simulate" if beside == OTHER else "judge_test:J1") and len(reasons) == 2 and state["visits"]["2"] == 1
    assert history.view(state)[-1]["cost"]["charged"] and "stop" not in out


def test_twin_a_real_gap_twice_in_a_row_still_stops(rt):
    wrong_judge_test(rt)                                      # a finding is on record, but nothing of it is failing
    state = start(rt)
    visit(rt, state, 2, [GAP])
    out, _r = visit(rt, state, 2, [GAP])
    assert out["stop"].startswith("missing evidence:")


def test_twin_a_gap_beside_a_failing_simulation_and_then_alone_still_stops(rt):
    wrong_judge_test(rt)
    state = start(rt)
    visit(rt, state, 2, [SIM, GAP], judged_sim())
    out, _r = visit(rt, state, 2, [GAP])
    assert out["stop"].startswith("missing evidence:")


def test_the_time_limit_note_leaves_the_simulation_text_marked_for_396(monkeypatch):
    monkeypatch.setattr(visit_cost, "cut_note", lambda sim: "[time limit] cut")
    owners, _sig = stage2_owners({"simulate": {"ok": False, "text": "boom", "first_failure": {"test": "test_top.t", "message": ["x"]}}, "lint": {"ok": True},
                            "contract": {"ok": True}})
    said = [t for texts in owners.values() for t in texts if "boom" in t]
    assert said and all(t.startswith("[simulate]") for t in said) and any("[time limit] cut" in t for t in owners["tests"])


# -- a cut simulation with a judge test in the run -------------------------------------------------------------------------------------


def cut_sim(name: str | None = None):
    return {"ok": False, "sim": "verilator", "text": "cut", "cut": {"reason": "cap", "limit_s": 600.0, "failed": [],
                                                                   **({"test": {"name": name, "index": 1, "of": 2}} if name else {})}}


def two_cuts(rt, sim):
    state = start(rt)
    for _ in range(2):
        out, reasons = visit(rt, state, 2, [SIM], sim)
        assert [r["place"] for r in reasons] == ["simulate: time limit"]
    return out


@pytest.mark.parametrize("name", [None, "test_judge_j1_rtl.test_x", "test_x"])
def test_a_cut_that_may_be_the_judge_tests_never_stops(rt, name):
    wrong_judge_test(rt)
    (rt.design / "tests" / "test_judge_j1_rtl.py").write_text("async def test_x(dut):\n    pass\n")
    out = two_cuts(rt, cut_sim(name))
    assert "stop" not in out, out.get("stop")


@pytest.mark.parametrize("judged,name", [(False, None), (True, "test_top_rtl.test_x"), (True, "test_other")])
def test_twin_a_cut_that_is_not_a_judge_tests_still_stops_the_second_time(rt, judged, name):
    if judged:
        (rt.design / "tests").mkdir(parents=True, exist_ok=True)
        (rt.design / "tests" / "test_judge_j1_rtl.py").write_text("async def test_x(dut):\n    pass\n")
    out = two_cuts(rt, cut_sim(name))
    assert out["stop"].startswith("missing evidence:")


# -- "no visit is left" waits for the charge -------------------------------------------------------------------------------------------


def last_visit_finding(rt, monkeypatch, fails):
    """A design read on the last stage-2 visit, then that visit's gate fails with ``fails`` and the run advances."""
    tested = []
    monkeypatch.setattr(judge, "_read", lambda *a, **k: [{"id": "CUST-01", "verdict": "not_followed", "reason": "r"}])
    monkeypatch.setattr(judge, "_place", lambda r: ("rtl/top.sv", 1))
    monkeypatch.setattr(judge, "make_test", lambda r, s, f: (tested.append(f["id"]), (None, ""))[1])
    last = entry_limit(2, rt.cfg.run_limits, False)
    state = start(rt)
    state.update(stage=2, visits={"2": last}, fails=list(fails))
    st = judge.load_state(rt)
    judge._design_round(rt, state, {}, [], st, [{"id": "CUST-01", "text": "t"}], {})
    judge.save_state(rt, st)
    assert judge.load_state(rt)["findings"][0]["status"] == judge.NO_VISIT_UNLESS
    state["history"] = [*state["history"], {"n": 2, "stage": MACHINE[2].name, "passed": False, "visit": last, "fails": list(fails)}]
    gr.node_advance(state)
    return judge.load_state(rt)["findings"][0], state, tested


def test_twin_a_charged_last_visit_marks_the_finding_as_having_no_visit_left(rt, monkeypatch):
    finding, _state, _t = last_visit_finding(rt, monkeypatch, [OTHER])
    assert finding["status"] == judge.NO_VISIT and "untested" not in finding


def test_a_last_visit_given_back_marks_nothing_and_the_finding_is_tested_at_the_next_gate(rt, monkeypatch):
    finding, state, tested = last_visit_finding(rt, monkeypatch, [OURS])
    assert finding["status"] != judge.NO_VISIT and finding["untested"] and not tested
    monkeypatch.setattr(judge, "design_tests_pass", lambda r, ev: True)
    monkeypatch.setattr(judge, "statements", lambda d, s: [{"id": "CUST-01", "text": "t"}])
    monkeypatch.setattr(judge.sources, "design_rtl", lambda d: [])
    monkeypatch.setattr(judge, "_visits_left", lambda r, s: True)
    judge.gate_step(rt, state, {"simulate": {"ok": True, "sim": "none"}}, [])
    assert tested == ["CUST-01"]


# -- stage 0: one visit is freed by one rule ------------------------------------------------------------------------------------------

FRESH = "customer requirement CUST-09 has no spec requirement and is not declined"


def test_a_stage_0_visit_that_both_rules_would_free_is_freed_once(rt):
    state = start(rt)
    visit(rt, state, 0, [OURS], free0=1, free0_total=1)
    assert state["visits"]["0"] == 1 and stage0_wait.charged(0, state["visits"]["0"], 1) == 0
    cost = history.view(state)[-1]["cost"]
    assert not cost["charged"] and cost["by"] == "answers"


def test_twin_a_stage_0_visit_that_only_the_fault_rule_frees_is_refunded(rt):
    state = start(rt)
    visit(rt, state, 0, [OURS], free0=0, free0_total=0)
    assert state["visits"].get("0", 0) == 0 and "by" not in history.view(state)[-1]["cost"]


def test_a_visit_freed_for_answers_neither_counts_towards_nor_breaks_the_two_in_a_row(rt):
    state = start(rt)
    visit(rt, state, 0, [OURS], free0=0, free0_total=0)
    visit(rt, state, 0, [OURS], free0=0)
    out, _r = visit(rt, state, 0, [FRESH], free0=1, free0_total=1)
    assert "stop" not in out
    out, _r = visit(rt, state, 0, [OURS], free0=0)
    assert out["stop"].startswith("harness fault: 3 visits of stage 0")


def test_twin_two_faults_round_two_free_visits_do_not_stop(rt):
    state = start(rt)
    visit(rt, state, 0, [OURS], free0=0, free0_total=0)
    visit(rt, state, 0, [FRESH], free0=1, free0_total=1)
    visit(rt, state, 0, [FRESH], free0=2, free0_total=2)
    out, _r = visit(rt, state, 0, [OURS], free0=0)
    assert "stop" not in out
