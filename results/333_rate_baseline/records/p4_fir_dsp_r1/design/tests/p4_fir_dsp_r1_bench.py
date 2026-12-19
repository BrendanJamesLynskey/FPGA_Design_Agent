"""cocotb bench for p4_fir_dsp_core: register port driven directly, checked against model.py."""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge

import model
from model import Model

ID_, BUILD, SCRATCH, CTRL, INP, OUTP, STAT, SAT, DONE = 0x00, 0x04, 0x08, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24
DEPTH = 1024


def _has(dut, name):
    try:
        getattr(dut, name)
        return True
    except AttributeError:
        return False


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def ref_outputs(h, xs, start):
    """Independent bench-side golden FIR: outputs for xs[start:], history from xs[:start]."""
    out = []
    for n in range(start, len(xs)):
        acc = 0
        for k in range(32):
            if n - k >= 0:
                acc += h[k] * s16(xs[n - k])
        y = (acc + 0x4000) >> 15
        y = max(-32768, min(32767, y))
        out.append(y & 0xFFFF)
    return out


def saturates(h, xs):
    n = len(xs) - 1
    acc = sum(h[k] * s16(xs[n - k]) for k in range(32) if n - k >= 0)
    y = (acc + 0x4000) >> 15
    return y > 32767 or y < -32768


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = Model()
        self.xs = []       # every sample pushed (and accepted) since CLEAR
        self.done_idx = 0  # samples already processed in the reference
        self.sfp_bad = 0

    async def start(self):
        d = self.dut
        for n in ("h_we", "h_re", "h_addr", "h_wdata"):
            getattr(d, n).value = 0
        d.rst.value = 1
        cocotb.start_soon(Clock(d.clk, 40, "ns").start())
        if _has(d, "clk_dsp"):
            cocotb.start_soon(Clock(d.clk_dsp, 4, "ns").start())
        cocotb.start_soon(self._sfp_mon())
        await self.reset()

    async def _sfp_mon(self):
        d = self.dut
        await RisingEdge(d.clk)
        while True:
            await FallingEdge(d.clk)
            if _has(d, "sfp_tx_disable"):
                assert int(d.sfp_tx_disable.value) == 1, "sfp_tx_disable dropped"

    async def reset(self):
        d = self.dut
        d.h_we.value = 0
        d.h_re.value = 0
        d.rst.value = 1
        for _ in range(12):
            await RisingEdge(d.clk)
        d.rst.value = 0
        for _ in range(24):
            await RisingEdge(d.clk)
        self.m = Model()
        self.xs = []
        self.done_idx = 0

    async def clks(self, n):
        for _ in range(n):
            await RisingEdge(self.dut.clk)

    async def write(self, addr, val):
        d = self.dut
        d.h_addr.value = addr
        d.h_wdata.value = val & 0xFFFFFFFF
        d.h_we.value = 1
        await RisingEdge(d.clk)
        d.h_we.value = 0

    async def write_many(self, addr, vals):
        d = self.dut
        d.h_addr.value = addr
        d.h_we.value = 1
        for v in vals:
            d.h_wdata.value = v & 0xFFFFFFFF
            await RisingEdge(d.clk)
        d.h_we.value = 0

    async def read(self, addr):
        d = self.dut
        d.h_addr.value = addr
        d.h_re.value = 1
        await RisingEdge(d.clk)   # captured here
        d.h_re.value = 0
        await RisingEdge(d.clk)
        await RisingEdge(d.clk)   # 2 clk after capture
        await FallingEdge(d.clk)
        return int(d.h_rdata.value)

    # ---- model-checked operations ----
    async def rd_chk(self, addr, msg=""):
        got = await self.read(addr)
        exp = self.m.read_reg(addr)
        assert got == exp, f"read 0x{addr:03x} {msg}: rtl 0x{got:08x} model 0x{exp:08x}"
        return got

    async def wr(self, addr, val):
        await self.write(addr, val)
        self.m.write_reg(addr, val)

    async def push(self, vals, junk=0):
        vals = list(vals)
        await self.write_many(INP, [((junk << 16) | (v & 0xFFFF)) for v in vals])
        for v in vals:
            if len(self.m.fin) < DEPTH:
                self.xs.append(v & 0xFFFF)
            self.m.write_reg(INP, (junk << 16) | (v & 0xFFFF))

    def model_run(self):
        self.m.write_reg(CTRL, 2)

    def model_finish(self):
        while self.m.busy:
            self.m.step()

    async def wait_idle(self, limit=6000):
        exp = self.m.read_reg(STAT) & ~1
        for _ in range(limit // 4):
            s = await self.read(STAT)
            if (s & 1) == 0 and s == exp:
                return s
        assert False, f"timeout: STATUS 0x{s:08x}, expected 0x{exp:08x} idle"

    async def run(self, expect_busy=False):
        """RUN, wait for completion, compare STATUS/SAMPLES_DONE/SAT with model."""
        await self.write(CTRL, 2)
        self.model_run()
        was_busy = self.m.busy
        if expect_busy and was_busy:
            s = await self.read(STAT)
            assert s & 1, "BUSY not 1 shortly after RUN"
            assert int(self.dut.led.value) & 1, "led[0] not BUSY"
        self.model_finish()
        await self.wait_idle()
        await self.rd_chk(DONE, "SAMPLES_DONE")
        await self.rd_chk(SAT, "SAT_COUNT")
        await self.rd_chk(CTRL, "CTRL")

    async def pop_all(self, check_ref=True):
        h = self.m.h
        n = len(self.m.fout)
        ref = ref_outputs(h, self.xs, self.done_idx)[:n] if check_ref else None
        for i in range(n):
            got = await self.read(OUTP)
            exp = self.m.read_reg(OUTP)
            assert got == exp, f"OUT_POP[{i}] rtl 0x{got:08x} model 0x{exp:08x}"
            assert got >> 31 == 1
            if ref is not None:
                assert got & 0xFFFF == ref[i], f"OUT_POP[{i}] vs bench ref 0x{ref[i]:04x}"
        self.done_idx += n
        return n

    async def stream(self, xs, chunk=1000):
        for i in range(0, len(xs), chunk):
            await self.push(xs[i:i + chunk])
            await self.run()
            await self.pop_all()

    async def clear(self):
        await self.wr(CTRL, 1)
        self.xs = []
        self.done_idx = 0
        await self.clks(30)
        await self.rd_chk(STAT, "STATUS after CLEAR")
        await self.rd_chk(CTRL, "CTRL after CLEAR")
        await self.rd_chk(SAT)
        await self.rd_chk(DONE)


async def setup(dut):
    b = Bench(dut)
    await b.start()
    return b


# req: REQ-30, REQ-42, REQ-14, REQ-24, REQ-25, REQ-35, REQ-31, REQ-19
@cocotb.test()
async def test_smoke_reset_values(dut):
    b = await setup(dut)
    assert await b.read(ID_) == 0x20940001
    for a in (BUILD, SCRATCH, CTRL, OUTP, STAT, SAT, DONE):
        await b.rd_chk(a, "reset value")
    assert await b.read(SCRATCH) == 0
    assert await b.read(OUTP) == 0
    assert int(dut.led.value) == 0
    # reset clears state (FIFOs, scratch)
    await b.wr(SCRATCH, 0xDEADBEEF)
    await b.push([1, 2, 3])
    await b.reset()
    assert await b.read(SCRATCH) == 0
    assert await b.read(STAT) == 0
    assert await b.read(OUTP) == 0


# req: REQ-26, REQ-27, REQ-41, REQ-32, REQ-24, REQ-25, REQ-42
@cocotb.test()
async def test_bus_timing_and_scratch(dut):
    b = await setup(dut)
    d = dut
    for v in (0xFFFFFFFF, 0x55555555, 0xAAAAAAAA, 0x80000001, 0x12345678, 0, 1):
        # write at edge E1; read pulse immediately on the next edge E2 sees the new value
        d.h_addr.value = SCRATCH
        d.h_wdata.value = v
        d.h_we.value = 1
        await RisingEdge(d.clk)
        d.h_we.value = 0
        d.h_addr.value = SCRATCH
        d.h_re.value = 1
        await RisingEdge(d.clk)
        d.h_re.value = 0
        await RisingEdge(d.clk)
        await RisingEdge(d.clk)
        await FallingEdge(d.clk)
        assert int(d.h_rdata.value) == v, f"scratch back-to-back 0x{v:08x}"
        b.m.write_reg(SCRATCH, v)
    # h_rdata holds until next h_re, whatever happens on the other inputs
    await b.write(SCRATCH, 0xCAFEF00D)
    assert await b.read(SCRATCH) == 0xCAFEF00D
    for i in range(12):
        d.h_addr.value = [ID_, STAT, 0x3FC, OUTP][i % 4]
        d.h_wdata.value = 0x1000 + i
        d.h_we.value = 1 if i % 3 == 0 else 0
        if i % 3 == 0:
            d.h_addr.value = 0x2C   # unmapped write, must not disturb
        await RisingEdge(d.clk)
        await FallingEdge(d.clk)
        assert int(d.h_rdata.value) == 0xCAFEF00D, "h_rdata did not hold"
    d.h_we.value = 0
    # read of a different register replaces it
    assert await b.read(ID_) == 0x20940001
    # write takes effect in exactly one clock: a read issued the same edge as write sees
    # the old or new value only on E2+ (checked above); also a write is not visible as a change
    # of a RO register
    await b.write(ID_, 0)
    assert await b.read(ID_) == 0x20940001


# req: REQ-28, REQ-29, REQ-25, REQ-14, REQ-30
@cocotb.test()
async def test_unmapped_and_ro_writes(dut):
    b = await setup(dut)
    await b.wr(SCRATCH, 0x13572468)
    await b.push([5, 6, 7])
    for a in (0x00C, 0x02C, 0x030, 0x040, 0x080, 0x100, 0x400, 0x800, 0xFFC, 0x3C0):
        assert await b.read(a) == 0, f"unmapped 0x{a:03x} must read 0"
    for a in (0x00C, 0x02C, 0x030, 0x040, 0x100, 0x400, 0x800, 0xFFC, 0x3C0):
        await b.write(a, 0xFFFFFFFF)
        await b.write(a, 0x2)       # looks like RUN
        await b.write(a, 0x1)       # looks like CLEAR
    for a in (ID_, BUILD, OUTP, STAT, SAT, DONE):  # RO registers ignore writes
        await b.write(a, 0xFFFFFFFF)
    await b.clks(40)
    await b.rd_chk(ID_)
    await b.rd_chk(BUILD)
    await b.rd_chk(SCRATCH)
    await b.rd_chk(STAT, "state unchanged by stray writes")
    await b.rd_chk(SAT)
    await b.rd_chk(DONE)
    # only h_addr[11:2] selects: byte offsets within the word alias to it
    assert await b.read(SCRATCH + 1) == 0x13572468
    assert await b.read(ID_ + 3) == 0x20940001
    await b.write(SCRATCH + 2, 0x0BADF00D)
    b.m.write_reg(SCRATCH, 0x0BADF00D)
    await b.rd_chk(SCRATCH)
    await b.run()
    await b.pop_all()


# req: REQ-01, REQ-02, REQ-04, REQ-05, REQ-22, REQ-11, REQ-38, REQ-39, REQ-17, REQ-18, REQ-21
@cocotb.test()
async def test_impulse_and_step(dut):
    b = await setup(dut)
    # impulse (zero history: samples before the first read as 0)
    await b.stream([0x7FFF] + [0] * 63)
    await b.clear()
    await b.stream([1] + [0] * 40)
    await b.clear()
    await b.stream([0x8000] + [0] * 40)
    await b.clear()
    # step responses
    await b.stream([0x4000] * 80)
    await b.clear()
    await b.stream([0x7FFF] * 80)
    await b.clear()
    await b.stream([0x8000] * 80)
    await b.clear()
    # impulse placed after earlier data without CLEAR (history persists)
    await b.stream([100, -200 & 0xFFFF, 300, 0, 0, 0])
    await b.stream([0x7FFF] + [0] * 40)
    # low-16-bit push with junk in the upper bits
    await b.push([0x1234, 0xF234], junk=0xABCD)
    await b.run()
    await b.pop_all()


# req: REQ-13, REQ-04, REQ-21
@cocotb.test()
async def test_saturation_count(dut):
    b = await setup(dut)
    h = b.m.h
    for sign in (1, -1):
        xs = [(32767 if (h[31 - j] >= 0) == (sign > 0) else -32768) & 0xFFFF for j in range(32)]
        xs = [x if h[31 - j] != 0 else 0 for j, x in enumerate(xs)]
        await b.clear()
        await b.stream(xs)
        assert saturates(h, [s16(x) for x in xs]), "bench stimulus must saturate"
        assert b.m.sat >= 1
        s = await b.rd_chk(SAT)
        assert s >= 1
    # several saturating outputs, then non-saturating ones do not count
    await b.clear()
    big = [0x7FFF if h[31 - j] >= 0 else 0x8000 for j in range(32)]
    await b.stream(big * 3 + [0] * 70)
    await b.rd_chk(SAT, "count after repeated saturation")
    await b.rd_chk(DONE)
    assert b.m.sat >= 2
    await b.clear()
    await b.rd_chk(SAT)


# req: REQ-06, REQ-38, REQ-20, REQ-04, REQ-11
@cocotb.test()
async def test_throughput_one_sample_per_dsp_clock(dut):
    b = await setup(dut)
    rng = random.Random(7)
    xs = [rng.randrange(0x10000) for _ in range(1000)]
    await b.push(xs)
    await b.write(CTRL, 2)
    b.model_run()
    n = 0
    seen = False
    while True:
        await FallingEdge(dut.clk)
        n += 1
        busy = int(dut.led.value) & 1
        if busy:
            seen = True
        elif seen or n > 6:
            break
        assert n < 400, "BUSY never fell"
    assert seen, "BUSY never rose after RUN"
    # 1000 samples at one per 4 ns = 100 clk (25 MHz); allow pipeline/CDC slack
    assert 95 <= n <= 150, f"1000 samples took {n} clk (expected about 100)"
    s = await b.read(STAT)
    b.model_finish()
    assert s == b.m.read_reg(STAT), f"STATUS at end of BUSY 0x{s:08x}"
    assert s >> 20 == 1000
    await b.pop_all()


# req: REQ-12, REQ-22, REQ-11, REQ-04, REQ-38, REQ-17, REQ-18, REQ-05, REQ-21, REQ-13
@cocotb.test()
async def test_chunked_10000(dut):
    b = await setup(dut)
    rng = random.Random(int(os.environ.get("RANDOM_SEED", "1")) * 7919 + 3)
    xs = []
    for i in range(10000):
        r = rng.random()
        if r < 0.05:
            xs.append(rng.choice([0x7FFF, 0x8000]))
        else:
            xs.append(rng.randrange(0x10000) if r < 0.6 else rng.randrange(-3000, 3000) & 0xFFFF)
    await b.stream(xs, chunk=1000)    # 10 chunks, no CLEAR
    assert b.m.done == 10000
    await b.rd_chk(DONE)
    await b.rd_chk(SAT)
    # the model is chunk-invariant: the bench reference ran over the whole 10000-sample stream
    assert len(b.xs) == 10000


# req: REQ-09, REQ-10, REQ-40, REQ-20, REQ-17, REQ-38, REQ-18
@cocotb.test()
async def test_fifo_capacity_and_full(dut):
    b = await setup(dut)
    rng = random.Random(11)
    first = [rng.randrange(0x10000) for _ in range(DEPTH)]
    await b.push(first)
    s = await b.rd_chk(STAT, "input FIFO full")
    assert (s >> 4) & 0xFFF == DEPTH
    # writes when full are ignored
    await b.push([0x7FFF, 0x1111, 0x2222])
    s = await b.rd_chk(STAT, "input FIFO after overflow writes")
    assert (s >> 4) & 0xFFF == DEPTH
    await b.run(expect_busy=True)
    s = await b.rd_chk(STAT, "output FIFO full")
    assert s >> 20 == DEPTH and (s >> 4) & 0xFFF == 0
    assert int(dut.led.value) == 2
    # output FIFO full and input refilled: RUN can process nothing
    second = [rng.randrange(0x10000) for _ in range(DEPTH)]
    await b.push(second)
    await b.run()
    s = await b.rd_chk(STAT, "RUN with no room")
    assert (s >> 4) & 0xFFF == DEPTH and s >> 20 == DEPTH and not s & 1
    await b.rd_chk(DONE, "SAMPLES_DONE counts only processed")
    # pop 10 outputs => room for 10 more
    for _ in range(10):
        await b.rd_chk(OUTP)
    b.done_idx += 10
    await b.run()
    s = await b.rd_chk(STAT, "partial run")
    assert s >> 20 == DEPTH and (s >> 4) & 0xFFF == DEPTH - 10
    await b.rd_chk(DONE)
    # drain it all: outputs in order, FIFO to empty
    await b.pop_all(check_ref=False)
    await b.rd_chk(STAT)
    assert await b.read(OUTP) == 0
    await b.run()
    await b.pop_all(check_ref=False)
    await b.rd_chk(STAT)
    assert await b.read(OUTP) == 0
    assert int(dut.led.value) == 0


# req: REQ-39, REQ-16, REQ-15, REQ-20, REQ-33, REQ-38
@cocotb.test()
async def test_busy_behaviour(dut):
    b = await setup(dut)
    rng = random.Random(5)
    xs = [rng.randrange(0x10000) for _ in range(900)]
    await b.push(xs)
    await b.write(CTRL, 2)
    b.model_run()
    s = await b.read(STAT)
    assert s & 1, "BUSY"
    assert int(dut.led.value) & 1
    # while busy: RUN ignored, IN_PUSH accepted but not processed until the next RUN
    await b.wr(CTRL, 2)
    await b.push([111, 222, 333])
    s = await b.read(STAT)
    assert s & 1, "still busy (run must not have been restarted/extended)"
    b.model_finish()
    await b.wait_idle()
    await b.rd_chk(STAT)
    await b.rd_chk(DONE)
    assert (await b.read(STAT) >> 4) & 0xFFF == 3
    await b.pop_all()
    await b.run()
    await b.pop_all()
    await b.rd_chk(DONE)
    # CLEAR while BUSY aborts the run
    await b.clear()
    xs = [rng.randrange(0x10000) for _ in range(1000)]
    await b.push(xs)
    await b.write(CTRL, 2)
    b.model_run()
    await b.clks(5)
    assert (await b.read(STAT)) & 1
    await b.write(CTRL, 1)
    b.m.write_reg(CTRL, 1)
    b.xs = []
    b.done_idx = 0
    await b.clks(200)   # any in-flight results must not appear
    s = await b.rd_chk(STAT, "after abort")
    assert s == 0
    await b.rd_chk(DONE)
    await b.rd_chk(SAT)
    assert await b.read(OUTP) == 0
    assert int(dut.led.value) == 0
    # history is zero after the abort
    await b.stream([0x7FFF] + [0] * 40)
    # RUN on empty input does nothing
    await b.run()
    await b.rd_chk(STAT)
    assert int(dut.led.value) == 0


# req: REQ-15, REQ-16, REQ-05, REQ-13, REQ-21, REQ-20, REQ-33, REQ-35
@cocotb.test()
async def test_clear_and_leds(dut):
    b = await setup(dut)
    h = b.m.h
    big = [0x7FFF if h[31 - j] >= 0 else 0x8000 for j in range(32)]
    await b.push(big + [0x1000] * 20)
    await b.run()
    # led[1] = output FIFO not empty
    assert int(dut.led.value) == 2
    await b.push([1, 2, 3, 4])          # input FIFO non-empty, output FIFO non-empty
    assert (await b.read(CTRL)) == 0
    await b.wr(CTRL, 1)
    b.xs = []
    b.done_idx = 0
    await b.clks(30)
    assert await b.read(CTRL) == 0
    await b.rd_chk(STAT)
    assert await b.read(STAT) == 0
    assert await b.read(SAT) == 0
    assert await b.read(DONE) == 0
    assert await b.read(OUTP) == 0
    assert int(dut.led.value) == 0
    # history zeroed: an impulse right after CLEAR gives the bare coefficients
    await b.stream([0x7FFF] + [0] * 33)
    # CLEAR is self-clearing: a following RUN-less sequence processes nothing
    await b.push([9, 9])
    await b.clks(20)
    await b.rd_chk(STAT)
    # (a write of 3 = CLEAR+RUN together is not defined by the spec and is not tested)
    for _ in range(5):
        await b.clks(3)
        assert int(dut.sfp_tx_disable.value) == 1


# req: REQ-04, REQ-05, REQ-11, REQ-12, REQ-13, REQ-15, REQ-16, REQ-17, REQ-18, REQ-19, REQ-20, REQ-21, REQ-28, REQ-29, REQ-32, REQ-40, REQ-10, REQ-09
@cocotb.test()
async def test_random_traffic(dut):
    b = await setup(dut)
    seed = int(getattr(cocotb, "RANDOM_SEED", 1) or 1)
    rng = random.Random(seed)
    h = b.m.h

    def sample():
        c = rng.choice(["zero", "one", "max", "min", "rand", "rand", "small", "pat"])
        if c == "zero":
            return 0
        if c == "one":
            return 1
        if c == "max":
            return 0x7FFF
        if c == "min":
            return 0x8000
        if c == "small":
            return rng.randrange(-500, 500) & 0xFFFF
        if c == "pat":
            return 0x7FFF if rng.random() < 0.5 else 0x8000
        return rng.randrange(0x10000)

    for it in range(120):
        op = rng.choice(["push", "push", "run", "run", "pop", "pop", "status", "clear",
                         "scratch", "unmapped", "counters", "pushrun"])
        if op in ("push", "pushrun"):
            k = rng.choice([1, 2, 5, 20, 60, 150, 400])
            if rng.random() < 0.05:
                k = 1100  # overflow the input FIFO
            junk = rng.randrange(0x10000) if rng.random() < 0.5 else 0
            await b.push([sample() for _ in range(k)], junk=junk)
            if op == "pushrun":
                await b.run()
        elif op == "run":
            await b.run()
        elif op == "pop":
            k = rng.choice([1, 3, 10, 50, 1100])
            for _ in range(min(k, len(b.m.fout) + 2)):
                got = await b.read(OUTP)
                exp = b.m.read_reg(OUTP)
                assert got == exp, f"it {it} pop rtl 0x{got:08x} model 0x{exp:08x}"
        elif op == "status":
            await b.rd_chk(STAT)
        elif op == "clear":
            if rng.random() < 0.5:
                await b.clear()
        elif op == "scratch":
            v = rng.choice([0, 0xFFFFFFFF, rng.getrandbits(32)])
            await b.wr(SCRATCH, v)
            await b.rd_chk(SCRATCH)
        elif op == "unmapped":
            a = rng.choice([0x00C, 0x02C, 0x040, 0x7FC, 0xFFC])
            await b.write(a, rng.getrandbits(32))
            assert await b.read(a) == 0
        else:
            await b.rd_chk(SAT)
            await b.rd_chk(DONE)
            await b.rd_chk(ID_)
        # keep the reference (used only by pop_all) consistent: the model alone is the oracle here
    # final drain compared with the model
    await b.run()
    await b.pop_all(check_ref=False)
    await b.rd_chk(STAT)
    await b.rd_chk(SAT)
    await b.rd_chk(DONE)
