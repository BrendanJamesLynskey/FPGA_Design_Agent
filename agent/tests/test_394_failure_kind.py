"""Brief 394: the failure kind of a run. Each line rule has a planted line it catches and a clean twin it leaves unknown."""
import json
import sys
from pathlib import Path

import pytest

from flow import failure_kind as FK

ROOT = Path(__file__).resolve().parents[2]
XDC_CMD = ('post_synth:post_synth_exceptions_clean (EXC-XDC-MSG known_post.xdc:14 set_max_delay -datapath_only -from [get_clocks a] '
           '-to [get_clocks b] [expr {min([get_property PERIOD x])}])')
XDC_PATH = ('post_synth:post_synth_exceptions_clean (EXC-IGNORED known_post.xdc:6 set_false_path -to [get_ports {led[*]}] Position=9 '
            'Status=Non-existent path)')
PLANTED = [
    # (rule, kind, planted line, clean twin: the same shape without the fault the rule reads)
    ("flow_xdc_command", "our_flow", XDC_CMD, XDC_CMD.replace("known_post.xdc", "design.xdc")),
    ("flow_xdc_no_path", "our_flow", XDC_PATH, XDC_PATH.replace("[get_ports {led[*]}]", "[get_pins u/q_reg/D]")),
    ("tool_crash", "tool_infrastructure", "bitstream: Abnormal program termination (11)", "bitstream: placement failed"),
    ("no_usable_output", "tool_infrastructure", "post_synth: did not run (its gates record is unreadable: bad JSON)", "post_synth: did not run (no gates record)"),
    ("inconclusive", "missing_evidence", "customer requirement CUST-13 (REQ-36): formal did not pass (pending)",
     "customer requirement CUST-13 (REQ-36): formal did not pass (fail)"),
    ("model_contract", "agent_bench", "model contract: step() returned None", "the model and the contract agree"),
    ("bench_cannot_fail", "agent_bench", "bench cannot fail: no test of tests/test_x.py can fail, whatever the design does",
     "the bench can fail"),
    ("omission", "design", "omission: CUST-31 names the port led, which the elaborated design does not have",
     "omission: CUST-17 names the register STATUS at offset 0x04; spec.yaml registers.map has no such register"),
    ("bench_lacks_test", "agent_bench", "V2 constrained_random_test_ran: no passing test with 'random' in its name",
     "V2 assertions_bound_zero_failures: a test failed in some seed"),
    ("tool_judged_design", "design", "post_synth:cdc_no_critical", "post_synth:post_synth_exceptions_clean"),
    ("resources", "design", "resources: lut 900 (above 500)", "resource estimate missing"),
    ("report_gate", "design", "report gate RPT-LL-02 timing.rpt: 14 logic levels", "report gate: skipped"),
]


def test_every_line_rule_is_planted():
    assert [r for r, _, _ in FK._LINE_RULES] == [p[0] for p in PLANTED]


@pytest.mark.parametrize("rule,kind,planted,clean", PLANTED, ids=[p[0] for p in PLANTED])
def test_line_rule(rule, kind, planted, clean):
    assert FK.line_kind(planted) == (kind, rule)
    assert FK.line_kind(clean) == ("unknown", "no_rule")


def test_a_missing_random_test_among_failing_tests_is_not_called_the_bench():
    line = "V2 constrained_random_test_ran: no passing test with 'random' in its name"
    assert FK.line_kind(line, [line, "V2 failing_tests: [3] a"])[0] == "unknown"
    assert FK.line_kind(line, [line])[0] == "agent_bench"


def _visit(n, v, *fails, passed=False):
    return {"n": n, "visit": v, "passed": passed, "fails": list(fails)}


def _stop(n, stop=None, **over):
    return {"stop": stop or f"stage {n} visited more than 4 times; last failing gate: x", "stop_detail": {"kind": "visit_limit", "stage": n}, **over}


def test_flow_fault_that_used_up_the_visits_is_ours_and_the_rest_is_listed():
    f = FK.of_run(_stop(3), history=[_visit(3, 1, XDC_CMD), _visit(3, 2, XDC_CMD, "post_synth:cdc_no_critical"), _visit(3, 3, "post_synth:cdc_no_critical")])
    assert (f["kind"], f["also"]) == ("our_flow", ["design"]) and len(f["flow_faults"]) == 2


def test_a_flow_fault_in_a_run_that_passed_is_reported_apart():
    f = FK.of_run({"stop": "done", "gates_last": {"a": True}}, history=[_visit(3, 1, XDC_CMD), _visit(3, 2, passed=True)])
    assert f["kind"] is None and f["flow_faults"] == ["flow_xdc_command: stage 3 visit 1: post_synth:post_synth_exceptions_clean EXC-XDC-MSG known_post.xdc:14"]
    assert FK.of_run({"stop": "done", "gates_last": {"a": True}}, history=[_visit(3, 1, passed=True)])["flow_faults"] == []


def test_a_visit_nothing_can_read_is_unknown_and_so_is_a_mixed_one():
    assert FK.of_run(_stop(2), history=[_visit(2, 1, "simulate not passing")])["kind"] == "unknown"
    assert FK.of_run(_stop(2), history=[_visit(2, 1, "simulate not passing", "post_synth:cdc_no_critical")])["kind"] == "unknown"
    f = FK.of_run(_stop(4), history=[_visit(4, 1, "post_synth:cdc_no_critical", "customer requirement CUST-1 (REQ-1): analysis did not pass (fail)")])
    assert f["kind"] == "design"                                       # the second line only follows the first
    f = FK.of_run(_stop(4), history=[_visit(4, 1, "post_synth:cdc_no_critical", "model contract: broken")])
    assert (f["kind"], f["rule"]) == ("unknown", "mixed")


@pytest.mark.parametrize("stop,kind,rule", [
    ("harness fault: tool server", "tool_infrastructure", "harness_fault"),
    ("claude_code blocked: no token", "tool_infrastructure", "arm_blocked"),
    ("permission denied: program the board", "safe_stop", "permission"),
    ("plan complete: the architecture is written", "safe_stop", "plan_only"),
    ("requirements: still changing after 3 spec returns", "safe_stop", "requirements_wait"),
    ("board bring-up did not complete at load: no board", "safe_stop", "bench_not_ready"),
    ("budget: the run's turn budget is used up", "unknown", "no_rule"),
])
def test_stop_lines(stop, kind, rule):
    f = FK.of_run({"stop": stop}, history=[])
    assert (f["kind"], f["rule"]) == (kind, rule)


def test_conflicting_statements_are_noted_on_a_requirements_stop():
    f = FK.of_run({"stop": "requirements: the fix for RPT-LL-02 (pipeline) conflicts with REQ-08"}, history=[])
    assert (f["kind"], f["also"]) == ("safe_stop", ["instructions"])
    assert FK.of_run({"stop": "requirements: 2 unanswered question(s)"}, history=[])["also"] == []


def test_a_pause_with_a_gate_not_passing_does_not_blame_a_repaired_visit():
    s = {"stop": "paused: awaiting the owner's approval to program the board (stage 9)", "gates_last": {"configuration-and-debug": False}}
    f = FK.of_run(s, history=[_visit(3, 1, "post_synth:cdc_no_critical")])
    assert (f["kind"], f["rule"]) == ("unknown", "gate_not_passing_at_end")


def test_record_without_history_reads_stop_detail_and_keeps_no_gate_wording():
    secret = "[some private question wording] (0x02): the answer is the whole map, remove them"
    f = FK.of_run({"stop": "stage 0 visited more than 4 times", "stop_detail": {"kind": "visit_limit", "stage": 0, "last_fails": [secret]}})
    assert f["kind"] == "unknown" and "wording" not in json.dumps(f)
    f = FK.of_run({"stop": "stage 3 visited more than 4 times", "stop_detail": {"kind": "visit_limit", "stage": 3, "last_fails": [XDC_PATH[:100]], "failing_line": XDC_PATH}})
    assert f["kind"] == "our_flow"                                     # the longer copy of a truncated line is the one read


def test_switch(monkeypatch):
    s = {"stop": "harness fault: x"}
    assert FK.attach(dict(s), [])["failure"]["kind"] == "tool_infrastructure"
    monkeypatch.setenv("FDA_FAILURE_KIND", "off")
    assert FK.attach(dict(s), []) == s


def test_summary_carries_the_field():
    """The run record: summary.json is what agent.graph.run.summary returns."""
    src = (ROOT / "agent" / "graph" / "run.py").read_text()
    body = src[src.index("def summary(rt: Runtime, state: dict) -> dict:"):src.index("__getattr__ = _prompts")]
    assert "return failure_kind.attach(out, hist, rt.design)" in body


def test_round_2_relabel_as_committed():
    """The refusals the flow no longer makes, and the clock-mux run, come out as our flow (results/394_failure_kinds/round2.json)."""
    rows = {f"{r['design']}_r{r['run']}": r for r in json.loads((ROOT / "results/394_failure_kinds/round2.json").read_text())["rows"]}
    for run in ("p3_crc_engine_r1", "p3_crc_engine_r2", "p6_glitchfree_mux_r3", "t2_pdm_vu_r1", "t2_spi_master_modes_r1", "t2_vga_sprite_r1"):
        assert rows[run]["kind"] == "our_flow", run


def test_recheck_refutes_only_what_todays_check_no_longer_says():
    sys.path.insert(0, str(ROOT / "results/394_failure_kinds"))
    import relabel
    spec = {"requirements": [{"id": "REQ-1", "text": "With EN high, the count increases by one."},
                             {"id": "REQ-2", "text": "The LED is on and the flag stays low."}]}
    fails = ["requirement REQ-1 is compound ('and' joins two statements): split it", "requirement REQ-2 is compound ('and' joins two statements): split it"]
    assert relabel.refute({"stage": 0, "fails": fails}, spec, "a counter") == fails[:1]
    assert relabel.refute({"stage": 2, "fails": fails}, spec, "a counter") == []
    assert relabel.refute({"stage": 0, "fails": fails}, None, "a counter") == []


def test_a_pause_with_a_gate_not_passing_reads_that_stage_only():
    s = {"stop": "paused: awaiting the owner's approval to program the board (stage 9)", "gates_last": {"constraints": True, "implementation": False}}
    hist = [{**_visit(3, 1, XDC_CMD), "stage": "constraints"}, {**_visit(5, 1, "post_route:setup"), "stage": "implementation"}]
    assert FK.of_run(s, history=hist)["kind"] == "design"
    assert FK.of_run(s, history=hist[:1])["kind"] == "unknown"


def test_a_cut_cross_check_is_missing_evidence_and_a_mismatch_is_not():
    cut = "simulate: the verilator cross-check finished no seed within its 600 s time limit; this is a time limit and not a mismatch"
    assert FK.of_visit([cut])["kind"] == "missing_evidence"
    assert FK.of_visit(["simulate not passing"])["kind"] == "unknown"


def test_typed_reasons_are_read_and_the_wording_is_then_ignored():
    reason = {"kind": "tool_infrastructure", "message": "private wording", "place": "simulate.time_limit", "details": {}}
    f = FK.of_visit([XDC_CMD], [reason])
    assert (f["kind"], f["rule"], f["flow_faults"]) == ("tool_infrastructure", "typed", []) and "private" not in json.dumps(f)
    assert FK.of_visit([XDC_CMD], [{"place": "x"}])["kind"] == "unknown"            # a reason with no kind is unknown, not read from the line
    hist = [{**_visit(2, 1, XDC_CMD), "reasons": [reason]}]
    assert FK.of_run(_stop(2), history=hist)["kind"] == "tool_infrastructure"
    f = FK.of_run({"stop": "stage 2 visited more than 4 times", "stop_detail": {"reason": {"kind": "safe_stop", "place": "guard"}}}, history=hist)
    assert (f["kind"], f["evidence"]) == ("safe_stop", ["typed: guard"])


def test_a_false_gate_no_line_names_is_listed():
    """p3_crc_engine round 2: the visit's line names the exceptions gate only, and the run's own gates record also has the CDC gate false. Twin: run 1."""
    records = ROOT / "results/361_rate_round2/records"
    rows = {f"{r['design']}_r{r['run']}": r for r in json.loads((ROOT / "results/394_failure_kinds/round2.json").read_text())["rows"]}
    for run, want in (("p3_crc_engine_r2", ["post_synth_cdc_no_critical"]), ("p3_crc_engine_r1", [])):
        gates = json.loads((records / run / "base__gates.json").read_text())
        summary = json.loads((records / run / "summary.json").read_text())
        f = FK.of_run(summary, gates_record=gates)
        assert (f["kind"], f["unnamed_false_gates"]) == ("our_flow", want), run
        assert rows[run]["unnamed_false_gates"] == want, run


def test_the_gates_record_is_read_from_the_design_folder(tmp_path):
    (tmp_path / "build" / "base").mkdir(parents=True)
    (tmp_path / "build" / "base" / "gates.json").write_text(json.dumps({"gates": {"post_synth_cdc_no_critical": False, "post_synth_drc_clean": True}}))
    hist = [_visit(3, 1, XDC_PATH)]
    assert FK.attach(_stop(3), hist, tmp_path)["failure"]["unnamed_false_gates"] == ["post_synth_cdc_no_critical"]
    assert FK.attach(_stop(3), hist, tmp_path / "none")["failure"]["unnamed_false_gates"] == []
    assert FK.attach({"stop": "done", "gates_last": {"a": True}}, hist, tmp_path)["failure"]["unnamed_false_gates"] == []


def test_our_flow_outranks_for_a_run_and_not_for_one_visit():
    lines = [XDC_CMD, "post_synth:cdc_no_critical"]
    assert FK.of_run(_stop(3), history=[_visit(3, 1, *lines)])["kind"] == "our_flow"
    f = FK.of_visit(lines)
    assert (f["kind"], f["rule"], f["also"]) == ("unknown", "mixed", ["design", "our_flow"]) and f["flow_faults"]
    assert FK.of_visit([XDC_CMD])["kind"] == "our_flow"


def test_what_the_judge_adds_comes_out_as_unknown():
    """``--judge on`` (brief 390) adds no stop and no failing line of its own. A test of one of its findings fails the simulation gate, and the line is
    the ordinary one: the sorter cannot tell a design fault from a wrong judge test, and says unknown. A budget stop the judge's calls helped to reach
    is unknown too, and a run that passes with findings open has no failure kind."""
    from agent.graph.stages import MACHINE, exit_check
    ev = {"simulate": {"ok": False, "sim": "icarus", "judge": ["CUST-02"], "first_failure": "test_judge_CUST-02_r1"}}
    lines = [x for x in exit_check(MACHINE[2], ev)[1] if x.startswith("simulate")]
    assert lines == ["simulate not passing"]
    stop = {"stop": "stage 2: no visits left", "judge": {"findings": [{"id": "CUST-02", "status": "open"}]}}
    assert FK.of_run(stop, history=[_visit(2, 1, *lines)])["kind"] == "unknown"
    assert FK.of_run({**stop, "stop": "budget: the run's token limit"}, history=[_visit(2, 1, *lines)])["kind"] == "unknown"
    assert FK.of_run({**stop, "stop": "done", "gates_last": {"rtl-design-creation": True}}, history=[])["kind"] is None
