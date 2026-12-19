"""Brief 336: transceiver pins in the board pin data, so a declared GT reference clock can be placed, and the checks that go with it.

The chain that stopped 335's p6 r6 at stage 3: no MGTREFCLK pin in the board data -> the port has no pin -> FDA-CON-1 refuses create_clock on
the port -> the clock on the IBUFDS_GTE4 input pin is an invalid primary clock (TIMING-3). These tests fix the first three links and the
stage 1 check that would have caught it."""
from __future__ import annotations

import copy
import hashlib
from pathlib import Path

import pytest
import yaml

from agent.core import constraints as con
from flow import architecture as A
from tools import board_pins_import as imp

ROOT = Path(__file__).resolve().parents[2]
KR = ROOT / "boards" / "kr260"

SRC = """\
set_property -dict { PACKAGE_PIN C3 IOSTANDARD LVCMOS18 } [get_ports { clk_in }];
set_property -dict { PACKAGE_PIN Y6 } [get_ports { mgt_refclk_p }];
set_property -dict { PACKAGE_PIN Y5 } [get_ports { mgt_refclk_n }];
set_property -dict { PACKAGE_PIN T2 } [get_ports { mgt_rx_p }];
set_property -dict { PACKAGE_PIN H9 } [get_ports { mystery }];
"""


def spec_for(tmp_path, with_gt=True):
    (tmp_path / "SRC").write_text(SRC)
    spec = {"board": "x", "out": "x.xdc", "title": "t",
            "sources": [{"id": "SRC", "url": "file:///x", "sha256": hashlib.sha256(SRC.encode()).hexdigest(), "format": "xdc", "licence": "own",
                         "use": "test"}],
            "iostandard": {"default": None}}
    if with_gt:
        spec["gt_pins"] = {"match": [r"^mgt_"], "quad": 224, "source": "the part's package pin table"}
    return spec


def test_import_writes_dedicated_pins_with_no_standard_and_the_quad(tmp_path):
    text = imp.build(spec_for(tmp_path), tmp_path)
    import re
    assert re.search(r"#set_property -dict \{ PACKAGE_PIN Y6\s+\} \[get_ports \{ mgt_refclk_p \}\]", text)
    assert "dedicated transceiver pin" in text and "quad 224" in text and "no I/O standard" in text
    assert "IOSTANDARD" not in "".join(l for l in text.splitlines() if "mgt_refclk_p" in l and l.startswith("#set_property"))
    assert re.search(r"PACKAGE_PIN T2\s+\} \[get_ports \{ mgt_rx_p \}\]", text)


def test_import_still_never_invents_a_standard_for_any_other_pin(tmp_path):
    text = imp.build(spec_for(tmp_path), tmp_path)
    assert "mystery" not in "".join(l for l in text.splitlines() if l.startswith("#set_property"))
    assert "mystery on H9" in text and "a standard is never invented" in text


def test_without_the_gt_class_the_old_output_is_unchanged(tmp_path):
    text = imp.build(spec_for(tmp_path, with_gt=False), tmp_path)
    assert "mgt_refclk_p" not in "".join(l for l in text.splitlines() if l.startswith("#set_property"))


def test_kr260_pin_file_has_the_sfp_transceiver_pins_from_board_data():
    gt = con.parse_gt_pins((KR / "kr260-pins.xdc").read_text())
    assert gt["sfp_mgt_refclk_p"]["pin"] == "Y6" and gt["sfp_mgt_refclk_n"]["pin"] == "Y5"
    assert gt["sfp_rx_p"]["pin"] == "T2" and gt["sfp_rx_n"]["pin"] == "T1"
    assert gt["sfp_tx_p"]["pin"] == "R4" and gt["sfp_tx_n"]["pin"] == "R3"
    assert all(v["quad"] == "224" for v in gt.values())
    b = yaml.safe_load((KR / "board.yaml").read_text())["gt"]["sfp"]["refclk"]
    assert (b["p"], b["n"]) == ("Y6", "Y5")                      # the pin file agrees with board.yaml


def test_the_other_boards_pin_files_name_no_transceiver_pin_without_a_source():
    for b in ("adalm_pluto", "aup_zu3", "pynq_z2", "redpitaya_stemlab_125_14", "ultra96_v2", "zcu104", "zedboard"):
        assert not con.parse_gt_pins((ROOT / "boards" / b / f"{b}-pins.xdc").read_text()), b


def test_board_constraints_places_a_gt_resource_with_no_iostandard():
    r = con.generate_xdc(KR, [{"resource": "sfp_mgt_refclk_p", "port": "gt_refclk_p"}, {"resource": "sfp_mgt_refclk_n", "port": "gt_refclk_n"}])
    assert not r.get("errors"), r
    lines = [l for l in r["xdc"].splitlines() if "PACKAGE_PIN" in l]
    assert any("PACKAGE_PIN Y6" in l and "gt_refclk_p" in l and "IOSTANDARD" not in l for l in lines), lines
    assert any("PACKAGE_PIN Y5" in l and "gt_refclk_n" in l and "IOSTANDARD" not in l for l in lines), lines
    assert "create_clock" not in r["xdc"]                        # the frequency is the design's to state


CLK = "set_property -dict { PACKAGE_PIN C3 IOSTANDARD LVCMOS18 } [get_ports { clk_25 }];\n"
PINS = ("set_property -dict { PACKAGE_PIN Y6 } [get_ports { gt_refclk_p }];\n"
        "set_property -dict { PACKAGE_PIN Y5 } [get_ports { gt_refclk_n }];\n")


def con1(xdc):
    return [f for f in con.check_xdc(xdc, KR) if f["rule"] == "FDA-CON-1"]


def test_con1_accepts_create_clock_on_a_port_placed_on_the_mgtrefclk_p_pin():
    assert not con1(CLK + PINS + "create_clock -name gt_refclk -period 6.400 [get_ports {gt_refclk_p}]\n")


def test_con1_still_refuses_a_clock_on_an_unplaced_or_unknown_port():
    f = con1(CLK + "create_clock -name gt_refclk -period 6.400 [get_ports {gt_refclk_p}]\n")
    assert f and "gt_refclk_p" in f[0]["message"]
    assert con1(CLK + "create_clock -name x -period 10 [get_ports {some_other}]\n")
    assert con1(CLK + "set_property -dict { PACKAGE_PIN B7 } [get_ports { some_other }];\ncreate_clock -name x -period 10 [get_ports {some_other}]\n")


def test_con1_refuses_a_clock_on_the_n_pin_and_says_where_a_gt_reference_clock_goes():
    f = con1(CLK + PINS + "create_clock -name gt_refclk -period 6.4 [get_ports {gt_refclk_n}]\n")
    assert f
    f = con1(CLK + "create_clock -name x -period 10 [get_ports {nowhere}]\n")
    m = f[0]["message"]
    assert "MGTREFCLK" in m and "IBUFDS_GTE" in m and "port" in m      # the repair text: constrain the port, never the buffer pin


def test_an_iostandard_on_a_dedicated_transceiver_pin_is_a_finding():
    f = con.check_xdc(CLK + "set_property -dict { PACKAGE_PIN Y6 IOSTANDARD LVDS } [get_ports { gt_refclk_p }];\n", KR)
    assert any("transceiver" in x["message"] and x["rule"] == "FDA-CON-3" for x in f), f


def test_the_gt_refclk_fix_line_says_port_not_buffer_pin():
    from flow import known_constraints as kc
    src = Path(kc.__file__).read_text()
    assert "never on the IBUFDS_GTE" in src or "not on the buffer" in src


# ---- stage 1: board planning ---------------------------------------------------------------------------------------------------------

ARCH = {"blocks": [{"name": "top", "function": "x"}], "interfaces": [],
        "clock_domains": [{"name": "sys", "clock": "clk_25", "freq_mhz": 25.0},
                          {"name": "xcvr_ref", "clock": "gt_refclk_p", "freq_mhz": 156.25, "gt_refclk": True}],
        "crossings": []}


def test_stage1_passes_when_the_board_can_place_the_declared_reference_clock():
    assert A.gt_refclk_board_problems(ARCH, KR) == []


def test_stage1_names_the_port_and_the_boards_mgtrefclk_pins_when_it_cannot(tmp_path):
    problems = A.gt_refclk_board_problems(ARCH, ROOT / "boards" / "zedboard")
    assert problems and "gt_refclk_p" in problems[0] and "no MGTREFCLK" in problems[0]
    b = tmp_path / "kr"
    b.mkdir()
    (b / "board.yaml").write_text((KR / "board.yaml").read_text())
    (b / "kr260-pins.xdc").write_text("\n".join(l for l in (KR / "kr260-pins.xdc").read_text().splitlines() if "mgt_refclk" not in l) + "\n")
    p = A.gt_refclk_board_problems(ARCH, b)
    assert p and "gt_refclk_p" in p[0] and "Y6" in p[0] and "Y5" in p[0] and "board pin data" in p[0]


def test_stage1_refuses_more_reference_clocks_than_the_board_has_pairs():
    a = copy.deepcopy(ARCH)
    a["clock_domains"].append({"name": "xcvr_ref2", "clock": "gt_refclk2_p", "freq_mhz": 156.25, "gt_refclk": True})
    p = A.gt_refclk_board_problems(a, KR)
    assert p and "gt_refclk2_p" in p[0]


def test_stage1_ignores_a_domain_that_does_not_declare_it():
    a = copy.deepcopy(ARCH)
    a["clock_domains"][1]["gt_refclk"] = False
    assert A.gt_refclk_board_problems(a, ROOT / "boards" / "zedboard") == []


def test_check_design_with_a_board_reports_it(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    (d / "architecture.yaml").write_text(yaml.safe_dump(ARCH))
    (d / "ARCHITECTURE.md").write_text("x")
    assert not any("MGTREFCLK" in e for e in A.check_design(d, board_dir=KR)["errors"])
    r = A.check_design(d, board_dir=ROOT / "boards" / "zedboard")
    assert any("gt_refclk_p" in e and "MGTREFCLK" in e for e in r["errors"])
