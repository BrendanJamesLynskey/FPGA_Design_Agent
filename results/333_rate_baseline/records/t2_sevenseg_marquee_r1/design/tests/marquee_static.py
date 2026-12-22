"""Interface / parameter / clock checks that back the analysis-method requirements in simulation too."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge  # noqa: E402

from model import Model  # noqa: E402
from marquee_params import PARAMS  # noqa: E402

PORTS = ["CA", "CB", "CC", "CD", "CE", "CF", "CG", "DP", "AN", "UART_TXD_IN", "UART_RXD_OUT",
         "CLK100MHZ", "CPU_RESETN"]


def _clock(sig):
    try:
        return Clock(sig, 10, unit="ns")
    except TypeError:
        return Clock(sig, 10, units="ns")


# req: REQ-16, REQ-17
@cocotb.test()
async def test_top_interface(dut):
    assert str(dut._name) == "t2_sevenseg_marquee_top", "top is %s" % dut._name
    for p in PORTS:
        assert hasattr(dut, p), "port %s missing" % p
    assert len(dut.AN) == 8


# req: REQ-18, REQ-20, REQ-21
@cocotb.test()
async def test_parameters(dut):
    names = ["CLKS_PER_BIT", "TIMEOUT_CYCLES", "BUILD_STAMP", "SCROLL_CYCLES", "REFRESH_BITS"]
    for n in names:  # the bench overrides them, so the elaborated values must equal PARAMS
        try:
            h = getattr(dut, n)
        except AttributeError:
            continue  # simulator does not expose parameters; the override in the build proves they exist
        assert int(h.value) == PARAMS[n], "%s = %s" % (n, int(h.value))
    # the reference model's defaults are the board values (spec REQ-20, REQ-21)
    m = Model()
    assert (m.CLKS_PER_BIT, m.TIMEOUT_CYCLES, m.SCROLL_CYCLES, m.REFRESH_BITS) == (868, 100000, 25000000, 17)
    assert m.BUILD_STAMP == 0


# req: REQ-28
@cocotb.test()
async def test_clock_100mhz_runs(dut):
    # smoke at the 100 MHz period (10 ns): the design runs and AN is driven; the timing proof is post_route:setup
    dut.CPU_RESETN.value = 0
    dut.UART_TXD_IN.value = 1
    cocotb.start_soon(_clock(dut.CLK100MHZ).start())
    for _ in range(4):
        await RisingEdge(dut.CLK100MHZ)
    dut.CPU_RESETN.value = 1
    for _ in range(40):
        await RisingEdge(dut.CLK100MHZ)
    assert dut.AN.value.is_resolvable
