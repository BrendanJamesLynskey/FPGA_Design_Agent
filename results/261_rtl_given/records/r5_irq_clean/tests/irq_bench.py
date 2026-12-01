import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

ID = 0xA5000001
KEYS = ["rst", "bus_we", "bus_re", "bus_addr", "bus_wdata", "irq_in"]


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.cur = dict(rst=0, bus_we=0, bus_re=0, bus_addr=0, bus_wdata=0, irq_in=0)

    async def start(self):
        cocotb.start_soon(Clock(self.dut.clk, 10, unit="ns").start())
        self.drive(self.cur)
        await Timer(1, unit="ns")
        # the spec promises reset values only after a reset edge: no pre-edge
        # check in the first reset cycle (DUT may hold state from a prior test)
        await self.cycle(_pre=False, rst=1)
        await self.cycle(rst=1)
        await self.cycle(rst=0)

    def drive(self, d):
        for k in KEYS:
            getattr(self.dut, k).value = d[k]

    async def cycle(self, _pre=True, **kw):
        c = dict(rst=0, bus_we=0, bus_re=0, bus_addr=0, bus_wdata=0, irq_in=0)
        c.update(kw)
        self.cur = c
        m = self.m
        self.drive(c)
        await Timer(1, unit="ns")
        if _pre:
            # combinational check before the edge (old registers)
            exp_rd = m.read_reg(c["bus_addr"]) if c["bus_re"] else 0
            exp_irq = 1 if (m.enable and (m.status & m.mask)) else 0
            self.chk(int(self.dut.bus_rdata.value), exp_rd, "pre rdata")
            self.chk(int(self.dut.irq_out.value), exp_irq, "pre irq")
        await RisingEdge(self.dut.clk)
        await Timer(1, unit="ns")
        out = m.step(c)
        self.chk(int(self.dut.bus_rdata.value), out["bus_rdata"], "post rdata")
        self.chk(int(self.dut.irq_out.value), out["irq_out"], "post irq")
        return out

    def chk(self, got, exp, what):
        assert got == exp, f"{what}: got {got:#x} expected {exp:#x} inputs {self.cur}"

    async def write(self, a, v, **kw):
        return await self.cycle(bus_we=1, bus_addr=a, bus_wdata=v, **kw)

    async def read(self, a, **kw):
        return await self.cycle(bus_re=1, bus_addr=a, **kw)


# req: REQ-14, REQ-15, REQ-16, REQ-17
@cocotb.test()
async def test_reset_values(dut):
    b = Bench(dut)
    await b.start()
    for a, exp in ((0, 0), (1, 0), (2, 0), (3, ID)):
        out = await b.read(a)
        assert out["bus_rdata"] == exp
    assert int(dut.irq_out.value) == 0
    # set state, then reset
    await b.write(0, 1)
    await b.write(2, 0xF)
    await b.cycle(irq_in=0xF)
    assert int(dut.irq_out.value) == 1
    await b.cycle(rst=1)
    assert int(dut.irq_out.value) == 0
    for a in (0, 1, 2):
        out = await b.read(a)
        assert out["bus_rdata"] == 0


# req: REQ-14, REQ-15, REQ-16, REQ-17
@cocotb.test()
async def test_reset_priority(dut):
    # assumption: reset wins over write and over irq_in at the same edge
    b = Bench(dut)
    await b.start()
    await b.write(0, 1)
    await b.write(2, 0xF)
    await b.cycle(rst=1, irq_in=0xF, bus_we=1, bus_addr=1, bus_wdata=0)
    assert int(dut.irq_out.value) == 0
    out = await b.read(1)
    assert out["bus_rdata"] == 0
    await b.cycle(rst=1, bus_we=1, bus_addr=0, bus_wdata=1)
    out = await b.read(0)
    assert out["bus_rdata"] == 0


# req: REQ-01, REQ-19
@cocotb.test()
async def test_ctrl(dut):
    b = Bench(dut)
    await b.start()
    for v in (1, 0, 0xFFFFFFFF, 0xFFFFFFFE, 3, 2):
        await b.write(0, v)
        out = await b.read(0)
        assert out["bus_rdata"] == (v & 1)


# req: REQ-02, REQ-16, REQ-20
@cocotb.test()
async def test_mask(dut):
    b = Bench(dut)
    await b.start()
    for v in (0xF, 0, 0xFFFFFFFF, 0xFFFFFFF0, 5, 0xA, 0x10):
        await b.write(2, v)
        out = await b.read(2)
        assert out["bus_rdata"] == (v & 0xF)
    for i in range(4):
        await b.write(2, 1 << i)
        out = await b.read(2)
        assert out["bus_rdata"] == 1 << i


# req: REQ-03, REQ-04, REQ-05, REQ-06, REQ-07
@cocotb.test()
async def test_id_unmapped_read(dut):
    b = Bench(dut)
    await b.start()
    await b.write(0, 1)
    await b.write(2, 0xF)
    await b.cycle(irq_in=0x5)
    out = await b.read(3)
    assert out["bus_rdata"] == ID
    for a in range(4, 8):
        out = await b.read(a)
        assert out["bus_rdata"] == 0
    # bus_re low: rdata zero for every address
    for a in range(8):
        out = await b.cycle(bus_re=0, bus_addr=a)
        assert out["bus_rdata"] == 0
    # reads change nothing
    for a in range(8):
        await b.read(a)
    for a in (0, 1, 2):
        await b.read(a)
    # read with we low strobes irq
    out = await b.read(1)
    assert out["bus_rdata"] == 0x5


# req: REQ-04
@cocotb.test()
async def test_write_ro_unmapped(dut):
    b = Bench(dut)
    await b.start()
    await b.write(0, 1)
    await b.write(2, 0xA)
    await b.cycle(irq_in=0xF)
    for a in (3, 4, 5, 6, 7):
        for v in (0, 0xFFFFFFFF, 0x12345678):
            await b.write(a, v)
            for r in range(8):
                await b.read(r)


# req: REQ-05
@cocotb.test()
async def test_re_low_zero(dut):
    b = Bench(dut)
    await b.start()
    await b.write(0, 1)
    await b.write(2, 0xF)
    for a in range(8):
        out = await b.cycle(bus_re=0, bus_addr=a, irq_in=0xF)
        assert out["bus_rdata"] == 0
        out = await b.cycle(bus_re=0, bus_we=1, bus_addr=a, bus_wdata=0)
        assert out["bus_rdata"] == 0


# req: REQ-08, REQ-09, REQ-10
@cocotb.test()
async def test_status_set_hold_clear(dut):
    b = Bench(dut)
    await b.start()
    for i in range(4):
        await b.cycle(irq_in=1 << i)
        out = await b.read(1)
        assert out["bus_rdata"] == 1 << i
        for _ in range(3):
            out = await b.read(1)
            assert out["bus_rdata"] == 1 << i
        await b.write(1, 1 << i)
        out = await b.read(1)
        assert out["bus_rdata"] == 0
    await b.cycle(irq_in=0xF)
    await b.cycle(irq_in=0)
    out = await b.read(1)
    assert out["bus_rdata"] == 0xF
    # clear bits individually; others stay
    await b.write(1, 0x5)
    out = await b.read(1)
    assert out["bus_rdata"] == 0xA
    await b.write(1, 0x0)
    out = await b.read(1)
    assert out["bus_rdata"] == 0xA
    await b.write(1, 0xFFFFFFF0)
    out = await b.read(1)
    assert out["bus_rdata"] == 0xA
    await b.write(1, 0xFFFFFFFF)
    out = await b.read(1)
    assert out["bus_rdata"] == 0


# req: REQ-08, REQ-11
@cocotb.test()
async def test_new_event_wins(dut):
    b = Bench(dut)
    await b.start()
    await b.cycle(irq_in=0xF)
    await b.cycle()
    for i in range(4):
        await b.write(1, 0xF, irq_in=1 << i)
        out = await b.read(1)
        assert out["bus_rdata"] == 1 << i
        await b.write(1, 0xF)
    # level held high during several clear attempts
    await b.cycle(irq_in=0x3)
    for _ in range(3):
        await b.write(1, 0xF, irq_in=0x3)
    out = await b.read(1)
    assert out["bus_rdata"] == 0x3
    # irq_in high, write 0 to the bit: stays set
    await b.write(1, 0x0, irq_in=0xC)
    out = await b.read(1)
    assert out["bus_rdata"] == 0xF


# req: REQ-12, REQ-13
@cocotb.test()
async def test_irq_out(dut):
    b = Bench(dut)
    await b.start()
    for en in (0, 1):
        await b.write(0, en)
        for mask in range(16):
            await b.write(2, mask)
            for ev in range(16):
                await b.write(1, 0xF)
                await b.cycle(irq_in=ev)
                await b.cycle()
    # irq_out changes at the edge of the register change
    await b.write(1, 0xF)
    await b.write(2, 0x1)
    await b.write(0, 1)
    assert int(dut.irq_out.value) == 0
    await b.cycle(irq_in=1)
    assert int(dut.irq_out.value) == 1
    await b.write(1, 1)
    assert int(dut.irq_out.value) == 0
    await b.cycle(irq_in=1)
    await b.write(2, 0)
    assert int(dut.irq_out.value) == 0
    await b.write(2, 1)
    assert int(dut.irq_out.value) == 1
    await b.write(0, 0)
    assert int(dut.irq_out.value) == 0


# req: REQ-01, REQ-07, REQ-08, REQ-13
@cocotb.test()
async def test_read_write_same_cycle(dut):
    # reading while writing the same address shows the old value
    b = Bench(dut)
    await b.start()
    await b.cycle(bus_re=1, bus_we=1, bus_addr=0, bus_wdata=1)
    await b.cycle(bus_re=1, bus_we=1, bus_addr=0, bus_wdata=0)
    await b.cycle(bus_re=1, bus_we=1, bus_addr=2, bus_wdata=0xF)
    await b.cycle(irq_in=3)
    await b.cycle(bus_re=1, bus_we=1, bus_addr=1, bus_wdata=3)
    await b.cycle(bus_re=1, bus_we=1, bus_addr=1, bus_wdata=3, irq_in=1)
    await b.cycle(bus_re=1, bus_addr=1)


# req: REQ-01, REQ-02, REQ-04, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16, REQ-17, REQ-19, REQ-20
@cocotb.test()
async def test_random_traffic(dut):
    b = Bench(dut)
    await b.start()
    rnd = random.Random(random.getrandbits(32))
    for n in range(6000):
        if rnd.random() < 0.01:
            kw = dict(rst=1)
        else:
            kw = {}
        kw["bus_we"] = int(rnd.random() < 0.4)
        kw["bus_re"] = int(rnd.random() < 0.6)
        kw["bus_addr"] = rnd.randrange(8)
        kw["bus_wdata"] = rnd.choice(
            [rnd.getrandbits(32), rnd.getrandbits(4), 0xFFFFFFFF, 0, 1]
        )
        r = rnd.random()
        kw["irq_in"] = 0 if r < 0.5 else (rnd.getrandbits(4) if r < 0.8 else 1 << rnd.randrange(4))
        await b.cycle(**kw)
