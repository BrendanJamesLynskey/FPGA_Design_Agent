"""cocotb bench for p6_glitchfree_mux_core (register port h_*, clock A = clk_c3, clock B = GT refclk).

The reference model (model.py) is cycle-approximate for the mux handshake, so the bench compares
register values with the model where they are static, and uses tolerances / invariants where the
handshake length or the clock ratio matters. Checks are taken from the spec, not from the RTL.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

A_PS = 20000   # half period of 25 MHz
B_PS = 3200    # half period of 156.25 MHz

REG = dict(ID=0x00, BUILD=0x04, SCRATCH=0x08, SEL=0x10, STATUS=0x14, B_DIV=0x18, GATE_LEN=0x1C,
           FREQ_CTRL=0x20, FREQ_STATUS=0x24, FREQ_COUNT=0x28, MUX_ERRS=0x2C, MUX_COUNT=0x30,
           SWITCH_COUNT=0x34, SNAPSHOT=0x38)

_reset_done = False


def val(sig):
    try:
        return int(sig.value)
    except (ValueError, TypeError):
        return -1


def _steps(ps):
    try:
        from cocotb.utils import get_sim_steps
        return max(1, int(get_sim_steps(ps, "ps")))
    except Exception:
        return ps


async def _drive(pos, neg, half):
    while True:
        for s in pos:
            s.value = 1
        for s in neg:
            s.value = 0
        await Timer(half)
        for s in pos:
            s.value = 0
        for s in neg:
            s.value = 1
        await Timer(half)


def _find(dut, names):
    return [getattr(dut, n) for n in names if hasattr(dut, n)]


class Bus:
    def __init__(self, dut):
        self.dut = dut
        self.cyc = 0
        self.clk = _find(dut, ["clk", "clk_c3"])[0]
        self.sfp_bad = False
        self.ha = _steps(A_PS)
        self.hb = _steps(B_PS)
        self.ratio = self.ha / self.hb

    async def start(self):
        d = self.dut
        cocotb.start_soon(_drive(_find(d, ["clk", "clk_c3"]), [], self.ha))
        pos = _find(d, ["mgtrefclk0_p", "gt_refclk", "clk_b", "clkb", "clk_gt", "refclk_b", "refclk"])
        neg = _find(d, ["mgtrefclk0_n"])
        cocotb.start_soon(_drive(pos, neg, self.hb))
        for n in ("h_we", "h_re", "h_addr", "h_wdata"):
            getattr(d, n).value = 0
        global _reset_done
        rst = _find(d, ["rst"])
        if rst and not _reset_done:
            rst[0].value = 1
            for _ in range(4):
                await RisingEdge(self.clk)
            rst[0].value = 0
        elif rst:
            rst[0].value = 0
        _reset_done = True
        cocotb.start_soon(self._mon())
        await self.tick(3)

    async def _mon(self):
        if not hasattr(self.dut, "sfp_tx_disable"):
            return
        while True:
            await Timer(5, "ns")
            v = val(self.dut.sfp_tx_disable)
            if v == 0:
                self.sfp_bad = True

    async def tick(self, n=1):
        for _ in range(n):
            await RisingEdge(self.clk)
            self.cyc += 1
            await Timer(2, "ns")

    async def write(self, addr, v):
        d = self.dut
        d.h_addr.value = addr
        d.h_wdata.value = v & 0xFFFFFFFF
        d.h_we.value = 1
        await self.tick()
        d.h_we.value = 0

    async def read(self, addr, hold=0):
        d = self.dut
        d.h_addr.value = addr
        d.h_re.value = 1
        await self.tick()
        d.h_re.value = 0
        await self.tick(2)          # rdata valid within 2 clocks of h_re
        r = val(d.h_rdata)
        assert r >= 0, "h_rdata unknown after read of %#x" % addr
        for k in range(hold):       # holds the value; wiggle addr/wdata without h_re
            d.h_addr.value = (addr + 4 * (k + 1)) & 0xFFF
            d.h_wdata.value = 0xDEADBEEF ^ k
            await self.tick()
            assert val(d.h_rdata) == r, "h_rdata did not hold"
        return r

    def led(self):
        return val(self.dut.led)

    async def settle(self, maxloops=400):
        await self.tick(8)
        stable = 0
        for _ in range(maxloops):
            s = await self.read(REG["STATUS"])
            if s & 1:
                stable = 0
            else:
                stable += 1
                if stable >= 3:
                    return s
            await self.tick(3)
        raise AssertionError("SWITCHING never cleared")

    async def watch_switch(self, maxc=400):
        """Sample led every clock: wait for SWITCHING (led[1]) to rise and fall. Returns cycles high."""
        seen = 0
        for _ in range(maxc):
            await self.tick()
            sw = (self.led() >> 1) & 1
            if sw:
                seen += 1
            elif seen:
                return seen
        raise AssertionError("switch did not start/end (seen=%d)" % seen)

    async def count(self):
        return await self.read(REG["SWITCH_COUNT"])

    async def go_sel(self, v):
        await self.write(REG["SEL"], v)
        await self.tick(2)
        await self.settle()
        st = await self.read(REG["STATUS"])
        assert (st >> 1) & 1 == v, "ACTIVE_SEL %d expected %d" % ((st >> 1) & 1, v)

    async def check_errs(self):
        e = await self.read(REG["MUX_ERRS"])
        assert e == 0, "MUX_ERRS=%d" % e
        assert not self.sfp_bad, "sfp_tx_disable dropped to 0"

    async def gate(self, length):
        """Run one gate; returns (count, start_to_done_cycles)."""
        await self.write(REG["GATE_LEN"], length)
        await self.write(REG["FREQ_CTRL"], 1)
        t0 = self.cyc
        await self.tick(2)
        st = await self.read(REG["FREQ_STATUS"])
        assert st == 1, "mid-gate FREQ_STATUS=%#x (BUSY=1 DONE=0 expected)" % st
        last_busy = self.cyc
        for _ in range(length + 400):
            st = await self.read(REG["FREQ_STATUS"])
            if st & 2:
                break
            assert st & 1, "neither BUSY nor DONE"
            last_busy = self.cyc
        else:
            raise AssertionError("gate never finished")
        done_t = self.cyc - 3
        cnt = await self.read(REG["FREQ_COUNT"])
        return cnt, done_t - t0, last_busy - t0


# ---------------------------------------------------------------------------------------------
# req: REQ-01, REQ-09, REQ-11, REQ-18, REQ-19, REQ-20, REQ-24, REQ-25, REQ-28, REQ-30, REQ-31, REQ-32, REQ-49, REQ-50
@cocotb.test()
async def test_reset_values(dut):
    b = Bus(dut)
    await b.start()
    m = model.Model()
    m.reset()
    for name, off in REG.items():
        if name in ("SNAPSHOT", "BUILD"):
            continue
        r = await b.read(off)
        assert r == m.read_reg(off), "%s read %#x model %#x" % (name, r, m.read_reg(off))
    assert (await b.read(REG["ID"])) == 0x20960001
    await b.read(REG["BUILD"])
    assert (await b.read(REG["B_DIV"])) == 1
    assert (await b.read(REG["GATE_LEN"])) == 25000000
    assert (await b.read(REG["SCRATCH"])) == 0
    assert (await b.read(REG["SEL"])) == 0
    assert b.led() == 0
    assert val(dut.sfp_tx_disable) == 1 if hasattr(dut, "sfp_tx_disable") else True
    await b.check_errs()


# req: REQ-19, REQ-20, REQ-21, REQ-22, REQ-23, REQ-24, REQ-26, REQ-47, REQ-48
@cocotb.test()
async def test_bus_protocol(dut):
    b = Bus(dut)
    await b.start()
    m = model.Model()
    pats = [0xFFFFFFFF, 0xA5A5A5A5, 0x5A5A5A5A, 0, 0x80000000, 1] + [1 << k for k in range(32)]
    for p in pats:
        await b.write(REG["SCRATCH"], p)
        m.write_reg(8, p)
        r = await b.read(REG["SCRATCH"], hold=3)   # read in the very next clock after the write
        assert r == m.read_reg(8) == p
    await b.write(REG["SCRATCH"], 0x1234ABCD)
    # write then immediate read of a different register must not disturb it
    assert (await b.read(REG["ID"], hold=4)) == 0x20960001
    assert (await b.read(REG["SCRATCH"])) == 0x1234ABCD
    unmapped = [0x00C, 0x03C, 0x040, 0x044, 0x0FC, 0x100, 0x108, 0x110, 0x414, 0x408, 0x808, 0x810,
                0x7FC, 0xFFC, 0x420, 0x428, 0x430]
    for a in unmapped:
        assert (await b.read(a)) == 0, "unmapped %#x reads non-zero" % a
    for a in unmapped:
        await b.write(a, 0xFFFFFFFF)
    for a in unmapped:
        assert (await b.read(a)) == 0
    assert (await b.read(REG["SCRATCH"])) == 0x1234ABCD
    assert (await b.read(REG["SEL"])) == 0
    assert (await b.read(REG["GATE_LEN"])) == 25000000
    assert (await b.read(REG["FREQ_STATUS"])) == 0
    assert (await b.read(REG["SWITCH_COUNT"])) == (await b.read(REG["SWITCH_COUNT"]))
    # writes to read-only registers change nothing
    await b.write(REG["ID"], 0xFFFFFFFF)
    await b.write(REG["B_DIV"], 5)
    await b.write(REG["MUX_ERRS"], 0xF)
    await b.write(REG["STATUS"], 3)
    assert (await b.read(REG["ID"])) == 0x20960001
    assert (await b.read(REG["B_DIV"])) == 1
    assert (await b.read(REG["STATUS"])) == 0
    await b.write(REG["SCRATCH"], 0)
    await b.check_errs()


# req: REQ-04, REQ-10, REQ-12, REQ-13, REQ-27, REQ-45, REQ-46, REQ-50
@cocotb.test()
async def test_sel_switch(dut):
    b = Bus(dut)
    await b.start()
    await b.go_sel(0)
    c0 = await b.count()
    # A -> B
    await b.write(REG["SEL"], 1)
    assert (await b.read(REG["SEL"])) == 1
    hi = await b.watch_switch()
    assert hi >= 1
    st = await b.settle()
    assert st == 2, "STATUS %#x expected ACTIVE_SEL only" % st
    assert b.led() == 1
    assert (await b.count()) == c0 + 1
    # same value again: not a switch
    await b.write(REG["SEL"], 1)
    for _ in range(40):
        await b.tick()
        assert (b.led() >> 1) & 1 == 0, "SWITCHING raised by a same-value SEL write"
    assert (await b.read(REG["STATUS"])) == 2
    assert (await b.count()) == c0 + 1
    # only bit 0 of SEL counts
    await b.write(REG["SEL"], 0xFFFFFFFF)
    await b.tick(40)
    assert (await b.count()) == c0 + 1
    await b.write(REG["SEL"], 2)         # bit0 = 0 -> clock A
    hi = await b.watch_switch()
    st = await b.settle()
    assert st == 0
    assert b.led() == 0
    assert (await b.count()) == c0 + 2
    await b.write(REG["SEL"], 0)
    await b.tick(40)
    assert (await b.count()) == c0 + 2
    assert (await b.read(REG["SEL"])) == 0
    await b.check_errs()


# req: REQ-10, REQ-13, REQ-42, REQ-43, REQ-44, REQ-45, REQ-46
# Reading chosen: a write landing in the same clock as the switch start may be taken before the
# switch starts (no switch) or queued (switch + switch back); the test asserts parity of the count
# change and the final value for those, and exact counts where SWITCHING is observed first.
@cocotb.test()
async def test_sel_queue_window(dut):
    b = Bus(dut)
    await b.start()
    await b.go_sel(0)
    # (a) queued write back: switch to B must complete, then switch back -> +2
    c0 = await b.count()
    await b.write(REG["SEL"], 1)
    while not (b.led() >> 1) & 1:
        await b.tick()
    await b.write(REG["SEL"], 0)
    await b.settle()
    st = await b.read(REG["STATUS"])
    assert st == 0
    assert (await b.count()) == c0 + 2, "switch aborted or queued write lost"
    # (b) last value wins: 0 then 1 queued while switching to B -> ends on B with +1
    c0 = await b.count()
    await b.write(REG["SEL"], 1)
    while not (b.led() >> 1) & 1:
        await b.tick()
    await b.write(REG["SEL"], 0)
    await b.write(REG["SEL"], 1)
    await b.settle()
    assert (await b.read(REG["STATUS"])) == 2
    assert (await b.count()) == c0 + 1
    # (c) from B: write 0, then 1, then 0 while switching: ends on A with +1
    c0 = await b.count()
    await b.write(REG["SEL"], 0)
    while not (b.led() >> 1) & 1:
        await b.tick()
    await b.write(REG["SEL"], 1)
    await b.write(REG["SEL"], 0)
    await b.settle()
    assert (await b.read(REG["STATUS"])) == 0
    assert (await b.count()) == c0 + 1
    # (d) a second SEL write in each clock of the switch window after the first
    for k in range(0, 10):
        for first, second in ((1, 0), (0, 1)):
            cur = (await b.read(REG["STATUS"]) >> 1) & 1
            if cur != (0 if first == 1 else 1):
                await b.go_sel(0 if first == 1 else 1)
            c0 = await b.count()
            await b.write(REG["SEL"], first)
            await b.tick(k)
            await b.write(REG["SEL"], second)
            await b.settle()
            st = await b.read(REG["STATUS"])
            assert (st >> 1) & 1 == second and not st & 1, "k=%d final %#x" % (k, st)
            d = ((await b.count()) - c0) & 0xFFFFFFFF
            assert d in (0, 2), "k=%d delta=%d" % (k, d)
            # triple write ends on the last value
            await b.write(REG["SEL"], first)
            await b.tick(k)
            await b.write(REG["SEL"], second)
            await b.write(REG["SEL"], first)
            await b.settle()
            st = await b.read(REG["STATUS"])
            assert (st >> 1) & 1 == first
    await b.check_errs()


# req: REQ-08, REQ-14, REQ-15, REQ-34, REQ-35, REQ-39, REQ-40, REQ-41, REQ-02, REQ-33
@cocotb.test()
async def test_freq_gate(dut):
    b = Bus(dut)
    await b.start()
    await b.go_sel(0)
    m = model.Model()
    for v, exp in ((0, 1000), (1, 1000), (999, 1000), (1000, 1000), (1001, 1001), (5000, 5000)):
        await b.write(REG["GATE_LEN"], v)
        m.write_reg(28, v)
        r = await b.read(REG["GATE_LEN"])
        assert r == exp == m.read_reg(28), "GATE_LEN %d -> %d" % (v, r)
    # a gate with GATE_LEN 0 lasts 1000 cycles, counting ~1000 edges of clock A
    cnt, dur, lastbusy = await b.gate(0)
    assert 1000 - 10 <= dur <= 1000 + 12, "gate lasted %d" % dur
    assert lastbusy <= 1000 + 8
    assert abs(cnt - 1000) <= 6, "FREQ_COUNT %d" % cnt
    fs = await b.read(REG["FREQ_STATUS"])
    assert fs == 2, "DONE=1 BUSY=0 expected, got %#x" % fs
    assert (await b.read(REG["FREQ_CTRL"])) == 0, "START did not clear itself"
    # DONE stays set until the next START
    await b.tick(300)
    assert (await b.read(REG["FREQ_STATUS"])) == 2
    assert (await b.read(REG["FREQ_COUNT"])) == cnt
    # START with bit 0 = 0 is not a start
    await b.write(REG["FREQ_CTRL"], 2)
    await b.tick(10)
    assert (await b.read(REG["FREQ_STATUS"])) == 2
    # a new START clears DONE and raises BUSY
    cnt2, dur2, _ = await b.gate(1500)
    assert 1500 - 10 <= dur2 <= 1500 + 12, "gate lasted %d" % dur2
    assert abs(cnt2 - 1500) <= 6
    m.write_reg(28, 1500)
    m.write_reg(32, 1)
    for _ in range(1600):
        m.step()
    assert abs(m.read_reg(40) - cnt2) <= 6
    await b.write(REG["FREQ_CTRL"], 1)
    await b.tick(2)
    assert (await b.read(REG["FREQ_STATUS"])) == 1
    while (await b.read(REG["FREQ_STATUS"])) & 1:
        pass
    # on clock B (6.25x): count follows the ratio
    await b.go_sel(1)
    cntb, durb, _ = await b.gate(2000)
    assert 2000 - 10 <= durb <= 2000 + 12
    exp = 2000 * b.ratio
    assert abs(cntb - exp) <= 6 * b.ratio + 6, "B count %d expected %.1f" % (cntb, exp)
    await b.go_sel(0)
    await b.check_errs()


# req: REQ-14, REQ-15, REQ-36
@cocotb.test()
async def test_gate_start_ignored(dut):
    b = Bus(dut)
    await b.start()
    await b.go_sel(0)
    await b.write(REG["GATE_LEN"], 2000)
    await b.write(REG["FREQ_CTRL"], 1)
    t0 = b.cyc
    await b.tick(900)
    await b.write(REG["FREQ_CTRL"], 1)       # ignored: must not restart the gate
    assert (await b.read(REG["FREQ_STATUS"])) == 1
    last_busy = 0
    while True:
        st = await b.read(REG["FREQ_STATUS"])
        if st & 2:
            break
        last_busy = b.cyc - t0
    dur = b.cyc - 3 - t0
    assert dur <= 2000 + 12, "gate restarted by START while BUSY (%d)" % dur
    cnt = await b.read(REG["FREQ_COUNT"])
    assert abs(cnt - 2000) <= 6, "FREQ_COUNT %d" % cnt
    await b.check_errs()


# req: REQ-37, REQ-38, REQ-13, REQ-43
@cocotb.test()
async def test_gate_holdoff(dut):
    b = Bus(dut)
    await b.start()
    await b.go_sel(0)
    c0 = await b.count()
    await b.write(REG["GATE_LEN"], 2000)
    await b.write(REG["FREQ_CTRL"], 1)
    t0 = b.cyc
    await b.tick(40)
    await b.write(REG["SEL"], 1)             # change during the gate
    assert (await b.read(REG["SEL"])) == 1
    nxt = 150
    while b.cyc < t0 + 2000 - 14:
        await b.tick()
        assert b.led() == 0, "SWITCHING/ACTIVE changed during the gate at +%d" % (b.cyc - t0)
        if b.cyc - t0 > nxt:
            nxt += 300
            assert (await b.read(REG["STATUS"])) == 0
            assert (await b.read(REG["FREQ_STATUS"])) & 1 == 1
            assert (await b.count()) == c0
    while not (await b.read(REG["FREQ_STATUS"])) & 2:
        pass
    # the switch follows the gate
    seen = 0
    for _ in range(300):
        if (b.led() >> 1) & 1:
            seen = 1
            break
        await b.tick()
    st = await b.settle()
    assert st == 2, "switch after gate did not complete, STATUS %#x" % st
    assert (await b.count()) == c0 + 1
    cnt = await b.read(REG["FREQ_COUNT"])
    assert abs(cnt - 2000) <= 6, "gate counted a switched clock: %d" % cnt
    # same on the way back, with several SEL writes in the gate (last wins)
    await b.write(REG["GATE_LEN"], 1000)
    await b.write(REG["FREQ_CTRL"], 1)
    await b.tick(30)
    await b.write(REG["SEL"], 0)
    await b.write(REG["SEL"], 1)
    await b.write(REG["SEL"], 0)
    await b.tick(100)
    assert (await b.read(REG["STATUS"])) == 2
    while not (await b.read(REG["FREQ_STATUS"])) & 2:
        pass
    await b.settle()
    assert (await b.read(REG["STATUS"])) == 0
    assert (await b.count()) == c0 + 2
    # SEL back to current value in the gate: no switch at all
    await b.write(REG["FREQ_CTRL"], 1)
    await b.tick(30)
    await b.write(REG["SEL"], 1)
    await b.write(REG["SEL"], 0)
    while not (await b.read(REG["FREQ_STATUS"])) & 2:
        pass
    await b.tick(60)
    assert (await b.read(REG["STATUS"])) == 0
    assert (await b.count()) == c0 + 2
    await b.check_errs()


# req: REQ-05, REQ-06, REQ-16
@cocotb.test()
async def test_snapshot_counter(dut):
    b = Bus(dut)
    await b.start()
    await b.go_sel(0)
    m1 = await b.read(REG["MUX_COUNT"])
    assert m1 == (await b.read(REG["MUX_COUNT"]))     # only a SNAPSHOT changes it
    await b.write(REG["SNAPSHOT"], 0)
    c1 = b.cyc
    v1 = await b.read(REG["MUX_COUNT"])
    await b.tick(200)
    assert (await b.read(REG["MUX_COUNT"])) == v1
    await b.write(REG["SNAPSHOT"], 0xFFFFFFFF)
    c2 = b.cyc
    v2 = await b.read(REG["MUX_COUNT"])
    d = (v2 - v1) & 0xFFFFFFFF
    assert abs(d - (c2 - c1)) <= 6, "A counter advanced %d in %d clocks" % (d, c2 - c1)
    # on clock B
    await b.go_sel(1)
    await b.write(REG["SNAPSHOT"], 1)
    c1 = b.cyc
    v3 = await b.read(REG["MUX_COUNT"])
    await b.tick(200)
    await b.write(REG["SNAPSHOT"], 1)
    c2 = b.cyc
    v4 = await b.read(REG["MUX_COUNT"])
    d = (v4 - v3) & 0xFFFFFFFF
    exp = (c2 - c1) * b.ratio
    assert abs(d - exp) <= 6 * b.ratio + 8, "B counter advanced %d expected %.1f" % (d, exp)
    assert 0 < ((v3 - v2) & 0xFFFFFFFF) < 1000000
    await b.go_sel(0)
    await b.write(REG["SNAPSHOT"], 1)
    v5 = await b.read(REG["MUX_COUNT"])
    assert 0 < ((v5 - v4) & 0xFFFFFFFF) < 10000000
    # counter and twin agree and count +1 on every muxed clock, through the switches
    await b.check_errs()


# req: REQ-05, REQ-06, REQ-07, REQ-17, REQ-10, REQ-21, REQ-22, REQ-23, REQ-26, REQ-36, REQ-37, REQ-38, REQ-42, REQ-43, REQ-44, REQ-45, REQ-47, REQ-48
@cocotb.test()
async def test_random_traffic(dut):
    b = Bus(dut)
    await b.start()
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    rng = random.Random(seed)
    m = model.Model()
    await b.go_sel(0)
    await b.write(REG["SCRATCH"], 0)
    m.write_reg(8, 0)
    cur = 0
    for it in range(70):
        op = rng.choice(["scratch", "unmapped", "burst", "burst", "burst", "gate", "snap", "ro"])
        if op == "scratch":
            v = rng.choice([0, 0xFFFFFFFF, rng.getrandbits(32), 1 << rng.randrange(32)])
            await b.write(REG["SCRATCH"], v)
            m.write_reg(8, v)
            assert (await b.read(REG["SCRATCH"], hold=rng.randrange(3))) == m.read_reg(8)
        elif op == "unmapped":
            a = rng.choice([0x00C, 0x03C, 0x040, 0x100, 0x408, 0x808, 0xFFC, 0x7F0 + 4 * rng.randrange(4)])
            await b.write(a, rng.getrandbits(32))
            assert (await b.read(a)) == 0
            assert (await b.read(REG["SCRATCH"])) == m.read_reg(8)
        elif op == "burst":
            n = rng.randrange(1, 5)
            vals = [rng.randrange(2) for _ in range(n)]
            c0 = await b.count()
            for v in vals:
                await b.write(REG["SEL"], v | (rng.getrandbits(31) << 1 if rng.random() < 0.2 else 0))
                await b.tick(rng.randrange(0, 4))
            await b.settle()
            st = await b.read(REG["STATUS"])
            assert not st & 1
            assert (st >> 1) & 1 == vals[-1], "final active %d, last SEL %d" % ((st >> 1) & 1, vals[-1])
            assert b.led() == vals[-1]
            d = ((await b.count()) - c0) & 0xFFFFFFFF
            assert d <= n and (d & 1) == (1 if vals[-1] != cur else 0), \
                "delta %d from %d with %s" % (d, cur, vals)
            cur = vals[-1]
        elif op == "gate":
            L = rng.choice([0, 999, 1000, 1001, 1200])
            cnt, dur, _ = await b.gate(L)
            Le = max(L, 1000)
            assert Le - 10 <= dur <= Le + 12
            exp = Le * (b.ratio if cur else 1.0)
            assert abs(cnt - exp) <= (6 * b.ratio + 6 if cur else 6), "count %d exp %.1f" % (cnt, exp)
        elif op == "snap":
            await b.write(REG["SNAPSHOT"], rng.getrandbits(32))
            await b.read(REG["MUX_COUNT"])
        else:
            await b.write(rng.choice([REG["ID"], REG["B_DIV"], REG["MUX_ERRS"], REG["STATUS"]]), rng.getrandbits(32))
            assert (await b.read(REG["ID"])) == 0x20960001
            assert (await b.read(REG["B_DIV"])) == 1
        assert (await b.read(REG["MUX_ERRS"])) == 0
    await b.go_sel(0)
    await b.check_errs()
