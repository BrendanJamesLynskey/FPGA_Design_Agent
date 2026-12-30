#!/usr/bin/env python3
"""Write the one-way-crossing cases of brief 504 as designs the flow can build: ``make_designs.py <repository> [case ...]`` makes ``designs/x504_<case>`` there.

Two unrelated clocks: CLK100MHZ (domain ``sys``) and CLK_B on a connector pin (domain ``b``). Every case has a counter that crosses from b to sys through xpm_cdc_gray.
What each case adds is in CASES; records/ holds what Vivado 2026.1 reported after synthesis."""
import sys
from pathlib import Path

FLOW_BACK = ("set_max_delay -datapath_only -from [get_clocks -of_objects [get_ports {CLK100MHZ}]] -to [get_clocks -of_objects [get_ports {CLK_B}]] 10.000\n")
#: the extra logic from sys to b: none, the macro, registers read with no synchroniser at all
BACK = {
    "none": ("", "1'b0"),
    "gray": ("  logic [7:0] sys_count = 0, back;\n  always_ff @(posedge CLK100MHZ) sys_count <= sys_count + 8'd1;\n"
             "  xpm_cdc_gray #(.WIDTH(8), .REG_OUTPUT(1)) u_back (.src_clk(CLK100MHZ), .src_in_bin(sys_count), .dest_clk(CLK_B), .dest_out_bin(back));\n"
             "  logic back_q = 0;\n  always_ff @(posedge CLK_B) back_q <= ^back;\n", "back_q"),
    "raw": ("  logic [7:0] sys_count = 0, back = 0;\n  always_ff @(posedge CLK100MHZ) sys_count <= sys_count + 8'd1;\n"
            "  always_ff @(posedge CLK_B) back <= sys_count;\n  logic back_q = 0;\n  always_ff @(posedge CLK_B) back_q <= ^back;\n", "back_q"),
}
#: case -> (logic from sys to b, the architecture declares sys -> b, lines added to the design's own XDC)
CASES = {
    "oneway": ("none", False, ""),                          # the right design that must pass
    "both": ("gray", True, ""),                             # both directions, both declared
    "undeclared_raw": ("raw", False, ""),                   # planted: a real crossing nobody declared, with no synchroniser
    "undeclared_gray": ("gray", False, ""),                 # a real crossing nobody declared, through the macro
    "declared_absent": ("none", True, ""),                  # planted: declared, and not in the design
    "own_line": ("none", False, FLOW_BACK),                 # planted: the flow's line, written by the design
    "own_line_var": ("none", False, "set A [get_clocks -of_objects [get_ports {CLK100MHZ}]]\nset B [get_clocks -of_objects [get_ports {CLK_B}]]\n"
                     "set_max_delay -datapath_only -from $A -to $B 10.000\n"),      # planted: the same through Tcl variables
    "both_own_line_var": ("gray", True, "set A [get_clocks -of_objects [get_ports {CLK100MHZ}]]\nset B [get_clocks -of_objects [get_ports {CLK_B}]]\n"
                          "set_max_delay -datapath_only -from $A -to $B 10.000\n"),     # planted: the same where the macro's own bound covers the direction
    "own_false_path": ("none", False, FLOW_BACK.replace("set_max_delay -datapath_only", "set_false_path").replace(" 10.000", "")),    # planted: a false path between the same clocks
}


def rtl(back: str) -> str:
    logic, out = BACK[back]
    return ("module oneway_top (input logic CLK100MHZ, input logic CLK_B, output logic [1:0] LED);\n"
            "  logic [7:0] b_count = 0, seen;\n  always_ff @(posedge CLK_B) b_count <= b_count + 8'd1;\n"
            "  xpm_cdc_gray #(.WIDTH(8), .REG_OUTPUT(1)) u_gray (.src_clk(CLK_B), .src_in_bin(b_count), .dest_clk(CLK100MHZ), .dest_out_bin(seen));\n"
            f"  logic seen_q = 0;\n  always_ff @(posedge CLK100MHZ) seen_q <= ^seen;\n{logic}  assign LED = {{{out}, seen_q}};\nendmodule\n")


def write(repo: Path, case: str) -> Path:
    back, declared, own = CASES[case]
    d = repo / "designs" / f"x504_{case}"
    (d / "rtl").mkdir(parents=True, exist_ok=True)
    (d / "rtl" / "oneway_top.sv").write_text(rtl(back))
    pins = {"CLK100MHZ": "E3", "CLK_B": "H16", "LED[0]": "H17", "LED[1]": "K15"}
    (d / "design.xdc").write_text("".join(f"set_property -dict {{ PACKAGE_PIN {v} IOSTANDARD LVCMOS33 }} [get_ports {{{k}}}]\n" for k, v in pins.items())
                                  + "set_property CFGBVS VCCO [current_design]\nset_property CONFIG_VOLTAGE 3.3 [current_design]\n"
                                  "create_clock -name sys_clk -period 10.000 [get_ports {CLK100MHZ}]\ncreate_clock -name clk_b -period 16.667 [get_ports {CLK_B}]\n" + own)
    (d / "build.yaml").write_text(f"top: oneway_top\npart: xc7a100tcsg324-1\nboard: nexys_a7_100t\nsources:\n  - designs/{d.name}/rtl/*.sv\n"
                                  f"constraints:\n  - designs/{d.name}/design.xdc\ngenerics: {{}}\n")
    x = "  - {from: %s, to: %s, signal: %s, primitive: xpm_cdc_gray, inline_in: oneway_top}\n"
    (d / "architecture.yaml").write_text(
        "schema: fpga-design-agent/architecture/v1\nblocks:\n  - {name: oneway_top, function: fixture}\ninterfaces: []\n"
        "predicted_resources: {lut: [0, 200], ff: [0, 200], bram_tile: [0, 0], dsp: [0, 0]}\nclock_domains:\n  - {name: sys, clock: CLK100MHZ, freq_mhz: 100}\n"
        "  - {name: b, clock: CLK_B, freq_mhz: 60}\ncrossings:\n" + x % ("b", "sys", "b_count") + (x % ("sys", "b", "sys_count") if declared else "")
        + "clock_relations:\n  - {between: [sys, b], kind: async, reason: CLK_B comes from another board}\n")
    (d / "spec.yaml").write_text(
        f"schema: fpga-design-agent/spec/v0\nname: {d.name}\nboard: nexys_a7_100t\npart: xc7a100tcsg324-1\ntop: oneway_top\nclocks:\n"
        "  - {name: sys_clk, port: CLK100MHZ, freq_mhz: 100}\n  - {name: clk_b, port: CLK_B, freq_mhz: 60}\n")
    return d


if __name__ == "__main__":
    for c in sys.argv[2:] or CASES:
        print(write(Path(sys.argv[1]), c).name)
