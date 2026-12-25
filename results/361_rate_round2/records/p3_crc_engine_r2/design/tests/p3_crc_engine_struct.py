"""Structural checks of the design files and clock figures (cocotb test, no DUT stimulus)."""
import re
from pathlib import Path

import cocotb

D = Path(__file__).resolve().parents[1]


# req: REQ-06, REQ-07, REQ-14, REQ-27, REQ-28, REQ-29, REQ-30, REQ-31, REQ-32
# structural: file/spec checks backing the analysis-method requirements (timing slack itself is the post_route gate)
@cocotb.test()
async def test_structure_files(dut):
    top = (D / "rtl" / "p3_crc_engine_top.sv").read_text()
    core = (D / "rtl" / "p3_crc_engine_core.sv").read_text()
    assert re.search(r"\bmodule\s+p3_crc_engine_top\b", top), "top module name"
    assert re.search(r"\bmodule\s+p3_crc_engine_core\b", core), "core module name"
    allrtl = "".join(p.read_text() for p in (D / "rtl").glob("*.sv"))
    assert not re.search(r"\bGT[HYPX]E\d|IBUFDS_GTE", allrtl), "no GT transceiver"
    assert not re.search(r"assign\s+sfp_tx_disable|sfp_tx_disable\s*<=", allrtl), "sfp_tx_disable not driven"
    spec = (D / "spec.yaml").read_text()
    assert "pin C3" in spec and re.search(r"freq_mhz:\s*25\b", spec)
    m = re.search(r"name: clk\n\s+freq_mhz:\s*([\d.]+)", spec)
    assert m and float(m.group(1)) == 156.25 and float(m.group(1)) >= 100
