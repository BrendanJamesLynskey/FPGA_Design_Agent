"""Structural checks of the RTL sources (run inside the cocotb run, no clocks needed)."""
import re
from pathlib import Path

import cocotb
from cocotb.triggers import Timer

D = Path(__file__).resolve().parents[1]


def _rtl():
    return {p.name: p.read_text() for p in sorted((D / "rtl").glob("*.sv"))}


# req: REQ-32
@cocotb.test()
async def test_top_module_name(dut):
    await Timer(1, "ns")
    f = D / "rtl" / "p6_glitchfree_mux_top.sv"
    assert f.exists(), "rtl/p6_glitchfree_mux_top.sv missing"
    assert re.search(r"\bmodule\s+p6_glitchfree_mux_top\b", f.read_text())


# req: REQ-30
@cocotb.test()
async def test_no_gt_transceiver(dut):
    await Timer(1, "ns")
    for name, txt in _rtl().items():
        txt = re.sub(r"//[^\n]*", "", txt)
        assert not re.search(r"\bGT[HYPX]E?[0-9]?_?(CHANNEL|COMMON)\b|\bGT[HYPX]E[234]_(CHANNEL|COMMON)\b", txt), \
            "GT transceiver primitive in " + name


# req: REQ-19
@cocotb.test()
async def test_jtag_bus_unchanged(dut):
    await Timer(1, "ns")
    assert (D / "data" / "jtag_bus.sv").exists(), "data/jtag_bus.sv missing"
    top = (D / "rtl" / "p6_glitchfree_mux_top.sv").read_text()
    assert re.search(r"\bjtag_bus\b", top), "top does not instantiate jtag_bus"
    for name, txt in _rtl().items():
        assert not re.search(r"\bmodule\s+jtag_bus\b", txt), "jtag_bus copied into rtl/ (%s)" % name
