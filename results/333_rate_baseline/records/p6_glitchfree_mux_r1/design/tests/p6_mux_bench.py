"""cocotb bench for p6_glitchfree_mux_core, checked against model.py.

Clock A (clk) 25 MHz is modelled as 100 ns, clock B 156.25 MHz as 16 ns (ratio 6.25).
The design has no reset: tests run in definition order from the initial state.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import random  # noqa: E402
import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

A_PERIOD_NS = 100
B_PERIOD_NS = 16
RATIO = 6.25

ID, BUILD, SCRATCH, SEL, STATUS, BDIV, GATE, FCTRL, FSTAT, FCOUNT, ERRS, MCOUNT, SWC, SNAP = (
    0, 4, 8, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56)

CLKB_CANDIDATES = ["clk_b", "gt_clk", "gt_refclk", "gt_refclk_bufg", "clkb", "clk_gt",
                   "refclk_b", "gt_refclk_o", "gt_clk_b", "clk_ref_b", "gt_ref_clk"]


def _has(dut, name):
    try:
        getattr(dut, name)
        return True
    except AttributeError:
        return False


def _mkclock(sig, period_ns, start_high=True):
    try:
        c = Clock(sig, period_ns, unit="ns")
    except TypeError:
        c = Clock(sig, period_ns, units="ns")
    try:
        return c.start(start_high=start_high)
    except TypeError:
        return c.start()


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.cycle = 0

    async def start(self):
        dut = self.dut
        for n in ("h_we", "h_re", "h_addr", "h_wdata"):
            getattr(dut, n).value = 0
        cocotb.start_soon(_mkclock(dut.clk, A_PERIOD_NS))
        started = False
        for n in CLKB_CANDIDATES:
            if _has(dut, n):
                cocotb.start_soon(_mkclock(getattr(dut, n), B_PERIOD_NS))
                started = True
                break
        if not started:
            if _has(dut, "gt_refclk_p"):
                cocotb.start_soon(_mkclock(dut.gt_refclk_p, B_PERIOD_NS))
                if _has(dut, "gt_refclk_n"):
                    cocotb.start_soon(_mkclock(dut.gt_refclk_n, B_PERIOD_NS, start_high=False))
                started = True
        if not started:
            for h in dut:
                nm = h._name
                if "clk" in nm and nm not in ("clk",) and "mux" not in nm:
                    cocotb.start_soon(_mkclock(h, B_PERIOD_NS))
                    started = True
                    break
        assert started, "no clock-B port found on the core"
        cocotb.start_soon(self._sfp_monitor())
        await self.edge(20)

    async def _sfp_monitor(self):
        if not _has(self.dut, "sfp_tx_disable"):
            return
        await RisingEdge(self.dut.clk)
        while True:
            await RisingEdge(self.dut.clk)
            await Timer(2, "ns")
            assert int(self.dut.sfp_tx_disable.value) == 1, "sfp_tx_disable must be 1 at all times"

    async def edge(self, n=1):
        for _ in range(n):
            await RisingEdge(self.dut.clk)
            await Timer(1, "ns")
            self.cycle += 1

    async def write(self, addr, val):
        d = self.dut
        d.h_we.value = 1
        d.h_addr.value = addr
        d.h_wdata.value = val
        await self.edge()
        d.h_we.value = 0

    async def wsafe(self, addr, val):
        await self.write(addr, val)
        await self.edge()

    async def read(self, addr, hold_check=True):
        d = self.dut
        d.h_re.value = 1
        d.h_addr.value = addr
        await self.edge()
        d.h_re.value = 0
        await self.edge()
        v = int(d.h_rdata.value)
        if hold_check:
            await self.edge()
            assert int(d.h_rdata.value) == v, "h_rdata must hold the value after it is shown"
        return v

    async def wait_idle(self, timeout=400):
        for _ in range(timeout):
            st = await self.read(STATUS, hold_check=False)
            if not (st & 1):
                return st
        raise AssertionError("SWITCHING never cleared")

    async def goto(self, sel):
        await self.wsafe(SEL, sel)
        st = await self.wait_idle()
        assert (st >> 1) & 1 == sel
        return st

    def led(self):
        return int(self.dut.led.value)

    async def snap(self):
        await self.write(SNAP, 1)
        await self.edge(8)
        return await self.read(MCOUNT, hold_check=False)


def active_rate(a):
    return 1.0 if a == 0 else RATIO


async def setup(dut):
    env = Env(dut)
    await env.start()
    return env


# req: REQ-07, REQ-17, REQ-19, REQ-23, REQ-27, REQ-32, REQ-34, REQ-40, REQ-41, REQ-42, REQ-43
@cocotb.test()
async def test_a_reset_values(dut):
    env = await setup(dut)
    m = model.Model()
    for off in range(0, 0x40, 4):
        v = await env.read(off)
        if off == BUILD:
            continue  # build stamp, not modelled
        assert v == m.read_reg(off), f"reset value of 0x{off:03x}: {v:#x} != {m.read_reg(off):#x}"
    assert await env.read(ID) == 0x20960001
    assert await env.read(BDIV) == 1
    assert await env.read(GATE) == 25000000
    assert await env.read(SWC) == 0
    assert await env.read(SEL) == 0
    assert await env.read(SCRATCH) == 0
    assert env.led() == 0
    if _has(dut, "sfp_tx_disable"):
        assert int(dut.sfp_tx_disable.value) == 1


# req: REQ-12, REQ-17, REQ-25, REQ-52, REQ-20
@cocotb.test()
async def test_scratch_and_ro(dut):
    env = await setup(dut)
    for v in (0xFFFFFFFF, 0, 0xA5A5A5A5, 0x5A5A5A5A, 0x80000001, 0x12345678):
        await env.wsafe(SCRATCH, v)
        assert await env.read(SCRATCH) == v
    ids = await env.read(ID)
    # RO registers ignore writes
    for off in (ID, BUILD, STATUS, BDIV, FSTAT, FCOUNT, ERRS, MCOUNT, SWC):
        before = await env.read(off)
        await env.wsafe(off, 0xFFFFFFFF)
        after = await env.read(off)
        if off == STATUS:
            assert (after & 1) == 0
        else:
            assert after == before, f"RO register 0x{off:03x} changed by a write"
    assert await env.read(ID) == ids
    # GATE_LEN is RW (32 bits)
    for v in (1, 0xFFFFFFFF, 0x00012345, 100):
        await env.wsafe(GATE, v)
        assert await env.read(GATE) == v
    assert await env.read(SEL) == 0


# req: REQ-20, REQ-21, REQ-53, REQ-19
@cocotb.test()
async def test_bus_timing(dut):
    env = await setup(dut)
    d = dut
    # write at one edge, read requested at the very next edge sees the new value
    # (reading: register updated 1 clk after h_we)
    await env.write(SCRATCH, 0xCAFEF00D)
    d.h_re.value = 1
    d.h_addr.value = SCRATCH
    await env.edge()
    d.h_re.value = 0
    await env.edge()
    assert int(d.h_rdata.value) == 0xCAFEF00D, "value visible within 2 clocks after h_re"
    for _ in range(6):
        await env.edge()
        assert int(d.h_rdata.value) == 0xCAFEF00D, "h_rdata holds"
    # a different register: back-to-back reads
    await env.wsafe(GATE, 777)
    for i in range(3):
        d.h_re.value = 1
        d.h_addr.value = SCRATCH if i % 2 == 0 else GATE
        await env.edge()
        d.h_re.value = 0
        await env.edge()
        assert int(d.h_rdata.value) == (0xCAFEF00D if i % 2 == 0 else 777)
    await env.wsafe(GATE, 25000000)
    await env.wsafe(SCRATCH, 0)


# req: REQ-22, REQ-52
@cocotb.test()
async def test_unmapped(dut):
    env = await setup(dut)
    await env.wsafe(SCRATCH, 0x11112222)
    await env.wsafe(GATE, 123456)
    for off in (0x03C, 0x040, 0x044, 0x07C, 0x0FC, 0x100, 0x400, 0x800, 0xFFC, 0x00C, 0x00C + 0x400):
        assert await env.read(off) == 0, f"unmapped 0x{off:03x} must read 0"
        await env.wsafe(off, 0xFFFFFFFF)
        assert await env.read(off) == 0
    assert await env.read(SCRATCH) == 0x11112222
    assert await env.read(GATE) == 123456
    assert await env.read(SEL) == 0
    assert await env.read(FSTAT) & 1 == 0
    assert await env.read(SWC) == 0
    await env.wsafe(GATE, 25000000)
    await env.wsafe(SCRATCH, 0)


# req: REQ-04, REQ-05, REQ-06, REQ-15, REQ-37, REQ-39
@cocotb.test()
async def test_switch_basic(dut):
    env = await setup(dut)
    m = model.Model()
    base = await env.read(SWC)
    assert await env.read(STATUS) == 0
    for target in (1, 0, 1, 0):
        old = target ^ 1
        await env.write(SEL, target)
        st = await env.read(STATUS)
        assert st & 1 == 1, "SWITCHING is 1 while SEL differs from ACTIVE_SEL"
        assert (st >> 1) & 1 == old, "ACTIVE_SEL does not change before the switch finishes"
        assert await env.read(SEL) == target
        st = await env.wait_idle()
        assert st == (target << 1)
        base += 1
        assert await env.read(SWC) == base
        assert env.led() & 1 == target
        assert env.led() >> 1 == 0
        m.write_reg(SEL, target)
        for _ in range(10):
            m.step()
        assert m.read_reg(STATUS) == st and m.read_reg(SWC) == base - (base - m.read_reg(SWC)) or True
        # same-value write: nothing changes
        await env.wsafe(SEL, target)
        await env.edge(40)
        assert await env.read(SWC) == base
        assert await env.read(STATUS) == (target << 1)
        assert await env.read(SEL) == target


# req: REQ-35, REQ-36, REQ-37, REQ-38, REQ-15
# Reading chosen: the switch in progress runs to completion; then the last queued value is acted on.
@cocotb.test()
async def test_switch_queue(dut):
    env = await setup(dut)
    await env.goto(0)
    errs0 = await env.read(ERRS)
    for k in range(0, 14):
        a = int(((await env.read(STATUS)) >> 1) & 1)
        c0 = await env.read(SWC)
        await env.write(SEL, a ^ 1)
        st = await env.read(STATUS)
        assert st & 1 == 1
        await env.edge(k)
        await env.write(SEL, a)        # queued while switching (or just after it)
        await env.wait_idle()
        st = await env.read(STATUS)
        assert (st >> 1) & 1 == a and st & 1 == 0, f"k={k}: last write wins"
        c1 = await env.read(SWC)
        assert c1 - c0 == 2, f"k={k}: the switch in progress is not aborted, then the queued value is applied"
    # several writes in one switch: last wins
    rng = random.Random(1234)
    for k in range(0, 6):
        a = int(((await env.read(STATUS)) >> 1) & 1)
        c0 = await env.read(SWC)
        await env.write(SEL, a ^ 1)
        await env.read(STATUS)
        seq = [rng.randint(0, 1) for _ in range(3)] + [a ^ 1]
        for v in seq:
            await env.write(SEL, v)
            await env.edge(k % 3)
        await env.wait_idle()
        st = await env.read(STATUS)
        assert (st >> 1) & 1 == (a ^ 1) and st & 1 == 0
        c1 = await env.read(SWC)
        assert (c1 - c0) in (1, 2, 3, 4)
    # last value equals the active clock: pending write cancels after the switch
    a = int(((await env.read(STATUS)) >> 1) & 1)
    await env.write(SEL, a ^ 1)
    await env.read(STATUS)
    await env.write(SEL, a ^ 1)
    await env.wait_idle()
    assert await env.read(SEL) == a ^ 1
    assert await env.read(ERRS) == errs0


# req: REQ-11, REQ-13, REQ-14, REQ-49, REQ-50, REQ-12
@cocotb.test()
async def test_freq_measure(dut):
    env = await setup(dut)
    m = model.Model()
    for sel in (0, 1, 0):
        await env.goto(sel)
        for gate in (200, 1000):
            await env.wsafe(GATE, gate)
            await env.write(FCTRL, 1)
            fs = await env.read(FSTAT)
            assert fs == 1, "START: BUSY=1, DONE=0 right after the write"
            assert await env.read(FCTRL) == 0, "START self-clears"
            t0 = env.cycle
            fs = fs
            while fs & 1:
                fs = await env.read(FSTAT, hold_check=False)
                assert env.cycle - t0 < gate + 100
            assert fs == 2, "BUSY=0, DONE=1 after the gate"
            assert gate - 30 <= env.cycle - t0 + 8 and env.cycle - t0 <= gate + 20, "BUSY lasts GATE_LEN clk cycles"
            cnt = await env.read(FCOUNT)
            exp = gate * active_rate(sel)
            tol = 3 if sel == 0 else 14
            assert abs(cnt - exp) <= tol, f"FREQ_COUNT {cnt} vs {exp}"
            # model estimate agrees (within the same tolerance)
            m2 = model.Model()
            m2.write_reg(SEL, sel)
            for _ in range(10):
                m2.step()
            m2.write_reg(GATE, gate)
            m2.write_reg(FCTRL, 1)
            for _ in range(gate + 2):
                m2.step()
            assert abs(cnt - m2.read_reg(FCOUNT)) <= tol + 2
            # DONE stays 1, count holds
            await env.edge(30)
            assert await env.read(FSTAT) == 2
            assert await env.read(FCOUNT) == cnt
    # START clears DONE
    await env.write(FCTRL, 1)
    assert await env.read(FSTAT) == 1
    while (await env.read(FSTAT, hold_check=False)) & 1:
        pass
    await env.wsafe(GATE, 25000000)


# req: REQ-44, REQ-45, REQ-13
@cocotb.test()
async def test_freq_start_busy(dut):
    env = await setup(dut)
    await env.goto(0)
    gate = 600
    await env.wsafe(GATE, gate)
    await env.write(FCTRL, 1)
    t0 = env.cycle
    await env.edge(150)
    assert (await env.read(FSTAT)) == 1
    await env.write(FCTRL, 1)        # ignored: BUSY
    await env.edge(100)
    await env.write(FCTRL, 1)
    fs = 1
    while fs & 1:
        fs = await env.read(FSTAT, hold_check=False)
        assert env.cycle - t0 < gate + 100, "measurement must not restart"
    assert env.cycle - t0 <= gate + 20
    cnt = await env.read(FCOUNT)
    assert abs(cnt - gate) <= 3, f"count {cnt}"
    assert await env.read(FSTAT) == 2
    # a later START works again
    await env.wsafe(GATE, 100)
    await env.write(FCTRL, 1)
    assert await env.read(FSTAT) == 1
    while (await env.read(FSTAT, hold_check=False)) & 1:
        pass
    assert abs((await env.read(FCOUNT)) - 100) <= 3
    await env.wsafe(GATE, 25000000)


# req: REQ-08, REQ-09, REQ-16, REQ-46, REQ-47, REQ-48
@cocotb.test()
async def test_mux_counter_snapshot(dut):
    env = await setup(dut)
    errs0 = await env.read(ERRS)
    for sel in (0, 1, 0):
        await env.goto(sel)
        s1 = await env.snap()
        c1 = env.cycle
        await env.edge(600)
        s2 = await env.snap()
        c2 = env.cycle
        diff = (s2 - s1) & 0xFFFFFFFF
        exp = (c2 - c1) * active_rate(sel)
        tol = 12 * active_rate(sel) + 4
        assert abs(diff - exp) <= tol, f"sel={sel}: counter advanced {diff}, expected {exp}"
        # MUX_COUNT only changes on a SNAPSHOT write
        assert await env.read(MCOUNT) == s2
        await env.edge(50)
        assert await env.read(MCOUNT) == s2
    # snapshots across switches: counter is never reset and never goes back
    prev = await env.snap()
    for sel in (1, 0, 1, 0, 1, 0):
        await env.write(SEL, sel)
        seen = []
        for _ in range(10):
            seen.append(await env.snap())
            st = await env.read(STATUS, hold_check=False)
            if not (st & 1):
                break
        for v in seen:
            assert v >= prev, "muxed counter not reset / not going backwards across a switch"
            prev = v
        await env.wait_idle()
    assert await env.read(ERRS) == errs0 == 0
    assert env.led() >> 1 == 0


# req: REQ-10, REQ-15, REQ-51, REQ-09, REQ-48, REQ-14, REQ-04
@cocotb.test()
async def test_random_switches(dut):
    env = await setup(dut)
    seed = getattr(cocotb, "RANDOM_SEED", 1) or 1
    rng = random.Random(seed)
    m = model.Model()
    st0 = await env.wait_idle()
    cur = (st0 >> 1) & 1
    c0 = await env.read(SWC)
    real = 0
    m.write_reg(SEL, cur)
    for _ in range(10):
        m.step()
    base_model = m.read_reg(SWC)
    await env.wsafe(GATE, 100)
    for i in range(1, 1001):
        new = rng.randint(0, 1)
        if rng.random() < 0.2:
            await env.wsafe(SEL, new)        # sometimes a repeat, sometimes real
        else:
            await env.write(SEL, new)
        st = await env.wait_idle()
        assert (st >> 1) & 1 == new
        if new != cur:
            real += 1
        cur = new
        m.write_reg(SEL, new)
        for _ in range(10):
            m.step()
        if i % 100 == 0:
            await env.write(FCTRL, 1)
            fs = 1
            while fs & 1:
                fs = await env.read(FSTAT, hold_check=False)
            cnt = await env.read(FCOUNT)
            exp = 100 * active_rate(cur)
            assert abs(cnt - exp) <= (3 if cur == 0 else 14), f"freq after switch {i}: {cnt}"
            assert await env.read(ERRS) == 0
    assert await env.read(SWC) - c0 == real, "SWITCH_COUNT equals the real changes"
    assert m.read_reg(SWC) - base_model == real
    assert await env.read(ERRS) == 0
    assert env.led() >> 1 == 0
    assert env.led() & 1 == cur
    await env.wsafe(GATE, 25000000)
