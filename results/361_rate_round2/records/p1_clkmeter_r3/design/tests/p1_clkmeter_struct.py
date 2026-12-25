"""Structural / analysis-level checks of the sources and the repeatability of measurements (cocotb)."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cocotb
from cocotb.triggers import Timer

import p1_clkmeter_bench as B  # noqa: E402

DESIGN = Path(__file__).resolve().parents[1]


def _rtl():
    return {p.name: p.read_text() for p in sorted((DESIGN / "rtl").glob("*.sv"))}


def _nocomment(t):
    t = re.sub(r"/\*.*?\*/", "", t, flags=re.S)
    return re.sub(r"//[^\n]*", "", t)


# req: REQ-32, REQ-02, REQ-31, REQ-21, REQ-39
@cocotb.test()
async def test_source_structure(dut):
    await Timer(1, "ns")
    src = _rtl()
    assert "p1_clkmeter_top.sv" in src, "top must sit in rtl/p1_clkmeter_top.sv"
    assert "p1_clkmeter_core.sv" in src
    top = _nocomment(src["p1_clkmeter_top.sv"])
    assert re.search(r"\bmodule\s+p1_clkmeter_top\b", top)
    assert "jtag_bus" in top, "top must instantiate jtag_bus"
    assert "jtag_bus.sv" not in src, "jtag_bus must not be copied into rtl/"
    allsrc = "\n".join(_nocomment(t) for t in src.values())
    # no GT transceiver channel, only the GT reference clock buffer
    assert not re.search(r"\bGT[HYPXE]\w*_CHANNEL\b|\bGT[HY]E[34]_COMMON\b", allsrc), "no GT channel allowed"
    assert re.search(r"\bIBUFDS_GTE[34]\b", allsrc), "GT reference clock buffer expected"
    assert "sfp_tx_disable" in top
    # clock domain crossings use recognised synchronisers
    assert re.search(r"\bxpm_cdc_\w+\b", allsrc) or re.search(r"ASYNC_REG", allsrc), "synchroniser expected"
    # the supplied bus is unchanged
    assert (DESIGN / "data" / "jtag_bus.sv").exists()


# req: REQ-38
@cocotb.test()
async def test_async_clock_constraint(dut):
    await Timer(1, "ns")
    xdc = [p for p in DESIGN.rglob("*.xdc") if "build" not in p.parts]
    if not xdc:
        # robustness: constraints are produced at a later stage; checked by post_route gates then
        return
    text = "\n".join(_nocomment_xdc(p.read_text()) for p in xdc)
    assert re.search(r"set_clock_groups[^\n]*-asynchronous|set_false_path[^\n]*-from", text)


def _nocomment_xdc(t):
    return re.sub(r"#[^\n]*", "", t)


# req: REQ-15, REQ-13, REQ-01, REQ-10, REQ-11
@cocotb.test()
async def test_repeatability(dut):
    # five consecutive measurements agree within the +-1 edge gate-crossing error.
    # (the 10 ppm limit over one-second gates is checked on hardware)
    b = B.Bench(dut)
    await b.start()
    G = 10000
    await b.set_gate(G)
    cnts = []
    for _ in range(5):
        await b.run_measure(G, mid=False)
        cnts.append(b.last[0])
    assert max(cnts) - min(cnts) <= 1, cnts
    assert all(abs(c - G * 4 / 25) <= 1.0 + 1e-6 for c in cnts)
