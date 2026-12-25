"""Static checks of the sources and spec for the analysis-method requirements (no simulation needed)."""
import re
from pathlib import Path

import cocotb
from cocotb.triggers import Timer

DESIGN = Path(__file__).resolve().parents[1]


def _rtl_text():
    return {p.name: p.read_text() for p in sorted((DESIGN / "rtl").glob("*.sv"))}


# req: REQ-18
@cocotb.test()
async def test_static_jtag_bus_used(dut):
    await Timer(1, "ns")
    top = _rtl_text().get("p2_bram_rom_top.sv", "")
    assert re.search(r"\bjtag_bus\b", top), "top must instantiate jtag_bus"
    assert not (DESIGN / "rtl" / "jtag_bus.sv").exists(), "jtag_bus must not be copied into rtl/"


# req: REQ-27, REQ-27b
@cocotb.test()
async def test_static_clock_25mhz_c3(dut):
    await Timer(1, "ns")
    spec = (DESIGN / "spec.yaml").read_text()
    assert re.search(r"frequency_mhz:\s*25\b", spec)
    assert re.search(r"pin:\s*C3\b", spec)
    assert re.search(r"clock_period_ns:\s*40\b", spec)


# req: REQ-29
@cocotb.test()
async def test_static_no_gt(dut):
    await Timer(1, "ns")
    for name, txt in _rtl_text().items():
        assert not re.search(r"\b(GT[HYPX]E\d|IBUFDS_GTE\d|GTHE\d_CHANNEL)", txt), f"GT primitive in {name}"
