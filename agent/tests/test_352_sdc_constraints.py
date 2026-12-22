"""Brief 352, item 1: on a board Quartus builds, the constraints stage writes and checks an SDC, never an XDC. Written before the code.

No Quartus is needed: the designs here are small synthetic fixtures and the tools read and write files only."""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from agent.core import constraints_sdc as cs
from agent.core import tools as T
from agent.core.session import Session
from flow.quartus import project as qp

ROOT = Path(__file__).resolve().parents[2]
BOARD = ROOT / "boards" / "de10_lite"

TOP = """module t352_top (
    input  logic       MAX10_CLK1_50,
    input  logic [1:0] KEY,
    input  logic       ARDUINO_IO0,
    output logic       ARDUINO_IO1,
    output logic [9:0] LEDR{extra}
);
  assign LEDR = {{8'h0, KEY}};
  assign ARDUINO_IO1 = ARDUINO_IO0;
endmodule
"""
MAP = [{"resource": "clk50", "port": "MAX10_CLK1_50"}, {"resource": "key[0:1]", "port": "KEY"}, {"resource": "ledr[0:9]", "port": "LEDR"},
       {"resource": "uart_rx", "port": "ARDUINO_IO0"}, {"resource": "uart_tx", "port": "ARDUINO_IO1"}]


@pytest.fixture
def design(tmp_path):
    """A design directory inside a root that borrows the repository's boards, flow and tools by link."""
    root = tmp_path / "root"
    root.mkdir()
    for n in ("boards", "flow", "tools", "shell", "agent"):
        (root / n).symlink_to(ROOT / n)
    d = root / "designs" / "t352"
    (d / "rtl").mkdir(parents=True)
    (d / "rtl" / "t352_top.sv").write_text(TOP.format(extra=""))
    (d / ".no_shell").write_text("")
    (d / "build.yaml").write_text(yaml.safe_dump({"top": "t352_top", "part": "10M50DAF484C7G", "board": "de10_lite", "sources": ["designs/t352/rtl/*.sv"],
                                                  "constraints": ["designs/t352/design.sdc"], "generics": {}}))
    return d


def session(d: Path) -> Session:
    return Session(design=d, root=d.parents[1], board="de10_lite")


# ---- names --------------------------------------------------------------------------------------------------------------

def test_a_connector_bit_may_be_written_as_a_scalar_and_nothing_else_may():
    pins = qp.board_pins("de10_lite")
    assert qp.board_port("ARDUINO_IO0", pins) == "ARDUINO_IO[0]" and qp.board_port("GPIO35", pins) == "GPIO[35]"
    assert qp.board_port("LEDR[3]", pins) == "LEDR[3]"
    assert qp.board_port("LEDR3", pins) is None and qp.board_port("GPIO36", pins) is None and qp.board_port("led", pins) is None


def test_the_project_places_a_scalar_connector_port_under_its_own_name(design, tmp_path, monkeypatch):
    monkeypatch.setattr(qp, "ROOT", design.parents[1])
    (design / "design.sdc").write_text(cs.generate_sdc(BOARD, MAP)["sdc"])
    rec = qp.generate(design, tmp_path / "out")
    qsf = (tmp_path / "out" / "t352_top.qsf").read_text()
    assert rec["unassigned_ports"] == []
    assert "-to ARDUINO_IO0\n" in qsf and f"PIN_{qp.board_pins('de10_lite')['ARDUINO_IO[0]']['pin']} -to ARDUINO_IO0" in qsf


# ---- the generator ------------------------------------------------------------------------------------------------------

def test_generated_sdc_has_the_clock_the_uncertainty_and_every_slow_port():
    r = cs.generate_sdc(BOARD, MAP)
    assert r["ok"], r["errors"]
    t = r["sdc"]
    assert "create_clock -name clk50 -period 20.000 [get_ports {MAX10_CLK1_50}]" in t
    assert "derive_pll_clocks" in t and "derive_clock_uncertainty" in t
    assert "set_property" not in t and "PACKAGE_PIN" not in t
    for p in ("KEY[*]", "ARDUINO_IO0"):
        assert f"set_input_delay -clock clk50 0.000 [get_ports {{{p}}}]" in t and f"set_false_path -from [get_ports {{{p}}}]" in t
    for p in ("LEDR[*]", "ARDUINO_IO1"):
        assert f"set_output_delay -clock clk50 0.000 [get_ports {{{p}}}]" in t and f"set_false_path -to [get_ports {{{p}}}]" in t
    assert r["ports"] == {"MAX10_CLK1_50": 1, "KEY": 2, "LEDR": 10, "ARDUINO_IO0": 1, "ARDUINO_IO1": 1}
    assert cs.check_sdc(t, BOARD) == [] and cs.check_sdc_safety(t) == []


def test_a_port_with_another_name_is_refused_with_the_name_to_use():
    r = cs.generate_sdc(BOARD, [{"resource": "ledr[0:9]", "port": "led"}])
    assert not r["ok"] and "LEDR" in r["errors"][0] and "led" in r["errors"][0]


def test_a_port_that_is_not_slow_gets_no_invented_delay_and_is_named():
    r = cs.generate_sdc(BOARD, MAP + [{"resource": "gpio[4]", "port": "GPIO4"}])
    assert r["ok"] and r["needs_timing"] == ["GPIO4"] and "[get_ports {GPIO4}]" not in r["sdc"]


# ---- the checker --------------------------------------------------------------------------------------------------------

GOOD = cs.generate_sdc(BOARD, MAP)["sdc"] if cs.generate_sdc(BOARD, MAP)["ok"] else ""


@pytest.mark.parametrize("old, new, rule", [
    ("[get_ports {MAX10_CLK1_50}]", "[get_ports {KEY[0]}]", "FDA-CON-1"),
    ("-period 20.000", "-period 10.000", "FDA-SDC-2"),
    ("derive_clock_uncertainty\n", "\n", "FDA-SDC-3"),
    ("{LEDR[*]}", "{LED[*]}", "FDA-CON-7"),
    ("set_output_delay -clock clk50 0.000 [get_ports {LEDR[*]}]", "set_output_delay -clock clk50 3.000 [get_ports {LEDR[*]}]", "FDA-CON-11"),
])
def test_one_seeded_fault_each(old, new, rule):
    assert old in GOOD
    assert rule in {x["rule"] for x in cs.check_sdc(GOOD.replace(old, new), BOARD)}


def test_an_uncommented_false_path_is_a_finding():
    assert "FDA-CON-5" in {x["rule"] for x in cs.check_sdc("\n" * 9 + "set_false_path -from [get_ports {KEY[*]}]\n", BOARD)}


def test_xdc_commands_and_code_in_an_sdc_are_refused():
    assert "FDA-SDC-1" in {x["rule"] for x in cs.check_sdc_safety("set_property PACKAGE_PIN P11 [get_ports {MAX10_CLK1_50}]\n")}
    for bad in ("exec ls", "source x.tcl", "set a [exec ls]", "set_false_path -from [get_ports $x]", "post_message hello", "set x 5"):
        assert cs.check_sdc_safety(bad + "\n"), bad
    assert cs.check_sdc_safety("create_generated_clock -name d -source [get_ports {MAX10_CLK1_50}] -divide_by 2 [get_registers {q}]\n") == []


# ---- the tools ----------------------------------------------------------------------------------------------------------

def test_board_constraints_writes_design_sdc_and_no_xdc(design):
    s = session(design)
    assert "ledr[0:9]" in T.board_constraints(s)["output"]
    r = T.board_constraints(s, map=MAP)
    assert r["ok"] and r["written"].endswith("design.sdc") and (design / "design.sdc").is_file() and not (design / "design.xdc").exists()
    assert T.check_constraints(s)["ok"], T.check_constraints(s)["output"]


def test_an_xdc_in_a_quartus_design_is_an_error_not_ignored(design, monkeypatch):
    monkeypatch.setattr(qp, "ROOT", design.parents[1])
    s = session(design)
    T.board_constraints(s, map=MAP)
    (design / "design.xdc").write_text("create_clock -period 20 [get_ports MAX10_CLK1_50]\n")
    r = T.check_constraints(s)
    assert not r["ok"] and "FDA-SDC-1" in r["output"] and "design.xdc" in r["output"]
    b = T.build(s, until="synth")
    assert not b["ok"] and "design.xdc" in b["output"] and not (design / "build" / "base").exists()
    with pytest.raises(SystemExit, match="design.xdc"):          # the flow refuses it too, whoever calls it
        qp.generate(design, design / "build" / "x")


def test_a_top_port_with_no_constraint_stops_the_build_before_synthesis(design):
    s = session(design)
    T.board_constraints(s, map=MAP)
    (design / "rtl" / "t352_top.sv").write_text(TOP.format(extra=",\n    output logic [7:0] HEX0"))
    s.stage = "constraints"
    r = T.check_constraints(s)
    assert not r["ok"] and "FDA-CON-14" in r["output"] and "HEX0" in r["output"]
    b = T.build(s, until="synth")
    assert not b["ok"] and b["not_run"].startswith("FDA-CON-14")


def test_a_top_port_the_board_does_not_have_is_named(design):
    s = session(design)
    T.board_constraints(s, map=MAP)
    (design / "rtl" / "t352_top.sv").write_text(TOP.format(extra=",\n    output logic BUZZER"))
    r = T.check_constraints(s)
    assert not r["ok"] and "FDA-CON-7" in r["output"] and "BUZZER" in r["output"]


def test_a_spec_port_missing_on_the_top_is_still_a_finding(design):
    s = session(design)
    T.board_constraints(s, map=MAP)
    (design / "spec.yaml").write_text(yaml.safe_dump({"ports": [{"name": "SW", "direction": "input", "width": 10}]}))
    r = T.check_constraints(s)
    assert "FDA-CON-8" in r["output"] and "SW" in r["output"]


def test_a_vivado_board_still_gets_its_xdc(tmp_path):
    from agent.core import constraints as con
    r = con.generate_xdc(ROOT / "boards" / "nexys_a7_100t", [{"resource": "clk100", "port": "CLK100MHZ"}])
    assert r["ok"] and "set_property" in r["xdc"]


def test_the_agent_may_target_the_board():
    from agent.core.boards import board_arg
    assert board_arg("de10_lite") == "de10_lite"


# ---- design.sdc counts wherever design.xdc does -----------------------------------------------------------------------------

def test_the_rtl_role_may_write_design_sdc_and_the_tests_role_may_not(design):
    from agent.core.security import PathJail, SecurityError
    from agent.graph.roles import RoleJail
    assert RoleJail(PathJail(design), "rtl").resolve("design.sdc", write=True).name == "design.sdc"
    with pytest.raises(SecurityError):
        RoleJail(PathJail(design), "tests").resolve("design.sdc", write=True)


def test_an_sdc_edit_makes_a_build_stale_and_not_a_simulation(design):
    from flow import stale_check as sc
    root = design.parents[1]
    (design / "design.sdc").write_text("# a\n")
    b0, s0 = (sc.current_inputs(design, k, root) for k in ("build:base", "sim"))
    (design / "design.sdc").write_text("# b\n")
    assert sc.current_inputs(design, "build:base", root) != b0 and sc.current_inputs(design, "sim", root) == s0


def test_the_review_page_shows_the_sdc_and_the_pins(design, monkeypatch):
    from agent.graph.review import constraints_html
    monkeypatch.setattr(qp, "ROOT", design.parents[1])
    (design / "design.sdc").write_text(cs.generate_sdc(BOARD, MAP)["sdc"])
    h = constraints_html(design, BOARD)
    assert "derive_clock_uncertainty" in h and "P11" in h and "LEDR[9]" in h and "master XDC" not in h
