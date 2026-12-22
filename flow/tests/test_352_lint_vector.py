"""Brief 352: SYNCASYNCNET is judged per bit of a top-level input bus on a board Quartus builds. Written before the code.

The DE10-Lite's reset key and its other key are KEY[0] and KEY[1] of one bus. Verilator tracks the bus as one net, so a reset synchroniser on bit 0 beside a
two-register synchroniser on bit 1 is reported although no bit is used both ways. Verilator stays the judge: it reads a copy of the top with the bus split."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from flow import lint_vector as V

RST = """module rst_ff (input logic clk, input logic rst_n_async, output logic rst);
    logic m;
    always_ff @(posedge clk or negedge rst_n_async)
        if (!rst_n_async) {rst, m} <= 2'b11;
        else              {rst, m} <= {m, 1'b0};
endmodule
"""
FF = """module two_ff (input logic clk, input logic d, output logic q);
    logic m;
    always_ff @(posedge clk) {q, m} <= {m, d};
endmodule
"""
TOP = """// KEY[0] is the reset
module t (
    input  logic       clk,
    input  logic [1:0] KEY,
    output logic [1:0] LEDR
);
    rst_ff u_rst (.clk(clk), .rst_n_async(KEY[0]), .rst(LEDR[0]));
    two_ff u_key (.clk(clk), .d(KEY[%d]), .q(LEDR[1]));
endmodule
"""
WARN = "%Warning-SYNCASYNCNET: t.sv:4:24: Signal flopped as both synchronous and async: 'KEY'\n%Error: Exiting due to 1 warning(s)\n"


def test_the_bus_is_split_and_the_line_numbers_stay():
    s = V.split_port(TOP % 1, "KEY")
    assert "input logic KEY__0, input logic KEY__1" in s and ".rst_n_async(KEY__0)" in s and ".d(KEY__1)" in s
    assert len(s.splitlines()) == len((TOP % 1).splitlines())


@pytest.mark.parametrize("old, new", [
    (".d(KEY[1])", ".d(&KEY)"),                      # the whole bus is read
    (".d(KEY[1])", ".d(KEY[LEDR[0]])"),              # an index that is not a number
    (".d(KEY[1])", ".d(|KEY[1:0])"),                 # a slice
    ("input  logic [1:0] KEY", "inout  wire [1:0] KEY"),
])
def test_anything_but_single_bits_of_an_input_is_not_split(old, new):
    assert V.split_port((TOP % 1).replace(old, new), "KEY") is None


def test_only_a_bus_of_the_top_is_considered(tmp_path):
    f = tmp_path / "t.sv"
    f.write_text(TOP % 1)
    assert V.per_bit_copy(WARN, [str(f)], "t", tmp_path / "o")
    assert V.per_bit_copy(WARN.replace("'KEY'", "'u_core.x'"), [str(f)], "t", tmp_path / "o") is None
    assert V.per_bit_copy(WARN, [str(f)], "other_top", tmp_path / "o") is None
    assert V.per_bit_copy("", [str(f)], "t", tmp_path / "o") is None


@pytest.mark.parametrize("text, ok", [("", True), ("%Warning-UNUSEDSIGNAL: a.sv:1:1: x\n%Error: Exiting due to 1 warning(s)", True),
                                      (WARN.replace("KEY'", "KEY__0'"), False), ("%Error: a.sv:1:1: syntax error", False)])
def test_the_copy_clears_the_finding_only_when_it_was_read_and_is_silent(text, ok):
    assert V.cleared(text) is ok


@pytest.mark.skipif(not shutil.which("verilator"), reason="Verilator is not on PATH")
@pytest.mark.parametrize("bit, false_finding", [(1, True), (0, False)])
def test_verilator_itself_tells_the_two_cases_apart(tmp_path, bit, false_finding):
    for n, t in (("rst_ff", RST), ("two_ff", FF), ("t", TOP % bit)):
        (tmp_path / f"{n}.sv").write_text(t)
    srcs = [str(tmp_path / f"{n}.sv") for n in ("rst_ff", "two_ff", "t")]

    def lint(files):
        r = subprocess.run(["verilator", "--lint-only", "-Wall", "--top-module", "t", *files], capture_output=True, text=True)
        return r.stdout + r.stderr
    text = lint(srcs)
    assert "SYNCASYNCNET" in text
    copy = V.per_bit_copy(text, srcs, "t", tmp_path / "o")
    assert V.cleared(lint(copy)) is false_finding
