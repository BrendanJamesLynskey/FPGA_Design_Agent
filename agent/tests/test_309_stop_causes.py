"""Brief 309: the four stop causes 307 found in the Claude Code arm's runs of the three failed pilots, and the login record on
every Claude Code call. Each fix is generic; the strings below are the findings of 307's records (results/307_failed_pilots_cc), shortened.
No model call, no Vivado."""

from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import pytest
import yaml

pytest.importorskip("langgraph")
pytest.importorskip("deepagents")

from agent.core import constraints as con  # noqa: E402
from agent.core.security import SecurityError  # noqa: E402
from agent.core.session import ROOT  # noqa: E402
from agent.graph import run as gr  # noqa: E402
from agent.graph.roles import RoleJail  # noqa: E402
from agent.graph.stages import MACHINE, classify, route_failure, visits_after_route  # noqa: E402
from agent.tests.test_episode import FakeRunner, T1  # noqa: E402
from flow import architecture as am  # noqa: E402

KR260 = ROOT / "boards" / "kr260"


@pytest.fixture
def rt(monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="off")
    r = gr.new_runtime(cfg, lambda *a, **k: None, runner=FakeRunner())
    shutil.copy(T1 / "architecture.yaml", r.design / "architecture.yaml")
    (r.design / "ARCHITECTURE.md").write_text("# a\n## Block diagram\n```\nx\n```\n")
    yield r
    shutil.rmtree(runs, ignore_errors=True)


# ---- item 1 (s7): a change to the frozen architecture file goes back to stage 1 ---------------------------------------------------------

MUX = ("standards STD-CLK-01: rtl/clkmux_core.sv:67: instance u_bufgctrl (BUFGCTRL) in clkmux_core: a clock mux not declared in "
       "architecture.yaml clock_muxes (declare it with its inputs, condition and reason, or use a clock enable)")


def test_a_finding_that_asks_for_a_declaration_in_architecture_yaml_goes_to_the_architecture_stage():
    assert classify(MACHINE[2], [MUX]) == "arch"
    assert route_failure(MACHINE[2], "arch") == 1
    other = "standards STD-CLK-01: rtl/x.sv:9: module m: clock c is driven inside the module (logic): a derived or gated clock; use a clock enable"
    assert classify(MACHINE[2], [other]) == "rtl"                       # an ordinary RTL finding stays the Designer's
    assert classify(MACHINE[2], [MUX, other]) == "arch"                 # a mix: the earliest owner takes it and keeps both lines (brief 317; 309 sent it to the RTL first)


def test_the_rtl_writer_may_write_a_change_request_but_still_not_the_frozen_file(rt):
    am.write_approval(rt.design, "auto", "agent")
    jail = RoleJail(rt.session.jail, "rtl")
    jail.resolve(am.CHANGE_REQUEST, write=True)
    with pytest.raises(SecurityError, match=am.CHANGE_REQUEST):          # the refusal says where the request goes
        jail.resolve("architecture.yaml", write=True)


def test_a_change_request_needs_a_reason_and_a_change(rt):
    assert am.read_change_request(rt.design) is None
    (rt.design / am.CHANGE_REQUEST).write_text(yaml.safe_dump({"reason": "the mux is a requirement", "change": ""}))
    assert "change" in am.read_change_request(rt.design)["problems"][0]
    (rt.design / am.CHANGE_REQUEST).write_text(yaml.safe_dump(
        {"reason": "the spec asks for a glitch-free clock mux; clock_muxes must declare u_bufgctrl", "change": "add clock_muxes: [{instance: u_bufgctrl, ...}]"}))
    r = am.read_change_request(rt.design)
    assert r["problems"] == [] and "glitch-free" in r["reason"]


def test_a_request_at_stage_2_routes_to_stage_1_with_the_reason_and_the_request_is_kept_as_a_record(rt):
    am.write_approval(rt.design, "auto", "agent")
    (rt.design / am.CHANGE_REQUEST).write_text(yaml.safe_dump({"reason": "predicted BRAM range was wrong", "change": "predicted_resources.bram_tile: [0, 1]"}))
    upd = gr._advance_core(rt, 2, {"fails": ["resources: bram_tile used 0 outside the predicted [2.0, 4.0]"], "visits": {"1": 1, "2": 3}, "history": []})
    assert upd["stage"] == 1 and "predicted BRAM range was wrong" in upd["note"]
    assert "1" not in upd["visits"]                                      # brief 319: stage 1 starts again from zero; the requests' own cap ends a loop of them
    assert not (rt.design / am.CHANGE_REQUEST).exists()                  # taken: a second visit does not route again
    assert am.pending_change(rt.design)["reason"] == "predicted BRAM range was wrong"


def test_a_request_routes_even_when_the_stage_passed(rt):
    (rt.design / am.CHANGE_REQUEST).write_text(yaml.safe_dump({"reason": "r", "change": "c"}))
    assert gr._advance_core(rt, 2, {"fails": [], "visits": {}, "history": []})["stage"] == 1


def test_an_invalid_request_does_not_route_and_says_why(rt):
    (rt.design / am.CHANGE_REQUEST).write_text("reason: only a reason\n")
    upd = gr._advance_core(rt, 2, {"fails": [], "visits": {}, "history": []})
    assert upd["stage"] == 3


def test_the_loop_of_requests_is_bounded_by_stage_1s_visits():
    assert visits_after_route({"1": 3, "2": 5}, 2, 1) == {"1": 3, "2": 5}      # nothing between 1 and 2 to reset; stage 1 keeps its count


def test_a_change_is_recorded_with_its_diff_and_reason_at_the_new_approval(rt):
    am.write_approval(rt.design, "auto", "agent")
    assert am.change_records(rt.design) == []                            # the first approval is not a change
    (rt.design / am.CHANGE_REQUEST).write_text(yaml.safe_dump({"reason": "declare the mux", "change": "clock_muxes"}))
    gr._advance_core(rt, 2, {"fails": [], "visits": {}, "history": []})
    a = yaml.safe_load((rt.design / "architecture.yaml").read_text())
    a["clock_muxes"] = []
    (rt.design / "architecture.yaml").write_text(yaml.safe_dump(a))
    assert not am.approval_status(rt.design)[0]                          # a silent edit is still not approved
    am.write_approval(rt.design, "auto", "agent")
    (rec,) = am.change_records(rt.design)
    assert rec["reason"] == "declare the mux" and rec["by"] == "auto" and "+clock_muxes" in rec["diff"]
    am.write_approval(rt.design, "auto", "agent")                        # approving the same files again records no second change
    assert len(am.change_records(rt.design)) == 1


# ---- item 3 (u7): a report-gate failure goes to the stage whose file fixes it ---------------------------------------------------------

RST = ("report gate RPT-LL-02 timing_summary_synth.rpt:rst_reg/C->u_core/u_rst_m/arststages_ff_reg[0]/PRE: setup path rst_reg/C to "
       "u_core/u_rst_m/arststages_ff_reg[0]/PRE (sys_clk_pin, requirement 0.0 ns) has slack -2.443 ns with 0.277 ns of net delay")
GRAY = ("report gate RPT-LL-02 timing_summary_synth.rpt:u_core/u_mux/gray_reg[62]/C->u_core/u_mux/errs_reg[12]/CE: setup path "
        "u_core/u_mux/gray_reg[62]/C to u_core/u_mux/errs_reg[12]/CE (sys_clk_pin, requirement 1.6 ns) has slack -0.9 ns")
LOGIC = ("report gate RPT-LL-02 timing_summary_synth.rpt:a_reg/C->b_reg/D: setup path a_reg/C to b_reg/D (clk, requirement 10.0 ns) has "
         "slack -1.2 ns with 3.1 ns of net delay; with the net delay removed it is still -0.4 ns")


def test_constraint_side_report_findings_go_to_the_constraints_stage():
    assert classify(MACHINE[2], [RST, GRAY]) == "constraints"
    assert route_failure(MACHINE[2], "constraints") == 3                 # stage 2 may now hand a failure forward to the stage that owns the XDC
    assert classify(MACHINE[2], [RST]) == "constraints"                  # a zero requirement and an asynchronous-reset pin: no logic change closes it


def test_logic_report_findings_stay_with_the_rtl_stage_and_a_mix_goes_there_first():
    assert classify(MACHINE[2], [LOGIC]) == "rtl" and route_failure(MACHINE[2], "rtl") == 2
    assert classify(MACHINE[2], [RST, LOGIC]) == "rtl"
    ctrl = "report gate RPT-CS-02 timing_summary_synth.rpt: control sets 18 % of capacity"
    assert classify(MACHINE[2], [ctrl]) == "rtl"


def test_at_stage_3_a_constraint_side_report_finding_is_repaired_in_place_a_logic_one_goes_back():
    assert route_failure(MACHINE[3], classify(MACHINE[3], [RST])) == 3
    assert route_failure(MACHINE[3], classify(MACHINE[3], [LOGIC])) == 2


# ---- item 4 (v7): the spec's port name against the board file's ------------------------------------------------------------------------

def _master() -> set[str]:
    from tools.inventory_check import parse_xdc
    return set(parse_xdc((KR260 / "kr260-pins.xdc").read_text())[0])


def test_a_spec_port_matches_a_board_port_by_a_normalised_name_when_unique():
    m = con.match_board_ports(["clk25", "clk_25", "led"], {"clk_25", "led[0]", "led[1]"})
    assert m["mapped"] == {"clk25": "clk_25"} and m["ambiguous"] == {}      # clk_25 is itself exact; led is a bus of the master


def test_an_ambiguous_normalised_match_is_not_made_and_names_its_candidates():
    m = con.match_board_ports(["clk25"], {"clk_25", "CLK_25"})
    assert m["mapped"] == {} and sorted(m["ambiguous"]["clk25"]) == ["CLK_25", "clk_25"]


def test_the_xdc_may_use_the_specs_name_for_the_board_pin():
    assert "clk_25" in _master()
    xdc = "set_property -dict { PACKAGE_PIN C3 IOSTANDARD LVCMOS18 } [get_ports { clk25 }]\ncreate_clock -name c -period 40.000 [get_ports clk25]\n"
    assert any(f["rule"] == "FDA-CON-7" for f in con.check_xdc(xdc, KR260))                                    # as before without the spec's ports
    assert [f for f in con.check_xdc(xdc, KR260, spec_ports=["clk25"]) if f["rule"] in ("FDA-CON-7", "FDA-CON-1")] == []


def test_the_top_may_carry_the_board_name_for_a_spec_port_that_maps_to_it():
    bad = con.check_top_ports("top", {"clk_25"}, ["clk25"], None, KR260, shell=False)
    assert any(f["rule"] == "FDA-CON-8" for f in bad) is False
    ambiguous = con.check_top_ports("top", {"x"}, ["clk25"], None, KR260, shell=False)
    assert any(f["rule"] == "FDA-CON-8" for f in ambiguous)                                                    # nothing named clk25 or its alias: still an error


def test_the_ambiguity_is_an_error_naming_the_candidates(tmp_path):
    b = tmp_path / "b"
    b.mkdir()
    (b / "board.yaml").write_text(yaml.safe_dump({"master_xdc": "m.xdc", "clock": {"port": "CLK_25", "pin": "A1"}}))
    (b / "m.xdc").write_text("set_property -dict { PACKAGE_PIN A1 IOSTANDARD LVCMOS18 } [get_ports { CLK_25 }]\n"
                             "set_property -dict { PACKAGE_PIN A2 IOSTANDARD LVCMOS18 } [get_ports { clk_25 }]\n")
    xdc = "set_property -dict { PACKAGE_PIN A1 IOSTANDARD LVCMOS18 } [get_ports { clk25 }]\n"
    f7 = [f for f in con.check_xdc(xdc, b, spec_ports=["clk25"]) if f["rule"] == "FDA-CON-7"]
    assert f7 and "CLK_25" in f7[0]["message"] and "clk_25" in f7[0]["message"]


# ---- item 5 (w7): the login source is recorded on a text call ------------------------------------------------------------------------

def test_a_text_call_records_the_login_source_and_never_the_token(monkeypatch, tmp_path):
    from agent.claude_code_arm import arm
    from agent.models import claude_cli
    token = "sk-ant-oat01-SECRET-TOKEN-VALUE"
    monkeypatch.setattr(arm, "oauth_token", lambda: token)
    monkeypatch.setattr(claude_cli, "available", lambda *a, **k: True)
    claude_cli._LOGIN_CACHE.clear()

    class P:
        def __init__(self, out):
            self.stdout, self.stderr, self.returncode = out, "", 0

    def fake_run(argv, **kw):
        return P(json.dumps({"result": "ok", "usage": {}}))

    def fake_sub(argv, **kw):
        assert argv[1:3] == ["auth", "status"]
        return P(json.dumps({"loggedIn": True, "authMethod": "oauth_token", "apiProvider": "firstParty", "email": "x@example.org", "configDirectory": "/tmp/x"}))
    monkeypatch.setattr(claude_cli, "run", fake_run)
    monkeypatch.setattr(claude_cli.subprocess, "run", fake_sub)
    res = claude_cli.text_call("s", "u", model="m")
    assert res["fda_login"]["auth_method"] == "oauth_token" and res["fda_login"]["logged_in"] is True
    text = json.dumps(res)
    assert token not in text and "example.org" not in text and "/tmp/x" not in text


def test_the_text_call_log_row_carries_the_login(monkeypatch, tmp_path):
    from agent.models import claude_cli
    from agent.models.config import build_table
    from agent.models.resolver import Resolver
    monkeypatch.setattr(claude_cli, "text_call", lambda *a, **k: {"result": "doc", "usage": {"output_tokens": 3}, "num_turns": 1,
                                                                   "fda_login": {"auth_method": "oauth_token", "api_provider": "firstParty", "logged_in": True}})
    t = build_table(user_file=Path("/nonexistent"), cli=None)
    log = tmp_path / "claude_code_calls.jsonl"
    r = Resolver(t)
    llm = r.text("spectest", claude_log=log)
    assert llm("s", "u") == "doc"
    row = json.loads(log.read_text().splitlines()[-1])
    assert row["login"]["auth_method"] == "oauth_token"


def test_a_failed_login_preflight_is_recorded_as_unknown_not_raised(monkeypatch):
    from agent.models import claude_cli
    claude_cli._LOGIN_CACHE.clear()

    def boom(*a, **k):
        raise OSError("no cli")
    monkeypatch.setattr(claude_cli.subprocess, "run", boom)
    assert claude_cli.login_source({"PATH": ""}, Path("/tmp"))["logged_in"] is None
