"""Brief 329 A and B: a GT reference-clock buffer is a clock source for STD-CLK-01, and a reference-clock pin cannot be taken by a plain input buffer.

The fixture is built from p6 r4's committed records (results/326_p5r4_p6r4_rerun/p6_glitchfree_mux/run4: its architecture.yaml and the stage 2 trace: an IBUFDS_GTE4
into a BUFG_GT and a declared BUFGCTRL mux; its visit 6 swapped the buffer for a plain IBUFDS). The run's RTL files are not in the committed records, so the RTL below is
a reconstruction of that structure with the design's own simulation stubs; it is labelled so in the report."""

from pathlib import Path

import pytest
import yaml

from flow import standards_check as sc

ARCH = yaml.safe_load((Path(__file__).resolve().parents[2] / "results" / "326_p5r4_p6r4_rerun" / "p6_glitchfree_mux" / "run4" / "architecture.yaml").read_text())

STUBS = """`ifndef SYNTHESIS
module IBUFDS_GTE4 (input logic I, input logic IB, input logic CEB, output logic O, output logic ODIV2);
    assign O = I;
    logic r;
    always_ff @(posedge I) r <= ~r;
    assign ODIV2 = r;
endmodule
module BUFG_GT (input logic I, input logic CE, input logic CEMASK, input logic CLR, input logic CLRMASK, input logic [2:0] DIV, output logic O);
    logic [2:0] c;
    always_ff @(posedge I) c <= c + 3'd1;
    assign O = c[0];
endmodule
`endif
"""

TOP = """module p6_top (input logic clk, input logic gt_refclk_p, input logic gt_refclk_n, input logic sel, output logic q, output logic qb);
    logic sel_r, refclk, refclk_odiv2, clk_b, mux_clk;
    __BUF__
    BUFG_GT u_bufg_b (.I(refclk_odiv2), .CE(1'b1), .CEMASK(1'b0), .CLR(1'b0), .CLRMASK(1'b0), .DIV(3'b001), .O(clk_b));
    always_ff @(posedge clk) sel_r <= sel;
    BUFGCTRL u_bufgctrl (.I0(clk), .I1(clk_b), .S0(~sel_r), .S1(sel_r), .CE0(1'b1), .CE1(1'b1), .IGNORE0(1'b0), .IGNORE1(1'b0), .O(mux_clk));
    always_ff @(posedge mux_clk) q <= ~q;
    always_ff @(posedge clk_b) qb <= ~qb;
endmodule
"""
GTE4 = "IBUFDS_GTE4 u_ibufds (.I(gt_refclk_p), .IB(gt_refclk_n), .CEB(1'b0), .O(refclk), .ODIV2(refclk_odiv2));"
PLAIN = "IBUFDS u_ibufds (.I(gt_refclk_p), .IB(gt_refclk_n), .O(refclk)); assign refclk_odiv2 = refclk;"
XDC = """set_property -dict { PACKAGE_PIN C3 IOSTANDARD LVCMOS18 } [get_ports { clk }];
set_property PACKAGE_PIN Y6 [get_ports gt_refclk_p]
set_property PACKAGE_PIN Y5 [get_ports gt_refclk_n]
"""


def build(tmp_path, buf, xdc=XDC, arch=None, board="kr260", stubs=True):
    d = tmp_path / "designs" / "x"
    (d / "rtl").mkdir(parents=True)
    (d / "rtl" / "p6_top.sv").write_text(TOP.replace("__BUF__", buf))
    if stubs:
        (d / "rtl" / "xilinx_sim_stubs.sv").write_text(STUBS)
    (d / "architecture.yaml").write_text(yaml.safe_dump(arch or ARCH))
    if xdc is not None:
        (d / "design.xdc").write_text(xdc)
    (d / "build.yaml").write_text(f"top: p6_top\npart: xck26-sfvc784-2LV-c\n{'board: ' + board if board else ''}\n"
                                  "sources: [designs/x/rtl/*.sv]\nconstraints: [designs/x/design.xdc]\n")
    return d


def run(tmp_path, buf, **kw):
    d = build(tmp_path, buf, **kw)
    return {r["id"]: r for r in sc.evaluate(d, tmp_path, stages=("rtl",))["rules"]}


def failing(res):
    return {k for k, v in res.items() if v["status"] == "fail"}


def test_a_the_gt_buffer_output_is_a_clock_source_for_std_clk_01(tmp_path):
    """p6 r4 visits 1 to 5: IBUFDS_GTE4 into BUFG_GT was reported as 'a derived clock'. After: no finding."""
    res = run(tmp_path, GTE4)
    assert "STD-CLK-01" not in failing(res), res["STD-CLK-01"]["findings"]


@pytest.mark.parametrize("prim", ["IBUFDS_GTE2", "IBUFDS_GTE3", "IBUFDS_GTE4", "IBUFDS_GTE5"])
def test_a_every_family_gt_buffer_is_accepted_on_o_and_odiv2(tmp_path, prim):
    res = run(tmp_path, GTE4.replace("IBUFDS_GTE4", prim))
    assert "STD-CLK-01" not in failing(res), res["STD-CLK-01"]["findings"]


def test_a_plain_ibufds_is_still_accepted_as_before(tmp_path):
    res = run(tmp_path, PLAIN)
    assert "STD-CLK-01" not in failing(res), res["STD-CLK-01"]["findings"]


def test_a_a_gt_buffer_output_into_a_register_clock_is_still_refused_when_not_a_buffer(tmp_path):
    """Only the buffer family is added: a register that divides the reference clock in logic is still a derived clock."""
    res = run(tmp_path, GTE4 + "\n    logic dv; always_ff @(posedge refclk) dv <= ~dv; always_ff @(posedge dv) qb <= ~qb;")
    assert "STD-CLK-01" in failing(res)


def test_b_the_plain_ibufds_swap_on_the_sfp_reference_pins_is_refused_naming_pin_and_primitive(tmp_path):
    res = run(tmp_path, PLAIN)
    assert "STD-CLK-05" in failing(res), res.get("STD-CLK-05")
    msg = " | ".join(f["message"] for f in res["STD-CLK-05"]["findings"])
    assert "gt_refclk_p" in msg and "Y6" in msg and "IBUFDS_GTE4" in msg and "IBUFDS" in msg


def test_b_the_gt_buffer_on_those_pins_passes(tmp_path):
    res = run(tmp_path, GTE4)
    assert res["STD-CLK-05"]["status"] == "pass", res["STD-CLK-05"]


def test_b_a_plain_buffer_on_a_normal_pin_is_not_touched(tmp_path):
    xdc = XDC.replace("Y6", "D1").replace("Y5", "D2")
    res = run(tmp_path, PLAIN, xdc=xdc)
    assert res["STD-CLK-05"]["status"] == "pass", res["STD-CLK-05"]


def test_b_without_an_xdc_the_declared_reference_clock_domain_is_the_evidence(tmp_path):
    """Stage 2 usually has no XDC yet: the architecture's 156.25 MHz domain on the port gt_refclk_p equals the board's reference-clock frequency."""
    res = run(tmp_path, PLAIN, xdc=None)
    assert "STD-CLK-05" in failing(res)
    ok = run(tmp_path / "ok", GTE4, xdc=None)
    assert ok["STD-CLK-05"]["status"] == "pass"


def test_b_a_design_without_a_board_that_has_such_pins_is_not_checked(tmp_path):
    res = run(tmp_path, PLAIN, xdc=None, board="nexys_a7_100t")
    assert res["STD-CLK-05"]["status"] == "pass"
