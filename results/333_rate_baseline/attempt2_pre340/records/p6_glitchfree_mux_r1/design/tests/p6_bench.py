"""cocotb bench for p6_glitchfree_mux_core, checked against model.py.

Reading choices (the spec is silent, the bench names its reading):
 * a write is 'effective' when a read issued one idle clock after the h_we cycle sees it;
 * a SEL write inside a running switch is queued, latest wins, switch is never aborted;
 * GATE_LEN written while BUSY is not specified and is NOT tested.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import Edge, FallingEdge

import model as model_mod  # noqa: E402,F401
from model import Model  # noqa: E402

DESIGN_ID = 0x20960001
ST = {"inited": False, "fresh": True, "m": None, "off": 0}

MAPPED = [0x000, 0x004, 0x008, 0x010, 0x014, 0x018, 0x01C, 0x020, 0x024,
          0x028, 0x02C, 0x030, 0x034, 0x038]
RO_REGS = [0x000, 0x004, 0x014, 0x018, 0x024, 0x028, 0x02C, 0x030, 0x034]
UNMAPPED = [0x00C, 0x03C, 0x040, 0x044, 0x0FC, 0x100, 0x108, 0x110, 0x11C,
            0x120, 0x138, 0x200, 0x400, 0x408, 0x7FC, 0x800, 0x808, 0x810, 0xFFC]
CLKB_NAMES = ["clk_b", "clkb", "clk_gt", "gt_clk", "clk_gtref", "gt_refclk",
              "refclk_b", "clk_b_in", "clk_156", "clk_ref", "gt_refclk_bufg",
              "clk_gt_ref", "clk_156m", "clk_b_raw", "gt_refclk_p"]


def rng():
    return random.Random(getattr(cocotb, "RANDOM_SEED", 1))


async def _invert(p, n):
    while True:
        await Edge(p)
        try:
            n.value = 0 if int(p.value) else 1
        except ValueError:
            pass


class H:
    def __init__(self, dut):
        self.dut = dut
        self.clk = getattr(dut, "clk", None) or dut.clk_c3
        self.sfp = getattr(dut, "sfp_tx_disable", None)
        self.cyc = 0
        self.m = ST["m"]

    # ---- clocks / reset
    def find_b(self):
        for n in CLKB_NAMES:
            h = getattr(self.dut, n, None)
            if h is not None:
                return n, h
        names = []
        try:
            for ch in self.dut:
                names.append(getattr(ch, "_name", str(ch)))
        except Exception:
            pass
        for nm in names:
            low = nm.lower()
            if ("clk" in low or "ref" in low) and nm not in ("clk", "clk_c3", "clk_mux") \
                    and not low.endswith("_n") and "mux" not in low:
                return nm, getattr(self.dut, nm)
        raise AssertionError("no clock-B input found on the core; ports: %s" % names)

    def start_clocks(self):
        cocotb.start_soon(Clock(self.clk, 40, "ns").start())
        nm, b = self.find_b()
        cocotb.start_soon(Clock(b, 6400, "ps").start())
        if nm.endswith("_p"):
            n = getattr(self.dut, nm[:-2] + "_n", None)
            if n is not None:
                n.value = 1
                cocotb.start_soon(_invert(b, n))

    async def init(self):
        d = self.dut
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        if getattr(d, "rst", None) is not None:
            d.rst.value = 1
        await self.tick(12)
        if getattr(d, "rst", None) is not None:
            d.rst.value = 0
        await self.tick(40)

    # ---- primitives
    async def tick(self, n=1):
        for _ in range(n):
            await FallingEdge(self.clk)
            self.cyc += 1
            if self.sfp is not None:
                try:
                    v = int(self.sfp.value)
                except ValueError:
                    continue
                assert v == 1, "sfp_tx_disable dropped to %d" % v

    async def write(self, addr, val, idle=1, model=True):
        d = self.dut
        d.h_addr.value = addr
        d.h_wdata.value = val
        d.h_we.value = 1
        await self.tick()
        d.h_we.value = 0
        if idle:
            await self.tick(idle)
        if model:
            self.m.write_reg(addr, val)

    async def read(self, addr):
        d = self.dut
        d.h_addr.value = addr
        d.h_re.value = 1
        await self.tick()
        d.h_re.value = 0
        await self.tick()
        return int(d.h_rdata.value)

    def madv(self, n):
        for _ in range(n):
            self.m.step()

    def led(self):
        return int(self.dut.led.value) & 3

    # ---- compound helpers
    async def settle(self, maxpolls=120):
        for _ in range(maxpolls):
            s = await self.read(0x14)
            if not (s & 1):
                return s
        raise AssertionError("SWITCHING never cleared (switch not bounded)")

    async def sync_check(self, tag=""):
        """Settle, then compare every deterministic register with the model."""
        m = self.m
        s = await self.settle()
        self.madv(80)
        assert s == m.read_reg(0x14), "%s STATUS %#x model %#x" % (tag, s, m.read_reg(0x14))
        sel = await self.read(0x10)
        assert sel == m.read_reg(0x10), "%s SEL %#x" % (tag, sel)
        assert ((s >> 1) & 1) == sel, "%s ACTIVE_SEL != SEL once SWITCHING=0" % tag
        cnt = await self.read(0x34)
        assert ((cnt - ST["off"]) & 0xFFFFFFFF) == m.read_reg(0x34), \
            "%s SWITCH_COUNT %d model %d off %d" % (tag, cnt, m.read_reg(0x34), ST["off"])
        errs = await self.read(0x2C)
        assert errs == 0, "%s MUX_ERRS %d" % (tag, errs)
        assert self.led() == ((s >> 1) & 1), "%s led %d" % (tag, self.led())

    async def resync_count(self):
        # let the model finish any switch it has not been stepped through
        self.madv(100)
        cnt = await self.read(0x34)
        ST["off"] = (cnt - self.m.read_reg(0x34)) & 0xFFFFFFFF

    async def set_sel(self, v):
        """Write SEL, settle, compare with model."""
        await self.write(0x10, v)
        await self.sync_check("sel=%d" % v)

    async def monitor_switch(self, v):
        """Write SEL=v (a real change) and watch STATUS every clock until it ends."""
        d = self.dut
        m = self.m
        old = (m.read_reg(0x14) >> 1) & 1
        before = await self.read(0x34)
        await self.write(0x10, v, idle=0)
        d.h_addr.value = 0x14
        d.h_re.value = 1
        await self.tick(2)
        seen_sw = False
        ended = False
        for _ in range(200):
            s = int(d.h_rdata.value)
            sw, act = s & 1, (s >> 1) & 1
            if sw:
                seen_sw = True
            if seen_sw and not sw:
                assert act == v, "SWITCHING cleared with ACTIVE_SEL %d != SEL %d" % (act, v)
                ended = True
                break
            if not seen_sw:
                assert act == old or act == v
            await self.tick()
        d.h_re.value = 0
        assert seen_sw, "SWITCHING never observed 1"
        assert ended, "switch did not end"
        await self.tick(2)
        after = await self.read(0x34)
        assert after == (before + 1) & 0xFFFFFFFF, "SWITCH_COUNT %d -> %d" % (before, after)

    async def run_gate(self, glen, restart_at=None):
        """START a gate (GATE_LEN already written = glen), monitor, compare with model."""
        d = self.dut
        m = self.m
        t0 = self.cyc
        await self.write(0x20, 1, idle=1, model=False)
        c = await self.read(0x20)
        assert (c & 1) == 0, "START did not self-clear"
        m.write_reg(0x20, 1)
        act = (m.read_reg(0x14) >> 1) & 1
        d.h_addr.value = 0x24
        d.h_re.value = 1
        await self.tick(2)
        done_at = None
        restarted = False
        while True:
            el = self.cyc - t0
            v = int(d.h_rdata.value)
            busy, dn = v & 1, (v >> 1) & 1
            if dn:
                done_at = el
                assert not busy, "BUSY and DONE both set"
                break
            assert busy, "BUSY low before DONE at %d" % el
            assert el <= glen + 40, "gate too long (%d)" % el
            if restart_at and not restarted and el >= restart_at:
                d.h_re.value = 0
                await self.write(0x20, 1, idle=0, model=False)  # ignored while BUSY
                d.h_addr.value = 0x24
                d.h_re.value = 1
                await self.tick(2)
                restarted = True
                continue
            await self.tick()
        d.h_re.value = 0
        assert glen - 3 <= done_at <= glen + 12, "gate took %d for %d" % (done_at, glen)
        await self.tick(2)
        st = await self.read(0x24)
        assert st == 2, "FREQ_STATUS %#x" % st
        cnt = await self.read(0x28)
        self.madv(glen + 20)
        exp = m.read_reg(0x28)
        tol = 3 if act == 0 else 14
        assert abs(cnt - exp) <= tol, "FREQ_COUNT %d expected %d (+-%d)" % (cnt, exp, tol)
        assert m.read_reg(0x24) == 2
        return cnt


async def setup(dut):
    h = H(dut)
    if not ST["inited"]:
        ST["m"] = Model()
        h.m = ST["m"]
        h.start_clocks()
        await h.init()
        ST["inited"] = True
    else:
        h.start_clocks()
        await h.tick(3)
    return h


# req: REQ-09, REQ-40, REQ-46, REQ-33, REQ-02, REQ-32, REQ-25, REQ-28, REQ-29, REQ-30, REQ-47, REQ-16
@cocotb.test()
async def test_reset_values(dut):
    h = await setup(dut)
    exp = {0x000: DESIGN_ID, 0x008: 0, 0x010: 0, 0x014: 0, 0x018: 1,
           0x01C: 25000000, 0x020: 0, 0x024: 0, 0x028: 0, 0x02C: 0,
           0x030: 0, 0x034: 0, 0x038: 0}
    for a, e in exp.items():
        v = await h.read(a)
        assert v == h.m.read_reg(a), "reg %#x = %#x model %#x" % (a, v, h.m.read_reg(a))
        if ST["fresh"]:
            assert v == e, "reset value of %#x: %#x != %#x" % (a, v, e)
    assert h.led() == 0
    b1 = await h.read(0x004)
    await h.tick(5)
    b2 = await h.read(0x004)
    assert b1 == b2, "BUILD not stable"
    ST["fresh"] = False


# req: REQ-16, REQ-19, REQ-20, REQ-21, REQ-24, REQ-25, REQ-26, REQ-27, REQ-45, REQ-46
@cocotb.test()
async def test_register_map(dut):
    h = await setup(dut)
    assert await h.read(0) == DESIGN_ID
    for val in [0, 0xFFFFFFFF, 0xA5A5A5A5, 0x5A5A5A5A, 0x80000000, 0x00000001,
                0x12345678] + [1 << i for i in range(32)]:
        await h.write(0x008, val)
        assert await h.read(0x008) == val, "SCRATCH %#x" % val
    await h.write(0x008, 0xCAFEF00D)
    static = {0x000, 0x008, 0x010, 0x018, 0x01C, 0x020, 0x038}
    mapped = set(MAPPED)
    for a in range(0, 0x1000, 4):
        v = await h.read(a)
        if a in static:
            assert v == h.m.read_reg(a), "read %#x = %#x" % (a, v)
        elif a not in mapped:
            assert v == 0, "unmapped %#x read %#x" % (a, v)
    dynamic = [0x004, 0x014, 0x024, 0x028, 0x02C, 0x030, 0x034]
    before = {}
    for a in dynamic:
        before[a] = await h.read(a)
    for a in RO_REGS:
        await h.write(a, 0xFFFFFFFF)
    for a in RO_REGS:
        await h.write(a, 0x00000001)
    assert await h.read(0) == DESIGN_ID
    assert await h.read(0x018) == 1
    for a in dynamic:
        assert await h.read(a) == before[a], "RO %#x changed by write" % a
    for i, a in enumerate(UNMAPPED):
        await h.write(a, 0xFFFFFFF0 + (i & 7), model=False)
    assert await h.read(0x008) == 0xCAFEF00D
    for a in sorted(static):
        v = await h.read(a)
        assert v == h.m.read_reg(a), "after unmapped writes %#x = %#x" % (a, v)
    for a in dynamic:
        assert await h.read(a) == before[a], "%#x changed by unmapped write" % a
    for a in UNMAPPED:
        assert await h.read(a) == 0, "unmapped %#x" % a
    await h.write(0x008, 0)
    await h.sync_check("map")


# req: REQ-20, REQ-22, REQ-23, REQ-44, REQ-24, REQ-27
@cocotb.test()
async def test_bus_timing(dut):
    h = await setup(dut)
    d = dut
    await h.write(0x008, 0x11111111)
    await h.write(0x008, 0x22222222, idle=1)
    d.h_addr.value = 0x008
    d.h_re.value = 1
    await h.tick()
    d.h_re.value = 0
    await h.tick(2)
    assert int(d.h_rdata.value) == 0x22222222, "read within 2 clocks of h_re"
    # rdata holds until the next h_re, even when the register changes
    await h.write(0x008, 0x33333333)
    for _ in range(8):
        await h.tick()
        assert int(d.h_rdata.value) == 0x22222222, "h_rdata did not hold"
    assert await h.read(0x008) == 0x33333333
    assert await h.read(0x03C) == 0
    for _ in range(4):
        await h.tick()
        assert int(d.h_rdata.value) == 0
    for a, e in [(0x000, DESIGN_ID), (0x008, 0x33333333), (0x018, 1), (0x03C, 0)]:
        d.h_addr.value = a
        d.h_re.value = 1
        await h.tick()
        d.h_re.value = 0
        await h.tick(2)
        assert int(d.h_rdata.value) == e
    # address/data wiggle without h_we changes nothing
    d.h_addr.value = 0x008
    d.h_wdata.value = 0xDEADBEEF
    await h.tick(3)
    d.h_re.value = 1
    await h.tick()
    d.h_re.value = 0
    await h.tick(2)
    assert int(d.h_rdata.value) == 0x33333333
    await h.write(0x008, 0)


# req: REQ-09, REQ-10, REQ-35
@cocotb.test()
async def test_gate_len(dut):
    h = await setup(dut)
    for v in [0, 1, 500, 999, 1000, 1001, 1234, 0x00FFFFFF, 0x7FFFFFFF,
              0x80000000, 0xFFFFFFFF, 0x12345678, 25000000, 0, 999, 1000]:
        await h.write(0x01C, v)
        got = await h.read(0x01C)
        assert got == max(v, 1000), "GATE_LEN %d read %d" % (v, got)
        assert got == h.m.read_reg(0x01C)
    assert (await h.read(0x024)) & 1 == 0


# req: REQ-03, REQ-04, REQ-12, REQ-13, REQ-14, REQ-34, REQ-40, REQ-41, REQ-42, REQ-43
@cocotb.test()
async def test_sel_switching(dut):
    h = await setup(dut)
    d_ = h.dut
    await h.sync_check("start")
    # same-value write is not a switch
    c0 = await h.read(0x34)
    await h.write(0x10, 0)
    d_.h_addr.value = 0x14
    d_.h_re.value = 1
    await h.tick(2)
    for _ in range(40):
        assert int(d_.h_rdata.value) & 1 == 0, "same-value SEL write switched"
        await h.tick()
    d_.h_re.value = 0
    assert await h.read(0x34) == c0
    await h.sync_check("same")
    # A -> B -> A with per-clock status monitor
    for v in [1, 0, 1, 0]:
        await h.monitor_switch(v)
        await h.sync_check("mon%d" % v)
    # RW on bit 0 only
    await h.write(0x10, 0x3)
    await h.sync_check("sel3")
    assert await h.read(0x10) == 1
    await h.write(0x10, 0xFFFFFFFE)
    await h.sync_check("sel_fffe")
    assert await h.read(0x10) == 0
    # SEL reads the latest written value even while switching
    await h.write(0x10, 1, idle=0)
    assert await h.read(0x10) == 1
    await h.sync_check("rb")
    # queued write [1,0] with 2 idle clocks: two completed switches (never aborted)
    await h.write(0x10, 0)
    await h.sync_check("to0")
    await h.write(0x10, 1, idle=2)
    await h.write(0x10, 0, idle=1)
    await h.sync_check("Q1")
    # latest wins: [1,0,1] back to back -> one switch, final B
    await h.write(0x10, 1, idle=0)
    await h.write(0x10, 0, idle=0)
    await h.write(0x10, 1, idle=1)
    await h.sync_check("Q2")
    assert await h.read(0x14) == 2
    # [0,1,0] from B -> one switch, final A
    await h.write(0x10, 0, idle=0)
    await h.write(0x10, 1, idle=0)
    await h.write(0x10, 0, idle=1)
    await h.sync_check("Q3")
    assert await h.read(0x14) == 0
    # a repeated write of the target during a switch changes nothing
    await h.write(0x10, 1, idle=3)
    await h.write(0x10, 1, idle=1)
    await h.sync_check("Q4")
    assert await h.read(0x14) == 2
    await h.set_sel(0)


# req: REQ-08, REQ-11, REQ-36, REQ-37, REQ-38, REQ-39, REQ-04, REQ-01, REQ-31, REQ-09, REQ-10
@cocotb.test()
async def test_freq_gate(dut):
    h = await setup(dut)
    await h.set_sel(0)
    # GATE_LEN 0 -> stored 1000: gate of 1000 cycles, not an immediate DONE
    await h.write(0x01C, 0)
    assert await h.read(0x01C) == 1000
    cnt = await h.run_gate(1000)
    assert abs(cnt - 1000) <= 3, "clock A count %d" % cnt
    # a START written with bit0 = 0 does nothing
    await h.write(0x20, 0xFFFFFFFE)
    assert await h.read(0x24) == 2
    # clock B
    await h.set_sel(1)
    await h.write(0x01C, 1000)
    cnt = await h.run_gate(1000)
    assert abs(cnt - 6250) <= 14, "clock B count %d" % cnt
    # other gate length, START while BUSY ignored
    await h.write(0x01C, 1500)
    cnt = await h.run_gate(1500, restart_at=100)
    assert abs(cnt - 9375) <= 14, "clock B count %d" % cnt
    # back to A with gate length 1234
    await h.set_sel(0)
    await h.write(0x01C, 1234)
    cnt = await h.run_gate(1234, restart_at=50)
    assert abs(cnt - 1234) <= 3
    # DONE and FREQ_COUNT stay after the gate
    await h.tick(30)
    assert await h.read(0x24) == 2
    assert abs(await h.read(0x28) - 1234) <= 3
    # RO: FREQ_COUNT / FREQ_STATUS writes ignored
    await h.write(0x28, 0)
    await h.write(0x24, 0)
    assert await h.read(0x24) == 2
    assert abs(await h.read(0x28) - 1234) <= 3
    await h.write(0x01C, 1000)


# req: REQ-15, REQ-04, REQ-05
@cocotb.test()
async def test_snapshot_mux_count(dut):
    h = await setup(dut)
    for sel, rate, tol in [(0, 1.0, 5), (1, 6.25, 12)]:
        await h.set_sel(sel)
        await h.write(0x38, 0xDEADBEEF, model=False)
        t1 = h.cyc
        c1 = await h.read(0x30)
        assert c1 != 0xDEADBEEF
        await h.tick(300)
        await h.write(0x38, 0x0, model=False)
        t2 = h.cyc - 1
        c2 = await h.read(0x30)
        assert c1 != c2
        await h.tick(60)
        assert await h.read(0x30) == c2, "MUX_COUNT changed without SNAPSHOT"
        assert await h.read(0x38) == 0, "SNAPSHOT reads nonzero"
        delta = (c2 - c1) & 0xFFFFFFFF
        el = t2 - (t1 - 2)
        assert abs(delta - el * rate) <= tol + 3 * rate, \
            "sel=%d delta %d vs %.1f" % (sel, delta, el * rate)
        assert await h.read(0x2C) == 0
    await h.set_sel(0)


# req: REQ-07, REQ-12, REQ-03, REQ-04, REQ-05, REQ-06, REQ-17, REQ-18
@cocotb.test()
async def test_many_switches(dut):
    h = await setup(dut)
    r = rng()
    await h.sync_check("pre")
    act = (h.m.read_reg(0x14) >> 1) & 1
    for i in range(400):
        v = r.choice([0, 1, 1 - act]) if i % 5 else 1 - act
        before = await h.read(0x34)
        await h.write(0x10, v)
        s = await h.settle()
        assert ((s >> 1) & 1) == v, "iter %d: ACTIVE_SEL %d != SEL %d" % (i, (s >> 1) & 1, v)
        after = await h.read(0x34)
        exp = (before + (1 if v != act else 0)) & 0xFFFFFFFF
        assert after == exp, "iter %d SWITCH_COUNT %d -> %d (act %d sel %d)" % (i, before, after, act, v)
        act = v
        assert h.led() & 1 == act
        if i % 25 == 0:
            assert await h.read(0x2C) == 0, "MUX_ERRS nonzero at iter %d" % i
            assert (h.led() >> 1) == 0
        if i == 200:
            await h.write(0x01C, 1000)
            h.madv(60)
            await h.run_gate(1000)
    await h.resync_count()
    await h.sync_check("post")
    assert await h.read(0x2C) == 0


# req: REQ-05, REQ-06, REQ-07, REQ-12, REQ-13, REQ-16, REQ-21, REQ-24, REQ-27, REQ-35, REQ-41, REQ-45, REQ-15, REQ-08
@cocotb.test()
async def test_random_traffic(dut):
    h = await setup(dut)
    m = h.m
    r = rng()
    await h.sync_check("rnd-start")
    gates = 0

    def val32():
        c = r.choice(["zero", "one", "max", "rand", "rand", "pow"])
        return {"zero": 0, "one": 1, "max": 0xFFFFFFFF, "rand": r.getrandbits(32),
                "pow": 1 << r.randrange(32)}[c]

    for it in range(160):
        op = r.choice(["scratch", "read", "ro", "unmapped", "gatelen", "sel", "selburst",
                       "snap", "idle", "gate"])
        if op == "scratch":
            v = val32()
            await h.write(0x008, v)
            assert await h.read(0x008) == v
        elif op == "read":
            a = r.choice(MAPPED + UNMAPPED + [r.randrange(0, 0x1000, 4)])
            v = await h.read(a)
            if a in (0x000, 0x008, 0x010, 0x018, 0x01C, 0x020, 0x038):
                assert v == m.read_reg(a), "read %#x" % a
            elif a not in MAPPED:
                assert v == 0, "unmapped %#x" % a
        elif op == "ro":
            a = r.choice(RO_REGS[:1] + RO_REGS[2:])
            before = await h.read(a)
            await h.write(a, val32())
            assert await h.read(a) == before
        elif op == "unmapped":
            a = r.choice(UNMAPPED)
            await h.write(a, val32(), model=False)
            assert await h.read(a) == 0
            assert await h.read(0x008) == m.read_reg(0x008)
            assert await h.read(0x010) == m.read_reg(0x010)
            assert await h.read(0x01C) == m.read_reg(0x01C)
            assert (await h.read(0x024)) & 1 == 0
        elif op == "gatelen":
            v = r.choice([0, 1, 999, 1000, 1001, val32(), val32()])
            await h.write(0x01C, v)
            assert await h.read(0x01C) == m.read_reg(0x01C) == max(v, 1000)
        elif op == "sel":
            await h.set_sel(r.getrandbits(32) if r.random() < 0.3 else r.randrange(2))
        elif op == "selburst":
            vals = [r.randrange(2) for _ in range(r.randrange(2, 7))]
            for v in vals:
                await h.write(0x10, v, idle=r.randrange(0, 5))
            s = await h.settle()
            assert ((s >> 1) & 1) == vals[-1], "burst %s ended on %d" % (vals, (s >> 1) & 1)
            c1 = await h.read(0x34)
            h.madv(80)
            ST["off"] = (c1 - m.read_reg(0x34)) & 0xFFFFFFFF
            await h.sync_check("burst")
        elif op == "snap":
            await h.write(0x38, val32(), model=False)
            v1 = await h.read(0x30)
            await h.tick(r.randrange(5, 40))
            assert await h.read(0x30) == v1
        elif op == "idle":
            await h.tick(r.randrange(1, 30))
        elif op == "gate" and gates < 3:
            gates += 1
            await h.write(0x01C, 1000 + r.randrange(0, 200))
            await h.sync_check("pre-gate")
            await h.run_gate(m.read_reg(0x01C))
    await h.write(0x01C, 1000)
    await h.sync_check("rnd-end")
    assert await h.read(0x2C) == 0
