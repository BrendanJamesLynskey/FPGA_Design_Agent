"""cocotb bench for fir32_sym register core, checked against model.py."""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

ID = 0x20940001
A_ID, A_BUILD, A_SCR, A_CTRL, A_PUSH, A_POP, A_STAT, A_SAT, A_DONE = 0, 4, 8, 16, 20, 24, 28, 32, 36


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def ref_fir(h, xs):
    """Independent reference (not the Model class): full-history exact FIR."""
    out = []
    for n in range(len(xs)):
        s = 0x4000
        for k in range(32):
            if n - k >= 0:
                s += h[k] * s16(xs[n - k])
        y = s >> 15
        y = max(-32768, min(32767, y))
        out.append(y & 0xFFFF)
    return out


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.m = None

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 40, units="ns").start())
        if hasattr(d, "dp_clk"):
            cocotb.start_soon(Clock(d.dp_clk, 4, units="ns").start())
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        await self.reset()

    async def tick(self, n=1):
        for _ in range(n):
            await RisingEdge(self.dut.clk)
            await Timer(1, units="ns")

    async def reset(self):
        d = self.dut
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        await self.tick(8)
        d.rst.value = 0
        await self.tick(30)
        self.m = model.Model()
        self.m.reset()

    async def wr(self, addr, data):
        d = self.dut
        d.h_addr.value = addr
        d.h_wdata.value = data & 0xFFFFFFFF
        d.h_we.value = 1
        await self.tick()
        d.h_we.value = 0

    async def rd(self, addr):
        d = self.dut
        d.h_addr.value = addr
        d.h_re.value = 1
        await self.tick()
        d.h_re.value = 0
        await self.tick(2)
        return int(d.h_rdata.value)

    # model-synchronised ops
    async def mwr(self, addr, data):
        await self.wr(addr, data)
        self.m.write_reg(addr, data)

    async def mrd(self, addr, check=True):
        v = await self.rd(addr)
        e = self.m.read_reg(addr)
        if check:
            assert v == e, f"read 0x{addr:x}: dut 0x{v:08x} model 0x{e:08x}"
        return v

    async def wait_idle(self, limit=30000):
        for _ in range(limit // 4):
            st = await self.rd(A_STAT)
            if not (st & 1):
                return st
        raise AssertionError("BUSY never dropped")

    def m_settle(self):
        for _ in range(100000):
            if not self.m.busy:
                return
            self.m.step({})
        raise AssertionError("model busy forever")

    async def run_and_wait(self):
        await self.mwr(A_CTRL, 2)
        self.m_settle()
        await self.wait_idle()

    async def push_many(self, xs):
        for x in xs:
            await self.mwr(A_PUSH, x & 0xFFFF)

    async def pop_all_check(self):
        n = (await self.rd(A_STAT)) >> 20
        mn = len(self.m.outfifo)
        assert n == mn, f"out count dut {n} model {mn}"
        got = []
        for _ in range(n):
            v = await self.mrd(A_POP)
            assert v & 0x80000000
            got.append(v & 0xFFFF)
        return got

    async def check_status(self):
        st = await self.mrd(A_STAT)
        await self.mrd(A_SAT)
        await self.mrd(A_DONE)
        return st


async def setup(dut):
    e = Env(dut)
    await e.start()
    return e


def rng():
    return random.Random(getattr(cocotb, "RANDOM_SEED", 1))


# req: REQ-01, REQ-04, REQ-05, REQ-37, REQ-30, REQ-35
@cocotb.test()
async def test_smoke_reset_values(dut):
    e = await setup(dut)
    assert await e.rd(A_ID) == ID
    assert await e.rd(A_SCR) == 0
    assert await e.rd(A_CTRL) == 0
    assert await e.rd(A_PUSH) == 0
    assert await e.rd(A_POP) == 0
    assert await e.rd(A_STAT) == 0
    assert await e.rd(A_SAT) == 0
    assert await e.rd(A_DONE) == 0
    assert int(dut.sfp_tx_disable.value) == 1
    assert int(dut.led.value) == 0
    # CTRL self-clears
    await e.mwr(A_CTRL, 1)
    assert await e.rd(A_CTRL) == 0
    await e.mwr(A_CTRL, 2)
    assert await e.rd(A_CTRL) == 0
    e.m_settle()
    await e.wait_idle()
    assert int(dut.sfp_tx_disable.value) == 1


# req: REQ-03, REQ-04, REQ-06, REQ-05
@cocotb.test()
async def test_scratch_and_unmapped(dut):
    e = await setup(dut)
    r = rng()
    vals = [0xFFFFFFFF, 0, 0x12345678, 0x80000000, 1] + [r.getrandbits(32) for _ in range(8)]
    for v in vals:
        await e.wr(A_SCR, v)
        assert await e.rd(A_SCR) == v
    await e.wr(A_SCR, 0xCAFEF00D)
    unm = [0x00C, 0x114, 0x028, 0x02C, 0x030, 0x040, 0x0FC, 0x100, 0x400, 0x800, 0xFFC, 0x3C]
    for a in unm:
        assert await e.rd(a) == 0, f"unmapped 0x{a:x} reads nonzero"
    for a in unm:
        await e.wr(a, 0xFFFFFFFF)
        await e.wr(a, 0xA5A5A5A5)
    assert await e.rd(A_SCR) == 0xCAFEF00D
    assert await e.rd(A_ID) == ID
    assert await e.rd(A_STAT) == 0
    assert await e.rd(A_SAT) == 0
    assert await e.rd(A_DONE) == 0
    for a in unm:
        assert await e.rd(a) == 0
    await e.wr(A_ID, 0)
    assert await e.rd(A_ID) == ID
    await e.reset()
    assert await e.rd(A_SCR) == 0


# req: REQ-07, REQ-08, REQ-22, REQ-23
@cocotb.test()
async def test_read_latency_and_hold(dut):
    e = await setup(dut)
    await e.mwr(A_SCR, 0xDEADBEEF)
    d = dut
    d.h_addr.value = A_SCR
    d.h_re.value = 1
    await e.tick()
    d.h_re.value = 0
    await e.tick(2)
    assert int(d.h_rdata.value) == 0xDEADBEEF
    for a in (A_ID, A_STAT, A_SAT, 0x40, A_POP):
        d.h_addr.value = a
        await e.tick(3)
        assert int(d.h_rdata.value) == 0xDEADBEEF
    await e.wr(A_SCR, 0x1111)  # scratch changes, rdata must hold
    await e.tick(4)
    assert int(d.h_rdata.value) == 0xDEADBEEF
    assert await e.rd(A_ID) == ID
    assert await e.rd(A_SCR) == 0x1111
    await e.mwr(A_PUSH, 0)
    await e.mwr(A_PUSH, 0x7FFF)
    await e.run_and_wait()
    v = await e.mrd(A_POP)
    await e.tick(8)
    assert int(d.h_rdata.value) == v
    assert (await e.rd(A_STAT)) >> 20 == 1
    await e.mrd(A_POP)
    assert await e.rd(A_POP) == 0


# req: REQ-09, REQ-10, REQ-36, REQ-14
@cocotb.test()
async def test_impulse(dut):
    e = await setup(dut)
    xs = [0x7FFF] + [0] * 40
    await e.push_many(xs)
    await e.run_and_wait()
    got = await e.pop_all_check()
    assert got == ref_fir(e.m.h, xs), "impulse vs reference"
    await e.mwr(A_CTRL, 1)
    await e.wait_idle()
    ys = [0x8000, 0, 1, 0xFFFF] + [0] * 40
    await e.push_many(ys)
    await e.run_and_wait()
    got = await e.pop_all_check()
    assert got == ref_fir(e.m.h, ys)
    await e.check_status()


# req: REQ-09, REQ-11, REQ-28, REQ-29, REQ-36
@cocotb.test()
async def test_step(dut):
    e = await setup(dut)
    for amp in (0x4000, 0x7FFF, 0x8000):
        await e.mwr(A_CTRL, 1)
        await e.wait_idle()
        xs = [amp] * 100
        await e.push_many(xs)
        await e.run_and_wait()
        got = await e.pop_all_check()
        assert got == ref_fir(e.m.h, xs)
        await e.check_status()


# req: REQ-28, REQ-29, REQ-09, REQ-34, REQ-33
@cocotb.test()
async def test_saturation_and_led(dut):
    e = await setup(dut)
    h = e.m.h
    pos = [32767 if c >= 0 else -32768 for c in reversed(h)]
    neg = [-v - 1 if v == 32767 else 32767 for v in pos]
    xs = pos * 2 + neg * 2 + [0] * 40
    await e.push_many(xs)
    await e.run_and_wait()
    assert e.m.sat > 0
    assert int(dut.led.value) == 2  # sticky sat, not busy
    got = await e.pop_all_check()
    assert got == ref_fir(h, xs)
    sat = await e.mrd(A_SAT)
    done = await e.mrd(A_DONE)
    assert sat == e.m.sat and sat > 0
    assert done == len(xs)
    await e.mwr(A_CTRL, 1)
    await e.wait_idle()
    assert await e.rd(A_SAT) == 0
    assert await e.rd(A_DONE) == 0
    assert await e.rd(A_STAT) == 0
    assert int(dut.led.value) == 0


# req: REQ-13, REQ-32, REQ-31, REQ-33, REQ-34
@cocotb.test()
async def test_history_and_clear(dut):
    e = await setup(dut)
    r = rng()
    xs = [r.randrange(-32768, 32768) & 0xFFFF for _ in range(50)]
    allx = []
    for c in range(5):
        ch = xs[c * 10:(c + 1) * 10]
        allx += ch
        await e.push_many(ch)
        await e.run_and_wait()
    got = await e.pop_all_check()
    assert got == ref_fir(e.m.h, allx)
    await e.push_many([0x7000] * 5)
    await e.run_and_wait()
    await e.push_many([0x1234] * 7)
    st = await e.mrd(A_STAT)
    assert (st >> 4) & 0xFFF == 7 and st >> 20 == 5
    await e.mwr(A_CTRL, 1)
    await e.wait_idle()
    assert await e.rd(A_STAT) == 0
    assert await e.rd(A_SAT) == 0
    assert await e.rd(A_DONE) == 0
    assert await e.rd(A_POP) == 0
    ys = [0x7FFF] + [0] * 33
    await e.push_many(ys)
    await e.run_and_wait()
    assert await e.pop_all_check() == ref_fir(e.m.h, ys)
    await e.check_status()


# req: REQ-19, REQ-20, REQ-21, REQ-26, REQ-27, REQ-36
@cocotb.test()
async def test_fifo_capacity(dut):
    e = await setup(dut)
    r = rng()
    xs = [r.getrandbits(16) for _ in range(1030)]
    await e.push_many(xs)  # 1025..1030 must be ignored
    st = await e.mrd(A_STAT)
    assert (st >> 4) & 0xFFF == 1024
    await e.run_and_wait()
    st = await e.mrd(A_STAT)
    assert (st >> 4) & 0xFFF == 0 and (st >> 20) == 1024 and (st & 1) == 0
    got = await e.pop_all_check()
    assert got == ref_fir(e.m.h, xs[:1024])
    assert await e.rd(A_DONE) == 1024
    assert await e.rd(A_POP) == 0
    assert await e.rd(A_STAT) >> 20 == 0


# req: REQ-21, REQ-26, REQ-27, REQ-36, REQ-23, REQ-13
@cocotb.test()
async def test_output_room_limit(dut):
    e = await setup(dut)
    r = rng()
    xs = [r.getrandbits(16) for _ in range(1034)]
    await e.push_many(xs[:1024])
    await e.run_and_wait()
    await e.push_many(xs[1024:1034])
    st = await e.mrd(A_STAT)
    assert st >> 20 == 1024 and (st >> 4) & 0xFFF == 10
    await e.run_and_wait()  # output FIFO full: nothing processed
    st = await e.mrd(A_STAT)
    assert st >> 20 == 1024 and (st >> 4) & 0xFFF == 10 and not st & 1
    first = []
    for _ in range(5):
        v = await e.mrd(A_POP)
        first.append(v & 0xFFFF)
    await e.run_and_wait()  # room for 5
    st = await e.mrd(A_STAT)
    assert (st >> 4) & 0xFFF == 5 and st >> 20 == 1024
    got = first + await e.pop_all_check()
    assert got == ref_fir(e.m.h, xs[:1029])
    await e.run_and_wait()
    got = await e.pop_all_check()
    assert got == ref_fir(e.m.h, xs[:1034])[1029:]


# req: REQ-25, REQ-36, REQ-31
@cocotb.test()
async def test_busy_and_concurrent_access(dut):
    e = await setup(dut)
    r = rng()
    xs = [r.getrandbits(16) for _ in range(1000)]
    await e.push_many(xs)
    await e.wr(A_CTRL, 2)
    st = await e.rd(A_STAT)
    assert st & 1 == 1, "BUSY not set after RUN"
    assert int(dut.led.value) & 1 == 1
    # IN_PUSH accepted while busy, RUN while busy ignored
    await e.wr(A_PUSH, 0x0123)
    await e.wr(A_CTRL, 2)
    await e.wait_idle()
    st = await e.rd(A_STAT)
    inc, outc = (st >> 4) & 0xFFF, st >> 20
    assert inc + outc == 1001, f"in {inc} out {outc}"
    assert int(dut.led.value) & 1 == 0
    if inc:
        await e.wr(A_CTRL, 2)
        await e.wait_idle()
    allx = xs + [0x0123]
    st = await e.rd(A_STAT)
    assert st >> 20 == 1001 and (st >> 4) & 0xFFF == 0
    got = []
    for _ in range(1001):
        v = await e.rd(A_POP)
        assert v & 0x80000000
        got.append(v & 0xFFFF)
    assert got == ref_fir(e.m.h, allx)
    assert await e.rd(A_DONE) == 1001
    # CLEAR while busy always takes effect
    await e.push_many(xs)
    await e.wr(A_CTRL, 2)
    await e.wr(A_CTRL, 1)
    await e.wait_idle()
    assert await e.rd(A_STAT) == 0
    assert await e.rd(A_DONE) == 0
    assert await e.rd(A_SAT) == 0
    ys = [0x6000] + [0] * 3
    await e.push_many(ys)
    await e.wr(A_CTRL, 2)
    await e.wait_idle()
    got = []
    for _ in range(4):
        got.append((await e.rd(A_POP)) & 0xFFFF)
    assert got == ref_fir(e.m.h, ys)


# req: REQ-12, REQ-09, REQ-13, REQ-14, REQ-28, REQ-29, REQ-36
@cocotb.test()
async def test_random_chunks(dut):
    e = await setup(dut)
    r = rng()
    allx = []
    got = []
    for c in range(10):
        if c % 3 == 0:
            ch = [r.getrandbits(16) for _ in range(1000)]
        elif c % 3 == 1:
            ch = [r.choice([0x7FFF, 0x8000, r.getrandbits(16)]) for _ in range(1000)]
        else:
            ch = [(r.randrange(-3000, 3000)) & 0xFFFF for _ in range(1000)]
        allx += ch
        await e.push_many(ch)
        await e.run_and_wait()
        n = (await e.rd(A_STAT)) >> 20
        assert n == 1000
        for _ in range(n):
            v = await e.mrd(A_POP)  # compared with the model on every pop
            assert v & 0x80000000
            got.append(v & 0xFFFF)
    assert got == ref_fir(e.m.h, allx)
    assert await e.rd(A_DONE) == 10000
    assert await e.rd(A_SAT) == e.m.sat
