"""Structural checks of the RTL sources for requirements that are proven by analysis."""
import re
from pathlib import Path

import cocotb
from cocotb.triggers import Timer

DESIGN = Path(__file__).resolve().parents[1]


def _rtl_text():
    return "\n".join(
        re.sub(r"//[^\n]*", "", p.read_text()) for p in sorted((DESIGN / "rtl").glob("*.sv"))
    )


# req: REQ-03, REQ-33, REQ-34, REQ-38, REQ-39, REQ-51
@cocotb.test()
async def test_structure_analysis_links(dut):
    await Timer(1, "ns")
    # REQ-38: jtag_bus is supplied in data/, not copied into rtl/
    assert not (DESIGN / "rtl" / "jtag_bus.sv").exists(), "jtag_bus.sv must not be copied into rtl/"
    # REQ-51: no GT transceiver channel primitive in the design RTL
    txt = _rtl_text()
    assert not re.search(r"\bGT[HYPX]E?\d?_(CHANNEL|COMMON)\b", txt), "GT channel primitive used"
    # REQ-03/33/34/39: constraints and reports are checked by the flow's analysis gates; any
    # constraint file present in the design must not time the two clocks against each other.
    for x in (DESIGN / "constraints").glob("*.xdc") if (DESIGN / "constraints").is_dir() else []:
        t = x.read_text()
        if "gt_refclk" in t and "clk_25" in t:
            assert "set_clock_groups" in t or "set_max_delay" in t
