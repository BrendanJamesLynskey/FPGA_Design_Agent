"""Author's bench for irq_regs (held out of every run). REQ ids = clause numbers of spec.md."""
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    for s in ("bus_we", "bus_re", "bus_addr", "bus_wdata", "irq_in"):
        getattr(dut, s).value = 0
    dut.rst.value = 1
    for _ in range(3):
        await RisingEdge(dut.clk)
    dut.rst.value = 0
    await Timer(1, unit="ns")


async def wr(dut, a, d, irq=0):
    dut.bus_we.value, dut.bus_addr.value, dut.bus_wdata.value, dut.irq_in.value = 1, a, d, irq
    await RisingEdge(dut.clk)
    await Timer(1, unit="ns")
    dut.bus_we.value, dut.irq_in.value = 0, 0


async def idle(dut, irq=0, n=1):
    dut.irq_in.value = irq
    for _ in range(n):
        await RisingEdge(dut.clk)
    await Timer(1, unit="ns")
    dut.irq_in.value = 0


async def rd(dut, a):
    dut.bus_re.value, dut.bus_addr.value = 1, a
    await Timer(1, unit="ns")
    v = int(dut.bus_rdata.value)
    await RisingEdge(dut.clk)
    await Timer(1, unit="ns")
    dut.bus_re.value = 0
    return v


@cocotb.test()
async def t_reset_and_id(dut):
    await setup(dut)
    assert [await rd(dut, a) for a in (0, 1, 2, 3)] == [0, 0, 0, 0xA5000001]
    assert int(dut.irq_out.value) == 0
    dut.bus_re.value = 0
    dut.bus_addr.value = 3
    await Timer(1, unit="ns")
    assert int(dut.bus_rdata.value) == 0


@cocotb.test()
async def t_rw_registers(dut):
    await setup(dut)
    await wr(dut, 0, 0xFFFFFFFF)
    assert await rd(dut, 0) == 1
    await wr(dut, 2, 0xFFFFFFFF)
    assert await rd(dut, 2) == 0xF
    await wr(dut, 2, 0x5)
    assert await rd(dut, 2) == 0x5
    await wr(dut, 3, 0)
    assert await rd(dut, 3) == 0xA5000001


@cocotb.test()
async def t_w1c(dut):
    await setup(dut)
    await idle(dut, 0b1011)
    assert await rd(dut, 1) == 0b1011
    await wr(dut, 1, 0b0010)
    assert await rd(dut, 1) == 0b1001
    await wr(dut, 1, 0)
    assert await rd(dut, 1) == 0b1001
    await wr(dut, 1, 0xFFFFFFF0)
    assert await rd(dut, 1) == 0b1001
    await wr(dut, 1, 0b1001)
    assert await rd(dut, 1) == 0


@cocotb.test()
async def t_set_wins_over_clear(dut):
    await setup(dut)
    await idle(dut, 0b0100)
    await wr(dut, 1, 0b0100, irq=0b0100)
    assert await rd(dut, 1) == 0b0100


@cocotb.test()
async def t_event_during_read(dut):
    await setup(dut)
    dut.bus_re.value, dut.bus_addr.value, dut.irq_in.value = 1, 1, 0b0001
    await RisingEdge(dut.clk)
    await Timer(1, unit="ns")
    dut.bus_re.value, dut.irq_in.value = 0, 0
    assert await rd(dut, 1) == 1


@cocotb.test()
async def t_irq_out(dut):
    await setup(dut)
    await idle(dut, 0b0010)
    assert int(dut.irq_out.value) == 0
    await wr(dut, 2, 0b0010)
    assert int(dut.irq_out.value) == 0
    await wr(dut, 0, 1)
    assert int(dut.irq_out.value) == 1
    await wr(dut, 2, 0b0100)
    assert int(dut.irq_out.value) == 0
    await wr(dut, 2, 0b0010)
    await wr(dut, 1, 0b0010)
    assert int(dut.irq_out.value) == 0
    await wr(dut, 0, 0)


@cocotb.test()
async def t_reset_defaults_mask(dut):
    await setup(dut)
    await wr(dut, 0, 1)
    await idle(dut, 0b0001)
    assert int(dut.irq_out.value) == 0


@cocotb.test()
async def t_unmapped(dut):
    await setup(dut)
    await wr(dut, 2, 0x3)
    for a in (4, 5, 6, 7):
        assert await rd(dut, a) == 0
    await wr(dut, 4, 0xFFFFFFFF)
    await wr(dut, 5, 0xFFFFFFFF)
    await wr(dut, 6, 0)
    assert await rd(dut, 0) == 0 and await rd(dut, 2) == 3
