"""Brief 325: the stage 2 RTL-stage record (decision A), the BUFG_GT in a labelled generate block (B), the frozen architecture.yaml (C).
The stops are 310's p4 r3 and 324's p5 r3 and p6 r3 (``rtl: did not run`` on the last visits, no build reports). No model, no Vivado: fake runners and temporary trees."""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agent.core import dispatch  # noqa: E402
from agent.core.runner import RunResult  # noqa: E402
from agent.graph import run as gr  # noqa: E402
from agent.graph.stages import MACHINE, exit_check  # noqa: E402
from flow import known_constraints as KC  # noqa: E402
from agent.tests.test_242_clock_groups import design  # noqa: E402
from agent.tests.test_319_clock_objects import XDC  # noqa: E402

RTL_LINE = "rtl: did not run (the rtl stage is in the gates record but not marked as run)"      # the line 324's p5 r3 and p6 r3 stopped on
NO_RTL = {"stages": {"rtl": {"ran": False, "gates": {}}, "post_synth": {"ran": False, "gates": {}}}}
WITH_RTL = {"stages": {"rtl": {"ran": True, "gates": {"rtl_methodology_no_critical": True}}, "post_synth": {"ran": False, "gates": {}}}}
T1 = ROOT / "designs" / "t1_dimmer_counter"


# ---- A: the harness elaborates the RTL itself ---------------------------------------------------------------------------------------------------------
class Recorder:
    """The runner of the build tool: remembers argv and the environment; answers like run_vivado.sh."""

    def __init__(self, rc=0):
        self.rc, self.calls = rc, []

    def run(self, kind, argv, cwd, env=None, timeout=600):
        self.calls.append((kind, dict(env or {})))
        return RunResult(self.rc, "build ok" if self.rc == 0 else "", "" if self.rc == 0 else "ERROR: [Synth 8-439] module 'x' not found", 0.1)


def test_the_build_tool_can_stop_after_the_rtl_elaboration(session):
    """The elaboration is a stage of the flow (``synth_design -rtl`` and ``report_methodology``); the build tool names it as a stop."""
    session.runner = Recorder()
    r = dispatch(session, "build", {"until": "rtl"})
    assert r["ok"] is True and r["until"] == "rtl", r
    assert session.runner.calls[0][1]["FDA_STOP_AFTER"] == "rtl"


def test_an_rtl_only_build_is_not_held_up_by_the_constraint_completeness_check_and_leaves_no_stamp(session, monkeypatch):
    """The elaboration needs no constraints: 324's p6 r3 never got a record because the pre-synthesis check (FDA-CON-14/15) refused every build."""
    import agent.core.tools as T
    monkeypatch.setattr(T, "complete_findings", lambda s, cfg: ([{"rule": "FDA-CON-15", "message": "clock b has no clock"}], []))
    session.runner = Recorder()
    full = dispatch(session, "build", {"until": "synth"})
    assert full.get("not_run") == "FDA-CON-14/15" and not session.runner.calls          # as before: the full build still waits for complete constraints
    r = dispatch(session, "build", {"until": "rtl"})
    assert r["ok"] is True and len(session.runner.calls) == 1
    from flow import stale_check
    assert "build:base" not in stale_check._load(session.design).get("stamps", {}), "an rtl-only build must not stamp the synthesis evidence as fresh"


def test_the_flow_scripts_know_the_rtl_stop():
    from flow import prepare
    assert "rtl" in prepare.STOP_AFTER
    tcl = (ROOT / "flow" / "build.tcl").read_text()
    assert "stop_here rtl" in tcl and tcl.index("stop_here rtl") < tcl.index("synth_design -top $top -part $part")


def test_the_line_says_why_and_which_tool_call_makes_the_record():
    """324: the line said only that the stage had not run; the agent read it as a clock problem and edited constraints for six visits."""
    ok, why = exit_check(MACHINE[2], {"gates_base": NO_RTL, "rtl_record": {"started": True, "why": "the RTL elaboration failed: ERROR: [Synth 8-439] module 'x' not found"}})
    line = [w for w in why if w.startswith("rtl: did not run")][0]
    assert "Synth 8-439" in line and 'build(until="rtl")' in line and "not a clock" in line
    ok, why = exit_check(MACHINE[2], {"gates_base": NO_RTL, "rtl_record": {"started": False, "why": "lint does not pass, so the RTL cannot be elaborated yet"}})
    line = [w for w in why if w.startswith("rtl: did not run")][0]
    assert "lint does not pass" in line and 'build(until="rtl")' in line


class FakeRt:
    def __init__(self, design: Path):
        self.design = design


def _ev(lint_ok=True, gates=NO_RTL):
    return {"lint": {"ok": lint_ok}, "simulate": {"ok": True}, "gates_base": gates}


def test_a_stage_2_that_ends_without_the_record_runs_the_elaboration_itself(monkeypatch, tmp_path):
    """324 p5 r3 / p6 r3 / 310 p4 r3: lint, standards, constants and simulation passed, no methodology_rtl.rpt: the harness builds until rtl and reads the gates from that."""
    seen = []

    def fake_build(rt, until, variant="base"):
        seen.append(until)
        return {"build": {"ok": True}, "gates": WITH_RTL}
    monkeypatch.setattr(gr, "_build", fake_build)
    ev = _ev()
    gr.ensure_rtl_record(FakeRt(tmp_path), ev, False)
    assert seen == ["rtl"] and ev["gates_base"] is WITH_RTL and "rtl_record" not in ev
    ok, why = exit_check(dataclass_gates(MACHINE[2], ("stage_rtl",)), ev)
    assert ok, why


def dataclass_gates(stage, gates):
    import dataclasses
    return dataclasses.replace(stage, gates=gates)


def test_a_record_that_exists_is_not_built_again(monkeypatch, tmp_path):
    monkeypatch.setattr(gr, "_build", lambda *a, **k: pytest.fail("the elaboration ran although the record exists"))
    ev = _ev(gates=WITH_RTL)
    gr.ensure_rtl_record(FakeRt(tmp_path), ev, False)
    assert ev["gates_base"] is WITH_RTL


def test_no_elaboration_while_lint_fails_and_the_line_says_so(monkeypatch, tmp_path):
    monkeypatch.setattr(gr, "_build", lambda *a, **k: pytest.fail("elaborating RTL that does not lint"))
    ev = _ev(lint_ok=False)
    gr.ensure_rtl_record(FakeRt(tmp_path), ev, False)
    ok, why = exit_check(dataclass_gates(MACHINE[2], ("stage_rtl",)), ev)
    assert not ok and "lint does not pass" in why[0] and why[0].startswith("rtl: did not run")


def test_a_failed_elaboration_puts_its_error_on_the_line(monkeypatch, tmp_path):
    def fake_build(rt, until, variant="base"):
        rt.last_build_output = "ERROR: [Synth 8-439] module 'x' not found"
        return {"build": {"ok": False}, "gates": NO_RTL}
    monkeypatch.setattr(gr, "_build", fake_build)
    rt = FakeRt(tmp_path)
    ev = _ev()
    gr.ensure_rtl_record(rt, ev, False)
    ok, why = exit_check(dataclass_gates(MACHINE[2], ("stage_rtl",)), ev)
    assert not ok and "Synth 8-439" in why[0] and why[0].startswith("rtl: did not run")


def test_the_services_that_never_build_do_not_elaborate(monkeypatch, tmp_path):
    monkeypatch.setattr(gr, "_build", lambda *a, **k: pytest.fail("a build in a no-build run"))
    ev = _ev()
    gr.ensure_rtl_record(FakeRt(tmp_path), ev, True)
    assert ev["gates_base"] is NO_RTL


def test_a_refused_elaboration_is_a_busy_fault_that_names_it_and_gives_the_visit_back(monkeypatch, tmp_path):
    """As 314 for any build: a refusal that outlasts the wait is no gate result and no visit; the text says it was the RTL elaboration."""
    def busy(rt, until, variant="base"):
        raise gr.VivadoBusy("refused", {"what": "RTL elaboration (build until rtl)", "refusals": 3, "waited_s": 90})
    monkeypatch.setattr(gr, "_build", busy)
    with pytest.raises(gr.VivadoBusy):
        gr.ensure_rtl_record(FakeRt(tmp_path), _ev(), False)
    out = gr.vivado_busy_fault_stop(2, {"2": 3}, {"what": "RTL elaboration (build until rtl)", "refusals": 3, "waited_s": 90})
    assert out["visits"] == {"2": 2} and "RTL elaboration (build until rtl)" in out["stop"]


def test_the_build_tool_names_the_elaboration_when_vivado_is_busy(session, monkeypatch):
    monkeypatch.setenv("FDA_VIVADO_WAIT_S", "0")

    class Busy:
        def run(self, kind, argv, cwd, env=None, timeout=600):
            return RunResult(75, "", "run_vivado: 1 Vivado job(s) running (PIDs 3925564), limit FDA_VIVADO_MAX=1 on this PC", 0.1)
    session.runner = Busy()
    r = dispatch(session, "build", {"until": "rtl"})
    assert r.get("vivado_busy") is True and "RTL elaboration" in r["output"]


# ---- B: a BUFG_GT in a labelled generate block --------------------------------------------------------------------------------------------------------
GEN_RD = """
module top (input logic clk, input logic gt_p, input logic gt_n, input logic d, output logic q);
    logic gt_ref, clk_rd;
    generate
        if (1) begin : u_clk_rd_buf
            IBUFDS_GTE4 u_ibuf (.I(gt_p), .IB(gt_n), .O(gt_ref));
            BUFG_GT u_bufg_gt (.I(gt_ref), .O(clk_rd));
        end
    endgenerate
    always_ff @(posedge clk_rd) q <= d;
endmodule
"""


def _rd_arch(pin):
    return {"clock_domains": [{"name": "clk", "clock": "clk"}, {"name": "clk_rd", "clock": "clk_rd", "clock_pin": pin}]}


@pytest.mark.parametrize("pin", ["u_clk_rd_buf/u_bufg_gt/O", "u_clk_rd_buf.u_bufg_gt/O", "u_bufg_gt/O"])
def test_fda_con_19_accepts_the_generate_label_with_a_slash_or_a_dot(tmp_path, pin):
    """324 p5 r3: ``u_clk_rd_buf/u_bufg_gt/O`` was refused ("no instance u_clk_rd_buf/u_bufg_gt in the RTL") although the instance is there under Vivado's name
    ``u_clk_rd_buf.u_bufg_gt``; the agent then wrapped the buffers in a module, which STD-CLK-01 refuses."""
    ctx, xdc = design(tmp_path, _rd_arch(pin), xdc=XDC, top=GEN_RD)
    assert KC.clock_object_findings(ctx) == []


def test_the_object_written_for_a_slash_spelled_generate_pin_is_vivados_name(tmp_path):
    ctx, xdc = design(tmp_path, _rd_arch("u_clk_rd_buf/u_bufg_gt/O"), xdc=XDC, top=GEN_RD)
    dom = _rd_arch("x")["clock_domains"][1]
    obj, why = KC._pin_object(ctx, "u_clk_rd_buf/u_bufg_gt/O")
    assert why == "" and obj == "[get_clocks -of_objects [get_pins {u_clk_rd_buf.u_bufg_gt/O}]]", (obj, why)


def test_a_wrong_path_says_which_paths_exist(tmp_path):
    ctx, xdc = design(tmp_path, _rd_arch("u_wrong/u_bufg_gt/O"), xdc=XDC, top=GEN_RD)
    msg = KC.clock_object_findings(ctx)[0]["message"]
    assert "u_clk_rd_buf.u_bufg_gt" in msg


MUX_GEN = """
module top (input logic clk, input logic clk_b, input logic sel, input logic d, output logic q);
    logic clk_mux;
    generate
        for (genvar i = 0; i < 1; i++) begin : g_mux
            BUFGCTRL u_mux (.I0(clk), .I1(clk_b), .S0(~sel), .S1(sel), .O(clk_mux));
        end
    endgenerate
    always_ff @(posedge clk_mux) q <= d;
endmodule
"""
MUX_ARCH = {"clock_domains": [{"name": "clk", "clock": "clk"}, {"name": "clk_b", "clock": "clk_b"}, {"name": "clk_mux", "clock": "clk_mux"}]}


def _std(tmp_path, rtl, arch):
    from flow import standards_check as sc
    d = tmp_path / "d"
    (d / "rtl").mkdir(parents=True)
    (d / "rtl" / "top.sv").write_text(rtl)
    (d / "build.yaml").write_text(yaml.safe_dump({"top": "top", "part": "xck26-sfvc784-2LV-c", "sources": ["rtl/*.sv"], "constraints": []}))
    (d / "architecture.yaml").write_text(yaml.safe_dump(arch))
    return {r["id"]: r for r in sc.evaluate(d, tmp_path, stages=("rtl",))["rules"]}


@pytest.mark.parametrize("instance", ["u_mux", "g_mux[0].u_mux", "g_mux.u_mux", "top/g_mux[0].u_mux"])
def test_std_clk_01_accepts_a_declared_mux_under_every_spelling_fda_con_19_accepts(tmp_path, instance):
    """324 p6 r3: the agent renamed the declared instance to clear STD-CLK-01; 322 had made the generate path (``g_mux[0].u_mux``) the form the flow writes."""
    decl = {"instance": instance, "primitive": "BUFGCTRL", "inputs": ["clk", "clk_b"], "output": "clk_mux", "condition": "tolerant", "reason": "a switch between two clocks"}
    res = _std(tmp_path, MUX_GEN, {**MUX_ARCH, "clock_muxes": [decl]})
    assert res["STD-CLK-01"]["status"] == "pass", res["STD-CLK-01"]["findings"]


def test_std_clk_01_still_refuses_an_undeclared_mux_in_a_generate_block(tmp_path):
    res = _std(tmp_path, MUX_GEN, MUX_ARCH)
    assert res["STD-CLK-01"]["status"] == "fail"


def test_std_clk_01_accepts_a_bufg_gt_in_a_labelled_generate_block_and_refuses_it_in_a_wrapper_module(tmp_path):
    """The same buffers in the top inside the generate block pass; the wrapper module the agent tried (clock driven by a sub-module output) is still refused."""
    res = _std(tmp_path / "a", GEN_RD, {"clock_domains": [{"name": "clk_rd", "clock": "clk_rd"}]})
    assert res["STD-CLK-01"]["status"] == "pass", res["STD-CLK-01"]["findings"]
    wrapped = """
module clk_rd_buf (input logic gt_p, input logic gt_n, output logic clk_rd);
    logic gt_ref;
    IBUFDS_GTE4 u_ibuf (.I(gt_p), .IB(gt_n), .O(gt_ref));
    BUFG_GT u_bufg_gt (.I(gt_ref), .O(clk_rd));
endmodule
module top (input logic gt_p, input logic gt_n, input logic d, output logic q);
    logic clk_rd;
    clk_rd_buf u_clk_rd_buf (.gt_p(gt_p), .gt_n(gt_n), .clk_rd(clk_rd));
    always_ff @(posedge clk_rd) q <= d;
endmodule
"""
    res = _std(tmp_path / "b", wrapped, {"clock_domains": [{"name": "clk_rd", "clock": "clk_rd"}]})
    assert res["STD-CLK-01"]["status"] == "fail"


# ---- C: the frozen architecture.yaml ------------------------------------------------------------------------------------------------------------------
def _frozen(tmp_path):
    from agent.core import Session
    d = tmp_path / "designs" / "x"
    (d / "build" / "approvals").mkdir(parents=True)
    (d / "spec.yaml").write_text("name: x\n")
    (d / "architecture.yaml").write_text("clock_muxes:\n  - {instance: u_mux}\n")
    (d / "build" / "approvals" / "architecture.json").write_text('{"decision": "approve"}')
    return Session(design=d, root=tmp_path, stage="rtl-design-creation"), d


@pytest.mark.parametrize("stage", ["rtl-design-creation", "constraints", "synthesis"])
@pytest.mark.parametrize("path", ["architecture.yaml", "./architecture.yaml", "rtl/../architecture.yaml", "ARCHITECTURE.md"])
def test_a_role_after_stage_1_may_not_edit_the_approved_architecture_and_is_told_the_change_request_path(tmp_path, stage, path):
    """324 p6 r3: the ``clock_muxes`` instance was renamed after the approval, with no change request. 324's call table puts the edit at a stage 1 visit (call 009, a route
    back), but nothing may rely on that: a write by the rtl role at any later stage is refused by the jail, and the refusal names ARCH_CHANGE_REQUEST.yaml."""
    from agent.graph.roles import role_session
    s, d = _frozen(tmp_path)
    s.stage = stage
    before = (d / "architecture.yaml").read_text()
    r = dispatch(role_session(s, "rtl"), "write_file", {"path": path, "content": "clock_muxes:\n  - {instance: u_bufgctrl}\n"})
    assert r.get("refused") and "ARCH_CHANGE_REQUEST.yaml" in r["output"] and "frozen" in r["output"], r
    assert (d / "architecture.yaml").read_text() == before


def test_the_change_request_file_itself_is_still_writable(tmp_path):
    from agent.graph.roles import role_session
    s, d = _frozen(tmp_path)
    r = dispatch(role_session(s, "rtl"), "write_file", {"path": "ARCH_CHANGE_REQUEST.yaml", "content": "reason: x\nchange: y\n"})
    assert r.get("ok") and (d / "ARCH_CHANGE_REQUEST.yaml").is_file()


# ---- E: the Architect line --------------------------------------------------------------------------------------------------------------------------
def test_the_architect_prompt_says_how_a_wider_mux_and_a_generate_instance_are_declared():
    """The stage 1 conventions (``graph/run/conventions``) name the cascade of two-input entries (brief 323's form) and the generate-block spelling."""
    import os
    from agent.graph import run as R
    text = " ".join(R._p("graph/run/conventions").split())
    if "cascade" not in text and not os.environ.get("FDA_PROMPTS_UNPINNED"):
        pytest.skip("the prompts pin has not moved to the knowledge commit with the cascade sentence yet (brief 325, knowledge PR 131)")
    assert "cascade" in text and "two-input" in text and "generate block" in text and "dot" in text
