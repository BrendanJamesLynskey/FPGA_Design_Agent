"""Brief 319, fix 3 (310 group C): the flow's own ``set_max_delay -datapath_only`` between two clocks that the XPM CDC macros' own bounds override completely
(310's p5 run 3: positions 9 and 10, ``max_dpo=6.4`` from clk_25 to gt_refclk, "Totally overridden path by FP/DPO rows") must not fail the exception gate, and a
design-written exception that is really overridden must still fail it. No model, no Vivado: report text in the shape Vivado 2026.1 prints (rows taken from
``results/242_clock_groups/replay_r3/records``, the same design family, and from the 310 run record for p5 run 3)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from flow import exceptions_check as E  # noqa: E402

FROM25 = "[get_clocks -of_objects [get_ports clk_25]]"
TOGT = "[get_clocks gt_refclk]"
# what flow/known_constraints.py writes for the pair (both directions), as in 242's records
BOUND = ("set_max_delay -datapath_only -from [get_clocks -of_objects [get_ports {clk_25}]] -to [get_clocks gt_refclk] "
         "[expr {min([get_property PERIOD [get_clocks -of_objects [get_ports {clk_25}]]], [get_property PERIOD [get_clocks gt_refclk]])}]\n"
         "set_max_delay -datapath_only -from [get_clocks gt_refclk] -to [get_clocks -of_objects [get_ports {clk_25}]] "
         "[expr {min([get_property PERIOD [get_clocks -of_objects [get_ports {clk_25}]]], [get_property PERIOD [get_clocks gt_refclk]])}]\n")
KNOWN_PRE = ("create_clock -name gt_refclk -period 6.400 [get_ports {gt_refclk_p}]\n"
             "create_clock -name jtag_tck -period 33.333 [get_pins u_jtag/u_bscan/INTERNAL_TCK]\n"
             "create_clock -name usr_cclk -period 10.000 [get_pins u_core/u_usr/CCLK]\n")
DESIGN_XDC = ("create_clock -add -name sys_clk_pin -period 40.00 [get_ports { clk_25 }]\n"
              "set_output_delay -clock sys_clk_pin 0.0 [get_ports { led[*] }]\n"
              "set_false_path -to [get_ports { led[*] }]\n"
              "set_false_path -from [get_clocks usr_cclk] -to [get_clocks sys_clk_pin]\n"
              "set_clock_groups -asynchronous -group [get_clocks usr_cclk] -group [get_clocks sys_clk_pin]\n")
# 8 timing commands before the flow's two bounds, so Vivado numbers them 9 and 10: the same numbers as 310's p5 run 3
OVERRIDE = "Totally overridden path by FP 11 - DPO 12 - DPO 14 - DPO 20"


def table(cols: list[str], rows: list[list[str]]) -> str:
    widths = [max(len(c), *(len(r[i]) for r in rows)) for i, c in enumerate(cols)]
    out = ["Exceptions Report", "", "  ".join(c.ljust(w) for c, w in zip(cols, widths)), "  ".join("-" * w for w in widths)]
    out += ["  ".join(c.ljust(w) for c, w in zip(r, widths)) for r in rows]
    return "\n".join(out) + "\n"


def build(tmp: Path, ignored: list[list[str]], design_xdc: str = DESIGN_XDC, known_post: str = BOUND, vivado_extra_before: int = 0) -> dict:
    """A build directory with the three reports and the flow's two XDC files; ``vivado_extra_before``: timing commands Vivado counted that the XDC text
    does not show (a Tcl loop), which move every later Position."""
    d = tmp / "build"
    d.mkdir()
    (d / "known_pre.xdc").write_text(KNOWN_PRE)
    (d / "known_post.xdc").write_text(known_post)
    (tmp / "design.xdc").write_text(design_xdc)
    cols = ["Position", "From", "Through", "To", "Setup", "Hold", "Status"]
    (d / "exceptions_synth.rpt").write_text(table(cols, ignored or [["1", "*", "*", "*", "-", "-", "-"]]))
    (d / "exceptions_ignored_synth.rpt").write_text(table(cols, ignored) if ignored else "Exceptions Report\n\nNo ignored timing exceptions found.\n")
    cov = ["Position", "Type", "Setup", "Hold", "From", "Through", "To", "Endpoints"]
    (d / "exceptions_coverage_synth.rpt").write_text(table(cov, [[r[0], "Max Delay Datapath Only", r[4], "-", r[1], "", r[3], "0"] for r in ignored] or [["1", "x", "-", "-", "*", "", "*", "5"]]))
    (d / "methodology_synth.rpt").write_text("")
    return {"d": d, "xdc": tmp / "design.xdc"}


def rows(shift: int = 0, status: str = OVERRIDE) -> list[list[str]]:
    return [[str(9 + shift), FROM25, "*", TOGT, "max_dpo=6.4", "-", status],
            [str(10 + shift), TOGT.replace("gt_refclk", "gt_refclk"), "*", FROM25, "max_dpo=6.4", "-", status]]


def run(tmp: Path, ign: list[list[str]], **kw) -> dict:
    b = build(tmp, ign, **kw)
    return E.evaluate(b["d"], "synth", [b["xdc"]])


# ---- the 310 row ------------------------------------------------------------------------------------------------------------------------------------------
def test_the_310_rows_as_vivado_numbers_them_are_information(tmp_path):
    r = run(tmp_path, rows())
    assert r["pass"], r["failures"]
    assert [i["rule"] for i in r["info"]] == ["EXC-IGNORED-FLOW-PAIR-BOUND"] * 2


def test_the_rows_are_known_by_what_they_say_not_by_their_position(tmp_path):
    """Positions are this module's reconstruction of how Vivado numbers the XDC's commands. No mismatch was measured (the clean real run in
    results/319_clock_objects_xpm_exceptions has none), but the rule must not depend on it: for every shift, in either direction, the flow's own bound is still
    recognised by its From and To."""
    for shift in (1, 2, 3, -1):
        d = tmp_path / f"s{shift}"
        d.mkdir()
        r = run(d, rows(shift))
        assert r["pass"], (shift, r["failures"])


def test_a_bound_overridden_by_a_clock_group_still_fails(tmp_path):
    r = run(tmp_path, rows(status="Totally overridden path by CG 5 - FP 11 - DPO 12"))
    assert not r["pass"] and {f["rule"] for f in r["failures"]} == {"EXC-IGNORED"}


# ---- a design-written exception that is really overridden still fails -----------------------------------------------------------------------------------
PLANTED = ("set_max_delay -datapath_only -from [get_clocks -of_objects [get_ports {clk_25}]] -to [get_clocks gt_refclk] 6.4\n")


def test_a_design_written_bound_that_is_overridden_still_fails(tmp_path):
    """The same From, To and status as the flow's rows, but the line is in design.xdc and the flow wrote nothing for the pair."""
    ign = [["9", FROM25, "*", TOGT, "max_dpo=6.4", "-", OVERRIDE]]
    r = run(tmp_path, ign, design_xdc=DESIGN_XDC + PLANTED, known_post="")
    assert not r["pass"]
    f = next(x for x in r["failures"] if x["rule"] == "EXC-IGNORED")
    assert (f["file"], f["line"]) == ("design.xdc", 6)


def test_a_design_bound_and_a_flow_bound_for_the_same_pair_is_not_excused(tmp_path):
    """Both wrote the pair: the row cannot be told apart by what it says, so it is not excused (the design's line is the one the gate is for)."""
    ign = [["9", FROM25, "*", TOGT, "max_dpo=6.4", "-", OVERRIDE]]
    r = run(tmp_path, ign, design_xdc=DESIGN_XDC + PLANTED)
    assert not r["pass"]


def test_a_design_line_in_the_flows_numbers_is_not_excused_by_a_flow_line_for_another_pair(tmp_path):
    ign = [["6", "[get_clocks usr_cclk]", "*", "[get_clocks jtag_tck]", "max_dpo=6.4", "-", OVERRIDE]]
    r = run(tmp_path, ign, design_xdc=DESIGN_XDC.replace("set_false_path -to", "set_max_delay -datapath_only -from [get_clocks usr_cclk] -to [get_clocks jtag_tck] 6.4\nset_false_path -to"))
    assert not r["pass"] and r["failures"][0]["rule"] == "EXC-IGNORED"


def test_the_310_gate_record_has_the_row_this_reproduces():
    """The row of 310's p5 run 3 (From, To, Setup) is the one built above."""
    rec = json.loads((ROOT / "results/310_failed_pilots_rerun/p5_async_fifo/run3/run_record.json").read_text())
    text = json.dumps(rec)
    assert f"From={FROM25} Through=* To={TOGT} Setup=max_dpo=6.4" in text


def test_the_real_vivado_rows_of_242s_replays_are_recognised_by_content():
    """Real ``report_exceptions -ignored`` text and the flow's real known_post.xdc (Vivado 2026.1, the replays of 242's p5 designs)."""
    for n in ("replay_p5", "replay_r2", "replay_r3"):
        d = ROOT / "results/242_clock_groups" / n / "records"
        keys = E.datapath_bound_keys((d / "known_post.xdc").read_text())
        got = E.parse_exceptions((d / "exceptions_ignored_synth.rpt").read_text())
        assert keys and got and all(E.is_flow_pair_bound(r, {}, keys, set()) for r in got), n
        assert not any(E.is_flow_pair_bound(r, {}, keys, {k for k in keys}) for r in got), n      # the design bounding the pair too: not excused


# ---- the flow writes no bound beside a clock group that the design wrote for the same pair -----------------------------------------------------------
# Measured (results/319_clock_objects_xpm_exceptions/gate_verdicts.json, plant_cg, Vivado 2026.1, xck26): a design group over the FIFO's two clocks, named by their
# Vivado clock names (sys_clk_pin, gt_refclk), while the flow wrote its pair bound by port: Vivado listed both flow rows "Totally overridden path by CG 8", the
# gate failed on rows of known_post.xdc, which nothing in design.xdc could change, and the cause (the design's group) was in TIMING-24.
GRAY_TOP = """
module top (input logic clk_a, input logic clk_b, input logic [3:0] g, output logic [3:0] q);
    logic [3:0] s;
    xpm_cdc_gray u_g (.src_clk(clk_a), .src_in_bin(g), .dest_clk(clk_b), .dest_out_bin(s));
    always_ff @(posedge clk_b) q <= s;
endmodule
"""
NAMED_XDC = ("create_clock -name sys_a -period 40.0 [get_ports clk_a]\ncreate_clock -name gt_b -period 6.4 [get_ports clk_b]\n")
GRAY = {"clock_relations": [{"between": ["a", "b"], "kind": "async", "reason": "unrelated oscillators"}],
        "crossings": [{"from": "a", "to": "b", "signal": "g", "primitive": "xpm_cdc_gray"}]}


def _plan(tmp_path, xdc):
    from agent.tests.test_242_clock_groups import design
    from flow import known_constraints as KC
    ctx, x = design(tmp_path, GRAY, xdc=xdc, top=GRAY_TOP)
    return KC.clock_group_plan(ctx, x)


def test_the_pair_is_bounded_when_the_design_has_no_group(tmp_path):
    p = _plan(tmp_path, NAMED_XDC)
    assert len(p["written"]) == 1 and p["written"][0].get("mode") == "bound"


def test_no_bound_is_written_beside_a_design_group_that_separates_the_pair_by_vivado_clock_names(tmp_path):
    p = _plan(tmp_path, NAMED_XDC + "set_clock_groups -asynchronous -group [get_clocks sys_a] -group [get_clocks gt_b]\n")
    assert not p["written"] and "design's" in p["skipped"][0]["why"], p


def test_a_design_group_that_does_not_separate_the_pair_does_not_stop_the_bound(tmp_path):
    """A group of one clock with a third clock (310's usr_cclk against the board clock) says nothing about the pair."""
    xdc = NAMED_XDC + "create_clock -name usr -period 10.0 [get_pins u_x/CCLK]\nset_clock_groups -asynchronous -group [get_clocks sys_a] -group [get_clocks usr]\n"
    p = _plan(tmp_path, xdc)
    assert len(p["written"]) == 1 and p["written"][0].get("mode") == "bound", p
