import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

ID = 0xA5000001


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.m = Model()
        self.cur = dict(rst=0, bus_we=0, bus_re=0, bus_addr=0, bus_wdata=0, irq_in=0)

    async def start(self):
        d = self.dut
        for k, v in self.cur.items():
            getattr(d, k).value = v
        cocotb.start_soon(Clock(d.clk, 10, units="ns").start())
        await Timer(1, units="ns")

    async def cycle(self, **kw):
        """Apply inputs, check pre-edge read, clock, check post-edge outputs."""
        d = self.dut
        self.cur.update(kw)
        for k, v in self.cur.items():
            getattr(d, k).value = v
        await Timer(1, units="ns")
        exp = self.m.read_reg(self.cur["bus_addr"] & 7) if self.cur["bus_re"] else 0
        got = int(d.bus_rdata.value)
        assert got == exp, f"pre-edge rdata {got:#x} != {exp:#x} {self.cur}"
        await RisingEdge(d.clk)
        await Timer(1, units="ns")
        out = self.m.step(dict(self.cur))
        assert int(d.bus_rdata.value) == out["bus_rdata"], \
            f"rdata {int(d.bus_rdata.value):#x} != {out['bus_rdata']:#x} {self.cur}"
        assert int(d.irq_out.value) == out["irq_out"], f"irq_out != {out['irq_out']} {self.cur}"
        return out

    async def reset(self):
        await self.cycle(rst=1, bus_we=0, bus_re=0, irq_in=0)
        assert int(self.dut.irq_out.value) == 0
        await self.cycle(rst=0)

    async def write(self, a, v):
        await self.cycle(bus_we=1, bus_re=0, bus_addr=a, bus_wdata=v)
        await self.cycle(bus_we=0, bus_wdata=0)

    async def read(self, a):
        out = await self.cycle(bus_we=0, bus_re=1, bus_addr=a)
        await self.cycle(bus_re=0)
        return out["bus_rdata"]


async def setup(dut):
    e = Env(dut)
    await e.start()
    await e.reset()
    return e


# req: REQ-01, REQ-02, REQ-03, REQ-04
@cocotb.test()
async def test_reset(dut):
    e = await setup(dut)
    await e.write(0, 1)
    await e.write(2, 0xF)
    await e.cycle(irq_in=0b0101)
    await e.cycle(irq_in=0)
    assert int(dut.irq_out.value) == 1
    await e.cycle(rst=1, irq_in=0b1111, bus_we=1, bus_addr=0, bus_wdata=1)
    assert int(dut.irq_out.value) == 0
    await e.cycle(rst=0, irq_in=0, bus_we=0)
    for a, n in ((0, 0), (1, 0), (2, 0)):
        assert await e.read(a) == n
    assert int(dut.irq_out.value) == 0


# req: REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-20
@cocotb.test()
async def test_id_unmapped(dut):
    e = await setup(dut)
    await e.write(0, 1)
    await e.write(2, 0x5)
    await e.cycle(irq_in=0b0100)
    await e.cycle(irq_in=0)
    assert await e.read(3) == ID
    for a in (3, 4, 5, 6, 7):
        await e.write(a, 0xFFFFFFFF)
        await e.write(a, 0)
        assert await e.read(3) == ID
        assert await e.read(0) == 1
        assert await e.read(1) == 4
        assert await e.read(2) == 5
    for a in (4, 5, 6, 7):
        assert await e.read(a) == 0
    for a in range(8):
        await e.cycle(bus_re=0, bus_we=0, bus_addr=a)
        assert int(dut.bus_rdata.value) == 0


# req: REQ-10, REQ-09
@cocotb.test()
async def test_read_no_side_effects(dut):
    e = await setup(dut)
    await e.write(0, 1)
    await e.write(2, 0xA)
    await e.cycle(irq_in=0b1010)
    await e.cycle(irq_in=0)
    for _ in range(3):
        for a in range(8):
            await e.cycle(bus_re=1, bus_addr=a, bus_wdata=0xFFFFFFFF)
    await e.cycle(bus_re=0)
    assert await e.read(1) == 0b1010
    assert int(dut.irq_out.value) == 1


# req: REQ-11, REQ-12, REQ-13, REQ-14
@cocotb.test()
async def test_ctrl_mask(dut):
    e = await setup(dut)
    for v in (0xFFFFFFFF, 0xFFFFFFFE, 1, 0, 0x80000001, 2, 0xF, 0x10, 0xFFFFFFF0, 0xA5):
        await e.write(0, v)
        assert await e.read(0) == v & 1
        await e.write(2, v)
        assert await e.read(2) == v & 0xF


# req: REQ-15, REQ-16, REQ-20
@cocotb.test()
async def test_status_set_hold(dut):
    e = await setup(dut)
    for i in range(4):
        await e.cycle(irq_in=1 << i)
        await e.cycle(irq_in=0)
        assert await e.read(1) == 1 << i
        for _ in range(5):
            await e.cycle()
        assert await e.read(1) == 1 << i
        await e.write(1, 0xFFFFFFFF)
    await e.cycle(irq_in=0xF)
    await e.cycle(irq_in=0)
    assert await e.read(1) == 0xF


# req: REQ-17, REQ-18, REQ-19
@cocotb.test()
async def test_status_clear(dut):
    e = await setup(dut)
    for pend in range(16):
        for clr in (0, 0xF, 0x5, 0xA, 0xFFFFFFFF, 0xFFFFFFF0, 1 << (pend % 4)):
            await e.write(1, 0xFFFFFFFF)
            await e.cycle(irq_in=pend)
            await e.cycle(irq_in=0)
            await e.write(1, clr)
            assert await e.read(1) == pend & ~clr & 0xF
    # new event wins over the clear, per bit
    for pend in range(16):
        for ev in range(16):
            await e.write(1, 0xFFFFFFFF)
            await e.cycle(irq_in=pend)
            await e.cycle(bus_we=1, bus_addr=1, bus_wdata=0xF, irq_in=ev)
            await e.cycle(bus_we=0, irq_in=0)
            assert await e.read(1) == ev
            await e.cycle(bus_we=1, bus_addr=1, bus_wdata=0, irq_in=ev)
            await e.cycle(bus_we=0, irq_in=0)
            assert await e.read(1) == ev


# req: REQ-21, REQ-22
@cocotb.test()
async def test_irq_out(dut):
    e = await setup(dut)
    for en in (0, 1):
        await e.write(0, en)
        for mask in range(16):
            await e.write(2, mask)
            for pend in range(16):
                await e.write(1, 0xF)
                await e.cycle(irq_in=pend)
                await e.cycle(irq_in=0)
                assert int(dut.irq_out.value) == (1 if en and (pend & mask) else 0)
    await e.write(0, 1)
    await e.write(2, 1)
    await e.write(1, 0xF)
    await e.cycle(irq_in=1)
    assert int(dut.irq_out.value) == 1
    await e.cycle(irq_in=0)
    await e.cycle(bus_we=1, bus_addr=1, bus_wdata=1)
    assert int(dut.irq_out.value) == 0
    await e.cycle(bus_we=0)
    await e.cycle(irq_in=1)
    assert int(dut.irq_out.value) == 1
    await e.cycle(irq_in=0, bus_we=1, bus_addr=0, bus_wdata=0)
    assert int(dut.irq_out.value) == 0
    await e.cycle(bus_we=1, bus_addr=0, bus_wdata=1)
    assert int(dut.irq_out.value) == 1
    await e.cycle(bus_we=1, bus_addr=2, bus_wdata=0)
    assert int(dut.irq_out.value) == 0


# req: REQ-10, REQ-11, REQ-13, REQ-17
# reading chosen: simultaneous we+re act independently, the read shows the pre-edge value
@cocotb.test()
async def test_we_re_same_cycle(dut):
    e = await setup(dut)
    for a in range(8):
        for v in (0, 1, 0xF, 0xFFFFFFFF):
            await e.cycle(bus_we=1, bus_re=1, bus_addr=a, bus_wdata=v)
            await e.cycle(bus_we=0, bus_re=1, bus_addr=a)
    await e.cycle(bus_we=0, bus_re=0)


# req: REQ-15, REQ-16, REQ-17, REQ-18, REQ-19, REQ-21, REQ-22
# window: the event is driven in each clock around a STATUS write
@cocotb.test()
async def test_event_window(dut):
    e = await setup(dut)
    await e.write(0, 1)
    await e.write(2, 0xF)
    for off in range(-2, 3):
        for ev in (1, 0xF):
            await e.write(1, 0xF)
            await e.cycle(irq_in=0xF)
            await e.cycle(irq_in=0)
            for t in range(5):
                await e.cycle(bus_we=int(t == 2), bus_addr=1, bus_wdata=0xF,
                              irq_in=ev if t == 2 + off else 0)
            await e.cycle(bus_we=0, irq_in=0)


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16, REQ-17, REQ-18, REQ-19, REQ-20, REQ-21, REQ-22
@cocotb.test()
async def test_random_traffic(dut):
    e = await setup(dut)
    rng = random.Random(1234)
    for n in range(6000):
        await e.cycle(
            rst=1 if rng.random() < 0.01 else 0,
            bus_we=rng.getrandbits(1),
            bus_re=rng.getrandbits(1),
            bus_addr=rng.randrange(8) if rng.random() < 0.5 else rng.randrange(4),
            bus_wdata=rng.choice([rng.getrandbits(32), rng.getrandbits(4), 0, 0xFFFFFFFF]),
            irq_in=rng.choice([0, 0, 0, rng.getrandbits(4)]),
        )
