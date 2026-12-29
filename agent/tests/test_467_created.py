"""Brief 467: a created name counts only if something other than a constant drives it. A lamp driver, elaborated by Icarus."""

from __future__ import annotations

import shutil
import subprocess

import pytest

pytest.importorskip("yaml")
import yaml

from agent.graph import omission

RTL = """module lamp (input wire clk, input wire go, output reg lamp, output wire spare);
  wire armed = 1'b1;
  wire copy = armed;
  wire level = 1'b0;
  reg busy = 1'b0;
  reg [7:0] store [0:3];
  reg seen;
  always @(posedge clk) if (go) seen <= 1'b1;
  always @(posedge clk) begin busy <= go; lamp <= busy & copy & ~level; store[0] <= store[0] + 8'd1; end
  assign spare = level;
endmodule
"""


@pytest.fixture()
def check(tmp_path):
    if not shutil.which("iverilog"):
        pytest.skip("iverilog")
    root = tmp_path / "root"
    (root / "boards" / "b").mkdir(parents=True)
    (root / "boards" / "b" / "b.xdc").write_text("")

    def go(name, text, kind="signal", fw=None):
        d = tmp_path / "lamp"
        (d / "rtl").mkdir(parents=True, exist_ok=True)
        (d / "rtl" / "lamp.sv").write_text(RTL)
        (d / "spec.yaml").write_text(yaml.safe_dump({"top": "lamp", "requirements": [{"id": "REQ-01", "text": text, "creates": [{kind: name}]}]}))
        if fw is not None:
            (d / "fw").mkdir(exist_ok=True)
            (d / "fw" / "main.c").write_text(fw)

        def run(argv):
            r = subprocess.run(argv, capture_output=True, text=True, timeout=60)
            return r.returncode, r.stdout + r.stderr
        got = omission.design_check(d, root, "b", "lamp", run)
        return got["names"][0]["counts"], got["names"][0]["state"], got["problems"]
    return go


def test_real_logic_counts(check):
    assert check("busy", "busy goes high when go is high") == (True, "driven", [])
    assert check("store", "store counts the clocks")[:2] == (True, "driven")


@pytest.mark.parametrize("name", ["armed", "copy"])
def test_a_tied_name_that_should_change_is_found(check, name):
    counts, state, problems = check(name, f"{name} goes high when the test has passed")
    assert (counts, state) == (False, "constant") and "only a constant drives it" in problems[0]


def test_a_constant_that_is_asked_for_counts_and_an_unclear_one_accuses_nobody(check):
    assert check("level", "level is tied to 0") == (True, "constant", [])
    counts, _, problems = check("level", "The design has a level signal")
    assert not counts and problems == []


def test_a_flag_that_is_only_ever_set_is_not_a_constant(check):
    assert check("seen", "seen goes high when go was high") == (False, "unread", [])


@pytest.mark.parametrize("text", ["spare shall be set to 0", "spare shall be off while running", "spare shall be driven to 0 when idle", "spare shall be low after reset"])
def test_words_that_ask_for_a_level_accuse_nobody(check, text):
    assert check("spare", text, "port")[2] == []


def test_a_board_pin_tied_to_a_constant_is_found(check, tmp_path):
    (tmp_path / "root" / "boards" / "b" / "b.xdc").write_text("get_ports { spare }\n")
    assert "only a constant drives it" in check("spare", "spare blinks every second", "port")[2][0]


def test_with_a_program_nobody_is_asked_for_a_wire(check):
    text = "armed goes high when the test has passed"
    assert check("armed", text, fw="int main(void) { return 0; }") == (False, "constant", [])
    counts, state, problems = check("armed", text, fw="static int armed;\nint main(void) { armed = 1; return armed; }")
    assert (counts, state, problems) == (True, "elsewhere", [])
    assert check("self_test", "self_test passes", fw="int main(void) { return 0; }")[2] == []


def test_a_missing_name_is_still_an_omission(check):
    assert "does not have" in check("alarm", "alarm goes high on a fault")[2][0]
