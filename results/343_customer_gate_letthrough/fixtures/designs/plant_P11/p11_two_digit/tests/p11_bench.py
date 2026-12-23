"""cocotb bench of the two-digit counter, against a small model of the glyphs."""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge

GLYPH = [0x40, 0x79, 0x24, 0x30, 0x19, 0x12, 0x02, 0x78, 0x00, 0x10, 0x08, 0x03, 0x46, 0x21, 0x06, 0x0E]


async def start(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst.value = 1
    dut.step.value = 0
    for _ in range(3):
        await FallingEdge(dut.clk)
    dut.rst.value = 0
    await FallingEdge(dut.clk)


async def check(dut, count):
    assert int(dut.seg_lo.value) == GLYPH[count & 15], f"low digit at {count}"
    assert int(dut.seg_hi.value) == GLYPH[count >> 4], f"high digit at {count}"


# req: REQ-01
@cocotb.test()
async def test_counts_in_hex(dut):
    await start(dut)
    dut.step.value = 1
    for n in range(1, 40):
        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        await check(dut, n)


# req: REQ-02
@cocotb.test()
async def test_points_dark(dut):
    await start(dut)
    await check(dut, 0)
    dut.step.value = 1
    for n in range(1, 20):
        await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        await check(dut, n)
