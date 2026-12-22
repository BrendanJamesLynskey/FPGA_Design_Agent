"""Brief 351: the Quartus back end, part 1: the DE10-Lite board file, vendor dispatch and project generation. Written before the code
(committed failing first). No Quartus is needed: these tests read and write files only.

What they pin down:
* the board file says which vendor's flow builds it (``flow: quartus``); every board without the key is a Vivado board, so the Vivado path
  is unchanged for every existing design;
* ``flow/run_vivado.sh`` hands a Quartus board's design to ``flow/quartus/run_quartus.sh`` before it looks for Vivado;
* the project generator writes the device, family, top, sources, SDC and one location and one I/O standard per top-level port bit
  found in the board's pin list, and lists (never invents) a port the board does not have.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from flow import vendor  # noqa: E402
from flow.quartus import project as qp  # noqa: E402

BOARD = ROOT / "boards" / "de10_lite"


# ---- the board file -----------------------------------------------------------------------------------------------------

def test_de10_lite_board_file_names_the_quartus_flow_and_the_device():
    b = yaml.safe_load((BOARD / "board.yaml").read_text())
    assert b["flow"] == "quartus"
    assert b["part"] == "10M50DAF484C7G" and b["family"] == "MAX 10"
    assert b["clock"]["port"] == "MAX10_CLK1_50" and b["clock"]["pin"] == "P11" and b["clock"]["freq_mhz"] == 50


def test_de10_lite_pins_have_provenance_and_no_pin_is_used_twice():
    pins = qp.board_pins("de10_lite")
    # counts from the user manual's tables 3-2 to 3-8
    def n(prefix):
        return sum(1 for p in pins if p.startswith(prefix))
    assert (n("LEDR["), n("SW["), n("KEY["), n("HEX"), n("GPIO["), n("ARDUINO_IO[")) == (10, 10, 2, 48, 36, 16)
    assert {"MAX10_CLK1_50", "MAX10_CLK2_50", "ADC_CLK_10", "ARDUINO_RESET_N"} <= set(pins)
    seen: dict[str, str] = {}
    for port, p in pins.items():
        assert p["pin"] not in seen, f"{port} and {seen.get(p['pin'])} share pin {p['pin']}"
        seen[p["pin"]] = port
        assert p["iostandard"] in ("3.3-V LVTTL", "3.3 V SCHMITT TRIGGER"), port
        assert p["source"]["doc"] == "UM" and p["source"]["table"].startswith("Table 3-") and p["source"]["pages"], port
    assert pins["KEY[0]"]["pin"] == "B8" and pins["LEDR[9]"]["pin"] == "B11" and pins["HEX5[7]"]["pin"] == "L19"


def test_every_vivado_board_stays_a_vivado_board():
    for f in sorted((ROOT / "boards").glob("*/board.yaml")):
        want = "quartus" if f.parent.name == "de10_lite" else "vivado"
        assert vendor.vendor_for_board(f.parent.name) == want, f.parent.name
    assert vendor.vendor_for_board(None) == "vivado"


def test_existing_designs_dispatch_to_vivado():
    for d in ("designs/t1_dimmer_counter",):
        assert vendor.vendor_for_design(ROOT / d) == "vivado"


# ---- port parsing ---------------------------------------------------------------------------------------------------------

TOP = """
module de10_top #(
    parameter int          N = 4,
    parameter logic [31:0] BUILD_STAMP = 32'h0
) (
    input  logic        MAX10_CLK1_50,
    input  logic [1:0]  KEY,
    input  logic [9:0]  SW,
    output logic [9:0]  LEDR,
    output logic [7:0]  HEX0, HEX1,
    inout  wire         ARDUINO_RESET_N,
    output logic        NOT_ON_THE_BOARD   // a comment, (with brackets)
);
endmodule
"""


def test_top_ports_expands_buses_bit_by_bit():
    ports = qp.top_ports(TOP, "de10_top")
    names = [p for _, p in ports]
    assert names[:3] == ["MAX10_CLK1_50", "KEY[0]", "KEY[1]"]
    assert "HEX1[7]" in names and "HEX0[0]" in names and "LEDR[9]" in names and "SW[0]" in names
    assert ("inout", "ARDUINO_RESET_N") in ports and ("output", "NOT_ON_THE_BOARD") in ports
    assert len(names) == 1 + 2 + 10 + 10 + 16 + 1 + 1


def test_top_ports_refuses_a_missing_module():
    with pytest.raises(ValueError):
        qp.top_ports(TOP, "other_top")


# ---- project generation ---------------------------------------------------------------------------------------------------

def _design(tmp: Path, top_text: str = TOP, sdc: bool = True) -> Path:
    d = tmp / "d"
    (d / "rtl").mkdir(parents=True)
    (d / "rtl" / "de10_top.sv").write_text(top_text)
    (d / "rtl" / "helper.v").write_text("module helper; endmodule\n")
    rel = d.relative_to(ROOT) if d.is_relative_to(ROOT) else d
    cfg = {"top": "de10_top", "board": "de10_lite", "part": "10M50DAF484C7G",
           "sources": [str(d / "rtl" / "*.sv"), str(d / "rtl" / "*.v")], "constraints": [], "generics": {"N": 8}}
    if sdc:
        (d / "top.sdc").write_text("create_clock -name clk50 -period 20.000 [get_ports MAX10_CLK1_50]\n")
        cfg["constraints"] = [str(d / "top.sdc")]
    (d / "build.yaml").write_text(yaml.safe_dump(cfg))
    del rel
    return d


def test_generate_writes_device_top_sources_sdc_and_one_pin_per_port_bit(tmp_path):
    d = _design(tmp_path)
    out = tmp_path / "build"
    rec = qp.generate(d, out)
    qsf = (out / "de10_top.qsf").read_text()
    assert (out / "de10_top.qpf").read_text().count("PROJECT_REVISION = \"de10_top\"") == 1
    assert 'set_global_assignment -name FAMILY "MAX 10"' in qsf
    assert "set_global_assignment -name DEVICE 10M50DAF484C7G" in qsf
    assert "set_global_assignment -name TOP_LEVEL_ENTITY de10_top" in qsf
    assert f"set_global_assignment -name SYSTEMVERILOG_FILE {d / 'rtl' / 'de10_top.sv'}" in qsf
    assert f"set_global_assignment -name VERILOG_FILE {d / 'rtl' / 'helper.v'}" in qsf
    assert f"set_global_assignment -name SDC_FILE {d / 'top.sdc'}" in qsf
    assert "set_location_assignment PIN_P11 -to MAX10_CLK1_50" in qsf
    # MAX 10: a design with initialised memory (a ROM) is refused by the assembler (error 14703) in the default internal configuration
    # mode; brief 351 found it on t1_pattern_sequencer, so the generator chooses the mode that allows memory initialisation
    assert 'set_global_assignment -name INTERNAL_FLASH_UPDATE_MODE "SINGLE IMAGE WITH ERAM"' in qsf
    assert 'set_instance_assignment -name IO_STANDARD "3.3 V SCHMITT TRIGGER" -to KEY[0]' in qsf
    assert "set_location_assignment PIN_L19 -to HEX5[7]" not in qsf          # HEX5 is not a port of this top
    assert "set_location_assignment PIN_C14 -to HEX0[0]" in qsf
    assert qsf.count("set_location_assignment") == 1 + 2 + 10 + 10 + 16 + 1
    # generics from build.yaml and the build stamp the Vivado flow also sets (the top has BUILD_STAMP)
    assert "set_parameter -name N 8" in qsf
    # a decimal integer (Quartus reads 32'h... in set_parameter as a string; brief 351's first real build showed it truncated)
    assert f"set_parameter -name BUILD_STAMP {int(rec['build_stamp'], 16)}" in qsf
    # the port the board lacks is listed, not invented, so the pins gate can name it
    assert rec["unassigned_ports"] == ["NOT_ON_THE_BOARD"]
    assert rec["vendor"] == "quartus" and rec["board"] == "de10_lite" and rec["top"] == "de10_top"
    assert len(rec["sources_sha256"]) == 64 and rec["build_stamp"] == rec["sources_sha256"][:8]
    assert rec["sdc"] == [str(d / "top.sdc")]


def test_generate_without_sdc_says_so(tmp_path):
    rec = qp.generate(_design(tmp_path, sdc=False), tmp_path / "b")
    assert rec["sdc"] == []


def test_generate_refuses_a_vivado_board_and_an_xdc(tmp_path):
    d = _design(tmp_path)
    cfg = yaml.safe_load((d / "build.yaml").read_text())
    (d / "x.xdc").write_text("# xdc\n")
    (d / "build.yaml").write_text(yaml.safe_dump({**cfg, "constraints": [str(d / "x.xdc")]}))
    with pytest.raises(SystemExit, match="XDC"):
        qp.generate(d, tmp_path / "b1")
    (d / "build.yaml").write_text(yaml.safe_dump({**cfg, "board": "nexys_a7_100t", "part": "xc7a100tcsg324-1"}))
    with pytest.raises(SystemExit, match="not a Quartus board"):
        qp.generate(d, tmp_path / "b2")


def test_generate_refuses_a_part_that_is_not_the_boards(tmp_path):
    d = _design(tmp_path)
    cfg = yaml.safe_load((d / "build.yaml").read_text())
    (d / "build.yaml").write_text(yaml.safe_dump({**cfg, "part": "10M08DAF484C8G"}))
    with pytest.raises(SystemExit, match="part"):
        qp.generate(d, tmp_path / "b")


# ---- dispatch through the one build entry point --------------------------------------------------------------------------

def test_run_vivado_hands_a_quartus_design_to_the_quartus_runner(tmp_path):
    d = _design(tmp_path)
    env = {**os.environ, "FDA_QUARTUS_DRYRUN": "1", "VIVADO": "/nonexistent/vivado"}
    r = subprocess.run([str(ROOT / "flow" / "run_vivado.sh"), str(d)], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "run_quartus: dry run" in r.stdout
    assert (d / "build" / "base" / "de10_top.qsf").is_file()
    assert (d / "build" / "base" / "prepare.json").is_file()


def test_the_quartus_runner_refuses_variants_it_does_not_have(tmp_path):
    d = _design(tmp_path)
    env = {**os.environ, "FDA_QUARTUS_DRYRUN": "1"}
    for v in ("ila", "program"):
        r = subprocess.run([str(ROOT / "flow" / "run_vivado.sh"), str(d), v], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
        assert r.returncode != 0 and "Quartus" in r.stderr, v
