"""Structural checks on the sources (names, files, bus module, no GT); the timing/resource
claims are discharged by the flow's analysis gates named in the testplan."""
import re
from pathlib import Path

import cocotb

D = Path(__file__).resolve().parents[1]


# req: REQ-04, REQ-05, REQ-07, REQ-39, REQ-24, REQ-32, REQ-34, REQ-35, REQ-37, REQ-47, REQ-55, REQ-56
@cocotb.test()
async def test_structure(dut):
    top = D / "rtl" / "p4_fir_dsp_top.sv"
    core = D / "rtl" / "p4_fir_dsp_core.sv"
    assert top.is_file(), "REQ-55: rtl/p4_fir_dsp_top.sv"
    assert core.is_file(), "REQ-56: rtl/p4_fir_dsp_core.sv"
    t = top.read_text()
    c = core.read_text()
    assert re.search(r"\bmodule\s+p4_fir_dsp_top\b", t), "REQ-47"
    assert re.search(r"\bmodule\s+p4_fir_dsp_core\b", c), "REQ-48/56"
    assert "jtag_bus" in t, "REQ-24: top instantiates jtag_bus"
    assert re.search(r"\bled\b", t), "REQ-34: led port"
    assert "sfp_tx_disable" in t
    assert not re.search(r"GT[HYPX]E\d|GTHE|GTYE", t + c), "REQ-37: no GT"
    assert (D / "data" / "jtag_bus.sv").is_file(), "REQ-24"
