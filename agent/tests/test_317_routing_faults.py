"""Brief 317 (review 315 F4, F5, F6, F12; the gaps of 314): each failing line goes to the stage that owns its cause, a stop names the gate, role and line that
caused it, machine faults are counted apart from the agent's, and a later passing gate supersedes an earlier false in ``gates_last``. The strings are the
findings of the 310 records (results/310_failed_pilots_rerun), shortened as the records shorten them. No model, no Vivado."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest

from agent.claude_code_arm import arm
from agent.core.runner import ENV_KEEP, LocalRunner, RunResult
from agent.core.session import ROOT
from agent.graph import history
from agent.graph import run as gr
from agent.graph.stages import MACHINE, classify, route_failure
from agent.models import claude_cli

T1 = ROOT / "designs" / "t1_dimmer_counter"

# 310 p6 r3, stage 3 visit 2 (summary.json, stop_detail.last_failed_gate.fails)
UNCON = "post_synth:post_synth_no_unconstrained_endpoints (multiple_clock (421): u_core/u_cnt_x/src_gray_ff_reg[0]/C, u_core/u_cnt_x/src_gray_ff_reg[10]/C"
METH = "post_synth:post_synth_methodology_no_critical"
EXC = "post_synth:post_synth_exceptions_clean (EXC-IGNORED design.xdc:15 set_clock_groups -physically_exclusive -group [get_clocks sys_clk_pin]"
RPT_GRAY = ("report gate RPT-LL-02 timing_summary_synth.rpt:u_core/u_mux_dom/gray_reg[58]/C->u_core/u_mux_dom/gray_reg[61]/D: setup path "
            "u_core/u_mux_dom/gray_reg[58]/C to u_core/u_mux_dom/gray_reg[61]/D (sys_clk_")
RPT_LOGIC = ("report gate RPT-LL-02 timing_summary_synth.rpt:u_core/u_alu/acc_reg[3]/C->u_core/u_alu/acc_reg[9]/D: setup path u_core/u_alu/acc_reg[3]/C "
             "to u_core/u_alu/acc_reg[9]/D (clk) fails with no net delay, requirement 10.0 ns")
P6R3 = [UNCON, METH, EXC, RPT_GRAY]


# ---- F4: a mixed failure goes to the earliest owner, not to the RTL on one substring ---------------------------------------------------

def test_p6_r3_failure_stays_with_the_constraints_stage():
    """310 p6 r3: three constraint lines and one constraint-shaped report-gate line went to stage 2 on the substring ``report gate RPT-``."""
    assert classify(MACHINE[3], P6R3) == "constraints"
    assert route_failure(MACHINE[3], classify(MACHINE[3], P6R3)) == 3


def test_a_logic_report_line_in_a_mixed_failure_goes_to_the_rtl_and_carries_the_other_lines():
    from agent.graph.stages import route_lines
    rows = route_lines(MACHINE[3], [UNCON, RPT_LOGIC])
    assert [r["line"] for r in rows] == [UNCON, RPT_LOGIC]          # every line is kept
    assert [r["target"] for r in rows] == [3, 2]
    assert route_failure(MACHINE[3], classify(MACHINE[3], [UNCON, RPT_LOGIC])) == 2       # the earliest owner


def test_each_line_is_routed_on_its_own_at_stage_6():
    from agent.graph.stages import route_lines
    rows = route_lines(MACHINE[6], ["post_route:setup", "post_route:post_route_bus_skew_met"])
    assert [r["target"] for r in rows] == [2, 3]


def test_the_stage_2_model_words_do_not_send_a_verification_line_to_the_clarifier():
    """F4 (plausible): a line that holds both words ``model`` and ``spec`` while another line is the RTL's is routed by line, not by the joined text."""
    rows = [f"model contract: the model returns a spec-width value ({'x' * 20})", "standards STD-RST-01: rtl/a.sv:3: an asynchronous reset"]
    from agent.graph.stages import route_lines
    r = route_lines(MACHINE[2], rows)
    assert r[0]["cause"] != "spec"


@pytest.fixture
def rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off")
    r = gr.new_runtime(cfg, lambda *a, **k: None, runner=_Runner())
    yield r
    shutil.rmtree(runs, ignore_errors=True)


class _Runner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "ok", "", 0.0)


def _state(rt, n, fails, visits, **kw):
    hist = [{"n": n, "stage": MACHINE[n].name, "passed": False, "visit": visits.get(str(n), 1), "fails": fails}]
    return {"run_id": rt.run_id, "stage": n, "visits": visits, "fails": fails, "history": hist, **kw}


def test_a_route_to_a_stage_with_no_visits_left_stops_with_a_named_cause(rt):
    """310 p6 r3: stage 3 failed with a logic line first, the route went to stage 2 whose six visits were used, and the entry was refused."""
    out = gr._advance_core(rt, 3, _state(rt, 3, [UNCON, RPT_LOGIC], {"0": 2, "1": 2, "2": 6, "3": 2}))
    assert out.get("stop"), out
    assert "stage 2" in out["stop"] and "no visits left" in out["stop"] and "RPT-LL-02" in out["stop"]
    d = out["stop_detail"]
    assert d["kind"] == "route_exhausted" and d["owner_stage"] == 2 and d["from_stage"] == 3 and d["visits_used"] == 6 and d["limit"] == 6


def test_a_route_to_a_stage_with_visits_left_still_goes(rt):
    state = _state(rt, 3, [UNCON, RPT_LOGIC], {"0": 2, "1": 2, "2": 5, "3": 2})
    out = gr._advance_core(rt, 3, state)
    assert out["stage"] == 2 and "stop" not in out
    assert "history" not in out                                      # brief 395: history is appended to, not rewritten
    routed = history.view({**state, **out})[-1]
    assert routed["routed_to"]["stage"] == 2 and [r["line"] for r in routed["routed_by_line"]] == [UNCON, RPT_LOGIC]


# ---- F5: the stop names the gate, role and line that caused it ----------------------------------------------------------------------

def _stale_stage2_state(n=1):
    """310 p6 r2: the last failure was ``check_constraints failed`` at stage 1; sig, owners and the simulate evidence are left over from stage 2."""
    lastfail = {"n": 1, "stage": "board-and-device-planning", "passed": False, "visit": 4, "fails": ["check_constraints failed"],
                "routed_to": {"stage": 1, "stage_name": "board-and-device-planning"}}
    return {"sig": "rtl:sim|rtl:standards:STD-RST-01", "owners": {"rtl": ["x"]}, "repeat": 0, "fails": ["check_constraints failed"],
            "fail_gates": ["inventory"], "history": [lastfail],
            "evidence": {"simulate": {"first_failure": {"test": "test_p6_glitchfree_mux_r2_rtl", "message": ["Traceback (most recent call last)"]}}}}


def test_the_stop_of_stage_1_names_stage_1s_gate_not_a_stage_2_leftover():
    from agent.graph.repair import stop_diagnosis
    why, d = stop_diagnosis(1, 4, _stale_stage2_state())
    assert "simulate" not in why and "design standards" not in why and "rtl role" not in why and "test_p6" not in why
    assert "inventory" in why and "check_constraints failed" in why
    assert d["kind"] == "visit_limit" and d["roles"] == [] and d["last_failing_assertion"] is None
    assert d["failing_line"] == "check_constraints failed" and d["gates"] == ["inventory"]


def test_the_stop_of_a_stage_3_failure_names_the_gate_that_failed_not_report_gates():
    from agent.graph.repair import stop_diagnosis
    hist = [{"n": 3, "stage": "constraints", "passed": False, "visit": 4, "fails": P6R3}]
    st = {"sig": "rtl:report_gates", "owners": {"rtl": ["x"]}, "fails": P6R3, "fail_gates": ["constraints_post_synth", "report_gates"], "history": hist}
    why, d = stop_diagnosis(3, 4, st)
    assert "constraints_post_synth" in why and "rtl role" not in why
    assert d["failing_line"].startswith("post_synth:post_synth_no_unconstrained_endpoints")


def test_a_gate_that_did_not_run_says_why():
    """310 p4 r3: ``rtl: did not run`` six times, with no reason on the line."""
    from agent.graph.stages import exit_check
    ok, why = exit_check(MACHINE[2], {"gates_base": {"stages": {"post_synth": {"ran": True, "gates": {}}}}})
    line = [w for w in why if w.startswith("rtl: did not run")][0]
    assert "did not run" in line and "(" in line and "no rtl stage" in line


# ---- F6: machine faults are not agent failures ----------------------------------------------------------------------------------

@pytest.mark.parametrize("text,cause", [
    ("API Error: 429 rate_limit_error: Number of request tokens has exceeded your per-minute rate limit", "model_rate_limit"),
    ("Claude AI usage limit reached|1789000000", "model_usage_limit"),
    ("You've hit your usage limit. Your limit resets at 3pm.", "model_usage_limit"),
    ("API Error: 529 overloaded_error: Overloaded", "model_overloaded"),
])
def test_a_limit_or_overload_reply_is_a_model_fault_named(text, cause):
    from agent.core import model_faults
    f = model_faults.classify({"is_error": True, "subtype": "success", "result": text}, text, "", False, False)
    assert f and f["cause"] == cause


def test_other_error_replies_are_not_model_faults():
    from agent.core import model_faults
    assert model_faults.classify({"is_error": True, "subtype": "error_max_turns", "result": ""}, "", "", False, False) is None
    assert model_faults.classify({"is_error": False, "subtype": "success", "result": "the rate limit of the filter is 3"}, "the rate limit of the filter", "", False, False) is None
    assert model_faults.classify({"is_error": True, "subtype": "success", "result": "FAILED test_x: assert 429 == 3"}, "FAILED test_x: assert 429 == 3", "", False, False) is None


def test_a_call_that_hangs_with_no_model_output_is_a_timeout_fault_but_a_budget_run_out_is_not():
    from agent.core import model_faults
    assert model_faults.classify({}, "", "", True, True)["cause"] == "model_timeout"
    assert model_faults.classify({}, "", "", True, False) is None


def _stream_result(text, subtype="success", is_error=True):
    ev = [{"type": "system", "subtype": "init", "tools": [], "mcp_servers": [{"name": "fda", "status": "connected"}], "model": "claude-haiku-5-5",
           "slash_commands": [], "skills": [], "plugins": [], "agents": [], "claude_code_version": "2.1.316"},
          {"type": "assistant", "message": {"id": "m1", "model": "claude-haiku-5-5", "usage": {"input_tokens": 10, "output_tokens": 3}, "content": []}},
          {"type": "result", "subtype": subtype, "is_error": is_error, "num_turns": 1, "total_cost_usd": 0.1, "result": text}]
    return "\n".join(json.dumps(e) for e in ev)


def test_a_rate_limit_reply_stops_the_run_as_a_harness_fault_and_the_visit_is_not_counted(rt, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "fake-token")
    monkeypatch.setattr(arm.shutil, "which", lambda n: "/bin/claude")
    monkeypatch.setattr(arm.subprocess, "run", lambda argv, **kw: subprocess.CompletedProcess(argv, 0, "2.1.316 (Claude Code)\n", ""))

    def fake(argv, **kw):
        p = subprocess.CompletedProcess(argv, 1, _stream_result("API Error: 429 rate_limit_error: please log in again later"), "")
        p.aborted = None
        return p
    monkeypatch.setattr(claude_cli, "_run_watched", fake)
    rt.cfg.harness, rt.cfg.cc_model = "claude_code", "claude-haiku-5-5"
    (rt.design / "spec.yaml").write_text("name: x\n")
    rt.meter.start_stage(MACHINE[0].limits)
    rt.session.stage = MACHINE[0].name
    out = gr.node_work({"run_id": rt.run_id, "stage": 0})
    assert out["stop"].startswith("harness fault:") and "rate limit" in out["stop"]        # not "could not authenticate", although the text says "log in"
    assert out["visits"] == {}
    d = out["stop_detail"]
    assert d["kind"] == "harness_fault" and d["cause"] == "model_rate_limit" and d["visits_charged"] == 0


def test_the_local_runner_passes_the_vivado_limit_through():
    assert "FDA_VIVADO_MAX" in ENV_KEEP
    old = os.environ.get("FDA_VIVADO_MAX")
    os.environ["FDA_VIVADO_MAX"] = "2"
    try:
        r = LocalRunner().run("probe", ["sh", "-c", "echo max=$FDA_VIVADO_MAX"], ROOT, timeout=20)
    finally:
        if old is None:
            os.environ.pop("FDA_VIVADO_MAX")
        else:
            os.environ["FDA_VIVADO_MAX"] = old
    assert "max=2" in r.stdout


def test_a_low_memory_refusal_has_its_own_exit_code_and_is_waited_out_and_recorded(session, monkeypatch):
    from agent.core import dispatch, vivado_busy as VB
    text = "run_vivado: only 3100 MiB available, need 12 GiB; close something (Chrome, other builds) and retry"
    assert VB.LOW_MEMORY_EXIT == 69 and VB.refusal(69, text)["kind"] == "low_memory"
    assert VB.refusal(1, text)["kind"] == "low_memory"                  # a script that still exits 1: the message is read too
    assert VB.refusal(75, "")["kind"] == "busy"

    class R:
        def run(self, kind, argv, cwd, env=None, timeout=600):
            return RunResult(69, "", text, 0.2)
    import agent.core.tools as T
    monkeypatch.setattr(T.time, "sleep", lambda s: None, raising=False)
    monkeypatch.setenv("FDA_VIVADO_WAIT_S", "0")
    session.runner = R()
    r = dispatch(session, "build", {"until": "synth"})
    assert r["ok"] is False and r["status"] == "refused: low memory" and r["vivado_busy"] is True and r["kind"] == "low_memory"
    assert "build_stamp" not in r and "wall_s" not in r


def test_the_flow_script_refuses_for_low_memory_with_exit_69_and_puts_the_earlier_build_back(tmp_path):
    fake = tmp_path / "vivado"
    fake.write_text("#!/bin/sh\nexit 1\n")
    fake.chmod(0o755)
    design = ROOT / "designs" / "t1_dimmer_counter"
    build = design / "build"
    keep = tmp_path / "kept_build"
    if build.exists():
        shutil.move(str(build), keep)
    try:
        (build / "base").mkdir(parents=True)
        (build / "base" / "run.json").write_text(json.dumps({"exit_code": 0, "build_stamp": "0ceed3fe"}))
        env = {**os.environ, "VIVADO": str(fake), "MIN_AVAIL_GB": "100000", "FDA_VIVADO_MAX": "1", "FDA_TEST_VIVADO_RUNNING": "0"}
        r = subprocess.run([str(ROOT / "flow" / "run_vivado.sh"), str(design), "base"], cwd=ROOT, env=env, capture_output=True, text=True)
        assert r.returncode == 69, (r.returncode, r.stdout[-300:], r.stderr[-300:])
        assert "available" in r.stderr
        assert json.loads((build / "base" / "run.json").read_text())["build_stamp"] == "0ceed3fe"
    finally:
        if build.exists():
            shutil.rmtree(build)
        if keep.exists():
            shutil.move(str(keep), build)


def test_a_low_memory_wait_that_ran_out_stops_as_a_harness_fault_with_its_own_cause():
    from agent.graph.run import vivado_busy_fault_stop
    out = vivado_busy_fault_stop(3, {"3": 2}, {"what": "build", "refusals": 3, "waited_s": 1200, "kind": "low_memory", "available_mib": 3100, "need_gib": 12})
    assert out["stop"].startswith("harness fault:") and "low memory" in out["stop"]
    assert out["stop_detail"]["cause"] == "low_memory" and out["visits"] == {"3": 1}


# ---- F12: a later passing gate supersedes an earlier false ----------------------------------------------------------------------------

def _h(n, passed, fail_gates=(), gated=True):
    return {"n": n, "stage": MACHINE[n].name, "passed": passed, "gated": gated, **({} if passed else {"fail_gates": list(fail_gates), "fails": ["x"]})}


def test_a_later_passing_gate_of_the_same_kind_supersedes_the_earlier_false():
    """310 item 5: stage 2 failed only on ``report_gates`` (a constraint-type RPT-LL-02), went on to stage 3, and stage 3's own report gate passed."""
    hist = [_h(0, True), _h(1, True), _h(2, False, ["report_gates"]), _h(3, True), _h(4, True)]
    g = gr.gates_last({"history": hist})
    assert g[MACHINE[2].name] is True and g[MACHINE[3].name] is True
    assert gr.gates_superseded({"history": hist}) == {MACHINE[2].name: ["report_gates"]}


def test_a_false_is_kept_when_no_later_gate_of_its_kind_passed():
    hist = [_h(0, True), _h(2, False, ["simulate", "report_gates"]), _h(3, True)]
    assert gr.gates_last({"history": hist})[MACHINE[2].name] is False       # simulate is stage 2's only
    hist = [_h(2, False, ["report_gates"]), _h(3, False, ["report_gates"])]
    assert gr.gates_last({"history": hist}) == {MACHINE[2].name: False, MACHINE[3].name: False}
    assert gr.gates_last({"history": [_h(2, False, [])]}) == {MACHINE[2].name: False}      # an old record with no gate names is never rewritten
