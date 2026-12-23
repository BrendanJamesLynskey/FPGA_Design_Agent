"""Structural checks of the RTL sources for the analysis-only requirements (text level)."""
import re
from pathlib import Path

import cocotb

RTL = Path(__file__).resolve().parents[1] / "rtl"


def _src(skip_stubs=True):
    out = {}
    for f in sorted(RTL.glob("*.sv")):
        if skip_stubs and "stub" in f.name:
            continue
        txt = f.read_text()
        txt = re.sub(r"//[^\n]*", "", txt)
        txt = re.sub(r"/\*.*?\*/", "", txt, flags=re.S)
        out[f.name] = txt
    return out


# req: REQ-20, REQ-40, REQ-29, REQ-39, REQ-43, REQ-41
@cocotb.test()
async def test_structure_sources(dut):
    srcs = _src()
    top = srcs.get("p1_clkmeter_top.sv")
    assert top is not None, "rtl/p1_clkmeter_top.sv missing"            # REQ-40
    assert re.search(r"\bmodule\s+p1_clkmeter_top\b", top)
    assert re.search(r"\bjtag_bus\b", top), "jtag_bus not instantiated"  # REQ-20
    alltxt = "\n".join(srcs.values())
    assert not re.search(r"\bGT[HYPX]E[234]_CHANNEL\b", alltxt)          # REQ-29: no GT channel
    assert len(re.findall(r"\bIBUFDS_GTE[234]\b", alltxt)) <= 1          # REQ-39
    assert re.search(r"\bc3_clk\b", top) and re.search(r"\bled\b", top)  # REQ-43/41: ports present
