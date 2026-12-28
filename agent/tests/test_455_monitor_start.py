"""Brief 455: the contract monitors before the first reset. A design whose reset comes through a synchroniser starts a simulation with that reset low and its registers
unknown; every block passed alone and the whole was refused for the first clocks. The rules now start with the first reset, and still watch a bench that never resets."""

import shutil
import subprocess

import pytest

from flow import contracts

IFACE = {"name": "s", "from": "a", "to": "b", "handshake": "valid_ready", "stall": {"who": "consumer", "max_cycles": None}, "ordering": "in_order",
         "errors": {"behaviour": "none"}, "signals": [{"name": "v", "role": "valid", "width": 1, "driver": "from", "reset": 0},
                                                      {"name": "r", "role": "ready", "width": 1, "driver": "to", "reset": "any"},
                                                      {"name": "d", "role": "data", "width": 4, "driver": "from", "reset": "any"}]}
BENCH = """module t;
  reg clk = 0, rst = 0, v, r = 0; reg [3:0] d;
  always #5 clk = ~clk;
  fda_mon_s_from m (.clk(clk), .rst(rst), .v(v), .r(r), .d(d));
  initial begin %s #20 $finish; end
endmodule
"""
RESET = "#33 rst = 1; #10 v = 0; #30 rst = 0; #40 "


def rules(tmp_path, body: str, has_reset: bool = True) -> set[tuple[str, str]]:
    if not shutil.which("iverilog"):
        pytest.skip("no iverilog here")
    (tmp_path / "m.sv").write_text(contracts._monitor_module(IFACE, "from", "a", has_reset) + BENCH % body)
    subprocess.run(["iverilog", "-g2012", "-o", "x", "m.sv"], cwd=tmp_path, check=True)
    out = subprocess.run(["vvp", "x"], cwd=tmp_path, check=True, capture_output=True, text=True).stdout
    assert "FDA_CONTRACT on iface=s" in out
    return {(v["rule"], v["signal"]) for v in contracts.violations(out)}


def test_unknown_values_before_the_first_reset_are_no_violation(tmp_path) -> None:
    assert rules(tmp_path, RESET) == set()


def test_after_the_first_reset_every_rule_still_counts(tmp_path) -> None:
    assert rules(tmp_path, RESET + "v = 1'bx; #20") == {("known", "v")}
    assert rules(tmp_path, RESET + "@(negedge clk) v = 1; d = 3; #20 v = 0; #20") == {("held", "v")}
    assert rules(tmp_path, RESET + "@(negedge clk) v = 1; d = 3; #20 d = 4; #20") == {("payload_stable", "d")}


def test_a_register_that_misses_its_reset_value_is_still_found(tmp_path) -> None:
    assert ("reset", "v") in rules(tmp_path, "#33 rst = 1; #50 rst = 0; v = 0; #20")


def test_a_bench_that_never_resets_and_a_block_without_a_reset_are_watched(tmp_path) -> None:
    assert rules(tmp_path, f"#{10 * (contracts.START_CLOCKS + 4)}") == {("known", "v")}
    assert rules(tmp_path, "#30", has_reset=False) == {("known", "v")}
