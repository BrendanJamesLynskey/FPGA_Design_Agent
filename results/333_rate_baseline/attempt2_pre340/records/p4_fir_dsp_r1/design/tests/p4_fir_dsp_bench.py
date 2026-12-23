"""cocotb bench for p4_fir_dsp_core against model.py and an independent FIR reference."""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

DESIGN_DIR = Path(__file__).resolve().parents[1]
ID_VAL = 0x20940001

REG_ID, REG_BUILD, REG_SCRATCH = 0x000, 0x004, 0x008
REG_CTRL, REG_PUSH, REG_POP, REG_STATUS, REG_SAT, REG_DONE = 0x010, 0x014, 0x018, 0x01C, 0x020, 0x024


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def load_coeffs():
    lines = [l.strip() for l in (DESIGN_DIR / "data" / "coeffs.hex").read_text().split() if l.strip()]
    return [s16(int(l, 16)) for l in lines]


COEFFS = load_coeffs()


class SignedModel(model.Model):
    """The reference model multiplies the coefficients by the raw unsigned sample;
    samples are signed 16-bit (spec: x[n] signed), so sign-extend before filtering."""

    def _compute(self, x):
        return super()._compute(s16(x))


class Ref:
    """Independent reference of the filter equation (spec behaviour.filter[0])."""

    def __init__(self):
        self.clear()

    def clear(self):
        self.hist = [0] * 32
        self.sat = 0
        self.done = 0

    def feed(self, x):
        self.hist = [s16(x)] + self.hist[:-1]
        s = sum(h * v for h, v in zip(COEFFS, self.hist))
        y = (s + 0x4000) >> 15
        if y > 32767:
            y = 32767
            self.sat += 1
        elif y < -32768:
            y = -32768
            self.sat += 1
        self.done += 1
        return y & 0xFFFF


def mkclock(sig, period):
    try:
        return Clock(sig, period, unit="ns")
    except TypeError:
        return Clock(sig, period, units="ns")


class Bench:
    def __init__(self, dut, params=None):
        self.dut = dut
        self.m = SignedModel(**(params or {}))
        self.last = {}

    async def start(self):
        d = self.dut
        cocotb.start_soon(mkclock(d.clk, 40).start())
        if hasattr(d, "clk_dp"):
            cocotb.start_soon(mkclock(d.clk_dp, 4).start())
        await self.reset(4)

    async def reset(self, n=4):
        d = self.dut
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        for _ in range(n):
            await RisingEdge(d.clk)
        await Timer(1, "ns")
        d.rst.value = 0
        self.m.reset()
        await self.idle(12)

    async def tick(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        await RisingEdge(d.clk)
        self.last = self.m.step({"h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata})
        await Timer(1, "ns")
        assert int(d.sfp_tx_disable.value) == 1, "sfp_tx_disable must be 1"

    async def idle(self, n):
        for _ in range(n):
            await self.tick()

    async def wr(self, addr, val):
        await self.tick(we=1, addr=addr, wdata=val)
        await self.tick()

    async def push_many(self, xs):
        for x in xs:
            await self.tick(we=1, addr=REG_PUSH, wdata=x & 0xFFFF)
        await self.tick()
        await self.tick()

    async def rd(self, addr, cmp=True):
        await self.tick(re=1, addr=addr)
        await self.tick()
        await self.tick()
        got = int(self.dut.h_rdata.value)
        if cmp:
            exp = self.last["h_rdata"]
            assert got == exp, f"read 0x{addr:03x}: rtl 0x{got:08x} model 0x{exp:08x}"
        return got

    async def wait_done(self, limit=60000):
        await self.idle(3)
        for _ in range(limit // 3):
            v = await self.rd(REG_STATUS, cmp=False)
            if not v & 1:
                break
        else:
            raise AssertionError("BUSY never cleared")
        for _ in range(2000):
            if not self.m.busy:
                break
            await self.tick()
        await self.idle(3)

    async def run_and_wait(self):
        await self.wr(REG_CTRL, 2)
        await self.wait_done()

    async def pop(self, n):
        out = []
        for _ in range(n):
            v = await self.rd(REG_POP)
            out.append(v)
        return out

    async def check_regs(self):
        for a in (REG_STATUS, REG_SAT, REG_DONE, REG_SCRATCH, REG_CTRL):
            await self.rd(a)


def vals(pops):
    for v in pops:
        assert v & 0x80000000 and not (v & 0x7FFF0000), f"bad pop word 0x{v:08x}"
    return [v & 0xFFFF for v in pops]


# req: REQ-27, REQ-28, REQ-29b, REQ-17, REQ-23, REQ-12, REQ-38, REQ-32, REQ-13e, REQ-14b
@cocotb.test()
async def test_reset_and_id(dut):
    b = Bench(dut)
    await b.start()
    assert await b.rd(REG_ID) == ID_VAL
    assert await b.rd(REG_BUILD) == 0  # BUILD reads 0 in simulation
    assert await b.rd(REG_SCRATCH) == 0
    assert await b.rd(REG_CTRL) == 0
    assert await b.rd(REG_STATUS) == 0
    assert await b.rd(REG_SAT) == 0
    assert await b.rd(REG_DONE) == 0
    assert await b.rd(REG_POP) == 0  # empty output FIFO reads 0
    # RUN on empty input FIFO: nothing happens, CTRL reads 0
    await b.wr(REG_CTRL, 2)
    await b.idle(10)
    assert await b.rd(REG_CTRL) == 0
    assert await b.rd(REG_STATUS) == 0
    assert await b.rd(REG_DONE) == 0
    await b.wr(REG_CTRL, 1)
    assert await b.rd(REG_CTRL) == 0


# req: REQ-29, REQ-29b, REQ-26, REQ-26b, REQ-23, REQ-12, REQ-22
@cocotb.test()
async def test_scratch_and_unmapped(dut):
    b = Bench(dut)
    await b.start()
    for v in (0xFFFFFFFF, 0x12345678, 0x80000000, 0x00000001, 0xA5A5A5A5, 0):
        await b.wr(REG_SCRATCH, v)
        assert await b.rd(REG_SCRATCH) == v
    await b.wr(REG_SCRATCH, 0xCAFEF00D)
    await b.push_many([5, 6, 7])
    unmapped = [0x00C, 0x028, 0x02C, 0x030, 0x040, 0x0FC, 0x100, 0x400, 0x800, 0xBFC, 0xFF8, 0xFFC]
    for a in unmapped:
        await b.wr(a, 0xFFFFFFFF)
    for a in unmapped:
        assert await b.rd(a) == 0, f"unmapped 0x{a:03x} must read 0"
    # writes to RO registers and unmapped ones changed nothing
    for a in (REG_ID, REG_BUILD, REG_STATUS, REG_SAT, REG_DONE):
        await b.wr(a, 0xFFFFFFFF)
    assert await b.rd(REG_ID) == ID_VAL
    assert await b.rd(REG_BUILD) == 0
    assert await b.rd(REG_SCRATCH) == 0xCAFEF00D
    assert await b.rd(REG_STATUS) == (3 << 4)
    assert await b.rd(REG_SAT) == 0
    assert await b.rd(REG_DONE) == 0


# req: REQ-24, REQ-25, REQ-25b, REQ-22
@cocotb.test()
async def test_bus_timing(dut):
    b = Bench(dut)
    await b.start()
    d = dut
    # write takes effect: read one idle clock after the write sees the new value
    await b.tick(we=1, addr=REG_SCRATCH, wdata=0x600DF00D)
    await b.tick()
    await b.tick(re=1, addr=REG_SCRATCH)
    await b.tick()
    await b.tick()
    assert int(d.h_rdata.value) == 0x600DF00D  # within 2 clocks of h_re
    # holds: no new h_re, other writes in between
    for i in range(6):
        await b.tick(we=(i % 2), addr=0x0FC if i % 2 else 0, wdata=0x11111111)
        assert int(d.h_rdata.value) == 0x600DF00D
    await b.tick(re=1, addr=REG_ID)
    await b.tick()
    await b.tick()
    assert int(d.h_rdata.value) == ID_VAL
    for _ in range(5):
        await b.tick()
        assert int(d.h_rdata.value) == ID_VAL
    # a repeated single-pulse read of OUT_POP pops once
    await b.push_many([1000])
    await b.run_and_wait()
    assert await b.rd(REG_STATUS) == (1 << 20)
    v = await b.rd(REG_POP)
    assert v & 0x80000000
    for _ in range(4):
        await b.tick()
        assert int(d.h_rdata.value) == v
    assert await b.rd(REG_STATUS) == 0


# req: REQ-01, REQ-04, REQ-05, REQ-09, REQ-16, REQ-16b, REQ-20, REQ-14, REQ-19, REQ-18c, REQ-18b
@cocotb.test()
async def test_impulse_step(dut):
    b = Bench(dut)
    await b.start()
    assert len(COEFFS) == 32 and all(COEFFS[k] == COEFFS[31 - k] for k in range(32))
    ref = Ref()
    # impulse: output k = round(h[k]*A)
    xs = [0x7FFF] + [0] * 39
    await b.push_many(xs)
    assert await b.rd(REG_STATUS) == (40 << 4)
    await b.run_and_wait()
    assert await b.rd(REG_STATUS) == (40 << 20)
    got = vals(await b.pop(40))
    exp = [ref.feed(x) for x in xs]
    assert got == exp
    for k in range(32):
        assert got[k] == ((COEFFS[k] * 32767 + 0x4000) >> 15) & 0xFFFF
    assert got[32:] == [0] * 8
    assert await b.rd(REG_DONE) == 40
    assert await b.rd(REG_STATUS) == 0
    # step (history persists; also negative values)
    xs = [0x2000] * 80 + [0xE000] * 60
    await b.push_many(xs)
    await b.run_and_wait()
    got = vals(await b.pop(len(xs)))
    assert got == [ref.feed(x) for x in xs]
    assert await b.rd(REG_DONE) == ref.done
    assert await b.rd(REG_POP) == 0


# req: REQ-11, REQ-04, REQ-20
@cocotb.test()
async def test_saturation(dut):
    b = Bench(dut)
    await b.start()
    ref = Ref()
    seq = []
    for j in range(32 * 4):
        c = COEFFS[31 - (j % 32)]
        seq.append(32767 if c > 0 else (-32767 if c < 0 else 0))
    xs = seq + [-v for v in seq] + [0x8000] * 40 + [0x7FFF] * 40
    await b.push_many(xs)
    await b.run_and_wait()
    got = vals(await b.pop(len(xs)))
    exp = [ref.feed(x) for x in xs]
    assert got == exp
    assert ref.sat > 10
    assert 0x7FFF in got and 0x8000 in got
    assert await b.rd(REG_SAT) == ref.sat
    assert await b.rd(REG_DONE) == len(xs)
    await b.wr(REG_CTRL, 1)
    assert await b.rd(REG_SAT) == 0


# req: REQ-13, REQ-13b, REQ-13c, REQ-13d, REQ-13e, REQ-16b
@cocotb.test()
async def test_clear(dut):
    b = Bench(dut)
    await b.start()
    ref = Ref()
    xs = [0x7FFF] * 50 + [0x1234, 0x4321]
    await b.push_many(xs)
    await b.run_and_wait()
    [ref.feed(x) for x in xs]
    await b.pop(10)
    await b.push_many([1, 2, 3, 4, 5])  # left in input FIFO
    await b.check_regs()
    await b.wr(REG_CTRL, 1)
    assert await b.rd(REG_CTRL) == 0
    assert await b.rd(REG_STATUS) == 0  # both FIFOs empty, not busy
    assert await b.rd(REG_SAT) == 0
    assert await b.rd(REG_DONE) == 0
    assert await b.rd(REG_POP) == 0
    await b.wr(REG_SCRATCH, 0x55)
    await b.wr(REG_CTRL, 1)
    # history zeroed: one sample gives only h[0] contribution
    ref.clear()
    await b.push_many([1000, 0, 0])
    await b.run_and_wait()
    got = vals(await b.pop(3))
    assert got == [ref.feed(x) for x in [1000, 0, 0]]
    assert got[0] == ((COEFFS[0] * 1000 + 0x4000) >> 15) & 0xFFFF
    assert await b.rd(REG_DONE) == 3
    # clear while saturated counts
    await b.push_many([0x7FFF] * 100)
    await b.run_and_wait()
    await b.wr(REG_CTRL, 1)
    ref.clear()
    await b.check_regs()
    # clear during a run
    await b.push_many([0x7FFF] * 300)
    await b.wr(REG_CTRL, 2)
    await b.idle(3)
    await b.wr(REG_CTRL, 1)
    await b.idle(40)
    ref.clear()
    assert await b.rd(REG_STATUS, cmp=False) == 0
    assert await b.rd(REG_DONE, cmp=False) == 0
    assert await b.rd(REG_POP, cmp=False) == 0


# req: REQ-18, REQ-18b, REQ-18c, REQ-15, REQ-19
@cocotb.test()
async def test_status_counts(dut):
    b = Bench(dut)
    await b.start()
    xs = [(i * 977) & 0xFFFF for i in range(37)]
    for i, x in enumerate(xs):
        await b.wr(REG_PUSH, x | ((i & 0xFFFF) << 16))  # upper bits ignored
        st = await b.rd(REG_STATUS)
        assert (st >> 4) & 0xFFF == i + 1
    await b.run_and_wait()
    st = await b.rd(REG_STATUS)
    assert st == (37 << 20)
    ref = Ref()
    got = vals(await b.pop(10))
    assert got == [ref.feed(x) for x in xs][:10]
    assert await b.rd(REG_STATUS) == (27 << 20)
    assert await b.rd(REG_DONE) == 37


# req: REQ-08, REQ-08b, REQ-15b, REQ-35, REQ-36, REQ-37, REQ-09, REQ-18b, REQ-18c
@cocotb.test()
async def test_fifo_full_overflow(dut):
    b = Bench(dut)
    await b.start()
    rng = random.Random(1234)
    ref = Ref()
    xs = [rng.randint(0, 0xFFFF) for _ in range(1030)]
    await b.push_many(xs[:1024])
    assert await b.rd(REG_STATUS) == (1024 << 4)
    await b.push_many(xs[1024:])  # ignored: input FIFO full
    assert await b.rd(REG_STATUS) == (1024 << 4)
    await b.run_and_wait()
    assert await b.rd(REG_STATUS) == (1024 << 20)
    assert await b.rd(REG_DONE) == 1024
    # output FIFO full: more input, RUN finds no room
    extra = [rng.randint(0, 0xFFFF) for _ in range(10)]
    await b.push_many(extra)
    assert await b.rd(REG_STATUS) == ((1024 << 20) | (10 << 4))
    await b.wr(REG_CTRL, 2)
    await b.idle(30)
    assert await b.rd(REG_STATUS) == ((1024 << 20) | (10 << 4))
    assert await b.rd(REG_DONE) == 1024
    got = vals(await b.pop(4))
    exp = [ref.feed(x) for x in xs[:1024]]
    assert got == exp[:4]
    await b.run_and_wait()  # room for 4: only 4 processed
    assert await b.rd(REG_DONE) == 1028
    assert await b.rd(REG_STATUS) == ((1024 << 20) | (6 << 4))
    got += vals(await b.pop(1024))
    exp += [ref.feed(x) for x in extra[:4]]
    assert got == exp
    assert await b.rd(REG_POP) == 0
    await b.run_and_wait()
    got = vals(await b.pop(6))
    assert got == [ref.feed(x) for x in extra[4:]]
    assert await b.rd(REG_DONE) == 1034


# req: REQ-09, REQ-37, REQ-14, REQ-18
# Reading asserted: RUN while BUSY is ignored; a sample pushed during BUSY is accepted
# (kept in the FIFO). Whether the running run also consumes it is not asserted:
# only in-count + done == pushed and the total output order are checked.
@cocotb.test()
async def test_run_while_busy(dut):
    b = Bench(dut)
    await b.start()
    rng = random.Random(77)
    ref = Ref()
    xs = [rng.randint(0, 0xFFFF) for _ in range(600)]
    await b.push_many(xs)
    await b.wr(REG_CTRL, 2)
    await b.idle(1)
    st = await b.rd(REG_STATUS, cmp=False)
    assert st & 1, "BUSY expected during a 600-sample run"
    await b.wr(REG_CTRL, 2)  # ignored
    late = [rng.randint(0, 0xFFFF) for _ in range(3)]
    await b.push_many(late)  # accepted during BUSY
    await b.wait_done()
    st = await b.rd(REG_STATUS, cmp=False)
    done = await b.rd(REG_DONE, cmp=False)
    incnt = (st >> 4) & 0xFFF
    assert done + incnt == 603
    assert done >= 600
    if incnt:
        await b.run_and_wait()
    allx = xs + late
    got = vals(await b.pop(603))
    assert got == [ref.feed(x) for x in allx]
    assert await b.rd(REG_POP, cmp=False) == 0


# req: REQ-06, REQ-18, REQ-14
@cocotb.test()
async def test_throughput_busy(dut):
    b = Bench(dut)
    await b.start()
    xs = [(i * 31) & 0xFFFF for i in range(1000)]
    await b.push_many(xs)
    await b.tick(we=1, addr=REG_CTRL, wdata=2)
    n = 0
    seen = False
    for _ in range(500):
        await b.tick()
        led0 = int(dut.led.value) & 1
        if led0:
            seen = True
            n += 1
        elif seen:
            break
    assert seen, "led[0] (BUSY) never rose"
    # 1000 samples at 10 clk_dp per clk = 100 clk, plus pipeline/CDC latency
    assert 90 <= n <= 160, f"busy lasted {n} clk"
    await b.wait_done()
    assert await b.rd(REG_DONE) == 1000


# req: REQ-10, REQ-20, REQ-04, REQ-09, REQ-11, REQ-19
@cocotb.test()
async def test_random_chunks(dut):
    b = Bench(dut)
    await b.start()
    rng = random.Random(cocotb.RANDOM_SEED)
    ref = Ref()
    total = 0
    for chunk in range(10):
        xs = []
        for _ in range(1000):
            r = rng.random()
            if r < 0.15:
                xs.append(0)
            elif r < 0.35:
                xs.append(rng.choice([0x7FFF, 0x8000, 0x7FFE, 0x8001]))
            elif r < 0.6:
                xs.append(rng.randint(-100, 100) & 0xFFFF)
            else:
                xs.append(rng.randint(0, 0xFFFF))
        if chunk % 3 == 1:  # aligned full-scale burst to force saturation
            sgn = 1 if chunk % 2 else -1
            for j in range(128):
                c = COEFFS[31 - (j % 32)]
                xs[100 + j] = (sgn * (32767 if c > 0 else -32767 if c < 0 else 0)) & 0xFFFF
        await b.push_many(xs)
        await b.run_and_wait()
        total += len(xs)
        assert await b.rd(REG_STATUS) == (len(xs) << 20)
        got = vals(await b.pop(len(xs)))
        assert got == [ref.feed(x) for x in xs], f"chunk {chunk}"
    assert await b.rd(REG_DONE) == 10000 == total
    assert await b.rd(REG_SAT) == ref.sat
    assert ref.sat > 0


# req: REQ-38, REQ-13, REQ-13b, REQ-29b
@cocotb.test()
async def test_reset_midrun(dut):
    b = Bench(dut)
    await b.start()
    await b.wr(REG_SCRATCH, 0xABCD)
    await b.push_many([0x7FFF] * 200)
    await b.wr(REG_CTRL, 2)
    await b.idle(4)
    await b.reset(4)
    await b.idle(10)
    await b.check_regs()
    assert await b.rd(REG_STATUS) == 0
    assert await b.rd(REG_SCRATCH) == 0
    ref = Ref()
    xs = [1000, 0, 0, 0]
    await b.push_many(xs)
    await b.run_and_wait()
    assert vals(await b.pop(4)) == [ref.feed(x) for x in xs]


# req: REQ-32, REQ-30
@cocotb.test()
async def test_sfp_led(dut):
    b = Bench(dut)
    await b.start()
    for _ in range(50):
        await b.tick()
        assert int(dut.sfp_tx_disable.value) == 1
        assert int(dut.led.value) & 1 == 0
    await b.push_many([5] * 300)
    await b.wr(REG_CTRL, 2)
    await b.idle(4)
    assert int(dut.led.value) & 1 == 1
    await b.wait_done()
    assert int(dut.led.value) & 1 == 0
