"""cocotb bench for p6_glitchfree_mux_core: checks the RTL against model.py.

Timing note: the model is cycle-level and approximate for the mux latency and the
muxed-clock edge counts, so those are compared with tolerances; every register
that is deterministic is compared exactly.
Clock A = 400 ns, clock B = 64 ns (ratio 6.25 = 156.25/25), both whole ns so the
ratio holds whatever the simulator time precision.
Reading used for a SEL write during SWITCHING (spec assumption, last value wins):
the final ACTIVE_SEL must equal the last value written; the number of switches in
such a window is not asserted exactly (0..3, parity fixed by the net change).
Exact SWITCH_COUNT checks are made only where each switch settles.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.triggers import RisingEdge, FallingEdge, Timer  # noqa: E402

CLK_NS = 400
B_NS = 64
M32 = 0xFFFFFFFF
RATE_A = 1.0
RATE_B = 6.25

ID_VAL = 0x20960001
A_ID, A_BUILD, A_SCRATCH, A_SEL, A_STATUS, A_BDIV, A_GLEN = 0, 4, 8, 16, 20, 24, 28
A_FCTRL, A_FSTAT, A_FCNT, A_ERRS, A_MCNT, A_SWCNT, A_SNAP = 32, 36, 40, 44, 48, 52, 56
UNMAPPED = [0x03C, 0x040, 0x044, 0x0FC, 0x100, 0x400, 0x808, 0x810, 0x818, 0x82C, 0xFFC]

ENV = None


def _find(dut, names):
    for n in names:
        try:
            return getattr(dut, n)
        except AttributeError:
            continue
    return None


async def _drive(pairs, half, phase):
    if phase:
        await Timer(phase, "ns")
    lvl = 0
    while True:
        for h, inv in pairs:
            h.value = lvl ^ inv
        await Timer(half, "ns")
        lvl ^= 1


class Env:
    def __init__(self):
        self.m = Model()
        self.mout = {"h_rdata": 0, "led": 0, "sfp_tx_disable": 1}
        self.trans = 0
        self.last0 = 0
        self.last_led = 0
        self.ncyc = 0
        self.sel = 0
        self.cnt_off = 0     # SWITCH_COUNT - model count (after windows that desynchronise them)
        self.trans_off = 0   # SWITCH_COUNT - led0 transitions

    # ---- binding and clocks
    def bind(self, dut):
        self.dut = dut
        self.rst = _find(dut, ["rst"])
        bp = _find(dut, ["gt_refclk_p"])
        bn = _find(dut, ["gt_refclk_n"])
        single = _find(dut, ["gt_refclk", "gt_refclk_i", "gt_refclk_b", "refclk_b",
                             "clk_b", "mgt_refclk", "refclk", "gt_ref_clk"])
        if single is not None:
            self.bpairs = [(single, 0)]
        elif bp is not None and bn is not None:
            self.bpairs = [(bp, 0), (bn, 1)]
        else:
            self.bpairs = []
            for h in dut:
                nm = h._name.lower()
                if nm != "clk" and ("ref" in nm or "gt" in nm or nm.endswith("clk_b")):
                    self.bpairs.append((h, 0))
                    break
        assert self.bpairs, "no clock B input found on the core"

    def start_clocks(self):
        cocotb.start_soon(_drive([(self.dut.clk, 0)], CLK_NS // 2, 0))
        cocotb.start_soon(_drive(self.bpairs, B_NS // 2, 8))

    # ---- low level
    @staticmethod
    def val(h):
        return int(h.value)

    def rdata(self):
        return self.val(self.dut.h_rdata)

    async def cycle(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        await RisingEdge(d.clk)
        self.mout = self.m.step({"h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata})
        await FallingEdge(d.clk)
        self.ncyc += 1
        assert self.val(d.sfp_tx_disable) == 1, "sfp_tx_disable must be 1 at all times"
        led = self.val(d.led)
        assert (led >> 1) == 0, "led[1] (MUX_ERRS nonzero) set: led=%x" % led
        a = led & 1
        if a != self.last0:
            self.trans += 1
            self.last0 = a
        self.last_led = led

    async def idle(self, n):
        for _ in range(n):
            await self.cycle()

    async def wr(self, addr, val, gap=2):
        await self.cycle(we=1, addr=addr, wdata=val)
        if gap:
            await self.idle(gap)

    async def rd(self, addr):
        """h_re for one clock then 2 clocks; returns (dut value, model value, cycle index of h_re)."""
        await self.cycle(re=1, addr=addr)
        exp = self.mout["h_rdata"]
        c = self.ncyc
        await self.cycle(addr=addr)
        await self.cycle(addr=addr)
        return self.rdata(), exp, c

    async def rd_eq(self, addr, what=""):
        got, exp, _ = await self.rd(addr)
        assert got == exp, "%s @0x%03x: rtl 0x%08x model 0x%08x" % (what, addr, got, exp)
        return got

    # ---- mux helpers
    def rate(self):
        return RATE_B if self.last0 else RATE_A

    async def settle(self, want, cap=300):
        n = 0
        while True:
            got, _, _ = await self.rd(A_STATUS)
            n += 1
            if not (got & 1) and ((got >> 1) & 1) == want:
                break
            assert n < cap, "ACTIVE_SEL never reached %d (STATUS %x)" % (want, got)
        await self.idle(8)

    async def switch_to(self, v):
        cur = self.sel
        await self.wr(A_SEL, v, gap=0)
        self.sel = v
        if v != cur:
            await self.settle(v)
        else:
            await self.idle(30)

    async def resync(self):
        """After a SEL-write window the model and the led monitor may differ from the counter."""
        await self.idle(20)
        sc, _, _ = await self.rd(A_SWCNT)
        self.cnt_off = sc - self.m.read_reg(A_SWCNT)
        self.trans_off = sc - self.trans

    async def check_counts(self, what=""):
        """SWITCH_COUNT equals the model and the led[0] transitions; STATUS/led match."""
        await self.idle(10)
        sc, sexp, _ = await self.rd(A_SWCNT)
        assert sc - self.cnt_off == sexp, "%s SWITCH_COUNT rtl %d model %d" % (what, sc, sexp)
        assert sc - self.trans_off == self.trans, \
            "%s SWITCH_COUNT %d != led0 transitions %d" % (what, sc, self.trans)
        st, stexp, _ = await self.rd(A_STATUS)
        assert st == stexp, "%s STATUS rtl %x model %x" % (what, st, stexp)
        assert (self.last_led & 1) == (self.mout["led"] & 1), "led rtl %x model %x" % (self.last_led, self.mout["led"])
        assert (st >> 1) == self.last0
        er = await self.rd_eq(A_ERRS, what)
        assert er == 0

    async def finish(self):
        if self.sel != 0:
            await self.switch_to(0)
        await self.idle(4)

    # ---- frequency gate
    async def gate(self, gl, midstart=False):
        rate = self.rate()
        await self.wr(A_GLEN, gl)
        await self.cycle(we=1, addr=A_FCTRL, wdata=1)
        start = self.ncyc
        await self.cycle()
        got, exp, _ = await self.rd(A_FCTRL)
        assert got == 0 == exp, "START must self-clear, FREQ_CTRL=%x" % got
        st, _, _ = await self.rd(A_FSTAT)
        assert st == 1, "right after START expect BUSY=1 DONE=0, got %x" % st
        prev = None
        injected = False
        while True:
            if midstart and not injected and self.ncyc - start >= gl // 2:
                await self.cycle(we=1, addr=A_FCTRL, wdata=1)  # START while BUSY: ignored
                injected = True
            got, _, c = await self.rd(A_FSTAT)
            if got & 2:
                assert got == 2, "DONE with BUSY: %x" % got
                break
            assert got == 1, "FREQ_STATUS %x" % got
            prev = c
            assert self.ncyc - start < gl + 60, "gate never finished"
        assert c >= start + gl - 6, "gate ended too early: %d vs %d" % (c - start, gl)
        assert prev is None or prev <= start + gl + 6, \
            "gate too long: busy at %d, GATE_LEN %d" % (prev - start, gl)
        await self.idle(10)
        cnt, cexp, _ = await self.rd(A_FCNT)
        tol = int(10 * rate) + 2
        want = int(gl * rate)
        assert abs(cnt - want) <= tol, "FREQ_COUNT %d expected ~%d (rate %.2f)" % (cnt, want, rate)
        assert abs(cnt - cexp) <= tol, "FREQ_COUNT rtl %d model %d" % (cnt, cexp)
        st, sexp, _ = await self.rd(A_FSTAT)
        assert st == 2 == sexp
        return cnt

    async def snap(self):
        await self.cycle(we=1, addr=A_SNAP, wdata=0xFFFFFFFF)
        c = self.ncyc
        await self.idle(24)
        got, exp, _ = await self.rd(A_MCNT)
        return got, exp, c


async def setup(dut):
    global ENV
    first = ENV is None
    if first:
        ENV = Env()
    e = ENV
    e.bind(dut)
    dut.h_we.value = 0
    dut.h_re.value = 0
    dut.h_addr.value = 0
    dut.h_wdata.value = 0
    e.start_clocks()
    if e.rst is not None:
        e.rst.value = 1
        for _ in range(16):
            await RisingEdge(dut.clk)
        e.rst.value = 0
        e.m.reset()
        e.sel = 0
        await FallingEdge(dut.clk)
        await e.idle(40)
        e.trans = 0
        e.cnt_off = 0
        e.trans_off = 0
        e.last0 = int(dut.led.value) & 1
    else:
        await FallingEdge(dut.clk)
        await e.idle(8)
        if first:
            e.trans = 0
            e.last0 = int(dut.led.value) & 1
    return e


# req: REQ-03, REQ-05B, REQ-11A, REQ-21, REQ-25, REQ-27A, REQ-29, REQ-31, REQ-33, REQ-34
@cocotb.test()
async def test_reset_defaults(dut):
    e = await setup(dut)
    exp_vals = {A_ID: ID_VAL, A_SCRATCH: 0, A_SEL: 0, A_STATUS: 0, A_BDIV: 1, A_GLEN: 25000000,
                A_FCTRL: 0, A_FSTAT: 0, A_FCNT: 0, A_ERRS: 0, A_MCNT: 0, A_SWCNT: 0, A_SNAP: 0}
    for a, v in exp_vals.items():
        got, exp, _ = await e.rd(a)
        assert got == v, "reset value @0x%03x: rtl 0x%x expected 0x%x" % (a, got, v)
        assert exp == v, "model disagrees with spec @0x%03x" % a
    assert e.last_led == 0
    b1 = (await e.rd(A_BUILD))[0]
    await e.idle(20)
    b2 = (await e.rd(A_BUILD))[0]
    assert b1 == b2


# req: REQ-20, REQ-21, REQ-22, REQ-27
@cocotb.test()
async def test_scratch_rw(dut):
    e = await setup(dut)
    pats = [0, 0xFFFFFFFF, 0x55555555, 0xAAAAAAAA, 0x80000000, 0x00000001, 0xDEADBEEF]
    pats += [1 << i for i in range(32)] + [M32 ^ (1 << i) for i in range(32)]
    for p in pats:
        await e.cycle(we=1, addr=A_SCRATCH, wdata=p)
        await e.cycle()            # one gap clock, then the read sees the write
        got, exp, _ = await e.rd(A_SCRATCH)
        assert got == p == exp, "SCRATCH wrote %x read %x model %x" % (p, got, exp)
    await e.wr(A_SCRATCH, 0)


# req: REQ-20, REQ-22, REQ-23, REQ-23A
@cocotb.test()
async def test_bus_read_timing_and_hold(dut):
    e = await setup(dut)
    rng = random.Random(7)
    other = [A_ID, A_SCRATCH, A_SEL, A_BDIV, A_GLEN, A_ERRS, 0x3C, 0x100]
    await e.wr(A_SCRATCH, 0x1234ABCD)
    await e.wr(A_GLEN, 777)
    for addr in (A_ID, A_SCRATCH, A_BDIV, A_GLEN, A_ERRS, A_SEL):
        await e.cycle(re=1, addr=addr)
        exp = e.mout["h_rdata"]
        await e.cycle(addr=rng.choice(other), wdata=rng.getrandbits(32))
        await e.cycle(addr=rng.choice(other), wdata=rng.getrandbits(32))
        got = e.rdata()
        assert got == exp, "h_rdata 2 clocks after h_re @0x%x: %x vs %x" % (addr, got, exp)
        # holds until the next h_re: address/wdata changes and a write do not move it
        for k in range(24):
            await e.cycle(addr=rng.choice(other), wdata=rng.getrandbits(32))
            assert e.rdata() == got, "h_rdata moved without h_re"
        await e.cycle(we=1, addr=A_SCRATCH, wdata=rng.getrandbits(32))
        for k in range(6):
            await e.cycle(addr=A_SCRATCH)
            assert e.rdata() == got, "h_rdata changed after a write without h_re"
        await e.wr(A_SCRATCH, 0x1234ABCD)
    # back-to-back reads: the last address wins
    await e.cycle(re=1, addr=A_ID)
    await e.cycle(re=1, addr=A_GLEN)
    await e.cycle(addr=A_GLEN)
    await e.cycle(addr=A_GLEN)
    assert e.rdata() == 777
    # a write is visible to a read issued with one clock of gap
    await e.cycle(we=1, addr=A_SCRATCH, wdata=0x600DF00D)
    await e.cycle()
    got, exp, _ = await e.rd(A_SCRATCH)
    assert got == 0x600DF00D == exp
    await e.wr(A_SCRATCH, 0)


# req: REQ-24, REQ-24A
@cocotb.test()
async def test_unmapped_addresses(dut):
    e = await setup(dut)
    await e.wr(A_SCRATCH, 0xA5A5A5A5)
    await e.wr(A_GLEN, 123)
    for a in UNMAPPED:
        got, exp, _ = await e.rd(a)
        assert got == 0 == exp, "unmapped 0x%03x read %x" % (a, got)
    mc0 = (await e.rd(A_MCNT))[0]
    for a in UNMAPPED:
        await e.wr(a, 0xFFFFFFFF)
        await e.wr(a, 0x1)
    for a in UNMAPPED:
        got, _, _ = await e.rd(a)
        assert got == 0
    assert await e.rd_eq(A_SCRATCH) == 0xA5A5A5A5
    assert await e.rd_eq(A_GLEN) == 123
    assert await e.rd_eq(A_SEL) == 0
    assert await e.rd_eq(A_FSTAT) == 0
    assert await e.rd_eq(A_STATUS) == 0
    assert (await e.rd(A_MCNT))[0] == mc0, "an unmapped write latched a snapshot"
    await e.check_counts("after unmapped writes")
    await e.wr(A_SCRATCH, 0)


# req: REQ-03, REQ-15, REQ-21, REQ-25, REQ-26, REQ-31
@cocotb.test()
async def test_read_only_registers(dut):
    e = await setup(dut)
    await e.finish()
    await e.gate(100)
    await e.snap()
    ro = [A_ID, A_BDIV, A_STATUS, A_FSTAT, A_FCNT, A_ERRS, A_MCNT, A_SWCNT]
    before = {}
    for a in ro + [A_BUILD]:
        before[a] = (await e.rd(a))[0]
    assert before[A_ID] == ID_VAL and before[A_BDIV] == 1
    for a in ro + [A_BUILD]:
        await e.wr(a, 0xFFFFFFFF)
        await e.wr(a, 0)
    for a in ro + [A_BUILD]:
        got, _, _ = await e.rd(a)
        assert got == before[a], "RO register 0x%03x changed by a write: %x -> %x" % (a, before[a], got)
    got, exp, _ = await e.rd(A_SNAP)
    assert got == 0 == exp, "SNAPSHOT reads 0"


# req: REQ-11, REQ-31
@cocotb.test()
async def test_gate_len_rw(dut):
    e = await setup(dut)
    for p in (0, 1, 0xFFFFFFFF, 0x55555555, 0xAAAAAAAA, 25000000, 12345678, 200):
        await e.wr(A_GLEN, p)
        got, exp, _ = await e.rd(A_GLEN)
        assert got == p == exp, "GATE_LEN %x read %x" % (p, got)
    await e.wr(A_GLEN, 200)


# req: REQ-04, REQ-05, REQ-05A, REQ-06, REQ-06A, REQ-17, REQ-17A, REQ-17B, REQ-28, REQ-31
@cocotb.test()
async def test_sel_switch(dut):
    e = await setup(dut)
    await e.finish()
    seen = {0: False, 1: False}
    for rnd in range(4):
        for v in (1, 0):
            await e.cycle(we=1, addr=A_SEL, wdata=v)
            e.sel = v
            got, exp, _ = await e.rd(A_SEL)
            assert got == v == exp, "SEL readback"
            n = 0
            while True:
                st, _, _ = await e.rd(A_STATUS)
                n += 1
                if st & 1:
                    seen[v] = True
                elif ((st >> 1) & 1) == v:
                    break
                else:
                    assert n <= 3, "SWITCHING=0 but ACTIVE_SEL still old (STATUS %x)" % st
                assert n < 300
            await e.idle(8)
            await e.check_counts("switch to %d" % v)
            before = e.trans
            # a write of the current value: no switch, SWITCH_COUNT unchanged
            await e.cycle(we=1, addr=A_SEL, wdata=v)
            for k in range(14):
                st, exp, _ = await e.rd(A_STATUS)
                assert st == exp == (v << 1), "same-value write started a switch: %x" % st
            assert e.trans == before
            await e.check_counts("same-value write %d" % v)
    assert seen[0] and seen[1], "SWITCHING never observed high %s" % seen
    await e.finish()


# req: REQ-06, REQ-17, REQ-17A, REQ-17B
@cocotb.test()
async def test_sel_write_window(dut):
    # Second SEL write issued d clocks after the first, for every d of the switching window.
    e = await setup(dut)
    await e.finish()
    for start_sel in (0, 1):
        await e.switch_to(start_sel)
        for d in range(0, 10):
            for mode in ("revert", "same", "other_then_back"):
                a0 = e.last0
                t0 = e.trans
                sc0, _, _ = await e.rd(A_SWCNT)
                first = 1 - a0
                await e.cycle(we=1, addr=A_SEL, wdata=first)
                await e.idle(d)
                second = first if mode == "same" else a0
                await e.cycle(we=1, addr=A_SEL, wdata=second)
                if mode == "other_then_back":
                    await e.idle(d)
                    second = first
                    await e.cycle(we=1, addr=A_SEL, wdata=second)
                e.sel = second
                await e.idle(80)
                await e.settle(second)
                await e.idle(40)
                sc1, _, _ = await e.rd(A_SWCNT)
                delta = (sc1 - sc0) & M32
                assert e.last0 == second, "final ACTIVE_SEL != last SEL written"
                assert delta <= 3, "too many switches %d" % delta
                assert delta % 2 == (second ^ a0), "switch count parity %d" % delta
                assert delta >= e.trans - t0
                st, _, _ = await e.rd(A_STATUS)
                assert st == (second << 1)
                assert (await e.rd(A_SEL))[0] == second
                assert (await e.rd(A_ERRS))[0] == 0
        await e.switch_to(0)
    await e.finish()
    # a fast flip can be invisible in clk, so rebase the monitors, then check exact counts again
    await e.resync()
    sc, _, _ = await e.rd(A_SWCNT)
    await e.switch_to(1)
    await e.switch_to(0)
    await e.check_counts("after window test")
    sc2, _, _ = await e.rd(A_SWCNT)
    assert sc2 == sc + 2


# req: REQ-01, REQ-02, REQ-10, REQ-12, REQ-12A, REQ-13, REQ-13A, REQ-14
@cocotb.test()
async def test_freq_clock_a(dut):
    e = await setup(dut)
    await e.finish()
    # a write with START clear does not start a gate
    await e.wr(A_FCTRL, 0)
    st, exp, _ = await e.rd(A_FSTAT)
    assert st == 0 == exp
    c1 = await e.gate(200)
    # DONE holds after the gate and START did not re-trigger
    await e.idle(60)
    assert (await e.rd(A_FSTAT))[0] == 2
    assert (await e.rd(A_FCNT))[0] == c1
    # a second gate (START clears DONE) with START while BUSY ignored
    c2 = await e.gate(120, midstart=True)
    assert abs(c2 - 120) <= 12
    c3 = await e.gate(60)
    assert abs(c3 - 60) <= 12


# req: REQ-02, REQ-05A, REQ-10, REQ-14
@cocotb.test()
async def test_freq_clock_b(dut):
    e = await setup(dut)
    await e.switch_to(1)
    assert e.last0 == 1
    cb = await e.gate(400)
    assert abs(cb - 2500) <= 70, "clock B count %d, expected about 2500 (156.25/25 x 400)" % cb
    cb2 = await e.gate(80)
    assert abs(cb2 - 500) <= 20
    await e.switch_to(0)
    ca = await e.gate(400)
    assert abs(ca - 400) <= 12
    await e.check_counts("after gates")
    await e.finish()


# req: REQ-16
@cocotb.test()
async def test_snapshot(dut):
    e = await setup(dut)
    await e.finish()
    for sel in (0, 1):
        await e.switch_to(sel)
        rate = e.rate()
        v1, m1, c1 = await e.snap()
        await e.idle(150)
        # MUX_COUNT holds between snapshots
        assert (await e.rd(A_MCNT))[0] == v1
        # other writes do not latch
        await e.wr(A_SCRATCH, 0x1)
        await e.wr(0x3C, 0x1)
        assert (await e.rd(A_MCNT))[0] == v1
        await e.idle(200)
        v2, m2, c2 = await e.snap()
        k = c2 - c1
        d = (v2 - v1) & M32
        dm = (m2 - m1) & M32
        tol = int(16 * rate) + 2
        assert abs(d - k * rate) <= tol, "snapshot delta %d expected ~%d over %d clk" % (d, k * rate, k)
        assert abs(d - dm) <= tol, "snapshot delta rtl %d model %d" % (d, dm)
        assert (await e.rd(A_SNAP))[0] == 0
    await e.wr(A_SCRATCH, 0)
    await e.finish()


# req: REQ-07, REQ-08, REQ-09, REQ-15A, REQ-15B, REQ-34
@cocotb.test()
async def test_mux_errs_stay_zero(dut):
    # No error can be injected from the bench, so this shows that the twin and the
    # previous+1 check raise no false error and MUX_ERRS never moves (nor wraps)
    # over many switches; the saturation itself is not reachable in simulation.
    e = await setup(dut)
    rng = random.Random(99)
    for i in range(60):
        v = rng.randint(0, 1)
        await e.cycle(we=1, addr=A_SEL, wdata=v)
        await e.idle(rng.randint(0, 14))
        if rng.random() < 0.4:
            v = 1 - v
            await e.cycle(we=1, addr=A_SEL, wdata=v)
        e.sel = v
        await e.idle(rng.randint(0, 20))
        got = (await e.rd(A_ERRS))[0]
        assert got == 0, "MUX_ERRS %d after switch %d" % (got, i)
    await e.idle(100)
    await e.settle(e.sel)
    assert (await e.rd(A_ERRS))[0] == 0
    await e.resync()
    await e.finish()
    assert (await e.rd(A_ERRS))[0] == 0
    assert e.last_led >> 1 == 0


# req: REQ-14, REQ-33, REQ-35
@cocotb.test()
async def test_freq_count_not_cleared(dut):
    e = await setup(dut)
    await e.finish()
    await e.switch_to(1)
    cnt = await e.gate(100)
    assert cnt > 400
    for act in range(6):
        await e.switch_to(act & 1)
        await e.wr(A_SCRATCH, act)
        await e.wr(A_GLEN, 50 + act)
        await e.snap()
        await e.wr(A_SNAP, 1)
        await e.wr(0x40, 0)
        got = (await e.rd(A_FCNT))[0]
        assert got == cnt, "FREQ_COUNT changed by other activity: %d -> %d" % (cnt, got)
        assert (await e.rd(A_FSTAT))[0] == 2
        assert (await e.rd(A_ERRS))[0] == 0
    await e.wr(A_SCRATCH, 0)
    await e.finish()


# req: REQ-17, REQ-18
@cocotb.test()
async def test_sel_random_switch_count(dut):
    e = await setup(dut)
    await e.finish()
    rng = random.Random(4242)
    base, _, _ = await e.rd(A_SWCNT)
    real = 0
    for i in range(200):
        v = rng.randint(0, 1)
        if v != e.sel:
            real += 1
        await e.switch_to(v)
        if i % 25 == 0:
            got = (await e.rd(A_SWCNT))[0]
            assert got == (base + real) & M32, "SWITCH_COUNT %d expected %d" % (got, base + real)
    await e.idle(10)
    got = (await e.rd(A_SWCNT))[0]
    assert got == (base + real) & M32
    assert (await e.rd(A_ERRS))[0] == 0
    await e.finish()


# req: REQ-05, REQ-10, REQ-11, REQ-14, REQ-16, REQ-17, REQ-24, REQ-24A, REQ-27, REQ-35
@cocotb.test()
async def test_random_traffic(dut):
    e = await setup(dut)
    await e.finish()
    seed = getattr(cocotb, "RANDOM_SEED", 1) or 1
    rng = random.Random(0x5EED ^ int(seed))
    det = [A_ID, A_SCRATCH, A_SEL, A_BDIV, A_GLEN, A_ERRS, A_FSTAT, A_STATUS, A_SNAP]
    cls = [0, 1, M32, 0x80000000]
    last_fcnt = None
    for it in range(160):
        op = rng.choices(["scratch", "sel", "gate", "snap", "unm", "read"], [3, 4, 2, 2, 2, 4])[0]
        if op == "scratch":
            v = rng.choice(cls) if rng.random() < 0.5 else rng.getrandbits(32)
            await e.wr(A_SCRATCH, v)
            got, exp, _ = await e.rd(A_SCRATCH)
            assert got == v == exp
        elif op == "sel":
            await e.switch_to(rng.randint(0, 1))
            await e.check_counts("random sel it %d" % it)
        elif op == "gate":
            last_fcnt = await e.gate(rng.randint(30, 120), midstart=rng.random() < 0.3)
        elif op == "snap":
            v1, m1, c1 = await e.snap()
            await e.idle(rng.randint(100, 250))
            v2, m2, c2 = await e.snap()
            rate = e.rate()
            tol = int(16 * rate) + 2
            assert abs(((v2 - v1) & M32) - (c2 - c1) * rate) <= tol
            assert abs(((v2 - v1) & M32) - ((m2 - m1) & M32)) <= tol
        elif op == "unm":
            a = rng.choice(UNMAPPED)
            await e.wr(a, rng.getrandbits(32))
            got, _, _ = await e.rd(a)
            assert got == 0
        else:
            a = rng.choice(det)
            got, exp, _ = await e.rd(a)
            assert got == exp, "random read @0x%03x rtl %x model %x" % (a, got, exp)
        if last_fcnt is not None:
            assert (await e.rd(A_FCNT))[0] == last_fcnt, "FREQ_COUNT changed without a gate"
    await e.check_counts("end of random")
    await e.wr(A_SCRATCH, 0)
    await e.finish()


# req: REQ-05B, REQ-11A, REQ-27A, REQ-33, REQ-34
@cocotb.test()
async def test_reset_after_activity(dut):
    e = await setup(dut)
    if e.rst is None:
        dut._log.info("core has no rst port: reset-after-activity covered only by the first test")
        return
    await e.finish()
    await e.wr(A_SCRATCH, 0x1234)
    await e.wr(A_GLEN, 100)
    await e.switch_to(1)
    await e.gate(100)
    await e.switch_to(0)
    await e.snap()
    assert (await e.rd(A_FCNT))[0] != 0
    assert (await e.rd(A_SWCNT))[0] != 0
    e2 = await setup(dut)   # pulses rst again and resets the model
    for a, v in {A_SCRATCH: 0, A_SEL: 0, A_STATUS: 0, A_GLEN: 25000000, A_FSTAT: 0,
                 A_FCNT: 0, A_ERRS: 0, A_MCNT: 0, A_SWCNT: 0}.items():
        got, _, _ = await e2.rd(a)
        assert got == v, "after reset @0x%03x: %x expected %x" % (a, got, v)
