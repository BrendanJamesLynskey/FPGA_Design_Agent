"""cocotb bench for the p5 async FIFO soak register core (clk25 bus, gt_refclk reader).

The two clocks are asynchronous, so the model (one step = one clk25 cycle) is compared
with tolerances for the reader-side counters; register behaviour is compared exactly.
COUNTER_WIDTH is overridden to 12 (the same value goes to the model) so the wrap is reachable.
Reading chosen for CLEAR written with RUN=1: it is ignored entirely (nothing cleared).
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402,F401
from model import Model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

CW = 12
M = 1 << CW
W_, R_, E_, OV_, UN_, ST_, OC_ = range(7)
CTRL, SNAP = 0x10, 0x30
SNAP_REGS = list(range(0x14, 0x30, 4))


def near(a, b, tol):
    d = (a - b) % M
    return min(d, M - d) <= tol


def expect_near(name, a, b, tol):
    assert near(a, b, tol), f"{name}: rtl {a} model {b} tol {tol}"


async def clock(p, n, half_ps, delay=0):
    p.value = 0
    if n is not None:
        n.value = 1
    if delay:
        await Timer(delay, "ps")
    while True:
        p.value = 1
        if n is not None:
            n.value = 0
        await Timer(half_ps, "ps")
        p.value = 0
        if n is not None:
            n.value = 1
        await Timer(half_ps, "ps")


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.clk = dut.clk25 if hasattr(dut, "clk25") else dut.clk
        self.n = 0
        self.m = Model(COUNTER_WIDTH=CW)
        self.use_model = True
        self.snap_tick = 0

    async def start(self):
        d = self.dut
        for s in ("h_we", "h_re", "h_addr", "h_wdata"):
            getattr(d, s).value = 0
        if hasattr(d, "rst"):
            d.rst.value = 1
        cocotb.start_soon(clock(self.clk, None, 20000))
        if hasattr(d, "gt_refclk"):
            cocotb.start_soon(clock(d.gt_refclk, None, 3200, 1700))
        else:
            cocotb.start_soon(clock(d.gt_refclk_p, d.gt_refclk_n, 3200, 1700))

    def check_sfp(self):
        assert str(self.dut.sfp_tx_disable.value) == "1", "sfp_tx_disable must be 1"

    async def reset(self, cycles=10):
        d = self.dut
        for s in ("h_we", "h_re", "h_addr", "h_wdata"):
            getattr(d, s).value = 0
        if hasattr(d, "rst"):
            d.rst.value = 1
        for _ in range(cycles):
            await RisingEdge(self.clk)
        await Timer(1, "ns")
        self.check_sfp()
        if hasattr(d, "rst"):
            d.rst.value = 0
        self.m.reset()
        for _ in range(8):
            await self.tick()

    async def tick(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        await RisingEdge(self.clk)
        await Timer(1, "ns")
        out = {"h_rdata": 0}
        if self.use_model:
            out = self.m.step({"h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata})
        self.n += 1
        self.check_sfp()
        return out

    async def ticks(self, k):
        for _ in range(k):
            await self.tick()

    async def write(self, addr, val):
        await self.tick(we=1, addr=addr, wdata=val)

    async def read(self, addr):
        """h_re for one clock, value checked 2 clocks after the h_re edge."""
        await self.tick(re=1, addr=addr)
        out = await self.tick(addr=0x3FC)
        return int(self.dut.h_rdata.value), out["h_rdata"]

    async def read_chk(self, addr, expect=None):
        r, mv = await self.read(addr)
        if expect is None:
            expect = mv
        assert r == expect, f"read {addr:#x}: rtl {r:#x} expected {expect:#x}"
        return r

    async def snapshot(self):
        await self.write(SNAP, 1)
        self.snap_tick = self.n
        await self.ticks(8)
        vals = []
        for off in SNAP_REGS:
            r, _ = await self.read(off)
            vals.append(r)
        return vals, list(self.m.snap)

    def led(self):
        return int(self.dut.led.value)

    async def stop(self, settle=30):
        await self.write(CTRL, 0)
        await self.ticks(settle)


def no_ovf_unf(vals):
    assert vals[OV_] == 0, f"OVERFLOWS {vals[OV_]}"
    assert vals[UN_] == 0, f"UNDERFLOWS {vals[UN_]}"


# req: REQ-01, REQ-02, REQ-03, REQ-27
@cocotb.test()
async def test_reset_and_id(dut):
    env = Env(dut)
    await env.start()
    await env.reset()
    await env.read_chk(0x00, 0x20950001)
    await env.read(0x04)  # BUILD: USR_ACCESS word (0 in simulation); only checked on hardware
    await env.read_chk(0x08, 0)
    await env.read_chk(CTRL, 0)
    vals, _ = await env.snapshot()
    assert vals == [0] * 7, vals
    assert env.led() == 0
    # dirty the state, then a reset must return everything to its reset value
    await env.write(0x08, 0xDEADBEEF)
    await env.write(CTRL, 3)
    await env.ticks(300)
    await env.reset()
    await env.read_chk(0x00, 0x20950001)
    await env.read_chk(0x08, 0)
    await env.read_chk(CTRL, 0)
    vals, _ = await env.snapshot()
    assert vals == [0] * 7, vals
    assert env.led() == 0


# req: REQ-30, REQ-04, REQ-31, REQ-01
@cocotb.test()
async def test_scratch_unmapped_ro(dut):
    env = Env(dut)
    await env.start()
    await env.reset()
    for v in (0xFFFFFFFF, 0, 0xA5A5A5A5, 0x5A5A5A5A, 0x80000000, 1, 0x12345678):
        await env.write(0x08, v)
        await env.read_chk(0x08, v)
    await env.write(0x08, 0x600DF00D)
    unmapped = [0x00C, 0x034, 0x038, 0x03C, 0x040, 0x080, 0x100, 0x400, 0x800, 0xFFC]
    for a in unmapped:
        await env.read_chk(a, 0)
    for a in unmapped:
        await env.write(a, 0xFFFFFFFF)
    await env.read_chk(0x08, 0x600DF00D)
    await env.read_chk(CTRL, 0)
    await env.read_chk(0x00, 0x20950001)
    # writes to read-only registers change nothing
    await env.write(0x00, 0xFFFFFFFF)
    await env.write(0x04, 0xFFFFFFFF)
    for a in SNAP_REGS:
        await env.write(a, 0xFFFFFFFF)
    await env.read_chk(0x00, 0x20950001)
    vals, _ = await env.snapshot()
    assert vals == [0] * 7, vals
    for a in unmapped:
        await env.read_chk(a, 0)
    # reserved CTRL bits read 0 and a write of them has no effect
    await env.write(CTRL, 0xFFFFFFF0)
    await env.read_chk(CTRL, 0)
    await env.read_chk(SNAP, 0)
    assert env.led() == 0


# req: REQ-05, REQ-32
@cocotb.test()
async def test_read_latency_hold(dut):
    env = Env(dut)
    await env.start()
    await env.reset()
    await env.write(0x08, 0xCAFEF00D)
    await env.ticks(2)
    await env.read_chk(0x08, 0xCAFEF00D)
    await env.read_chk(0x00, 0x20950001)
    # hold: after the read, other bus activity (no h_re) must not change h_rdata
    for i in range(10):
        await env.tick(we=1 if i % 2 == 0 else 0, addr=0x08 if i % 2 == 0 else 0x100 + 4 * i,
                       wdata=0x11111111 * (i + 1))
        assert int(dut.h_rdata.value) == 0x20950001, f"h_rdata changed at hold clock {i}"
    # back-to-back reads: the last h_re wins
    await env.tick(re=1, addr=0x00)
    await env.tick(re=1, addr=0x08)
    await env.tick(addr=0x14)
    out = await env.tick(addr=0x14)
    assert int(dut.h_rdata.value) == out["h_rdata"]
    for _ in range(6):
        await env.tick()
        assert int(dut.h_rdata.value) == out["h_rdata"]
    # an unmapped read returns 0 and then holds 0
    await env.read_chk(0x7FC, 0)


# req: REQ-06
@cocotb.test()
async def test_write_timing(dut):
    env = Env(dut)
    await env.start()
    await env.reset()
    # write at clock 1, read requested at clock 2 (the clock after) sees the new value
    for v in (0x01234567, 0xFEDCBA98, 0):
        await env.tick(we=1, addr=0x08, wdata=v)
        await env.tick(re=1, addr=0x08)
        await env.tick()
        assert int(dut.h_rdata.value) == v
        await env.ticks(2)
    # two writes in consecutive clocks: the last one stands
    await env.tick(we=1, addr=0x08, wdata=0x1111)
    await env.tick(we=1, addr=0x08, wdata=0x2222)
    await env.tick(re=1, addr=0x08)
    await env.tick()
    assert int(dut.h_rdata.value) == 0x2222
    # CTRL: write then read in the next clock
    await env.tick(we=1, addr=CTRL, wdata=2)
    await env.tick(re=1, addr=CTRL)
    await env.tick()
    assert int(dut.h_rdata.value) == 2
    await env.write(CTRL, 0)
    await env.ticks(3)
    await env.read_chk(CTRL, 0)


# req: REQ-09, REQ-10, REQ-33, REQ-08, REQ-07, REQ-20, REQ-21
@cocotb.test()
async def test_fast_run(dut):
    env = Env(dut)
    await env.start()
    await env.reset()
    await env.write(CTRL, 1)
    t0 = env.n
    await env.ticks(2500)
    assert env.led() == 1, f"led {env.led():#x}"
    await env.read_chk(CTRL, 1)
    t_stop = env.n
    await env.stop()
    run_ticks = t_stop - t0
    vals, ms = await env.snapshot()
    no_ovf_unf(vals)
    assert vals[E_] == 0, "DATA_ERRS in a plain run"
    assert abs(vals[W_] - run_ticks) <= 6, f"WORDS_W {vals[W_]} vs {run_ticks} run clocks"
    expect_near("WORDS_W", vals[W_], ms[W_], 4)
    expect_near("WORDS_R", vals[R_], ms[R_], 24)
    assert (vals[W_] - vals[R_]) % M <= 24, f"FIFO not drained by fast reader: {vals}"
    assert vals[ST_] == 0, "STALL_W with a fast reader"
    assert 1 <= vals[OC_] <= 16, f"OCC_MAX {vals[OC_]}"
    assert env.led() == 0
    # counters stay put once RUN is 0
    vals2, _ = await env.snapshot()
    assert vals2 == vals, (vals, vals2)


# req: REQ-12, REQ-34, REQ-11, REQ-07, REQ-09, REQ-17, REQ-18
@cocotb.test()
async def test_slow_fill(dut):
    env = Env(dut)
    await env.start()
    await env.reset()
    await env.write(CTRL, 3)
    t0 = env.n
    await env.ticks(3000)
    assert env.led() & 1 == 1
    va, ma = await env.snapshot()
    ta = env.snap_tick
    no_ovf_unf(va)
    assert 500 <= (va[W_] - va[R_]) % M <= 520, f"FIFO should be full at snapshot A: {va}"
    await env.ticks(800 - 8 - 14)
    vb, mb = await env.snapshot()
    tb = env.snap_tick
    dt = tb - ta
    no_ovf_unf(vb)
    dr = (vb[R_] - va[R_]) % M
    dw = (vb[W_] - va[W_]) % M
    ds = (vb[ST_] - va[ST_]) % M
    exp_r = dt * 6.25 / 8
    assert abs(dr - exp_r) <= 4, f"reader pops {dr} in {dt} clk25, expected about {exp_r} (1 per 8 gt_refclk)"
    assert abs(dw + ds - dt) <= 4, f"writes {dw} + stalls {ds} != {dt} writer clocks"
    assert ds > 0.15 * dt, f"STALL_W grew only {ds} in {dt} clocks with a full FIFO"
    assert vb[E_] == 0
    await env.ticks(200)
    t_stop = env.n
    await env.stop()
    vals, ms = await env.snapshot()
    no_ovf_unf(vals)
    assert vals[E_] == 0
    assert 505 <= (vals[W_] - vals[R_]) % M <= 512, f"FIFO depth: {vals}"
    assert 508 <= vals[OC_] <= 512, f"OCC_MAX {vals[OC_]}"
    assert vals[ST_] >= 100
    assert abs(((vals[W_] + vals[ST_]) % M) - ((t_stop - t0) % M)) <= 8
    expect_near("WORDS_W", vals[W_], ms[W_], 40)
    expect_near("WORDS_R", vals[R_], ms[R_], 40)
    expect_near("STALL_W", vals[ST_], ms[ST_], 40)
    assert env.led() == 0
    # fast reader drains the 512 words and every one still checks out
    await env.write(CTRL, 1)
    await env.ticks(300)
    await env.stop()
    vals, _ = await env.snapshot()
    no_ovf_unf(vals)
    assert vals[E_] == 0, "DATA_ERRS after draining a full FIFO"
    assert (vals[W_] - vals[R_]) % M <= 24, vals


# req: REQ-13, REQ-35, REQ-14
@cocotb.test()
async def test_inject(dut):
    env = Env(dut)
    await env.start()
    await env.reset()
    await env.write(CTRL, 1)
    await env.ticks(100)
    base, _ = await env.snapshot()
    assert base[E_] == 0
    for k in range(1, 4):
        await env.write(CTRL, 9)
        await env.ticks(40)
        await env.read_chk(CTRL, 1)  # INJECT reads 0 after the one word is flipped
        v, ms = await env.snapshot()
        assert v[E_] == k, f"DATA_ERRS {v[E_]} after {k} injects (must rise by exactly 1 each)"
        assert ms[E_] == k
        no_ovf_unf(v)
        assert env.led() == 3, f"led {env.led():#x}"
        await env.ticks(100)
    v, _ = await env.snapshot()
    assert v[E_] == 3, "DATA_ERRS rose without an INJECT (only one word per INJECT is flipped)"
    # inject while the FIFO is full and the reader slow
    await env.write(CTRL, 3)
    await env.ticks(3200)
    await env.write(CTRL, 0xB)
    await env.ticks(60)
    await env.read_chk(CTRL, 3)
    v, _ = await env.snapshot()
    assert v[E_] == 4, f"DATA_ERRS {v[E_]}"
    no_ovf_unf(v)
    await env.write(CTRL, 1)
    await env.ticks(300)
    await env.stop()
    v, _ = await env.snapshot()
    assert v[E_] == 4, f"DATA_ERRS {v[E_]} after drain"
    no_ovf_unf(v)
    assert env.led() == 2, f"sticky error led {env.led():#x}"


# req: REQ-15, REQ-36, REQ-16, REQ-37
@cocotb.test()
async def test_clear(dut):
    env = Env(dut)
    await env.start()
    await env.reset()
    # CLEAR while RUN=1 changes no counter and does not restart the sequences
    await env.write(CTRL, 9)
    await env.ticks(300)
    v0, _ = await env.snapshot()
    assert v0[E_] == 1
    await env.ticks(100)
    await env.write(CTRL, 5)  # RUN=1, CLEAR=1
    await env.ticks(300)
    v1, _ = await env.snapshot()
    assert v1[E_] == 1, f"CLEAR while RUN=1 must not clear DATA_ERRS or add errors: {v1}"
    assert v1[W_] > v0[W_] + 300 and v1[W_] >= v0[W_], f"WORDS_W {v0[W_]} -> {v1[W_]}"
    assert v1[R_] > v0[R_]
    await env.stop()
    v2, _ = await env.snapshot()
    assert v2[E_] == 1 and v2[W_] > v1[W_] and v2[R_] >= v1[R_]
    # CLEAR while RUN=0 zeroes everything
    await env.write(CTRL, 4)
    await env.ticks(1)
    await env.read_chk(CTRL, 0)  # CLEAR (and everything else) reads 0 afterwards
    await env.ticks(8)
    v3, _ = await env.snapshot()
    assert v3 == [0] * 7, v3
    assert env.led() == 0
    # both sequences restart from the seed: a fresh run has no mismatch
    await env.write(CTRL, 1)
    await env.ticks(1000)
    await env.stop()
    v4, m4 = await env.snapshot()
    assert v4[E_] == 0, f"DATA_ERRS {v4[E_]} after CLEAR and a fresh run"
    no_ovf_unf(v4)
    expect_near("WORDS_W", v4[W_], m4[W_], 4)
    assert 990 <= v4[W_] <= 1010, v4
    assert (v4[W_] - v4[R_]) % M <= 24
    # CLEAR with a full FIFO and sequences far apart: FIFO is emptied, both restart
    await env.write(CTRL, 3)
    await env.ticks(3200)
    await env.stop()
    v5, _ = await env.snapshot()
    assert (v5[W_] - v5[R_]) % M >= 500 and v5[ST_] > 0
    await env.write(CTRL, 4)
    await env.ticks(10)
    v6, _ = await env.snapshot()
    assert v6 == [0] * 7, v6
    await env.write(CTRL, 1)
    await env.ticks(400)
    await env.stop()
    v7, m7 = await env.snapshot()
    assert v7[E_] == 0, f"stale FIFO content or sequence not restarted: DATA_ERRS {v7[E_]}"
    assert v7[R_] > 300 and v7[ST_] == 0
    expect_near("WORDS_W", v7[W_], m7[W_], 4)
    # CLEAR also clears an error and the sticky LED
    await env.write(CTRL, 9)
    await env.ticks(100)
    await env.stop()
    assert env.led() == 2
    await env.write(CTRL, 4)
    await env.ticks(10)
    assert env.led() == 0
    v8, _ = await env.snapshot()
    assert v8 == [0] * 7


# req: REQ-17, REQ-18
@cocotb.test()
async def test_snapshot_hold(dut):
    env = Env(dut)
    await env.start()
    await env.reset()
    await env.write(CTRL, 3)
    await env.ticks(3000)
    s1, m1 = await env.snapshot()
    # all counters are from one instant: FIFO fill = written - read, with stalls and OCC consistent
    assert 500 <= (s1[W_] - s1[R_]) % M <= 520, s1
    assert 505 <= s1[OC_] <= 512 and s1[ST_] > 0
    expect_near("WORDS_W", s1[W_], m1[W_], 40)
    expect_near("WORDS_R", s1[R_], m1[R_], 40)
    # hold: counters keep running but the shadow registers do not move
    await env.ticks(500)
    held = []
    for off in SNAP_REGS:
        r, _ = await env.read(off)
        held.append(r)
    assert held == s1, (held, s1)
    await env.ticks(300)
    held2 = [(await env.read(off))[0] for off in SNAP_REGS]
    assert held2 == s1
    s2, _ = await env.snapshot()
    assert s2 != s1 and s2[W_] != s1[W_]
    # reader-domain counters are valid 8 bus clocks after the SNAPSHOT write
    await env.stop(60)
    s0, _ = await env.snapshot()
    await env.write(CTRL, 1)
    await env.ticks(100)
    await env.stop(60)
    await env.write(SNAP, 1)
    await env.ticks(8)
    a, _ = await env.read(0x18)  # WORDS_R: reader domain
    b, _ = await env.read(0x14)
    ref, _ = await env.snapshot()
    assert a == ref[R_] and b == ref[W_], (a, b, ref)
    assert a != s0[R_], "WORDS_R shadow not updated 8 clocks after SNAPSHOT"


# req: REQ-19
@cocotb.test()
async def test_counter_wrap(dut):
    """COUNTER_WIDTH is 12 in this run: counters wrap at 4096 (the 32 bit wrap is the same logic)."""
    env = Env(dut)
    await env.start()
    await env.reset()
    await env.write(CTRL, 3)
    n = 24000
    t0 = env.n
    await env.ticks(n)
    await env.stop()
    assert env.n - t0 > 3 * M
    vals, ms = await env.snapshot()
    no_ovf_unf(vals)
    assert vals[E_] == 0
    for i in (W_, R_, ST_):
        assert vals[i] < M
        expect_near(["WORDS_W", "WORDS_R", "", "", "", "STALL_W"][i], vals[i], ms[i], 40)
    assert vals[OC_] <= 512
    # fast run to just past one wrap of WORDS_W/WORDS_R
    await env.write(CTRL, 4)
    await env.ticks(10)
    await env.write(CTRL, 1)
    await env.ticks(M + 300)
    await env.stop()
    vals, ms = await env.snapshot()
    assert vals[E_] == 0
    assert vals[W_] < 700, f"WORDS_W {vals[W_]} did not wrap at {M}"
    expect_near("WORDS_W", vals[W_], ms[W_], 4)
    expect_near("WORDS_R", vals[R_], ms[R_], 24)


# req: REQ-19, REQ-35
@cocotb.test()
async def test_data_errs_wrap(dut):
    env = Env(dut)
    env.use_model = False
    await env.start()
    await env.reset()
    await env.write(CTRL, 1)
    await env.ticks(50)
    n = M + 3
    for _ in range(n):
        await env.tick(we=1, addr=CTRL, wdata=9)
        await env.ticks(15)
    await env.ticks(30)
    await env.write(CTRL, 0)
    await env.ticks(30)
    vals, _ = await env.snapshot()
    assert vals[E_] == 3, f"DATA_ERRS {vals[E_]} after {n} single injects (expect wrap to 3)"


# req: REQ-09, REQ-10, REQ-11, REQ-13, REQ-15, REQ-17, REQ-30, REQ-04, REQ-27, REQ-37
@cocotb.test()
async def test_random_traffic(dut):
    env = Env(dut)
    await env.start()
    await env.reset()
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    rnd = random.Random(seed)
    scratch = 0
    expected_errs = 0

    async def noise():
        nonlocal scratch
        for _ in range(rnd.randint(1, 3)):
            c = rnd.choice(["sw", "sr", "ur", "uw", "id"])
            if c == "sw":
                scratch = rnd.getrandbits(32)
                await env.write(0x08, scratch)
            elif c == "sr":
                await env.read_chk(0x08, scratch)
            elif c == "ur":
                await env.read_chk(rnd.choice([0x00C, 0x034, 0x100, 0x3F8, 0xFFC]), 0)
            elif c == "uw":
                await env.write(rnd.choice([0x00C, 0x034, 0x200, 0xFFC]), rnd.getrandbits(32))
            else:
                await env.read_chk(0x00, 0x20950001)

    for ep in range(8):
        slow = rnd.randint(0, 1)
        if ep > 0 and rnd.random() < 0.3:
            await env.write(CTRL, 4)
            await env.ticks(4)
            expected_errs = 0
            v, _ = await env.snapshot()
            assert v == [0] * 7, v
        run_len = rnd.randint(150, 1500) + (2500 if slow and rnd.random() < 0.3 else 0)
        ctrl = 1 | (slow << 1)
        await env.write(CTRL, ctrl)
        n_inj = rnd.choice([0, 0, 1, 2])
        left = run_len
        for _ in range(n_inj):
            pre = rnd.randint(20, 150)
            await env.ticks(pre)
            await noise()
            await env.write(CTRL, ctrl | 8)
            expected_errs += 1
            await env.ticks(40)
            left -= pre + 45
        await env.ticks(max(left, 20))
        if rnd.random() < 0.4:
            await env.write(CTRL, ctrl | 4)  # CLEAR while RUN=1 is ignored
            await env.ticks(20)
        await noise()
        await env.stop()
        v, m = await env.snapshot()
        no_ovf_unf(v)
        assert v[E_] == expected_errs, f"ep {ep}: DATA_ERRS {v[E_]} expected {expected_errs}"
        expect_near("WORDS_W", v[W_], m[W_], 40)
        assert (v[W_] - v[R_]) % M <= 520
        assert v[OC_] <= 512
        assert env.led() == (2 if expected_errs else 0)
        await noise()
