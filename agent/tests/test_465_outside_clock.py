"""Brief 465: a request with a clock of its own on a connector. FDA-CON-1 refused ``create_clock`` on every port but the board's oscillator, so stage 1 could not pass for a
design with two clock domains. The hazard the rule is for, a button used as a clock, is still refused. No model, no Vivado."""
from __future__ import annotations

import pytest

from agent.core import constraints as con
from agent.core.session import ROOT

BOARD = ROOT / "boards" / "nexys_a7_100t"
SPEC = {"clocks": [{"name": "sys_clk", "port": "clk"}, {"name": "det_clk", "port": "det_clk"}],
        "ports": [{"name": "clk", "dir": "in", "width": 1}, {"name": "det_clk", "dir": "in", "width": 1}, {"name": "hit", "dir": "in", "width": 1}]}
ASKED = "| `clk` | in |\n| `det_clk` | in | the detector's clock |\n| `hit` | in |\n"


def findings(pin: str, request: str = ASKED, spec: dict = SPEC, board=BOARD) -> list[str]:
    xdc = "\n".join(["set_property -dict { PACKAGE_PIN E3 IOSTANDARD LVCMOS33 } [get_ports { clk }];", "create_clock -name sys_clk -period 10.00 [get_ports { clk }];",
                     f"set_property -dict {{ PACKAGE_PIN {pin} IOSTANDARD LVCMOS33 }} [get_ports {{ det_clk }}];", "create_clock -name det_clk -period 8.00 [get_ports { det_clk }];"])
    return [f["message"] for f in con.check_xdc(xdc, board, spec_ports=con.spec_port_names(spec), spec_clocks=con.spec_clock_port_names(spec),
                                                requested=con.requested_port_names(spec, request)) if f["rule"] == "FDA-CON-1"]


def test_a_clock_the_customer_brings_is_accepted_on_a_clock_capable_connector_pin():
    assert findings("H16") == []                                        # JB[10], IO_L13P_T2_MRCC_15


@pytest.mark.parametrize("pin, what", [("P17", "a clock-capable pin, but a button's"), ("N17", "a button"), ("G16", "the N side of a pair"), ("G13", "no clock pin")])
def test_any_other_pin_is_still_refused_and_the_message_says_where(pin, what):
    got = findings(pin)
    assert len(got) == 1 and "H16 (JB[10])" in got[0] and "BTN" not in got[0], (what, got)


def test_a_clock_the_request_does_not_name_or_the_spec_does_not_declare_is_still_refused():
    assert findings("H16", request="A counter.")
    assert findings("H16", spec={**SPEC, "clocks": SPEC["clocks"][:1]})


def test_a_board_whose_file_does_not_name_the_sites_accepts_none():
    assert con.connector_clock_pins("set_property PACKAGE_PIN H16 [get_ports { JB[10] }];") == {}
