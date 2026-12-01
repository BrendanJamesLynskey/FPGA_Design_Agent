import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge


# req: REQ-19, REQ-31, REQ-21
# Primary evidence is analysis (timing slack, GT count, unchanged jtag_bus).
# This smoke test checks that the core runs on a free-running clock and that the
# pin outputs are static (no GT / pin driven by the datapath) through reset and traffic.
@cocotb.test()
async def test_analysis_smoke(dut):
    cocotb.start_soon(Clock(dut.clk, 10, units="ns").start())
    dut.rst.value = 1
    dut.h_we.value = 0
    dut.h_re.value = 0
    dut.h_addr.value = 0
    dut.h_wdata.value = 0
    dut.build_id.value = 0x1234
    for i in range(300):
        await FallingEdge(dut.clk)
        if i == 4:
            dut.rst.value = 0
        if i > 8:
            dut.h_we.value = i & 1
            dut.h_addr.value = 0x014 if i & 2 else 0x008
            dut.h_wdata.value = i * 0x01010101 & 0xFFFFFFFF
        assert int(dut.sfp_tx_disable.value) == 1
        assert int(dut.led.value) == 0
