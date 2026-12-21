"""cocotb bench for p5_async_fifo_core (register port + writer/reader FIFO soak).

Clocks: register/writer clock `clk` at 25 MHz (40 ns), reader clock at 156.25 MHz (6.4 ns), asynchronous
phase. The reader-clock port name of the core is not fixed by the spec, so it is discovered at run time.

Timing conventions used here (readings chosen where the spec text allows two):
  * inputs are driven on the falling edge, sampled by the next rising edge.
  * "write takes effect the clock after h_we": the bench reads back no earlier than 2 rising edges after the
    write edge (a read one edge after the write is not asserted: both readings are consistent with the text).
  * "h_rdata shows within 2 clocks of h_re": checked valid after the 2nd rising edge after the h_re edge
    and held (unchanged) until the next h_re, even when h_addr changes.
  * CLEAR is only exercised once RUN has been 0 for many clocks (writing RUN and CLEAR together is not asserted:
    both readings fit the text).
  * resuming RUN without CLEAR is not asserted (reader sequence restart is not specified for that case).
The model is cycle-level with no CDC latency, so counts are compared with tolerances; exact checks use
invariants (WORDS_W + STALL_W equals the writer clocks since RUN, etc.).
"""
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import FallingEdge, Timer  # noqa: E402

M32 = 0xFFFFFFFF
A_ID, A_BUILD, A_SCR, A_CTRL = 0x00, 0x04, 0x08, 0x10
A_SNAP = 0x30
N_NAMES = ["WORDS_W", "WORDS_R", "DATA_ERRS", "OVERFLOWS", "UNDERFLOWS", "STALL_W", "OCC_MAX"]
UNMAPPED = [0x00C, 0x034, 0x038, 0x03C, 0x040, 0x080, 0x100, 0x400, 0x800, 0xFFC]

RUN, SLOW, CLEAR, INJECT = 1, 2, 4, 8


def near(a, b, tol, msg):
    assert abs(a - b) <= tol, "%s: got %d expected %d +-%d" % (msg, a, b, tol)


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = Model()
        self.cyc = 0
        self.wname = "clk" if hasattr(dut, "clk") else "clk_25"
        self.clk = getattr(dut, self.wname)
        self.rclk = None
        self.diff = None
        self._find_reader_clock()

    def _names(self):
        out = []
        try:
            for h in self.dut:
                out.append(getattr(h, "_name", None) or getattr(h, "name", ""))
        except Exception:
            pass
        return out

    def _find_reader_clock(self):
        d = self.dut
        cands = ["gt_refclk", "gt_clk", "gt_refclk_int", "gt_refclk_buf", "clk_gt", "gt_clk156", "clk_156",
                 "clk_156p25", "rd_clk", "rclk", "clk_r", "clk_rd", "clk_reader", "reader_clk", "clk_read",
                 "rdclk", "clk_gt_refclk", "gtclk"]
        for n in cands:
            if hasattr(d, n):
                self.rclk = getattr(d, n)
                return
        names = self._names()
        for n in names:
            low = n.lower()
            if ("clk" in low or "clock" in low) and n not in (self.wname, "clk", "clk_25") and \
                    not low.endswith("_n") and not low.endswith("_p"):
                self.rclk = getattr(d, n)
                return
        if hasattr(d, "gt_refclk_p"):
            self.diff = (d.gt_refclk_p, getattr(d, "gt_refclk_n", None))
            return
        raise AssertionError("no reader clock port found on the core; ports: %s" % names)

    def _drive_gt(self, v):
        if self.rclk is not None:
            self.rclk.value = v
        else:
            p, n = self.diff
            p.value = v
            if n is not None:
                n.value = 1 - v

    async def _gt(self):
        await Timer(3, "ns")
        v = 0
        while True:
            v ^= 1
            self._drive_gt(v)
            await Timer(3200, "ps")

    def start(self):
        d = self.dut
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        cocotb.start_soon(Clock(self.clk, 40, "ns").start())
        cocotb.start_soon(self._gt())

    # ---- clocking helpers
    async def tick(self, model_step=True):
        await FallingEdge(self.clk)
        self.cyc += 1
        if model_step:
            self.m.step()

    async def ticks(self, n):
        for _ in range(n):
            await self.tick()

    async def reset(self, n=5):
        self.dut.rst.value = 1
        for _ in range(n):
            await self.tick(model_step=False)
        self.dut.rst.value = 0
        self.m.reset()
        await self.ticks(6)

    # ---- register port
    async def wr(self, addr, val):
        d = self.dut
        d.h_we.value = 1
        d.h_addr.value = addr
        d.h_wdata.value = val
        self.m.write_reg(addr, val)
        e = self.cyc
        await self.tick()
        d.h_we.value = 0
        d.h_wdata.value = 0
        await self.tick()
        return e

    async def rd(self, addr):
        d = self.dut
        d.h_re.value = 1
        d.h_addr.value = addr
        await self.tick()
        d.h_re.value = 0
        d.h_addr.value = 0x7FC  # unmapped: a combinational mux on h_addr would lose the held value
        await self.tick()
        await self.tick()
        return int(d.h_rdata.value)

    async def snap(self):
        e = await self.wr(A_SNAP, 0)
        vals = []
        for i in range(7):
            vals.append(await self.rd(0x14 + 4 * i))
        mv = [self.m.read_reg(0x14 + 4 * i) for i in range(7)]
        return e, vals, mv

    def led(self):
        if hasattr(self.dut, "led"):
            return int(self.dut.led.value)
        return None

    def check_pins(self):
        if hasattr(self.dut, "sfp_tx_disable"):
            assert int(self.dut.sfp_tx_disable.value) == 1, "sfp_tx_disable must be 1"

    def sane(self, s, tag, errs=0):
        w, r, er, ov, un, st, oc = s
        assert er == errs, "%s DATA_ERRS %d expected %d" % (tag, er, errs)
        assert ov == 0, "%s OVERFLOWS %d" % (tag, ov)
        assert un == 0, "%s UNDERFLOWS %d" % (tag, un)
        assert oc <= 512, "%s OCC_MAX %d > 512" % (tag, oc)
        assert -4 <= w - r <= 520, "%s W-R = %d" % (tag, w - r)


# req: REQ-25, REQ-29, REQ-30, REQ-43, REQ-46, REQ-47, REQ-48, REQ-50, REQ-33, REQ-16, REQ-32
@cocotb.test()
async def test_reset_and_identity(dut):
    b = Bench(dut)
    b.start()
    await b.reset(5)
    b.check_pins()
    assert await b.rd(A_ID) == 0x20950001
    assert await b.rd(A_ID) == b.m.read_reg(A_ID)
    assert await b.rd(A_SCR) == 0
    assert (await b.rd(A_CTRL)) & 0xF == 0
    bl1 = await b.rd(A_BUILD)  # value is checked on hardware; here it must be readable and stable
    bl2 = await b.rd(A_BUILD)
    assert bl1 == bl2
    _, s, _ = await b.snap()
    assert s == [0] * 7, "counters after reset: %r" % s
    if b.led() is not None:
        assert b.led() == 0
    b.check_pins()


# req: REQ-25, REQ-26, REQ-27, REQ-41, REQ-31, REQ-43
@cocotb.test()
async def test_register_timing(dut):
    b = Bench(dut)
    b.start()
    await b.reset(4)
    d = dut
    for v in (0xA5A5A5A5, 0xFFFFFFFF, 0x1, 0x80000000, 0x12345678, 0):
        await b.wr(A_SCR, v)
        assert await b.rd(A_SCR) == v
        assert v == b.m.read_reg(A_SCR)
    # read window: h_rdata valid after the 2nd edge following the h_re edge, then held
    await b.wr(A_SCR, 0xCAFEF00D)
    d.h_re.value = 1
    d.h_addr.value = A_SCR
    await b.tick()          # edge R sampled h_re
    d.h_re.value = 0
    d.h_addr.value = 0x7FC
    await b.tick()          # after R+1
    await b.tick()          # after R+2
    assert int(d.h_rdata.value) == 0xCAFEF00D, "h_rdata not valid within 2 clocks of h_re"
    for _ in range(6):
        await b.tick()
        assert int(d.h_rdata.value) == 0xCAFEF00D, "h_rdata did not hold"
    # hold across a register write and a change of the address; no h_re
    await b.wr(A_SCR, 0x0BADC0DE)
    for _ in range(4):
        await b.tick()
    assert int(d.h_rdata.value) == 0xCAFEF00D, "h_rdata changed without h_re"
    assert await b.rd(A_SCR) == 0x0BADC0DE
    # two writes on consecutive clocks: the later one wins
    d.h_we.value = 1
    d.h_addr.value = A_SCR
    d.h_wdata.value = 0x11111111
    await b.tick()
    d.h_wdata.value = 0x22222222
    await b.tick()
    d.h_we.value = 0
    await b.tick()
    await b.tick()
    assert await b.rd(A_SCR) == 0x22222222
    # back-to-back reads of two registers one clock apart: the second shows within 2 clocks
    await b.wr(A_SCR, 0x600DBEEF)
    d.h_re.value = 1
    d.h_addr.value = A_ID
    await b.tick()
    d.h_addr.value = A_SCR
    await b.tick()
    d.h_re.value = 0
    d.h_addr.value = 0x7FC
    await b.tick()
    await b.tick()
    assert int(d.h_rdata.value) == 0x600DBEEF
    # a write while h_re is not asserted never changes the read-back of a RO register
    await b.wr(A_ID, 0xFFFFFFFF)
    assert await b.rd(A_ID) == 0x20950001


# req: REQ-28, REQ-42, REQ-16, REQ-31
@cocotb.test()
async def test_unmapped_and_ro_writes(dut):
    b = Bench(dut)
    b.start()
    await b.reset(4)
    await b.wr(A_SCR, 0x5A5A1234)
    for a in UNMAPPED:
        assert await b.rd(a) == 0, "unmapped read 0x%03x" % a
    for a in UNMAPPED:
        await b.wr(a, 0xFFFFFFFF)
        await b.wr(a, 0x00000001)
    for a in UNMAPPED:
        assert await b.rd(a) == 0, "unmapped read after write 0x%03x" % a
    assert await b.rd(A_SCR) == 0x5A5A1234
    assert await b.rd(A_ID) == 0x20950001
    assert (await b.rd(A_CTRL)) & 0xF == 0, "write to unmapped address changed CTRL"
    # writes to read-only counter registers are ignored
    for a in range(0x14, 0x30, 4):
        await b.wr(a, 0xFFFFFFFF)
    _, s, _ = await b.snap()
    assert s == [0] * 7, s
    assert await b.rd(A_CTRL) & 0xF == 0
    b.check_pins()


# req: REQ-04, REQ-05, REQ-37, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-17, REQ-35, REQ-36, REQ-52, REQ-32, REQ-33
@cocotb.test()
async def test_fast_reader_run(dut):
    b = Bench(dut)
    b.start()
    await b.reset(5)
    e_run = await b.wr(A_CTRL, RUN)
    assert (await b.rd(A_CTRL)) & 3 == 1
    if b.led() is not None:
        assert b.led() == 1, "led[0] must show RUN, led[1] no error"
    await b.ticks(1500)
    e1, s1, m1 = await b.snap()
    b.sane(s1, "fast1")
    near(s1[0], e1 - e_run, 6, "WORDS_W one word per writer clock")
    near(s1[0], m1[0], 6, "WORDS_W vs model")
    assert 0 <= s1[0] - s1[1] <= 16, "WORDS_R lags WORDS_W by %d" % (s1[0] - s1[1])
    near(s1[1], m1[1], 16, "WORDS_R vs model")
    assert s1[5] == 0, "STALL_W with a fast reader"
    assert 1 <= s1[6] <= 16, "OCC_MAX %d" % s1[6]
    # snapshot values hold while the counters keep moving
    await b.ticks(50)
    assert await b.rd(0x14) == s1[0]
    # rate between two snapshots
    await b.ticks(700)
    e2, s2, m2 = await b.snap()
    b.sane(s2, "fast2")
    near(s2[0] - s1[0], e2 - e1, 3, "WORDS_W rate")
    near(s2[1] - s1[1], e2 - e1, 12, "WORDS_R rate")
    assert s2[6] >= s1[6]
    b.check_pins()
    # stop: both counters freeze, FIFO content bounded
    await b.wr(A_CTRL, 0)
    await b.ticks(60)
    _, s3, _ = await b.snap()
    await b.ticks(200)
    _, s4, _ = await b.snap()
    assert s3 == s4, "counters moved after RUN=0: %r %r" % (s3, s4)
    b.sane(s3, "stopped")
    assert 0 <= s3[0] - s3[1] <= 16
    if b.led() is not None:
        assert b.led() == 0


# req: REQ-12, REQ-10, REQ-11, REQ-35, REQ-52, REQ-08, REQ-09, REQ-07, REQ-06, REQ-17
@cocotb.test()
async def test_slow_read_fill(dut):
    b = Bench(dut)
    b.start()
    await b.reset(5)
    e_run = await b.wr(A_CTRL, RUN | SLOW)
    assert (await b.rd(A_CTRL)) & 3 == 3
    await b.ticks(5500)
    e1, s1, m1 = await b.snap()
    b.sane(s1, "slow1")
    assert s1[5] > 0, "STALL_W must increase with SLOW_READ"
    near(s1[0] + s1[5], e1 - e_run, 6, "WORDS_W + STALL_W = writer clocks since RUN")
    assert 500 <= s1[6] <= 512, "OCC_MAX %d (FIFO is 512 deep)" % s1[6]
    assert 496 <= s1[0] - s1[1] <= 520, "FIFO fill W-R = %d" % (s1[0] - s1[1])
    near(s1[1], m1[1], int(0.08 * m1[1]) + 16, "WORDS_R vs model")
    # read rate: 1 pop per 8 reader clocks = 6.25/8 words per writer clock
    await b.ticks(400)
    e2, s2, _ = await b.snap()
    el = e2 - e1
    dr = s2[1] - s1[1]
    near(dr, el * 6.25 / 8, int(0.05 * el) + 6, "slow reader rate")
    near(s2[5] - s1[5], el - dr, 8, "STALL_W rate when full")
    assert s2[6] <= 512 and s2[2] == 0 and s2[3] == 0 and s2[4] == 0
    if b.led() is not None:
        assert b.led() == 1
    # back to a fast reader: the FIFO drains, stalls stop
    await b.wr(A_CTRL, RUN)
    await b.ticks(600)
    _, s3, _ = await b.snap()
    await b.ticks(300)
    _, s4, _ = await b.snap()
    assert s3[5] == s4[5], "STALL_W still counting with a fast reader"
    assert s4[0] > s3[0] + 250
    b.sane(s4, "slow->fast")
    assert (await b.rd(A_CTRL)) & 3 == 1


# req: REQ-13, REQ-20, REQ-07, REQ-17, REQ-32
@cocotb.test()
async def test_inject(dut):
    b = Bench(dut)
    b.start()
    await b.reset(5)
    await b.wr(A_CTRL, RUN)
    await b.ticks(300)
    await b.wr(A_CTRL, RUN | INJECT)
    await b.ticks(300)
    _, s, _ = await b.snap()
    b.sane(s, "inject1", errs=1)
    assert (await b.rd(A_CTRL)) & INJECT == 0, "INJECT must self-clear"
    if b.led() is not None:
        assert b.led() == 3, "led[1] shows an error counter non-zero"
    await b.ticks(600)
    _, s, _ = await b.snap()
    b.sane(s, "inject1-later", errs=1)  # exactly one word, once
    await b.wr(A_CTRL, RUN | INJECT)
    await b.ticks(300)
    _, s, _ = await b.snap()
    b.sane(s, "inject2", errs=2)
    # inject with a full FIFO (slow reader): one error, once
    await b.wr(A_CTRL, RUN | SLOW)
    await b.ticks(3000)
    await b.wr(A_CTRL, RUN | SLOW | INJECT)
    await b.ticks(40)
    _, s, _ = await b.snap()
    b.sane(s, "inject-slow", errs=3)
    await b.ticks(2000)
    _, s, _ = await b.snap()
    b.sane(s, "inject-slow-later", errs=3)
    await b.wr(A_CTRL, 0)
    await b.ticks(30)
    if b.led() is not None:
        assert b.led() == 2, "error LED stays after RUN stops, run LED off"


# req: REQ-18, REQ-53, REQ-19, REQ-17, REQ-47, REQ-48, REQ-06
@cocotb.test()
async def test_clear(dut):
    b = Bench(dut)
    b.start()
    await b.reset(5)
    # (a) CLEAR with RUN=0 after a run, flushes the FIFO even when it is full
    await b.wr(A_CTRL, RUN | SLOW)
    await b.ticks(4000)
    await b.wr(A_CTRL, 0)
    await b.ticks(40)
    _, s, _ = await b.snap()
    assert s[0] > 600 and s[5] > 0
    await b.wr(A_SCR, 0x77)
    await b.wr(A_CTRL, CLEAR)
    await b.ticks(20)
    assert (await b.rd(A_CTRL)) & 0xF == 0, "CLEAR must self-clear and RUN stays 0"
    _, s, _ = await b.snap()
    assert s == [0] * 7, "CLEAR must zero all seven counters: %r" % s
    assert await b.rd(A_SCR) == 0x77, "CLEAR must not touch SCRATCH"
    # sequences restart from the seed on both sides and the FIFO is empty
    e_run = await b.wr(A_CTRL, RUN)
    await b.ticks(900)
    e1, s, m = await b.snap()
    b.sane(s, "after clear")
    near(s[0], e1 - e_run, 6, "WORDS_W after CLEAR")
    assert 0 <= s[0] - s[1] <= 16, "stale words after CLEAR: W-R = %d" % (s[0] - s[1])
    await b.wr(A_CTRL, 0)
    await b.ticks(40)
    # (b) CLEAR while RUN=1 is ignored (fast reader)
    await b.wr(A_CTRL, CLEAR)
    await b.ticks(20)
    await b.wr(A_CTRL, RUN)
    await b.ticks(400)
    _, s1, _ = await b.snap()
    await b.wr(A_CTRL, RUN | CLEAR)
    await b.ticks(30)
    assert (await b.rd(A_CTRL)) & CLEAR == 0, "CLEAR must self-clear even when ignored"
    await b.ticks(400)
    _, s2, _ = await b.snap()
    b.sane(s2, "clear-while-run")
    assert s2[0] >= s1[0] + 400 and s2[1] >= s1[1] + 380, "CLEAR while RUN=1 changed counters"
    assert s2[6] >= s1[6]
    # (c) CLEAR while RUN=1 with a full FIFO: no flush, stalls keep counting
    await b.wr(A_CTRL, RUN | SLOW)
    await b.ticks(3500)
    _, s1, _ = await b.snap()
    assert s1[0] - s1[1] >= 496
    await b.wr(A_CTRL, RUN | SLOW | CLEAR)
    await b.ticks(20)
    _, s2, _ = await b.snap()
    b.sane(s2, "clear-full")
    assert s2[0] >= s1[0] and s2[5] >= s1[5] and s2[6] >= s1[6], "counters dropped"
    assert s2[0] - s2[1] >= 496, "FIFO flushed by CLEAR while RUN=1"
    await b.wr(A_CTRL, RUN)
    await b.ticks(800)
    _, s3, _ = await b.snap()
    b.sane(s3, "clear-full-drain")


# req: REQ-14, REQ-07, REQ-10, REQ-15
@cocotb.test()
async def test_snapshot_atomic(dut):
    b = Bench(dut)
    b.start()
    await b.reset(5)
    rng = random.Random(7)
    e_run = await b.wr(A_CTRL, RUN | SLOW)
    await b.ticks(2700)  # FIFO full: WORDS_W + STALL_W = clocks since RUN, exactly one per clock
    offs = []
    prev = None
    for i in range(10):
        await b.ticks(rng.randint(1, 37))
        e, s, _ = await b.snap()
        b.sane(s, "snap%d" % i)
        offs.append(s[0] + s[5] - (e - e_run))
        assert 440 <= s[0] - s[1] + (0) <= 520 or s[0] - s[1] >= 440, "fill %d" % (s[0] - s[1])
        if prev is not None:
            assert all(s[k] >= prev[k] for k in range(7)), "counter went backwards"
        prev = s
    assert max(offs) - min(offs) <= 1, "counters not latched on one clock: offsets %r" % offs
    # registers hold until the next SNAPSHOT
    a = await b.rd(0x14)
    await b.ticks(100)
    assert await b.rd(0x14) == a
    assert await b.rd(0x28) == s[5]


# req: REQ-15, REQ-07
@cocotb.test()
async def test_counter_wrap(dut):
    """Counters wrap at 32 bits. A 2^32 run is impossible in simulation; where the core exposes the WORDS_W counter
    register by name it is preloaded near the maximum and must wrap (no saturation)."""
    b = Bench(dut)
    b.start()
    await b.reset(5)
    target = None
    for n in b._names():
        if re.fullmatch(r"(cnt_|r_)?words_w(_cnt|_q|_r|_reg)?", n.lower()):
            target = getattr(dut, n)
            break
    if target is None:
        dut._log.warning("WORDS_W counter not visible on the core ports: wrap checked only through the model")
        m = Model()
        m.reset()
        m.write_reg(A_CTRL, RUN)
        m.cnt[0] = M32 - 3
        for _ in range(8):
            m.step()
        assert m.cnt[0] < 8
        return
    await b.wr(A_CTRL, RUN)
    try:
        target.value = M32 - 20
    except Exception:
        dut._log.warning("cannot deposit into the counter")
        return
    await b.ticks(120)
    _, s, _ = await b.snap()
    assert s[0] != M32, "WORDS_W saturated instead of wrapping"
    assert s[0] < 0x1000 or s[0] >= 0xFFFF0000, "WORDS_W %x" % s[0]


# req: REQ-44, REQ-45, REQ-46, REQ-47, REQ-48, REQ-43, REQ-50
@cocotb.test()
async def test_async_reset(dut):
    b = Bench(dut)
    b.start()
    await b.reset(4)
    await b.wr(A_SCR, 0xDEADBEEF)
    await b.wr(A_CTRL, RUN | SLOW)
    await b.ticks(3500)  # FIFO full, counters running, RUN LED on
    if b.led() is not None:
        assert b.led() & 1 == 1
    # assert rst between clock edges: the registered RUN state clears without waiting for a clock edge
    await Timer(7, "ns")
    dut.rst.value = 1
    await Timer(1, "ns")
    if b.led() is not None:
        assert b.led() == 0, "reset must act asynchronously (LED before any clock edge)"
    for _ in range(3):
        await b.tick(model_step=False)
    # release between clock edges; the design must come out cleanly
    await Timer(11, "ns")
    dut.rst.value = 0
    b.m.reset()
    await b.ticks(8)
    b.check_pins()
    assert await b.rd(A_SCR) == 0, "SCRATCH resets to 0"
    assert (await b.rd(A_CTRL)) & 0xF == 0, "RUN/SLOW reset to 0"
    _, s, _ = await b.snap()
    assert s == [0] * 7, "counters after reset %r" % s
    assert await b.rd(A_ID) == 0x20950001
    # FIFO empty and both sequences at the seed: a fresh run is error free with no stale words
    e_run = await b.wr(A_CTRL, RUN)
    await b.ticks(1200)
    e1, s, _ = await b.snap()
    b.sane(s, "after reset")
    near(s[0], e1 - e_run, 6, "WORDS_W after reset")
    assert 0 <= s[0] - s[1] <= 16, "stale FIFO content after reset: %d" % (s[0] - s[1])
    # reset during a fast run
    await Timer(5, "ns")
    dut.rst.value = 1
    await Timer(1, "ns")
    if b.led() is not None:
        assert b.led() == 0
    await Timer(40, "ns")
    await b.tick(model_step=False)
    dut.rst.value = 0
    b.m.reset()
    await b.ticks(8)
    _, s, _ = await b.snap()
    assert s == [0] * 7
    b.check_pins()


# req: REQ-04, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-16, REQ-17, REQ-18, REQ-19, REQ-20, REQ-28, REQ-31, REQ-42, REQ-33, REQ-53, REQ-46, REQ-48
@cocotb.test()
async def test_random_traffic(dut):
    seed = getattr(cocotb, "RANDOM_SEED", 1) or 1
    rng = random.Random(seed)
    b = Bench(dut)
    b.start()
    await b.reset(5)
    state = "clean"        # clean (after reset/CLEAR), running, dirty (stopped after a run)
    slow = 0
    exp_err = 0
    last = [0] * 7
    scratch = 0
    for it in range(30):
        r = rng.random()
        if r < 0.06:
            # reset in any state
            if rng.random() < 0.5:
                await Timer(rng.randint(1, 30), "ns")
            dut.rst.value = 1
            for _ in range(rng.randint(2, 5)):
                await b.tick(model_step=False)
            dut.rst.value = 0
            b.m.reset()
            await b.ticks(8)
            state, slow, exp_err, last, scratch = "clean", 0, 0, [0] * 7, 0
            continue
        if state == "clean":
            op = rng.choice(["start", "start", "scratch", "unmapped", "snapshot"])
            if op == "start":
                slow = rng.randint(0, 1)
                await b.wr(A_CTRL, RUN | (SLOW if slow else 0))
                state = "running"
        elif state == "running":
            op = rng.choice(["idle", "idle", "inject", "snapshot", "toggle", "stop", "clear_run", "scratch",
                             "unmapped"])
            if op == "idle":
                await b.ticks(rng.choice([20, 150, 600, 2500]))
            elif op == "inject":
                await b.ticks(20)
                await b.wr(A_CTRL, RUN | (SLOW if slow else 0) | INJECT)
                await b.ticks(25)
                exp_err += 1
            elif op == "toggle":
                slow ^= 1
                await b.wr(A_CTRL, RUN | (SLOW if slow else 0))
            elif op == "stop":
                await b.ticks(20)
                await b.wr(A_CTRL, 0)
                await b.ticks(40)
                state = "dirty"
            elif op == "clear_run":
                await b.ticks(30)
                await b.wr(A_CTRL, RUN | (SLOW if slow else 0) | CLEAR)
                await b.ticks(10)
                assert (await b.rd(A_CTRL)) & CLEAR == 0
        else:
            op = rng.choice(["clear", "clear", "snapshot", "scratch", "unmapped"])
            if op == "clear":
                await b.wr(A_CTRL, CLEAR)
                await b.ticks(15)
                state, slow, exp_err, last = "clean", 0, 0, [0] * 7
                _, s, _ = await b.snap()
                assert s == [0] * 7, "CLEAR left counters %r" % s
        if op == "snapshot":
            await b.ticks(rng.choice([0, 5, 60]))
            _, s, _ = await b.snap()
            b.sane(s, "rand%d" % it, errs=exp_err)
            assert all(s[k] >= last[k] for k in range(7)), "counter decreased %r -> %r" % (last, s)
            last = s
        elif op == "scratch":
            scratch = rng.getrandbits(32)
            await b.wr(A_SCR, scratch)
            assert await b.rd(A_SCR) == scratch
        elif op == "unmapped":
            a = rng.choice(UNMAPPED)
            await b.wr(a, rng.getrandbits(32))
            assert await b.rd(a) == 0
            assert await b.rd(A_SCR) == scratch
        c = (await b.rd(A_CTRL)) & 3
        assert c == ((1 if state == "running" else 0) | (2 if (state == "running" and slow) else 0)) or \
            (state == "dirty" and c == 0) or (state == "clean" and c == 0), "CTRL %d in state %s" % (c, state)
        if b.led() is not None:
            run_led = 1 if state == "running" else 0
            err_led = 1 if exp_err else 0
            assert b.led() == run_led | (err_led << 1), "led %d state %s err %d" % (b.led(), state, exp_err)
        b.check_pins()
    if state == "running":
        await b.wr(A_CTRL, 0)
        await b.ticks(40)
    _, s, _ = await b.snap()
    b.sane(s, "final", errs=exp_err)
