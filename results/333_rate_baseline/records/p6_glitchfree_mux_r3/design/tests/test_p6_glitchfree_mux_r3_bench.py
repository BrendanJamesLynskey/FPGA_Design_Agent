"""cocotb bench for p6_glitchfree_mux_core, checked against model.py.

Reading used for timing: inputs are driven on falling clock edges; a read is
sampled two rising edges after it is driven. Dynamic quantities (switch time,
edge counts) are compared with tolerances, static registers exactly.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import FallingEdge  # noqa: E402

M32 = 0xFFFFFFFF
GATE = 1000
B_NAMES = ["clk_b", "gt_clk", "clk_gt", "gt_refclk", "clkb", "clk_b_in", "mux_clk_b",
           "gt_clk_b", "clk_gtb", "gt_refclk_div", "clk_ref", "refclk"]


def _opt(dut, name):
    try:
        return getattr(dut, name)
    except AttributeError:
        return None


def _clock(sig, ps):
    try:
        return Clock(sig, ps, unit="ps")
    except TypeError:
        return Clock(sig, ps, units="ps")


def _seed(default):
    return getattr(cocotb, "RANDOM_SEED", default)


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.cyc = 0
        self.toggles = 0
        self.sfp_bad = 0
        self.m = model.Model()
        self.last_led0 = 0

    async def start(self):
        d = self.dut
        cocotb.start_soon(_clock(d.clk, 40000).start())
        self.clkb = None
        for n in B_NAMES:
            s = _opt(d, n)
            if s is not None:
                self.clkb = s
                cocotb.start_soon(_clock(s, 6400).start())
                break
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        for _ in range(6):
            await self.tick()
        d.rst.value = 0
        for _ in range(4):
            await self.tick()
        self.last_led0 = int(d.led.value) & 1
        self.toggles = 0
        self.m = model.Model()
        cocotb.start_soon(self._mon())

    async def _mon(self):
        d = self.dut
        sfp = _opt(d, "sfp_tx_disable")
        while True:
            await FallingEdge(d.clk)
            l0 = int(d.led.value) & 1
            if l0 != self.last_led0:
                self.toggles += 1
                self.last_led0 = l0
            if sfp is not None and int(sfp.value) != 1:
                self.sfp_bad += 1

    async def tick(self, n=1):
        for _ in range(n):
            await FallingEdge(self.dut.clk)
            self.cyc += 1

    async def write(self, addr, val):
        d = self.dut
        d.h_addr.value = addr
        d.h_wdata.value = val & M32
        d.h_we.value = 1
        await self.tick()
        d.h_we.value = 0
        return self.cyc

    async def read(self, addr, wait=2):
        d = self.dut
        d.h_addr.value = addr
        d.h_re.value = 1
        await self.tick()
        d.h_re.value = 0
        await self.tick(wait - 1)
        return int(d.h_rdata.value)

    async def status(self):
        v = await self.read(0x14)
        return v & 1, (v >> 1) & 1

    async def settle(self, limit=300):
        sel = await self.read(0x10)
        for _ in range(limit):
            sw, act = await self.status()
            if not sw and act == sel:
                return act
        assert False, "switch did not settle"

    async def wait_done(self, limit=None):
        limit = limit or 40000
        n = 0
        while n < limit:
            v = await self.read(0x24)
            n += 2
            if v & 2:
                return v
        assert False, "gate never finished"

    async def measure(self, gate=GATE):
        await self.write(0x1C, gate)
        t0 = await self.write(0x20, 1)
        v = await self.read(0x24)
        assert v == 1, f"BUSY/DONE right after START: {v}"
        v = await self.wait_done()
        t1 = self.cyc
        assert v == 2
        assert gate - 8 <= t1 - t0 <= gate + 14, f"gate lasted {t1 - t0} for {gate}"
        return await self.read(0x28)

    def model_gate(self, sel, gate=GATE):
        m = model.Model()
        m.write_reg(0x10, sel)
        for _ in range(30):
            m.step()
        m.write_reg(0x1C, gate)
        m.write_reg(0x20, 1)
        for _ in range(gate + 5):
            m.step()
        assert m.read_reg(0x24) == 2
        return m.read_reg(0x28)

    async def final(self):
        assert self.sfp_bad == 0, "sfp_tx_disable dropped"
        assert await self.read(0x2C) == 0, "MUX_ERRS nonzero"
        assert (int(self.dut.led.value) >> 1) & 1 == 0, "led[1] set"


def near(a, b, rel=0.01, ab=10):
    return abs(a - b) <= max(ab, rel * b)


# req: REQ-04, REQ-05, REQ-07, REQ-18, REQ-39, REQ-40, REQ-46, REQ-49, REQ-51, REQ-53, REQ-16
@cocotb.test()
async def test_reset_values(dut):
    b = Bench(dut)
    await b.start()
    for off in range(0, 0x3C, 4):
        if off == 4:
            continue  # BUILD is the bitstream stamp
        got = await b.read(off)
        assert got == b.m.read_reg(off), f"reg {off:#x}: {got:#x} vs {b.m.read_reg(off):#x}"
    assert await b.read(0x18) == 1
    assert await b.read(0x00) == 0x20960001
    assert int(dut.led.value) == 0
    await b.final()


# req: REQ-15, REQ-40, REQ-41, REQ-43, REQ-44, REQ-45, REQ-48, REQ-42, REQ-39
@cocotb.test()
async def test_scratch_and_unmapped(dut):
    b = Bench(dut)
    await b.start()
    for v in (0xFFFFFFFF, 0, 0xA5A5A5A5, 0x5A5A5A5A, 0x80000001, 0x12345678):
        await b.write(0x08, v)
        # read issued in the very next clock: write must be visible
        assert await b.read(0x08) == v
        await b.tick(7)
        assert int(dut.h_rdata.value) == v, "h_rdata did not hold"
    assert await b.read(0x00) == 0x20960001
    await b.tick(6)
    assert int(dut.h_rdata.value) == 0x20960001
    # RO writes ignored
    sel0 = await b.read(0x10)
    for off in (0x00, 0x18, 0x24, 0x28, 0x2C, 0x30, 0x34):
        before = await b.read(off)
        await b.write(off, 0xFFFFFFFF)
        await b.tick(3)
        after = await b.read(off)
        assert before == after, f"RO {off:#x} changed"
    await b.write(0x14, 0xFFFFFFFF)
    await b.tick(3)
    assert await b.read(0x14) == 0
    assert await b.read(0x10) == sel0
    assert await b.read(0x20) == 0
    # unmapped
    for off in (0x3C, 0x40, 0x44, 0x80, 0x100, 0x400, 0x800, 0xFFC, 0x1C0):
        await b.write(off, 0xDEADBEEF)
        await b.tick(2)
        assert await b.read(off) == 0, f"unmapped {off:#x} not 0"
    assert await b.read(0x08) == 0x12345678
    assert await b.read(0x1C) == 25000000
    assert await b.read(0x10) == sel0
    await b.final()


# req: REQ-18, REQ-19
@cocotb.test()
async def test_gate_len_clamp(dut):
    b = Bench(dut)
    await b.start()
    for v, exp in ((0, 1000), (1, 1000), (999, 1000), (1000, 1000), (1001, 1001),
                   (0xFFFFFFFF, 0xFFFFFFFF), (25000000, 25000000), (123456, 123456)):
        await b.write(0x1C, v)
        got = await b.read(0x1C)
        assert got == exp, f"GATE_LEN {v} -> {got}"
        b.m.write_reg(0x1C, v)
        assert b.m.read_reg(0x1C) == got
    await b.final()


# req: REQ-17, REQ-20, REQ-21, REQ-22, REQ-23, REQ-24, REQ-25, REQ-26
@cocotb.test()
async def test_gate_measure_clock_a(dut):
    b = Bench(dut)
    await b.start()
    exp = b.model_gate(0)
    cnt = await b.measure(GATE)
    assert near(cnt, exp, 0.005, 8), f"FREQ_COUNT {cnt} vs model {exp}"
    assert await b.read(0x20) == 0  # START self-clears
    # DONE stays
    for _ in range(5):
        assert await b.read(0x24) == 2
        await b.tick(11)
    assert await b.read(0x28) == cnt
    # START while BUSY ignored at several clocks of the gate; count and length unchanged
    for k in (0, 1, 2, 5, 300, 900, 980):
        t0 = await b.write(0x20, 1)
        assert await b.read(0x24) == 1  # DONE cleared by START
        await b.tick(max(k - 3, 0))
        await b.write(0x20, 1)
        await b.write(0x20, 0x3)
        await b.wait_done()
        t1 = b.cyc
        assert t1 - t0 <= GATE + 14, f"gate extended by START while busy (k={k}): {t1 - t0}"
        c2 = await b.read(0x28)
        assert near(c2, exp, 0.005, 8)
        assert await b.read(0x20) == 0
    # START writing 0 does nothing
    await b.write(0x20, 0)
    await b.tick(5)
    assert await b.read(0x24) == 2
    c3 = await b.measure(2500)
    assert near(c3, b.model_gate(0, 2500), 0.005, 8)
    await b.final()


# req: REQ-07, REQ-08, REQ-09, REQ-55, REQ-35, REQ-30, REQ-06, REQ-32, REQ-10, REQ-16
@cocotb.test()
async def test_switch_basic(dut):
    b = Bench(dut)
    await b.start()
    assert await b.read(0x34) == 0
    for i in range(4):
        sel = (i + 1) & 1
        await b.write(0x10, sel)
        assert await b.read(0x10) == sel
        seen_switching = False
        n = 0
        while True:
            sw, act = await b.status()
            n += 3
            seen_switching |= bool(sw)
            if sw == 0 and act == sel:
                break
            assert not (sw == 0 and act != sel), "SWITCHING dropped before ACTIVE_SEL == SEL"
            assert n < 300
        assert seen_switching or n <= 6
        assert int(dut.led.value) & 1 == sel
        assert await b.read(0x34) == i + 1
        assert b.toggles == i + 1
        await b.tick(20)
        assert await b.read(0x2C) == 0
    # same value again: no switch, no count
    await b.write(0x10, 0)
    await b.tick(40)
    assert await b.read(0x34) == 4
    sw, act = await b.status()
    assert (sw, act) == (0, 0)
    assert b.toggles == 4
    await b.final()


# req: REQ-33, REQ-34, REQ-10, REQ-31, REQ-32, REQ-16
@cocotb.test()
async def test_snapshot_and_counter(dut):
    b = Bench(dut)
    await b.start()
    t1 = await b.write(0x38, 0x55)
    await b.tick(6)
    s1 = await b.read(0x30)
    assert await b.read(0x30) == s1  # holds
    await b.tick(500)
    assert await b.read(0x30) == s1  # only a SNAPSHOT write changes it
    t2 = await b.write(0x38, 0)
    await b.tick(6)
    s2 = await b.read(0x30)
    d = (s2 - s1) & M32
    assert abs(d - (t2 - t1)) <= 8, f"A count diff {d} vs {t2 - t1}"
    # count across a switch is not reset and keeps running
    await b.write(0x10, 1)
    await b.settle()
    ta = await b.write(0x38, 1)
    await b.tick(6)
    s3 = await b.read(0x30)
    assert 0 < ((s3 - s2) & M32) < (1 << 31), "counter reset by switch?"
    await b.tick(400)
    tb = await b.write(0x38, 2)
    await b.tick(6)
    s4 = await b.read(0x30)
    d = (s4 - s3) & M32
    exp = 6.25 * (tb - ta)
    assert abs(d - exp) <= 0.03 * exp + 16, f"B count diff {d} vs {exp}"
    # back to A: counts continue, not reset
    await b.write(0x10, 0)
    await b.settle()
    te = await b.write(0x38, 3)
    await b.tick(6)
    s5 = await b.read(0x30)
    d = (s5 - s4) & M32
    assert 0 < d <= 6.25 * (te - tb) + 16
    assert d >= (te - tb) * 0.9 - 40, "counts lost during switch"
    await b.final()


# req: REQ-17, REQ-26, REQ-03, REQ-09
@cocotb.test()
async def test_gate_measure_clock_b(dut):
    b = Bench(dut)
    await b.start()
    await b.write(0x10, 1)
    await b.settle()
    exp = b.model_gate(1)
    cnt = await b.measure(GATE)
    assert near(cnt, exp, 0.02, 16), f"FREQ_COUNT B {cnt} vs model {exp}"
    assert cnt > 3 * GATE
    await b.write(0x10, 0)
    await b.settle()
    cnt = await b.measure(GATE)
    assert near(cnt, b.model_gate(0), 0.005, 8)
    await b.final()


# req: REQ-27, REQ-28, REQ-29, REQ-08, REQ-20
# Both inputs in one window: SEL is written at each of these clock offsets after the START
# write (start, inside, and just before the gate end). Asserted reading: while BUSY=1 no
# switch is raised or made; a write right at the gate end may switch at once afterwards.
@cocotb.test()
async def test_sel_during_gate(dut):
    b = Bench(dut)
    await b.start()
    offsets = [0, 1, 2, 3, 4, 500, 990, 996, 998]
    cur = 0
    for idx, off in enumerate(offsets):
        want = 1 - cur
        await b.write(0x1C, GATE)
        t0 = await b.write(0x20, 1)
        for _ in range(off):
            await b.tick()
        await b.write(0x10, want)
        assert (int(dut.led.value) & 1) == cur
        while True:
            sw, act = await b.status()
            v = await b.read(0x24)
            if v & 1:
                assert sw == 0 and act == cur, f"switch started inside gate (off {off})"
                assert (int(dut.led.value) & 1) == cur
            elif v & 2:
                break
            assert b.cyc - t0 < GATE + 100
        cnt = await b.read(0x28)
        assert near(cnt, b.model_gate(cur), 0.005, 8), f"FREQ_COUNT corrupted {cnt}"
        await b.settle()
        assert (int(dut.led.value) & 1) == want
        cur = want
        assert await b.read(0x34) == idx + 1
    await b.final()


# req: REQ-08, REQ-35, REQ-55, REQ-12, REQ-13
@cocotb.test()
async def test_sel_follow_latest(dut):
    b = Bench(dut)
    await b.start()
    rng = random.Random(_seed(5))
    for rnd in range(30):
        n = rng.randint(1, 5)
        last = None
        for _ in range(n):
            last = rng.randint(0, 1)
            await b.write(0x10, last)
            await b.tick(rng.randint(0, 12))
        await b.settle()
        assert (await b.read(0x10)) == last
        assert (int(dut.led.value) & 1) == last, "did not follow the latest SEL"
        await b.tick(10)
        assert await b.read(0x34) == b.toggles, "SWITCH_COUNT != completed ACTIVE_SEL changes"
    await b.final()


# req: REQ-07, REQ-08, REQ-09, REQ-10, REQ-15, REQ-17, REQ-18, REQ-19, REQ-20, REQ-25, REQ-33, REQ-35, REQ-40, REQ-41, REQ-42, REQ-43, REQ-44, REQ-45, REQ-48, REQ-12, REQ-13, REQ-16, REQ-55
@cocotb.test()
async def test_random_traffic(dut):
    b = Bench(dut)
    await b.start()
    rng = random.Random(_seed(7))
    m = b.m
    static = [0x00, 0x08, 0x10, 0x18, 0x1C, 0x20]
    for i in range(160):
        op = rng.choice(["scr", "sel", "gate", "rd", "unm", "ro", "snap", "meas"])
        if op == "scr":
            v = rng.choice([0, 1, M32, rng.getrandbits(32)])
            await b.write(0x08, v)
            m.write_reg(0x08, v)
        elif op == "sel":
            v = rng.choice([0, 1, 2, 3, rng.getrandbits(32)])
            await b.write(0x10, v)
            m.write_reg(0x10, v)
            await b.settle()
            assert (int(dut.led.value) & 1) == (v & 1)
        elif op == "gate":
            v = rng.choice([0, 1, 999, 1000, 1001, 5000, rng.getrandbits(32)])
            await b.write(0x1C, v)
            m.write_reg(0x1C, v)
        elif op == "unm":
            a = rng.choice([0x3C, 0x40, 0x7C, 0x100, 0x200, 0x7FC, 0xFFC, 0xA00])
            await b.write(a, rng.getrandbits(32))
            assert await b.read(a) == 0
        elif op == "ro":
            a = rng.choice([0x00, 0x18, 0x24, 0x28, 0x2C, 0x30, 0x34])
            v = rng.getrandbits(32)
            before = await b.read(a)
            await b.write(a, v)
            assert await b.read(a) == before
        elif op == "snap":
            await b.write(0x38, rng.getrandbits(32))
            await b.tick(rng.randint(5, 20))
        elif op == "meas" and i % 8 == 0:
            await b.write(0x1C, GATE)
            m.write_reg(0x1C, GATE)
            await b.write(0x20, 1)
            await b.tick(rng.randint(0, 50))
            await b.write(0x20, 1)
            await b.wait_done()
            c = await b.read(0x28)
            sel = await b.read(0x10)
            assert near(c, b.model_gate(sel), 0.02, 16)
        a = rng.choice(static)
        got = await b.read(a)
        assert got == m.read_reg(a), f"op {op} reg {a:#x}: {got:#x} vs {m.read_reg(a):#x}"
        assert await b.read(0x34) == b.toggles
        await b.tick(rng.randint(0, 3))
    await b.final()
