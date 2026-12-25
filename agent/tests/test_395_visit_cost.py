"""Brief 395 (PR 2): a failed visit is sorted before it is charged. No model, no Vivado. Each rule has a planted fault and a clean twin."""
from __future__ import annotations

import shutil
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agent.core import bench_params  # noqa: E402
from agent.graph import history, repair, visit_cost  # noqa: E402
from agent.graph import run as gr  # noqa: E402
from agent.graph.stages import MACHINE  # noqa: E402
from agent.core.runner import RunResult  # noqa: E402
from flow import failure_kind as FK  # noqa: E402

T1 = ROOT / "designs" / "t1_dimmer_counter"
OURS = ('post_synth:post_synth_exceptions_clean (EXC-XDC-MSG known_post.xdc:14 set_max_delay -datapath_only -from [get_clocks a] '
        '-to [get_clocks b] [expr {min(1, 2)}])')
MACHINE_FAULT = "build failed (vivado): Abnormal program termination (11)"
DESIGN = "post_synth:post_synth_timing_met (setup slack -0.4 ns)"


class _Runner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "ok", "", 0.0)


@pytest.fixture
def rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off")
    yield gr.new_runtime(cfg, lambda *a, **k: None, runner=_Runner())
    shutil.rmtree(runs, ignore_errors=True)


def entry(n, visit, fails=(), **kw):
    return {"n": n, "stage": MACHINE[n].name, "passed": not fails, "visit": visit, **({"fails": list(fails)} if fails else {}), **kw}


def walk(rt, steps):
    """Advance after each (stage, fails); returns the last update and the state. The visit number is counted as ``node_work`` counts it."""
    state = {"run_id": rt.run_id, "visits": {}, "history": [], "routes": []}
    out = {}
    for n, fails in steps:
        visits = {**state["visits"], str(n): state["visits"].get(str(n), 0) + 1}
        state.update(stage=n, visits=visits, fails=list(fails), history=[*state["history"], entry(n, visits[str(n)], fails)])
        out = gr._advance_core(rt, n, state)
        state.update({k: v for k, v in out.items() if k in ("visits", "routes", "stop")})
    return out, state


def test_the_kinds_the_tests_rely_on():
    assert FK.of_visit([OURS])["kind"] == "our_flow" and not FK.of_visit([OURS])["also"]
    assert FK.of_visit([MACHINE_FAULT])["kind"] == "tool_infrastructure"


@pytest.mark.parametrize("line,charged", [(OURS, 0), (MACHINE_FAULT, 0), (DESIGN, 1)])
def test_a_fault_of_ours_costs_no_visit_and_a_design_fault_does(rt, line, charged):
    out, state = walk(rt, [(2, [line])])
    assert state["visits"].get("2", 0) == charged and "stop" not in out
    assert history.view(state)[-1]["cost"]["charged"] is bool(charged)


def test_the_switch_charges_every_visit_again(rt, monkeypatch):
    monkeypatch.setenv("FDA_VISIT_COST", "0")
    _, state = walk(rt, [(2, [OURS])])
    assert state["visits"]["2"] == 1


def test_a_mixed_visit_is_charged(rt):
    _, state = walk(rt, [(2, [OURS, DESIGN])])
    assert state["visits"]["2"] == 1


def test_the_third_uncharged_visit_in_a_row_stops_the_run_although_its_number_repeats(rt):
    """The planted repeat: every one of the three entries says visit 1."""
    out, state = walk(rt, [(2, [OURS])] * 3)
    assert [h["visit"] for h in state["history"]] == [1, 1, 1]
    assert out["stop"].startswith("harness fault: 3 visits of stage 2") and out["stop_detail"]["kind"] == "uncharged_limit"
    assert FK.of_run({"stop": out["stop"], "stop_detail": out["stop_detail"]}, history=history.view(state))["kind"] == "our_flow"


def test_twin_two_uncharged_a_charged_one_then_two_more_do_not_stop(rt):
    out, state = walk(rt, [(2, [OURS]), (2, [OURS]), (2, [DESIGN]), (2, [OURS]), (2, [OURS])])
    assert "stop" not in out and state["visits"]["2"] == 1


def test_the_count_goes_on_across_a_route_back(rt):
    """Stage 3's numbers start again after the route to stage 1 and back; its uncharged visits in a row are still three."""
    out, _ = walk(rt, [(3, [OURS]), (3, [OURS]), (1, [DESIGN]), (3, [OURS])])
    assert out["stop"].startswith("harness fault: 3 visits of stage 3")


def test_twin_a_charged_visit_of_the_stage_between_breaks_the_run_of_two(rt):
    out, _ = walk(rt, [(3, [OURS]), (3, [OURS]), (1, [DESIGN]), (3, [DESIGN]), (3, [OURS])])
    assert "stop" not in out


GAP = "gates: inconclusive: did not pass (pending)"


def test_missing_evidence_is_charged_once_and_the_same_gap_again_stops_safely(rt):
    assert FK.line_kind(GAP, [GAP])[0] == "missing_evidence"
    out, state = walk(rt, [(2, [GAP])])
    assert "stop" not in out and state["visits"]["2"] == 1
    out, state = walk(rt, [(2, [GAP]), (2, [GAP])])
    assert out["stop"].startswith("missing evidence:") and out["stop_detail"]["reason"]["kind"] == "safe_stop"


def test_twin_a_gap_that_the_next_visit_supplied_does_not_stop(rt):
    out, _ = walk(rt, [(2, [GAP]), (2, [DESIGN]), (2, [GAP])])
    assert "stop" not in out


# -- "did not run" ---------------------------------------------------------------------------------------------------------------------

NOT_RUN = "rtl: did not run (the report has no rtl stage)"


def _gates(*results):
    calls = []

    def gate(state):
        calls.append(1)
        return dict(results[min(len(calls), len(results)) - 1])
    return gate, calls


def test_a_gate_that_only_did_not_run_is_evaluated_once_more():
    gate, calls = _gates({"fails": [NOT_RUN], "evidence": {}}, {"fails": [], "evidence": {}})
    out = visit_cost.gate_again(gate, {}, gate({}))
    assert len(calls) == 2 and out["fails"] == [] and out["evidence"]["gate_rerun"]["first"] == [NOT_RUN]


def test_twin_an_earlier_failed_step_is_the_reason_and_nothing_is_rerun():
    gate, calls = _gates({"fails": [NOT_RUN], "evidence": {"lint": {"ok": False}}})
    visit_cost.gate_again(gate, {}, gate({}))
    assert len(calls) == 1


# -- the bench passes a parameter the top does not have --------------------------------------------------------------------------------

VERILATOR = "%Error: Parameters from the command line were not found in the design: TICK_CYCLES LINE_CHARS\n%Error: Exiting due to 1 error(s)"
ICARUS = ":0: error: parameter `TICK_CYCLES` not found in `top`.\n"


@pytest.mark.parametrize("text", [VERILATOR, ICARUS])
def test_the_benchs_unknown_parameter_is_read_from_both_simulators(tmp_path, text):
    (tmp_path / "spec.md").write_text("One parameter, TICK_MS.\n")
    assert "TICK_CYCLES" in bench_params.bench_parameter_error(text, tmp_path)


def test_twin_a_parameter_the_request_asked_for_is_not_the_benchs_fault(tmp_path):
    (tmp_path / "spec.md").write_text("The top has the parameters TICK_CYCLES and LINE_CHARS.\n")
    assert bench_params.bench_parameter_error(VERILATOR, tmp_path) == []


def ev(sim):
    return {"lint": {"ok": True}, "contract": {"ok": True}, "simulate": sim, "verif": {"reached": "V3"}}


def test_a_parameter_the_top_lacks_goes_to_the_bench_writer_not_to_firmware():
    sim = {"ok": False, "kind": "bench_build", "no_parameter": ["TICK_CYCLES"], "text": VERILATOR}
    owners, _ = repair.stage2_owners(ev(sim))
    assert list(owners) == ["tests"] and "TICK_CYCLES" in owners["tests"][0]
    assert visit_cost.visit_reasons(["simulate not passing"], ev(sim))[0]["kind"] == "agent_bench"


def test_the_bench_writer_is_told_of_the_time_limit_and_the_failures():
    cut = {"limit_s": 1500.0, "reason": "cap", "failed": ["b.test_one", "b.test_two"], "test": {"name": "b.test_nine", "index": 9, "of": 10}}
    sim = {"ok": False, "cut": cut, "first_failure": {"test": "b.test_one", "message": ["AssertionError: x"]}, "text": "cut"}
    owners, _ = repair.stage2_owners(ev(sim))
    said = "\n".join(owners["tests"])
    assert "rtl" in owners and "1500 s" in said and "test_one, test_two" in said and "9 of 10" in said
    assert visit_cost.sim_reason(sim)["kind"] == "unknown"          # tests had failed: there is evidence


def test_twin_a_plain_failure_says_nothing_of_a_time_limit():
    sim = {"ok": False, "first_failure": {"test": "b.test_one", "message": ["AssertionError: x"]}, "text": "f"}
    owners, _ = repair.stage2_owners(ev(sim))
    assert list(owners) == ["rtl"] and "time limit" not in owners["rtl"][0]


def test_a_cut_with_no_failure_is_missing_evidence_for_the_bench_writer_and_a_hung_one_is_not():
    slow = {"ok": False, "cut": {"limit_s": 600.0, "reason": "cap", "failed": [], "quiet_s": 5.0}, "text": "cut"}
    assert visit_cost.sim_reason(slow)["kind"] == "missing_evidence" and list(repair.stage2_owners(ev(slow))[0]) == ["tests"]
    hung = {"ok": False, "cut": {"limit_s": 600.0, "reason": "stalled", "failed": []}, "text": "cut"}
    assert visit_cost.sim_reason(hung)["kind"] == "unknown" and "rtl" in repair.stage2_owners(ev(hung))[0]


def test_the_typed_reasons_keep_the_other_failing_lines():
    reasons = visit_cost.visit_reasons(["simulate not passing", DESIGN], ev({"ok": False, "no_parameter": ["X"]}))
    assert [r["kind"] for r in reasons] == ["agent_bench", "design"]


# -- the stop text ----------------------------------------------------------------------------------------------------------------------

def stopped(later):
    hist = [entry(2, 1, ["simulate not passing"]), *later]
    return repair.stop_diagnosis(2, 4, {"history": hist, "fails": [], "evidence": {}})


def test_the_stop_does_not_name_a_gate_that_has_since_passed():
    why, detail = stopped([entry(2, 1)])                              # the same visit number, a later place
    assert "simulate not passing" not in why and "no gate is failing now" in why and detail["gates"] == []
    assert detail["since_passed"]["fails"] == ["simulate not passing"]


def test_twin_a_gate_still_failing_is_named():
    why, _ = stopped([entry(3, 1)])                                   # stage 3 passing repairs nothing of stage 2
    assert "simulate not passing" in why


# -- known_post.xdc over a pin with several clocks ------------------------------------------------------------------------------------

def test_the_bound_takes_the_least_period_of_every_clock_on_the_pin(tmp_path):
    from agent.tests import test_242_clock_groups as T
    xs = [{"from": "a", "to": "b", "signal": "d", "primitive": "xpm_cdc_single"}, {"from": "b", "to": "a", "signal": "bus", "primitive": "xpm_cdc_handshake"}]
    top = T.TOP + "\nmodule m2 (input logic clk_a, input logic clk_b);\n  xpm_cdc_handshake u_h (.src_clk(clk_b), .dest_clk(clk_a));\nendmodule\n"
    ctx, xdc = T.design(tmp_path, {**T.REL, "crossings": xs}, top=top)
    line = T.KC.clock_group_plan(ctx, xdc)["written"][0]["line"]
    assert line.count("[get_property -min PERIOD ") == 4 and "get_property PERIOD" not in line


# -- the wiring: the gate node's reasons reach the history entry ----------------------------------------------------------------------

def test_the_gates_typed_reasons_are_put_on_the_history_entry_and_cost_read_from_them(rt):
    """A line the rules would read as unknown is sorted by the reason set where it happened."""
    crash = visit_cost.visit_reasons(["simulate not passing"], ev({"ok": False, "text": "Segmentation fault", "first_failure": None}))
    state = {"run_id": rt.run_id, "stage": 2, "visits": {"2": 1}, "routes": [], "fails": ["simulate not passing"],
             "history": [entry(2, 1, ["simulate not passing"], reasons=crash)]}
    out = gr._advance_core(rt, 2, state)
    assert out["visits"].get("2", 0) == 0 and history.view({**state, **out})[-1]["cost"]["kind"] == "tool_infrastructure"
    assert "reasons" in gr.State.__annotations__          # an undeclared key is dropped by LangGraph


def test_the_gate_node_runs_a_step_that_did_not_run_once_more(monkeypatch):
    seen = []

    def fake(state):
        seen.append(1)
        return {"fails": [NOT_RUN] if len(seen) == 1 else [], "evidence": {}}
    monkeypatch.setattr(gr, "_node_gate", fake)
    out = gr.node_gate({"stage": 2, "history": [], "fails": []})
    assert len(seen) == 2 and out["fails"] == [] and out["reasons"] == []


def test_the_simulate_tool_says_the_bench_does_not_fit_the_top(rt):
    from agent.core import tools as T
    (rt.design / "tests").mkdir(parents=True, exist_ok=True)
    (rt.design / "rtl").mkdir(exist_ok=True)
    (rt.design / "rtl" / "top.sv").write_text("module top; endmodule\n")
    part = next(x.split(":", 1)[1].strip() for x in (T1 / "build.yaml").read_text().splitlines() if x.startswith("part:"))
    rel = rt.design.relative_to(rt.session.root)
    (rt.design / "build.yaml").write_text(f"top: top\npart: {part}\nsources: ['{rel}/rtl/*.sv']\nconstraints: ['{rel}/top.xdc']\n")
    (rt.design / "top.xdc").write_text("")
    (rt.design / "tests" / "test_top_rtl.py").write_text("def test_nothing():\n    pass\n")
    (rt.design / "spec.md").write_text("One parameter, TICK_MS.\n")
    rt.session.runner = type("R", (), {"run": lambda self, *a, **k: RunResult(1, VERILATOR, "", 0.1)})()
    res = T.simulate(rt.session, "icarus")
    assert not res["ok"] and res["no_parameter"] == ["LINE_CHARS", "TICK_CYCLES"] and res["kind"] == "bench_build", res


def test_the_ledger_knows_a_visit_by_its_place_when_its_number_repeats():
    from agent.graph import feedback as fb
    def e(sig, visit):
        return {"visit": visit, "sig": sig, "gates": ["simulate"], "roles": ["rtl"], "finding": sig}
    text = fb.ledger_text([e("a", 1), e("b", 1), e("c", 2)])          # the first was not charged
    assert "visit 1 (first attempt)" in text and "visit 2 (repair before it changed no file)" in text and text.count("first attempt") == 1


# -- what stands beside a failed simulation is dropped only when it is shown to follow from it --------------------------------------------

CRASH = {"ok": False, "text": "Segmentation fault (core dumped)", "first_failure": None}
REQ_LINE = "customer requirement REQ-07 (CUST-02): test did not pass (fail)"
V_LINE = "V0 model_present: False (need True)"
LINT_LINE = "lint not passing"


def charged(rt, sim, fails):
    reasons = visit_cost.visit_reasons(fails, ev(sim))
    state = {"run_id": rt.run_id, "stage": 2, "visits": {"2": 1}, "routes": [], "fails": fails, "history": [entry(2, 1, fails, reasons=reasons)]}
    return gr._advance_core(rt, 2, state)["visits"].get("2", 0) == 1, reasons


@pytest.mark.parametrize("beside", [REQ_LINE, V_LINE, LINT_LINE])
def test_a_crash_with_an_independent_fault_beside_it_is_charged(rt, beside):
    was, reasons = charged(rt, CRASH, ["simulate not passing", beside])
    assert was and len(reasons) == 2


def test_twin_a_crash_alone_is_not_charged(rt):
    was, reasons = charged(rt, CRASH, ["simulate not passing"])
    assert not was and [r["kind"] for r in reasons] == ["tool_infrastructure"]


def test_a_crash_after_a_test_had_failed_is_not_a_fault_of_the_tool_alone(rt):
    crash = {**CRASH, "text": "  5.00ns WARNING  cocotb.regression  b.test_one failed\nSegmentation fault"}
    assert charged(rt, crash, ["simulate not passing"])[0]


def failing_line(*names):
    return f"V2 failing_tests: [{len(names)}] " + ", ".join(f"seed1:{n}" for n in names) + " (need [])"


POINTS = "V2 assertions_bound_zero_failures: a test failed in some seed: see failing_tests [value [0] , need bound in the run; no failure]"
TWO_FAILED = {"ok": False, "first_failure": {"test": "b.test_one"}, "cut": {"reason": "cap", "failed": ["b.test_one", "b.test_two"]}, "text": "f"}


@pytest.mark.parametrize("line", [failing_line("b.test_one", "b.test_other"), "V2 failing_tests: [3] seed1:b.test_one (need [])",
                                  "V2 failing_tests: [1] bench:skip=True (need [])", "V2 planned_tests_missing: [1] seed1:b.test_two (need [])", REQ_LINE])
def test_a_line_that_is_not_shown_to_follow_stays(line):
    assert len(visit_cost.visit_reasons(["simulate not passing", line], ev(TWO_FAILED))) == 2


def test_twin_the_lines_that_cite_only_this_run_are_dropped():
    fails = ["simulate not passing", failing_line("b.test_one", "b.test_two"), POINTS]
    assert [r["place"] for r in visit_cost.visit_reasons(fails, ev(TWO_FAILED))] == ["simulate"]
    assert len(visit_cost.visit_reasons(["simulate not passing", POINTS], ev(TWO_FAILED))) == 2     # nothing to point to: it stays
