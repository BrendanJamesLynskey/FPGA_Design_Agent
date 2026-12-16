"""Brief 319, fix 2 (310 group B, p6 run 2): the flow names a clock it cannot derive, for a BUFGCTRL, MMCM or BUFG_GT output, when it writes clock groups and clock
relations; a mux's inputs are never grouped on their source clocks (brief 208's CLKMUX-SRC-GROUPED: it hides the crossing taken when the other input is selected).
The domains and crossings are 310's p6 run 2 (clk, clk_b = the BUFG_GT output, clk_mux = the BUFGCTRL output). No model, no Vivado: fixtures in a temporary tree."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from flow import architecture as A  # noqa: E402
from flow import known_constraints as KC  # noqa: E402
from agent.tests.test_242_clock_groups import design  # noqa: E402

TOP = """
module top (input logic clk, input logic gt_p, input logic gt_n, input logic sel, input logic d, output logic q);
    logic gt_ref, clk_b, clk_mux, s, mmcm_o;
    IBUFDS_GTE4 u_ibuf (.I(gt_p), .IB(gt_n), .O(gt_ref));
    BUFG_GT u_bufg_gt (.I(gt_ref), .O(clk_b));
    BUFGCTRL u_mux (.I0(clk), .I1(clk_b), .S0(~sel), .S1(sel), .O(clk_mux));
    MMCME4_ADV u_mmcm (.CLKIN1(clk), .CLKOUT0(mmcm_o));
    xpm_cdc_single u_s (.src_clk(clk), .src_in(d), .dest_clk(clk_mux), .dest_out(s));
    always_ff @(posedge clk_mux) q <= s;
endmodule
"""
XDC = "create_clock -name clk -period 40.0 [get_ports clk]\n"
DOMS = {"clock_domains": [{"name": "clk", "clock": "clk"}, {"name": "clk_b", "clock": "clk_b"}, {"name": "clk_mux", "clock": "clk_mux"}]}
MUX = {"clock_muxes": [{"instance": "u_mux", "primitive": "BUFGCTRL", "inputs": ["clk", "clk_b"], "output": "clk_mux", "condition": "static", "reason": "test"}]}
XING = {"crossings": [{"from": "clk", "to": "clk_mux", "signal": "d", "primitive": "xpm_cdc_single"}]}
OBJ_MUX = "[get_clocks -of_objects [get_pins {u_mux/O}]]"


def plan(tmp_path, arch, top=TOP):
    ctx, xdc = design(tmp_path, {**DOMS, **arch}, xdc=XDC, top=top)
    return KC.clock_group_plan(ctx, xdc), ctx, xdc


def written(p):
    return "\n".join(w["line"] for w in p["written"])


# ---- the mux's inputs ---------------------------------------------------------------------------------------------------------------------------------
def test_a_declared_mux_is_constrained_with_generated_clocks_on_its_output_not_a_group_on_its_inputs(tmp_path):
    p, _, _ = plan(tmp_path, MUX)
    text = written(p)
    assert not p["refused"], p["refused"]
    assert text.count("create_generated_clock") == 2 and "-physically_exclusive" in text
    groups = [ln for ln in text.splitlines() if ln.startswith("set_clock_groups")]
    assert len(groups) == 1 and "fda_u_mux_i0" in groups[0] and "fda_u_mux_i1" in groups[0]
    assert not re.search(r"-group \[get_clocks (-of_objects \[get_ports \{?clk\}?\]|clk|clk_b)\]", groups[0])      # never the source clocks (208: CLKMUX-SRC-GROUPED)


def test_the_generated_clocks_are_those_measured_in_208(tmp_path):
    """results/208/xdc/arm_gen_phys.xdc: UG949's template, the first input as the master, the second added with its master clock."""
    p, _, _ = plan(tmp_path, MUX)
    text = written(p)
    assert "-source [get_pins {u_mux/I0}] [get_pins {u_mux/O}]" in text
    assert "-add -master_clock [get_clocks -of_objects [get_pins {u_mux/I1}]]" in text and "-source [get_pins {u_mux/I1}] [get_pins {u_mux/O}]" in text


def test_a_mux_the_flow_cannot_find_in_the_rtl_is_refused_and_says_so(tmp_path):
    p, _, _ = plan(tmp_path, {"clock_muxes": [{**MUX["clock_muxes"][0], "instance": "u_nowhere"}]})
    assert not p["written"] and "u_nowhere" in p["refused"][0]["why"]


def test_a_mux_of_more_than_two_inputs_is_refused(tmp_path):
    arch = {"clock_domains": DOMS["clock_domains"] + [{"name": "clk_c", "clock": "clk_c"}],
            "clock_muxes": [{**MUX["clock_muxes"][0], "inputs": ["clk", "clk_b", "clk_c"]}]}
    ctx, xdc = design(tmp_path, arch, xdc=XDC, top=TOP)
    p = KC.clock_group_plan(ctx, xdc)
    assert any("two-input" in r["why"] for r in p["refused"]) and not any("create_generated_clock" in w["line"] for w in p["written"])


# ---- naming the clocks the flow cannot derive ---------------------------------------------------------------------------------------------------------
REL = {"clock_relations": [{"between": ["clk", "clk_mux"], "kind": "async", "reason": "the muxed clock has no common source with the register bus clock"}]}


def test_the_output_of_a_declared_mux_is_named_by_the_flow(tmp_path):
    """310's p6 run 2: no clock_object for the mux output, so no group was written for any pair that involved it."""
    p, _, _ = plan(tmp_path, {**MUX, **XING, **REL})
    async_ = [w for w in p["written"] if w["kind"] == "async"]
    assert async_ and OBJ_MUX in async_[0]["line"], (p["written"], p["refused"], p["skipped"])


def test_a_declared_clock_object_wins_and_a_clock_pin_names_an_mmcm_or_bufg_gt_output(tmp_path):
    arch = {"clock_domains": [{"name": "clk", "clock": "clk"}, {"name": "clk_b", "clock": "clk_b", "clock_pin": "u_bufg_gt/O"},
                              {"name": "mm", "clock": "mmcm_o", "clock_pin": "u_mmcm/CLKOUT0"},
                              {"name": "clk_mux", "clock": "clk_mux", "clock_object": "[get_clocks -of_objects [get_pins {u_mux/O}]]"}],
            "crossings": [{"from": "clk", "to": "mm", "signal": "d", "primitive": "xpm_cdc_single"}, {"from": "clk", "to": "clk_b", "signal": "d", "primitive": "xpm_cdc_single"}]}
    ctx, xdc = design(tmp_path, arch, xdc=XDC, top=TOP)
    p = KC.clock_group_plan(ctx, xdc)
    text = written(p)
    assert "[get_clocks -of_objects [get_pins {u_mmcm/CLKOUT0}]]" in text and "[get_clocks -of_objects [get_pins {u_bufg_gt/O}]]" in text, (p["refused"], p["skipped"], text)


def test_a_clock_pin_that_is_not_an_output_of_its_primitive_is_not_used(tmp_path):
    arch = {"clock_domains": [{"name": "clk", "clock": "clk"}, {"name": "clk_b", "clock": "clk_b", "clock_pin": "u_bufg_gt/I"}],
            "crossings": [{"from": "clk", "to": "clk_b", "signal": "d", "primitive": "xpm_cdc_single"}]}
    ctx, xdc = design(tmp_path, arch, xdc=XDC, top=TOP)
    p = KC.clock_group_plan(ctx, xdc)
    assert not p["written"] and (p["refused"] or p["skipped"])
    assert any("clock_pin" in f["message"] for f in KC.clock_object_findings(ctx))


# ---- what may be written ---------------------------------------------------------------------------------------------------------------------------------
def test_a_clock_object_is_one_get_clocks_expression_and_nothing_else():
    ok = ["[get_clocks -of_objects [get_pins {u_mux/O}]]", "[get_clocks clk_b]", "[get_clocks -of_objects [get_ports {clk_a}]]",
          "[get_clocks -of_objects [get_pins u_mmcm/CLKOUT0]]"]
    bad = ["[get_clocks clk_b]; exec rm -rf /", "[get_clocks $x]", "[get_clocks a] [get_clocks b]", "get_clocks clk_b", "[get_clocks -of_objects [get_pins {u/O}]]\nset_false_path -from *",
           "[exec echo]", "[get_clocks -of_objects [get_pins -hier *]]"]
    assert all(KC.clock_object_problem(o) is None for o in ok)
    assert all(KC.clock_object_problem(o) for o in bad)


def test_the_architecture_check_reads_the_clock_fields():
    base = {"blocks": [{"name": "t", "function": "f"}], "interfaces": [], "crossings": [], "predicted_resources": {r: 1 for r in A.RESOURCES}}

    def errs(dom):
        return A.check_architecture({**base, "clock_domains": [{"name": "a", "clock": "a"}, {"name": "m", "clock": "m", **dom}]})
    assert errs({"clock_object": "[get_clocks -of_objects [get_pins {u_mux/O}]]"}) == []
    assert errs({"clock_pin": "u_mux/O"}) == []
    assert any("clock_object" in e for e in errs({"clock_object": "[get_clocks x]; exec ls"}))
    assert any("clock_pin" in e for e in errs({"clock_pin": "u_mux"}))
    assert any("both" in e for e in errs({"clock_object": "[get_clocks x]", "clock_pin": "u_mux/O"}))
