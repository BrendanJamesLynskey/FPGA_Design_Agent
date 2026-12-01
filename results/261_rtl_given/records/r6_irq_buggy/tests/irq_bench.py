import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

ID = 0xA5000001


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.cur = dict(rst=0, bus_we=0, bus_re=0, bus_addr=0, bus_wdata=0, irq_in=0)
        # DUT state is unknown (left by a previous test) until the first reset edge
        self.synced = False

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 10, unit="ns").start())
        self.drive(self.cur)
        await Timer(1, "ns")
        await self.cycle(rst=1)
        await self.cycle(rst=1)

    def drive(self, c):
        d = self.dut
        d.rst.value = c["rst"]
        d.bus_we.value = c["bus_we"]
        d.bus_re.value = c["bus_re"]
        d.bus_addr.value = c["bus_addr"]
        d.bus_wdata.value = c["bus_wdata"]
        d.irq_in.value = c["irq_in"]

    async def cycle(self, rst=0, we=0, re=0, addr=0, wdata=0, irq=0):
        c = dict(rst=rst, bus_we=we, bus_re=re, bus_addr=addr, bus_wdata=wdata, irq_in=irq)
        self.cur = c
        self.drive(c)
        await Timer(1, "ns")
        # combinational view before the edge (registers still pre-edge);
        # only meaningful once a reset edge has synchronised DUT and model
        m = self.m
        if self.synced:
            exp = m.read_reg(addr & 7) if re else 0
            assert int(self.dut.bus_rdata.value) == exp, \
                f"pre-edge rdata {int(self.dut.bus_rdata.value):#x} != {exp:#x} addr={addr} re={re}"
            irq_exp = 1 if (m.ctrl and (m.status & m.mask)) else 0
            assert int(self.dut.irq_out.value) == irq_exp, "pre-edge irq_out"
        await RisingEdge(self.dut.clk)
        await Timer(1, "ns")
        o = m.step(c)
        if rst:
            self.synced = True
        got_r = int(self.dut.bus_rdata.value)
        got_i = int(self.dut.irq_out.value)
        assert got_r == o["bus_rdata"], f"rdata {got_r:#x} != {o['bus_rdata']:#x} in {c}"
        assert got_i == o["irq_out"], f"irq_out {got_i} != {o['irq_out']} in {c}"
        return got_r

    async def wr(self, a, v, irq=0, re=0):
        await self.cycle(we=1, addr=a, wdata=v, irq=irq, re=re)

    async def rd(self, a, irq=0):
        return await self.cycle(re=1, addr=a, irq=irq)

    async def readall(self):
        return [await self.rd(a) for a in range(8)]


# req: REQ-01, REQ-02, REQ-03, REQ-04
@cocotb.test()
async def test_reset(dut):
    b = Bench(dut)
    await b.start()
    r = await b.readall()
    assert r[:3] == [0, 0, 0]
    # dirty state then single-cycle reset
    await b.wr(0, 1)
    await b.wr(2, 0xF)
    await b.cycle(irq=0xF)
    await b.cycle()
    assert await b.rd(1) == 0xF
    await b.cycle(rst=1, irq=0)
    assert await b.rd(0) == 0 and await b.rd(1) == 0 and await b.rd(2) == 0
    # reset with irq_in high and a write present
    await b.wr(0, 1)
    await b.wr(2, 0xF)
    await b.cycle(irq=0xF)
    await b.cycle(rst=1, we=1, addr=0, wdata=1, irq=0xF)
    await b.cycle()
    assert await b.rd(1) == 0


# req: REQ-05, REQ-06, REQ-07
@cocotb.test()
async def test_id_unmapped_and_re_low(dut):
    b = Bench(dut)
    await b.start()
    await b.wr(0, 1)
    await b.wr(2, 0xF)
    await b.cycle(irq=0x5)
    assert await b.rd(3) == ID
    for a in range(4, 8):
        assert await b.rd(a) == 0
    for a in range(8):
        assert await b.cycle(re=0, addr=a) == 0
        assert await b.cycle(re=0, addr=a, we=1, wdata=0xFFFFFFFF) == 0


# req: REQ-08, REQ-09, REQ-10, REQ-11
@cocotb.test()
async def test_ctrl_mask_write(dut):
    b = Bench(dut)
    await b.start()
    for v in [0xFFFFFFFF, 0, 2, 3, 1, 0xFFFFFFFE, 0x80000001, 0]:
        await b.wr(0, v)
        assert await b.rd(0) == (v & 1)
    for v in [0xFFFFFFFF, 0, 0xF, 0x10, 0xA, 0x5, 0xFFFFFFF0, 0x80000005]:
        await b.wr(2, v)
        assert await b.rd(2) == (v & 0xF)


# req: REQ-12, REQ-13
@cocotb.test()
async def test_ignored_writes(dut):
    b = Bench(dut)
    await b.start()
    await b.wr(0, 1)
    await b.wr(2, 0xA)
    await b.cycle(irq=0x6)
    await b.cycle()
    for a in [3, 4, 5, 6, 7]:
        for v in [0, 0xFFFFFFFF, 0x12345678]:
            await b.wr(a, v)
            r = await b.readall()
            assert r[0] == 1 and r[1] == 6 and r[2] == 0xA and r[3] == ID


# req: REQ-14, REQ-15, REQ-16, REQ-17, REQ-18
@cocotb.test()
async def test_status(dut):
    b = Bench(dut)
    await b.start()
    for i in range(4):
        await b.cycle(irq=1 << i)
        assert await b.rd(1) == 1 << i
        await b.cycle()
        await b.cycle()
        assert await b.rd(1) == 1 << i
        # clear with irq low
        await b.wr(1, 1 << i)
        assert await b.rd(1) == 0
    # all set, clear subsets
    await b.cycle(irq=0xF)
    await b.cycle()
    await b.wr(1, 0x5)
    assert await b.rd(1) == 0xA
    await b.wr(1, 0x0)
    assert await b.rd(1) == 0xA
    await b.wr(1, 0xFFFFFFF0)
    assert await b.rd(1) == 0xA
    await b.wr(1, 0xFFFFFFFF)
    assert await b.rd(1) == 0
    # new event wins: for each bit, irq high at clear edge, and combos
    for i in range(4):
        await b.cycle(irq=0xF)
        await b.cycle()
        await b.wr(1, 1 << i, irq=1 << i)
        assert await b.rd(1) == 0xF
        await b.wr(1, 0xF, irq=1 << i)  # clears others, bit i stays
        assert await b.rd(1) == 1 << i
        await b.wr(1, 0xF)
    # irq on other bits while clearing bit i
    await b.cycle(irq=0x3)
    await b.cycle()
    await b.wr(1, 0x1, irq=0x2)
    assert await b.rd(1) == 0x2
    await b.wr(1, 0x2, irq=0x4)
    assert await b.rd(1) == 0x4
    # irq held high across reads and writes elsewhere
    await b.cycle(irq=0x8)
    await b.wr(0, 1, irq=0x8)
    await b.wr(1, 0xF, irq=0x8)
    assert await b.rd(1, irq=0x8) == 0x8


# req: REQ-19, REQ-20
@cocotb.test()
async def test_irq_out(dut):
    b = Bench(dut)
    await b.start()
    # enable alone, mask alone, status alone: irq low
    await b.wr(0, 1)
    assert int(dut.irq_out.value) == 0
    await b.wr(2, 0x4)
    assert int(dut.irq_out.value) == 0
    await b.cycle(irq=0x1)  # status bit0, mask bit2 -> low
    assert int(dut.irq_out.value) == 0
    await b.cycle(irq=0x4)  # rises at this edge
    assert int(dut.irq_out.value) == 1
    await b.cycle()
    await b.wr(0, 0)  # falls on enable write
    assert int(dut.irq_out.value) == 0
    await b.wr(0, 1)
    assert int(dut.irq_out.value) == 1
    await b.wr(2, 0x0)  # falls on mask write
    assert int(dut.irq_out.value) == 0
    await b.wr(2, 0x4)
    assert int(dut.irq_out.value) == 1
    await b.wr(1, 0x4)  # falls on status clear
    assert int(dut.irq_out.value) == 0
    await b.wr(1, 0x4, irq=0x4)  # new event wins
    assert int(dut.irq_out.value) == 1
    # each status/mask bit pair
    await b.wr(1, 0xF)
    for i in range(4):
        await b.wr(2, 1 << i)
        await b.cycle(irq=1 << i)
        assert int(dut.irq_out.value) == 1
        await b.wr(1, 0xF)
        assert int(dut.irq_out.value) == 0


# req: REQ-21, REQ-06
@cocotb.test()
async def test_read_no_side_effect(dut):
    b = Bench(dut)
    await b.start()
    await b.wr(0, 1)
    await b.wr(2, 0x9)
    await b.cycle(irq=0x9)
    await b.cycle()
    for _ in range(3):
        r = await b.readall()
        assert r[:4] == [1, 9, 9, ID]
    # same-cycle write+read: read shows state per model (post-edge reading;
    # reading choice documented in model.py) ; both act independently
    for a in range(8):
        await b.cycle(we=1, re=1, addr=a, wdata=0x5)
    await b.cycle(we=1, re=1, addr=1, wdata=0xF)
    await b.cycle(we=1, re=1, addr=1, wdata=0xF, irq=0x2)


# req: REQ-14, REQ-18, REQ-19
@cocotb.test()
async def test_random_traffic(dut):
    b = Bench(dut)
    await b.start()
    rng = random.Random(random.getrandbits(32))
    for n in range(6000):
        if n % 50 == 49:
            # periodic register readback (reads have no side effect): a
            # register divergence is reported at the register, not at irq_out
            await b.readall()
            continue
        if rng.random() < 0.01:
            await b.cycle(rst=1, we=rng.getrandbits(1), re=rng.getrandbits(1),
                          addr=rng.randrange(8), wdata=rng.getrandbits(32), irq=rng.getrandbits(4))
            continue
        irq = rng.getrandbits(4) if rng.random() < 0.4 else 0
        await b.cycle(
            we=int(rng.random() < 0.4),
            re=int(rng.random() < 0.6),
            addr=rng.choice([0, 1, 1, 2, 3, 4, 5, 6, 7]),
            wdata=rng.choice([rng.getrandbits(32), rng.getrandbits(4), 0, 0xFFFFFFFF, 1]),
            irq=irq,
        )
