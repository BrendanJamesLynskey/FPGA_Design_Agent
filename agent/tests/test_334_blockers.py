"""Brief 334: the three causes that stopped p6 r5 at stage 9, and two small items. No model, no Vivado, no board.

1. The XDC allow-list (FDA-CON-6) refused ``create_generated_clock`` because its ``-source`` option matched the word ``source``; the UG949 p.174
   template for a clock-buffer mux is written with ``-source`` and was therefore unwritable. The option is allowed on that command only; ``source``
   as a command, a substitution or a variable use is still refused.
2. The run keeps a turn reserve for stage 9 (the bring-up guide and the final gates) that earlier stages cannot spend, and a run that uses
   it up stops with a line that names the turn budget.
3. ``by_rule`` on a grant counts only when the mode itself allows the action; a policy file cannot mark its own grant as by rule.
4. The Claude Code arm's tool server carries ``FDA_SLOT_PREFIX``, so a Vivado build the model starts records its slot wait.
"""
from __future__ import annotations

import types
from pathlib import Path

import pytest

from agent.core import constraints as con
from agent.core import permissions as P
from agent.core.security import SecurityError

ROOT = Path(__file__).resolve().parents[2]
XDC208 = ROOT / "results" / "208" / "xdc"


def _safety(text: str) -> list[str]:
    return [f"{x['line']}: {x['message']}" for x in con.check_xdc_safety(text)]


# ---- 1. the mux template is writable ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", ["arm_gen_phys.xdc", "arm_gen_log.xdc", "arm_gen_inclgen.xdc", "arm_src_phys.xdc"])
def test_the_recorded_208_mux_constraint_files_pass_the_safety_check(name):
    """The files of the real Vivado runs of brief 208 (xc7a35t and xck26) use ``-source``; none of them is code."""
    assert _safety((XDC208 / name).read_text()) == []


P6_TEMPLATE = """\
# the muxed clock: UG949 p.174, one generated clock per mux input, then exclusive groups over those generated clocks only
create_generated_clock -name clk_a_mux -divide_by 1 -source [get_pins u_mux/I0] [get_pins u_mux/O]
create_generated_clock -name clk_b_mux -divide_by 1 -add -master_clock [get_clocks clk_b_ref] -source [get_pins u_mux/I1] [get_pins u_mux/O]
set_clock_groups -physically_exclusive -group [get_clocks clk_a_mux] -group [get_clocks clk_b_mux]
"""


def test_the_p6_style_template_passes_the_whole_constraint_check():
    d = ROOT / "boards" / "kr260"
    assert _safety(P6_TEMPLATE) == []
    assert [x["rule"] for x in con.check_xdc(P6_TEMPLATE, d)] == []


@pytest.mark.parametrize("line", [
    "source other.tcl",
    "exec rm -rf x",
    "eval create_clock -period 10 [get_ports c]",
    "create_clock -period 10 [source x.tcl]",
    "create_clock -period 10 [get_ports c] ; source x.tcl",
    "set_false_path -source [get_clocks a]",                                   # -source is an option of create_generated_clock only here
    "set_false_path -from [get_pins $x/C]",
    "create_generated_clock -name g -source [exec ls] [get_pins u/O]",
    "create_generated_clock -name g -source $p [get_pins u/O]",
    "create_generated_clock -name g \\\n -source [get_pins u/I0] [get_pins u/O]",     # a line continuation is still refused
])
def test_every_other_refusal_stays(line):
    assert _safety(line), line


# ---- 2. the stage-9 turn reserve ---------------------------------------------------------------------------------------------------

def _meter(cap=360, reserve=30):
    from agent.graph.llm import Meter
    return Meter({"turns": cap}, final_reserve=reserve)


def test_early_stages_cannot_spend_the_reserve():
    from agent.graph.llm import BudgetExceeded
    m = _meter()
    m.start_stage({"turns": 30}, 5)
    m.run["turns"] = 359
    m.check()                                                  # one turn left before the cap
    assert m.turns_left() == 1
    m.run["turns"] = 360
    with pytest.raises(BudgetExceeded) as e:
        m.check()
    assert str(e.value).startswith("run ") and "stage 9" in str(e.value)


def test_stage_9_gets_the_whole_reserve_on_top_of_the_cap():
    from agent.graph.llm import BudgetExceeded
    m = _meter()
    m.start_stage({"turns": 45}, 9)
    m.run["turns"] = 343
    assert m.turns_left() == 45                                # the stage limit binds: 343 + 45 < 390
    m.run["turns"] = 389
    m.check()
    assert m.turns_left() == 1
    m.run["turns"] = 390
    with pytest.raises(BudgetExceeded):
        m.check()


def test_r5_numbers_would_have_reached_stage_9_with_turns_left():
    """331's p6 r5 used 343 turns before stage 9 (cap 360) and stage 9 was allowed 2, then 0 turns. With the reserve stage 9 is allowed its stage limit."""
    m = _meter()
    m.run["turns"] = 343
    m.start_stage({"turns": 45}, 8)
    assert m.turns_left() == 17                                # stage 8 may use what is left of the cap
    m.start_stage({"turns": 45}, 9)
    assert m.turns_left() == 45


def test_no_reserve_by_default_so_existing_callers_are_unchanged():
    from agent.graph.llm import Meter
    m = Meter({"turns": 100})
    m.start_stage({"turns": 45})
    m.run["turns"] = 99
    assert m.turns_left() == 1


def test_stop_line_names_the_turn_budget():
    from agent.graph.run import turn_budget_stop
    m = _meter()
    m.start_stage({"turns": 30}, 6)
    m.run["turns"] = 360
    why, detail = turn_budget_stop(m, 6)
    assert "turn budget" in why and "360" in why and "stage 9" in why and detail["kind"] == "turn_budget" and detail["reserve"] == 30
    m.start_stage({"turns": 45}, 9)
    assert turn_budget_stop(m, 9) is None                      # the reserve is still there
    m.run["turns"] = 390
    why, detail = turn_budget_stop(m, 9)
    assert "turn budget" in why and "390 of 390" in why and detail["stage"] == 9
    assert turn_budget_stop(_meter(reserve=0), 3) is None      # a meter with nothing used is never stopped


def test_the_real_run_meter_carries_the_reserve():
    from agent.graph import stages as S
    assert S.FINAL_STAGE_TURN_RESERVE == 30 and S.FINAL_STAGE == 9


# ---- 3. a by_rule grant from a policy file is still bound to the bitstream ------------------------------------------------------------

def _design(tmp_path, content=b"bitstream-A"):
    d = tmp_path / "design"
    (d / "build" / "base").mkdir(parents=True)
    (d / "build" / "base" / "top.bit").write_bytes(content)
    return d


def test_a_policy_file_grant_marked_by_rule_is_still_bound_in_a_mode_that_asks(tmp_path):
    d = _design(tmp_path)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    s = types.SimpleNamespace(stage="configuration-and-debug", permissions_run_dir=run_dir, design=d)
    pol = P.Policy("ask", {}, "test", run_dir=run_dir)
    pol.grant(P.HW_APPROVAL_ACTIONS, "permissions.yaml", by_rule=True)         # a file claims "by rule"; the mode (ask) does not allow it
    with pytest.raises(SecurityError) as e:
        P.tool_gate(s, "program", {"variant": "base"})
    assert e.value.rule in ("hw-approval-used", "hw-approval-hash")


def test_by_rule_still_unbound_when_the_mode_itself_allows(tmp_path):
    d = _design(tmp_path)
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    s = types.SimpleNamespace(stage="configuration-and-debug", permissions_run_dir=run_dir, design=d)
    pol = P.Policy("full", {}, "test", run_dir=run_dir)
    pol.grant(["program_board_sram"], "mode full", 9, "allowed without a pause", by_rule=True)
    P.tool_gate(s, "program", {"variant": "base"})


# ---- 4. slot_wait_s on a call the model starts --------------------------------------------------------------------------------------------

def test_the_tool_server_env_carries_the_slot_prefix(monkeypatch):
    from agent.claude_code_arm import arm
    monkeypatch.setenv("FDA_SLOT_PREFIX", "334")
    monkeypatch.setenv("FDA_CALL_HINTS", "/dev/null")
    rt = types.SimpleNamespace(run_dir=None, design=Path("d"), cfg=types.SimpleNamespace(board="kr260", skill_routing="off"))
    env = arm.mcp_config(rt, {"role": "rtl", "stage": "synthesis", "file_tools": [], "core_tools": []})["mcpServers"]["fda"]["env"]
    assert env["FDA_SLOT_PREFIX"] == "334" and env["FDA_CALL_HINTS"] == "/dev/null"
    monkeypatch.delenv("FDA_SLOT_PREFIX")
    env = arm.mcp_config(rt, {"role": "rtl", "stage": "synthesis", "file_tools": [], "core_tools": []})["mcpServers"]["fda"]["env"]
    assert "FDA_SLOT_PREFIX" not in env


# ---- the repair text names the template, and the template is writable -------------------------------------------------------------------------

def test_the_mux_findings_carry_the_template_and_it_is_what_the_xdc_check_accepts():
    from flow import clock_mux_check as CM
    from flow.constraint_gates import parse_clock_pairs
    fix = ROOT / "flow" / "tests" / "fixtures" / "clock_mux"
    for arm_name, code in (("a7_u_srclog", "CLKMUX-SRC-GROUPED"), ("a7_u_none", "CLKMUX-NO-GROUPS")):
        dump = CM.parse_dump((fix / arm_name / "clock_mux.tsv").read_text())
        pairs = parse_clock_pairs((fix / arm_name / "clock_interaction.rpt").read_text())
        msg = next(f["message"] for f in CM.findings(dump, pairs) if f["code"] == code)
        assert "create_generated_clock" in msg and "-physically_exclusive" in msg and "-source [get_pins g_bufgmux.u_mux/I0]" in msg and "<" not in msg, arm_name
        assert _safety("\n".join(x for x in msg[msg.index("create_generated_clock"):].split("; ") if x.startswith(("create_", "set_")))) == []      # brief 514: filled in for this mux
    # the template, filled in for a mux, is accepted by the XDC safety check, and the recorded run of it (a7_u_genphys) is not flagged
    filled = (CM.TEMPLATE.split(": ", 1)[1].replace("; ", "\n").replace("<mux>", "u_mux").replace("<a>", "clk_a").replace("<b>", "clk_b"))
    assert _safety(filled) == []
    dump = CM.parse_dump((fix / "a7_u_genphys" / "clock_mux.tsv").read_text())
    pairs = parse_clock_pairs((fix / "a7_u_genphys" / "clock_interaction.rpt").read_text())
    assert [f for f in CM.findings(dump, pairs) if f["blocking"]] == []


def test_node_work_stops_on_the_turn_budget_instead_of_visiting_a_stage_with_no_turns(tmp_path, monkeypatch):
    """The 331 stop was 'stage 9 visited more than 4 times' after four visits that were given 0 turns; now the first visit stops on the budget."""
    import shutil
    import uuid
    from agent.core.session import ROOT as AROOT
    from agent.graph import run as gr
    runs = AROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    try:
        cfg = gr.Config(spec_md=AROOT / "designs" / "t1_dimmer_counter" / "spec.md", name="t1_dimmer_counter")
        rt = gr.new_runtime(cfg, lambda *a, **k: None, runner=types.SimpleNamespace(run=lambda *a, **k: None))
        rt.meter.run["turns"] = rt.meter.run_limits["turns"]          # the cap is used; the reserve is untouched
        out = gr.node_work({"run_id": rt.run_id, "stage": 6, "visits": {}})
        assert out["stop"].startswith("budget: ") and "turn budget" in out["stop"] and out["stop_detail"]["kind"] == "turn_budget"
        assert out["visits"] == {}                                     # the refused entry is not counted
        rt.meter.start_stage({"turns": 45}, 9)
        assert gr.turn_budget_stop(rt.meter, 9) is None                 # stage 9 still has its reserve
    finally:
        shutil.rmtree(runs, ignore_errors=True)
