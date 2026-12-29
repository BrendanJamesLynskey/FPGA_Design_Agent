"""Brief 493, mend 1: a signal on a connector keeps its own name. FDA-CON-7 refused ``spi_cs_n`` on a pin of JA and FDA-CON-8 refused the board's name for it, because
spec.yaml says ``spi_cs_n``: no name passed both. The planted cases are each a fault that must still be refused; the last tests are the same rule on a Quartus board."""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path

import pytest
import yaml

from agent.core import constraints as con
from agent.core import constraints_sdc as sdc
from agent.core.session import ROOT, Session
from agent.core.tools import board_constraints, check_constraints
from flow import connector_ports as cp
from flow.quartus import project as qp

NEXYS, DE10 = ROOT / "boards" / "nexys_a7_100t", ROOT / "boards" / "de10_lite"


def port(name: str, role: str = "", direction: str = "input", width: int = 1, **k) -> dict:
    return {"name": name, "direction": direction, "width": width, "board_pin_role": role, **k}


def findings(ports: list[dict], pins: dict[str, str], std: str = "LVCMOS33") -> dict[str, list[str]]:
    """``{port: [rule]}`` of design.xdc with ``pins`` and of a top that has the same names, for a spec with ``ports``."""
    spec = {"ports": ports}
    tied, names = cp.ties(spec, NEXYS), con.spec_port_names(spec)
    lines = [f"set_property -dict {{ PACKAGE_PIN {pin}  IOSTANDARD {std} }} [get_ports {{ {p} }}];" for p, pin in pins.items()]
    out: dict[str, list[str]] = {}
    for f in con.check_xdc("\n".join(lines), NEXYS, spec_ports=names, spec_clocks=con.spec_clock_port_names(spec), tied=tied):
        out.setdefault(list(pins)[f["line"] - 1], []).append(f["rule"])
    for f in con.check_top_ports("top", {p.split("[")[0] for p in pins}, names, None, NEXYS, shell=False, tied=tied):
        out.setdefault("top", []).append(f["rule"])
    return out


# ---- clean: one name passes both rules --------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("role", ["JA[1]", "JA pin 1", "pmod_ja_pin_1", "Pmod JA pin 1 (chip select)", "pin 1 of Pmod JA", "JA1", "chip select, JA[1] (pin C17)"])
def test_a_port_tied_to_a_connector_pin_keeps_its_own_name(role):
    assert findings([port("spi_cs_n", role)], {"spi_cs_n": "C17"}) == {}


def test_a_bus_is_tied_bit_by_bit():
    p = [port("level", "Pmod JA, pins 2 to 4", width=3)]
    assert findings(p, {"level[0]": "D18", "level[1]": "E18", "level[2]": "G17"}) == {}
    assert findings(p, {"level[0]": "E18", "level[1]": "D18", "level[2]": "G17"}) == {"level[0]": ["FDA-CON-3"], "level[1]": ["FDA-CON-3"]}


@pytest.mark.parametrize("role, tied", [
    ("JA pins 1 and 2 (bit 0 = JA1)", True), ("JA pin 1 and pin 2, LSB on pin 1", True), ("JA pins 1-2, MSB on pin 2", True), ("JA[1] to JA[2]", True), ("JA1 and JA2", True),
    ("JA pins 1 and 2 (bit 0 = JA2)", False), ("JA pins 1 and 2, LSB on pin 2", False), ("JA pins 1-2, MSB first", False), ("JA pins 1 and 2 or JB pins 1 and 2", False)])
def test_the_order_of_a_bus_is_the_one_its_role_says(role, tied):
    got = findings([port("pair", role, width=2)], {"pair[0]": "C17", "pair[1]": "D18"})
    assert (got == {}) is tied, got


@pytest.mark.parametrize("role", ["not JA pin 1", "JA pin 1 is reserved, do not use", "formerly JA pin 1, now JB", "mirrors the signal on JA pin 1", "clocked by the strobe on JA pin 1",
                                  "data from sensor C17", "JA pin 1 is taken by the fault flag, so it goes elsewhere", "on the header, e.g. JA[1]",
                                  "close to the switch which sits on JA[1]", "JA pin 1 (to be confirmed)", "receiver output; the transmit line is on JA pin 1", "any pin of JA, JA pin 1 suggested", "JA pin 1, or JB", "JB, by way of JA pin 1"])
def test_a_role_that_speaks_of_another_signals_pin_ties_nothing(role):
    assert cp.ties({"ports": [port("x", role)]}, NEXYS) == {}


def test_fields_that_disagree_tie_nothing_and_a_connector_with_a_number_ties():
    def tied(**e):
        return [p.port for p in cp.ties({"ports": [{"name": "x", "direction": "input", "width": 1, **e}]}, NEXYS).values()]
    assert tied(role="JA pin 1", connector="JB") == tied(role="JA pin 1", pin=2) == tied(role="JA pin 1", resource="LED0") == tied(role="JA pin 1", connector="JA", pin=2) == []
    assert tied(connector="JA", pin=2) == ["JA[2]"] and tied(role="chip select", pin="C17") == ["JA[1]"]
    assert tied(role=["JA pin 1"]) == ["JA[1]"] and tied(role=5) == tied(role={"a": 1}) == []


def test_a_slice_of_a_bus_is_its_own_bits_and_a_bit_said_twice_is_not_tied():
    low, high = port("d[3:0]", "JA pins 1 to 4", width=4), port("d[7:4]", "JB pins 1 to 4", width=4)
    t = cp.ties({"ports": [low, high]}, NEXYS)
    assert {k: p.port for k, p in t.items()} == {**{f"d[{i}]": f"JA[{i + 1}]" for i in range(4)}, **{f"d[{i + 4}]": f"JB[{i + 1}]" for i in range(4)}}
    assert cp.ties({"ports": [low, {**high, "name": "d[3:0]"}]}, NEXYS) == {}


@pytest.mark.parametrize("words", ["reversed", "in descending order", "pin 1 is d[3]", "d[0] on pin 4", "d0 on pin 4", "d[3] first", "highest bit on pin 1", "MSB..LSB", "MSB to LSB", "pin 4 is bit 0", "MSB on JA pin 1 and LSB on JA pin 3",
                                   "bit 3 on JA1 while bit 0 on JA3", "LSB at pin 3 and MSB at pin 1"])
def test_an_order_against_the_list_ties_nothing(words):
    assert cp.ties({"ports": [port("d", f"JA pins 1 to 4, {words}", width=4)]}, NEXYS) == {}


def test_a_list_against_the_numbers_is_taken_in_its_own_order():
    for role in ("block on Pmod JA: bit 0 on JA pin 4, bit 1 on pin 3, bit 2 on pin 2, bit 3 on pin 1", "probes on JA: MSB on pin 1, then pins 2, 3, LSB on pin 4",
                 "bit 3 on JA[1], bit 2 on JA[2], bit 1 on JA[3], bit 0 on JA[4]"):
        assert [p.port for p in cp.ties({"ports": [port("lv", role, width=4)]}, NEXYS).values()] == ["JA[4]", "JA[3]", "JA[2]", "JA[1]"], role
    assert [p.port for p in cp.ties({"ports": [port("lv", "bit0..bit3 on JA pins 4, 3, 2, 1 respectively", width=4)]}, NEXYS).values()] == ["JA[4]", "JA[3]", "JA[2]", "JA[1]"]


def test_a_header_pin_by_the_shields_name():
    assert [p.pin for p in cp.ties({"ports": [port("lv", "switches on header IO8 and IO9 (bit 0 = IO8)", width=2)]}, ROOT / "boards" / "arty_s7_50").values()] == ["R15", "T15"]
    t = cp.ties({"ports": [port("duty", "header ck_io[5:2]; bit 0 on IO5, bit 3 on IO2", width=4)]}, ROOT / "boards" / "arty_a7_35t")
    assert [t[f"duty[{i}]"].port for i in range(4)] == ["ck_io5", "ck_io4", "ck_io3", "ck_io2"]
    assert len(cp.ties({"ports": [port("coil", "driver inputs on shield pins IO8..IO11", width=4)]}, ROOT / "boards" / "arty_a7_35t")) == 4


def test_a_clock_on_the_cable_does_not_hide_the_boards_own_clock():
    ports = [port("clk", "100 MHz clock"), port("sck", "serial clock, JA[4]")]
    assert findings(ports, {"clk": "E3", "sck": "G17"}) == {}


# ---- planted: still refused ---------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("ports, pins, want", [
    ([port("cs_n", "JA[1]")], {"cs_n": "D18"}, {"cs_n": ["FDA-CON-3"]}),                                            # another pin of the same connector
    ([port("cs_n", "JA[1]")], {"cs_n": "H17"}, {"cs_n": ["FDA-CON-3"]}),                                            # an LED's pin
    ([port("a", "JA[1]"), port("b", "JA[1]")], {"a": "C17", "b": "C17"}, {"b": ["FDA-CON-4"]}),                     # one pin, two ports
    ([port("ja_1", "JA[1]")], {"ja_1": "C17"}, {"ja_1": ["FDA-CON-7"]}),                                            # near misses of a board name
    ([port("led3", "JA[1]", "output")], {"led3": "C17"}, {"led3": ["FDA-CON-7"]}),
    ([port("cs_n", "chip select")], {"cs_n": "C17"}, {"cs_n": ["FDA-CON-7"]}),                                      # tied to no pin
    ([port("cs_n", "JA[1] or JA[2]")], {"cs_n": "C17"}, {"cs_n": ["FDA-CON-7"]}),
    ([port("cs_n", "JA pin 1 or pin 4")], {"cs_n": "C17"}, {"cs_n": ["FDA-CON-7"]}),
    ([port("cs_n", "JA[5]")], {"cs_n": "C17"}, {"cs_n": ["FDA-CON-7"]}),                                            # pin 5 is ground
    ([port("cs_n", "chip select", note="on JA[1]")], {"cs_n": "C17"}, {"cs_n": ["FDA-CON-7"]}),                     # a note is prose
    ([port("alarm_out", "LED[0]", "output")], {"alarm_out": "H17"}, {"alarm_out": ["FDA-CON-7"]}),                  # renamed fixed peripherals
    ([port("limit", "SW[0]")], {"limit": "J15"}, {"limit": ["FDA-CON-7"]}),
    ([port("cs_n", "JA[1], shown on LED[0]")], {"cs_n": "C17"}, {"cs_n": ["FDA-CON-7"]}),
])
def test_what_was_refused_stays_refused(ports, pins, want):
    assert findings(ports, pins) == want


def test_the_boards_name_on_the_top_is_told_the_route_that_passes():
    spec = {"ports": [port("spi_cs_n", "JA[1]")]}
    f = con.check_top_ports("top", {"JA1"}, ["spi_cs_n"], None, NEXYS, shell=False, tied=cp.ties(spec, NEXYS))
    assert [x["rule"] for x in f] == ["FDA-CON-8"] and "keeps its own name" in f[0]["message"] and "C17" in f[0]["message"]


@pytest.mark.parametrize("board, role, pin", [("basys3", "JA pin 1", "J1"), ("basys3", "JA[1]", "L2"), ("arty_a7_35t", "ck_io3", "T11"), ("zedboard", "JA7", "AB11"),
                                              ("pynq_z2", "PMODA pin 1", "Y18"), ("de10_lite", "ARDUINO_IO[10]", "AB19"), ("de10_lite", "Arduino header pin 0", "AB5")])
def test_a_connector_pin_is_its_printed_number_and_brackets_are_the_board_files_index(board, role, pin):
    assert cp.ties({"ports": [port("x", role)]}, ROOT / "boards" / board)["x"].pin == pin


# ---- the tools, and the Quartus back end ------------------------------------------------------------------------------------------------------
@pytest.fixture
def design():
    d = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}" / "reader"
    (d / "rtl").mkdir(parents=True)
    yield d
    shutil.rmtree(d.parent, ignore_errors=True)


def write(d: Path, board: str, part: str, clock: str, role: str, con_file: str) -> Session:
    (d / "spec.yaml").write_text(yaml.safe_dump({"board": board, "ports": [port(clock, "board clock"), port("cs_n", role)]}))
    (d / "rtl" / "reader.sv").write_text(f"module reader (\n    input  logic {clock},\n    input  logic cs_n\n);\nendmodule\n")
    rel = d.relative_to(ROOT).as_posix()
    (d / "build.yaml").write_text(yaml.safe_dump({"top": "reader", "part": part, "board": board, "sources": [f"{rel}/rtl/*.sv"], "constraints": [f"{rel}/{con_file}"]}))
    (d / "NO_SHELL").write_text("")
    return Session(design=d, board=board)


def names(r: dict) -> set[str]:
    return {f["rule"] for f in r["findings"] if f["rule"] in ("FDA-CON-3", "FDA-CON-4", "FDA-CON-7", "FDA-CON-8")}


def test_the_vivado_tools_accept_the_ports_own_name(design):
    s = write(design, "nexys_a7_100t", "xc7a100tcsg324-1", "CLK100MHZ", "JA[1]", "design.xdc")
    m = [{"resource": "clk100", "port": "CLK100MHZ"}, {"resource": "ja[1]", "port": "cs_n"}]
    assert not names(board_constraints(s, map=m)) and not names(check_constraints(s))
    board_constraints(s, map=[m[0], {"resource": "ja[2]", "port": "cs_n"}])
    assert names(check_constraints(s)) == {"FDA-CON-3"}


def test_quartus_gives_the_tied_port_its_pin(design, tmp_path):
    s = write(design, "de10_lite", "10M50DAF484C7G", "MAX10_CLK1_50", "ARDUINO_IO[10]", "design.sdc")
    m = [{"resource": "clk50", "port": "MAX10_CLK1_50"}, {"resource": "arduino_io[10]", "port": "cs_n"}]
    r = board_constraints(s, map=m)
    assert "written" in r and r["written"], r["output"]
    assert not names(check_constraints(s))
    rec = qp.generate(design, tmp_path / "out")
    assert rec["unassigned_ports"] == [] and "set_location_assignment PIN_AB19 -to cs_n" in (tmp_path / "out" / "reader.qsf").read_text()
    assert qp.assigned_pins(design)["cs_n"]["port"] == "ARDUINO_IO[10]"


@pytest.mark.parametrize("role", ["chip select", "KEY[0]"])
def test_quartus_still_refuses_a_port_tied_to_no_connector_pin(design, tmp_path, role):
    s = write(design, "de10_lite", "10M50DAF484C7G", "MAX10_CLK1_50", role, "design.sdc")
    (design / "design.sdc").write_text("create_clock -name clk50 -period 20.000 [get_ports {MAX10_CLK1_50}]\nderive_clock_uncertainty\n")
    assert names(check_constraints(s)) == {"FDA-CON-7"} and qp.generate(design, tmp_path / "out")["unassigned_ports"] == ["cs_n"]


def test_the_spec_test_role_is_told_the_names_only_when_there_are_some(design):
    from agent.graph.spectest import own_names_text
    write(design, "nexys_a7_100t", "xc7a100tcsg324-1", "CLK100MHZ", "JA[1]", "design.xdc")
    assert "cs_n (board pin JA[1])" in own_names_text(design, "nexys_a7_100t")
    write(design, "nexys_a7_100t", "xc7a100tcsg324-1", "CLK100MHZ", "chip select", "design.xdc")
    assert own_names_text(design, "nexys_a7_100t") == ""
