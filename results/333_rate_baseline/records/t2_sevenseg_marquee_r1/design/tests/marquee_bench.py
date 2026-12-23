"""cocotb bench for t2_sevenseg_marquee: every register access goes through the UART test shell
(PROTOCOL.md 1.1, window base 0x80); the display pins are compared with model.py cycle by cycle.

Readings named here (the spec leaves them open):
 * The display phase is not assumed: the bench finds the start of digit slot 0 on AN (AN == 0xFE after anything
   else) and aligns a freshly built model to it, then compares every clock.
 * Segment pins are compared only on lit cycles, skipping the first and last cycle of a slot (a one-clock skew
   between AN and the cathodes is not specified).
 * A scroll step may show on the pins at once or at the next digit slot ("position_step" latency): step times are
   measured per slot (mid-slot sample) with a tolerance of 24 clocks.
 * The scroll counter counts only while CTRL.SCROLL is 1 (counter 0 on enabling). test_scroll_counter_reset also
   accepts a free-running counter that is cleared by reset.
 * LENGTH is rewritten before POS everywhere (a POS written under an older LENGTH is not specified), and the
   LENGTH read-back is only checked for values 1..16.
 * Response bytes of the shell may be separated by idle gaps: each byte's start bit is hunted for after the
   previous byte's stop bit.
"""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import FallingEdge  # noqa: E402

import model  # noqa: E402,F401
from model import Model  # noqa: E402
from marquee_params import PARAMS  # noqa: E402

SEG_NAMES = ["CA", "CB", "CC", "CD", "CE", "CF", "CG", "DP"]
MAPPED = [0, 1, 2, 3] + list(range(0x10, 0x20))
SC = PARAMS["SCROLL_CYCLES"]
STEP_TOL = 24


def _seed():
    return getattr(cocotb, "RANDOM_SEED", 1)


def _clock(sig):
    try:
        return Clock(sig, 10, unit="ns")
    except TypeError:
        return Clock(sig, 10, units="ns")


def uniq_chars():
    return [((i * 37 + 11) & 0xFF) for i in range(16)]


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.C = PARAMS["CLKS_PER_BIT"]
        self.rb = PARAMS["REFRESH_BITS"]
        self.slot = 1 << self.rb
        self.scan = 8 * self.slot
        self.cycle = 0
        self.an = None
        self.seg = {}
        self.rx = None
        self.cfg = []
        self.samples = []  # (cycle, digit k, character) sampled mid-slot
        self._pk = None
        self._ks = 0
        self.require_one = False
        self.last_tx_end = 0
        self.t_release = 0

    # ---------------------------------------------------------------- clocking
    @staticmethod
    def _rd(sig):
        try:
            return int(sig.value)
        except Exception:
            return None

    async def tick(self):
        """Advance to the next falling clock edge and sample the outputs (state after the previous rising edge)."""
        d = self.dut
        await FallingEdge(d.CLK100MHZ)
        self.cycle += 1
        self.an = self._rd(d.AN)
        self.seg = {n: self._rd(getattr(d, n)) for n in SEG_NAMES}
        self.rx = self._rd(d.UART_RXD_OUT)
        if self.an is None:
            return
        low = (~self.an) & 0xFF
        # REQ-14: at most one AN bit low at any time
        assert low & (low - 1) == 0, "more than one AN bit low: AN=0x%02X at cycle %d" % (self.an, self.cycle)
        if self.require_one:  # REQ-13
            assert low != 0, "no AN bit low at cycle %d (DIM 7 steady state)" % self.cycle
        if low:
            k = low.bit_length() - 1
            if k != self._pk:
                self._pk = k
                self._ks = self.cycle
            if self.cycle - self._ks == self.slot // 2 and all(v is not None for v in self.seg.values()):
                self.samples.append((self.cycle, k, self.char()))

    def char(self):
        c = 0
        for i, n in enumerate(SEG_NAMES):
            c |= (1 - self.seg[n]) << i
        return c

    async def idle(self, n):
        self.dut.UART_TXD_IN.value = 1
        for _ in range(n):
            await self.tick()

    async def start(self):
        d = self.dut
        d.CPU_RESETN.value = 0
        d.UART_TXD_IN.value = 1
        cocotb.start_soon(_clock(d.CLK100MHZ).start())
        for _ in range(4):
            await self.tick()
        d.CPU_RESETN.value = 1
        self.t_release = self.cycle
        self.cfg = []
        await self.idle(10)

    async def reset(self, hold=3, after=10):
        """Assert the asynchronous reset in mid-cycle (at a falling edge) for `hold` clocks."""
        d = self.dut
        d.UART_TXD_IN.value = 1
        d.CPU_RESETN.value = 0
        for _ in range(hold):
            await self.tick()
        d.CPU_RESETN.value = 1
        self.t_release = self.cycle
        self.cfg = []
        if after:
            await self.idle(after)

    # ---------------------------------------------------------------- shell
    async def transact(self, cmd, addr, data=0):
        body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
        chk = 0
        for b in body:
            chk ^= b
        req = bytes([0xA5]) + body + bytes([chk])
        bits = []
        for b in req:
            bits += [0] + [(b >> i) & 1 for i in range(8)] + [1]
        C = self.C
        total = len(bits) * C
        rxw = []
        f = None
        n = 0
        while True:
            self.dut.UART_TXD_IN.value = bits[n // C] if n < total else 1
            await self.tick()
            n += 1
            if n == total:
                self.last_tx_end = self.cycle
            rxw.append(1 if self.rx is None else self.rx)
            if f is None and rxw[-1] == 0:
                f = len(rxw) - 1
            if f is not None and len(rxw) >= f + 100 * C:
                break
            if f is None and n > total + 30 * C + 200:
                raise AssertionError("no response to request %s" % req.hex(" "))
        self.dut.UART_TXD_IN.value = 1
        frame = []
        pos = f
        for j in range(7):
            # hunt for the start bit (a gap between response bytes is allowed)
            base = pos
            while base < len(rxw) and rxw[base] != 0:
                base += 1
            assert base + 9 * C + C // 2 < len(rxw), "response byte %d: no start bit (frame so far %s)" % (
                j, [hex(x) for x in frame])
            assert rxw[base + C // 2] == 0, "response byte %d: bad start bit" % j
            v = 0
            for i in range(8):
                v |= rxw[base + (1 + i) * C + C // 2] << i
            assert rxw[base + 9 * C + C // 2] == 1, "response byte %d: bad stop bit" % j
            frame.append(v)
            pos = base + 9 * C + C // 2
        assert frame[0] == 0x5A, "response sync 0x%02X" % frame[0]
        x = 0
        for b in frame[1:6]:
            x ^= b
        assert x == frame[6], "response checksum"
        await self.idle(2 * C)
        return frame[1], int.from_bytes(bytes(frame[2:6]), "little")

    async def write(self, off, val):
        st, _ = await self.transact(2, 0x80 + off, val)
        assert st == 0, "write 0x%02X status %d" % (off, st)
        if off in MAPPED:
            self.cfg.append((off, val & 0xFFFFFFFF))

    async def read(self, off):
        st, d = await self.transact(1, 0x80 + off)
        assert st == 0, "read 0x%02X status %d" % (off, st)
        return d

    async def read_shell(self, addr):
        st, d = await self.transact(1, addr)
        assert st == 0, "shell read 0x%02X status %d" % (addr, st)
        return d

    def fresh_model(self):
        m = Model(**PARAMS)
        for off, val in self.cfg:
            m.write_reg(off, val)
        return m

    async def expect_reg(self, off, label=""):
        got = await self.read(off)
        exp = self.fresh_model().read_reg(off)
        assert got == exp, "%s reg 0x%02X read 0x%X expected 0x%X" % (label, off, got, exp)

    # ---------------------------------------------------------------- display
    async def sync_to_slot0(self):
        prev = self.an
        for _ in range(2 * self.scan + 4):
            await self.tick()
            if self.an == 0xFE and prev != 0xFE:
                return
            prev = self.an
        raise AssertionError("start of the digit 0 slot never seen on AN (last AN=%s)" % self.an)

    def cmp(self, o, off, label, i):
        assert self.an == o["AN"], "%s: AN 0x%s expected 0x%02X (clock %d of the compare)" % (
            label, "xx" if self.an is None else "%02X" % self.an, o["AN"], i)
        assert self.rx == 1, "%s: UART_RXD_OUT not idle high" % label
        if o["AN"] != 0xFF and 0 < off < self.slot - 1:
            for n in SEG_NAMES:
                assert self.seg[n] == o[n], "%s: %s=%s expected %d (clock %d, AN 0x%02X)" % (
                    label, n, self.seg[n], o[n], i, o["AN"])

    async def sync_compare(self, nscans=2, settle=2, label="display"):
        """Compare all outputs with a freshly built model every clock (scrolling must be off)."""
        await self.idle(settle * self.scan)
        m = self.fresh_model()
        assert m.read_reg(0) & 1 == 0, "sync_compare needs scrolling off"
        await self.sync_to_slot0()
        prevm = None
        o = None
        for _ in range(self.scan + 2):
            o = m.step()
            if prevm is not None and o["AN"] == 0xFE and prevm != 0xFE:
                break
            prevm = o["AN"]
        else:
            raise AssertionError("model never reached digit 0")
        i = 0
        while True:
            self.cmp(o, i % self.slot, label, i)
            i += 1
            if i >= nscans * self.scan:
                break
            await self.tick()
            o = m.step()

    async def check_dim(self, dim):
        """AN window straight from the spec formula (no model): lit for the first (DIM+1)*2^(RB-3) clocks."""
        await self.idle(2 * self.scan)
        await self.sync_to_slot0()
        lit_n = (dim + 1) * (self.slot // 8)
        for i in range(2 * self.scan):
            if i:
                await self.tick()
            k = (i // self.slot) % 8
            off = i % self.slot
            exp = (0xFF & ~(1 << k)) if off < lit_n else 0xFF
            assert self.an == exp, "DIM %d: AN=0x%s expected 0x%02X (slot %d offset %d)" % (
                dim, "xx" if self.an is None else "%02X" % self.an, exp, k, off)

    async def check_explicit(self, msg, L, pos, label):
        """Digit k shows msg[(pos + k) mod L] on the pins (DIM 7), from the spec text alone."""
        Lc = min(max(L, 1), 16)
        pe = (pos & 0xF) % Lc
        await self.idle(2 * self.scan)
        await self.sync_to_slot0()
        for i in range(2 * self.scan):
            if i:
                await self.tick()
            k = (i // self.slot) % 8
            off = i % self.slot
            if off == self.slot // 2:
                assert self.an == (0xFF & ~(1 << k)), "%s: AN 0x%s in slot %d" % (label, self.an, k)
                ch = msg[(pe + k) % Lc]
                for b, n in enumerate(SEG_NAMES):
                    assert self.seg[n] == 1 - ((ch >> b) & 1), "%s: digit %d pin %s (char 0x%02X)" % (label, k, n, ch)

    # ---------------------------------------------------------------- scrolling
    def infer(self, mark, chars, L):
        obs = []
        for cyc, k, ch in self.samples[mark:]:
            assert ch in chars, "character 0x%02X on digit %d is not in the message" % (ch, k)
            idx = chars.index(ch)
            assert idx < L, "digit %d shows buffer[%d] but LENGTH is %d" % (k, idx, L)
            obs.append((cyc, (idx - k) % L))
        return obs

    async def load_chars(self, chars):
        for i, c in enumerate(chars):
            await self.write(0x10 + i, c)

    async def scroll_run(self, L, direction, pos0, nsteps):
        chars = uniq_chars()
        await self.load_chars(chars)
        await self.write(1, L)
        await self.write(2, pos0)
        await self.idle(2 * self.scan)
        mark = len(self.samples)
        await self.write(0, 1 | (direction << 1))
        t0 = self.last_tx_end
        await self.idle(max(1, t0 + nsteps * SC + 80 - self.cycle))
        end = len(self.samples)
        obs = self.infer(mark, chars, L)
        assert obs, "no display samples"
        assert obs[0][1] == pos0 % L, "initial position %d expected %d" % (obs[0][1], pos0 % L)
        d = -1 if direction else 1
        changes = []
        for (c0, p0), (c1, p1) in zip(obs, obs[1:]):
            if p1 != p0:
                assert p1 == (p0 + d) % L, "position went %d -> %d, expected step %+d mod %d" % (p0, p1, d, L)
                changes.append(c1)
        assert len(changes) == nsteps, "%d scroll steps seen, expected %d" % (len(changes), nsteps)
        assert 0 < changes[0] - t0 <= SC + 64, "first step %d clocks after enabling" % (changes[0] - t0)
        for a, b in zip(changes, changes[1:]):
            assert abs((b - a) - SC) <= STEP_TOL, "step interval %d, SCROLL_CYCLES %d" % (b - a, SC)
        assert abs((changes[-1] - changes[0]) - (nsteps - 1) * SC) <= STEP_TOL, \
            "%d steps took %d clocks, expected %d" % (nsteps - 1, changes[-1] - changes[0], (nsteps - 1) * SC)
        del self.samples[end:]
        # stop, then POS read through the shell must equal what the pins show
        await self.write(0, 0)
        mark2 = len(self.samples)
        await self.idle(3 * self.scan)
        tail = self.infer(mark2, chars, L)
        assert len(tail) >= 8
        finals = set(p for _, p in tail[-8:])
        assert len(finals) == 1, "position still changing after scrolling stopped: %s" % sorted(finals)
        pos_reg = await self.read(2)
        assert pos_reg == finals.pop(), "POS register %d differs from displayed position" % pos_reg
        ctrl = await self.read(0)
        assert ctrl == 0


# ================================================================ tests
# req: REQ-15
@cocotb.test()
async def test_design_id(dut):
    env = Env(dut)
    await env.start()
    assert await env.read_shell(0x00) == 0x4D415251
    assert await env.read_shell(0x01) == 0x00010001
    assert await env.read_shell(0x02) == PARAMS["BUILD_STAMP"]


# req: REQ-24, REQ-25, REQ-22, REQ-26, REQ-14
@cocotb.test()
async def test_reset_defaults(dut):
    env = Env(dut)
    await env.start()
    m = Model(**PARAMS)
    for off in (0, 1, 2, 3):
        assert await env.read(off) == m.read_reg(off), "reset value of register %d" % off
    assert [await env.read(0) for _ in range(1)] == [0]
    assert await env.read(1) == 8 and await env.read(2) == 0 and await env.read(3) == 7
    for i in range(16):
        assert await env.read(0x10 + i) == 0, "MSG%d not 0 after reset" % i
    await env.sync_compare(nscans=2, label="after reset")


# req: REQ-01, REQ-08, REQ-10, REQ-22, REQ-24
@cocotb.test()
async def test_register_rw(dut):
    env = Env(dut)
    await env.start()
    rng = random.Random(_seed() + 100)
    # all-ones words (SCROLL bit left 0 so POS stays still)
    await env.write(0, 0xFFFFFFFE)
    await env.expect_reg(0, "CTRL")
    await env.write(1, 0xFFFFFFF0)  # LENGTH 16, upper bits set
    await env.expect_reg(1, "LENGTH")
    await env.write(2, 0xFFFFFFFF)
    await env.expect_reg(2, "POS")
    await env.write(3, 0xFFFFFFFF)
    await env.expect_reg(3, "DIM")
    await env.write(0x10, 0xFFFFFFFF)
    await env.expect_reg(0x10, "MSG0")
    await env.write(0x1F, 0xFFFFFFFF)
    await env.expect_reg(0x1F, "MSG15")
    # random words
    await env.write(0, rng.getrandbits(32) & ~1)
    await env.expect_reg(0, "CTRL")
    await env.write(1, (rng.getrandbits(27) << 5) | rng.randrange(1, 17))
    await env.expect_reg(1, "LENGTH")
    await env.write(2, rng.getrandbits(32))
    await env.expect_reg(2, "POS")
    await env.write(3, rng.getrandbits(32))
    await env.expect_reg(3, "DIM")
    vals = []
    for i in range(16):
        v = rng.getrandbits(32)
        vals.append(v)
        await env.write(0x10 + i, v)
    for i in range(16):
        got = await env.read(0x10 + i)
        assert got == vals[i] & 0xFF, "MSG%d read 0x%X expected 0x%02X" % (i, got, vals[i] & 0xFF)
    await env.expect_reg(2, "POS")
    await env.sync_compare(nscans=1, label="after rw")


# req: REQ-02, REQ-03, REQ-04, REQ-05, REQ-01
@cocotb.test()
async def test_display_explicit(dut):
    env = Env(dut)
    await env.start()
    msg = [1 << i for i in range(8)] + [0xFF, 0x00, 0x55, 0xAA, 0x81, 0x7E, 0x3F, 0x06]
    await env.load_chars(msg)
    for L, pos in ((16, 0), (16, 8), (3, 1), (0, 5), (20, 13), (5, 4), (8, 0)):
        await env.write(1, L)
        await env.write(2, pos)
        await env.check_explicit(msg, L, pos, "L=%d POS=%d" % (L, pos))


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05
@cocotb.test()
async def test_display_model(dut):
    env = Env(dut)
    await env.start()
    rng = random.Random(_seed() + 200)
    await env.load_chars([rng.randrange(256) for _ in range(16)])
    for L, pos in ((16, 0), (16, 5), (16, 15), (8, 3), (5, 2), (5, 4), (3, 2), (1, 0), (12, 7),
                   (13, 12), (0, 0), (0, 5), (20, 9), (17, 11), (31, 15), (9, 8)):
        await env.write(1, L)
        await env.write(2, pos)
        await env.sync_compare(nscans=1, settle=2, label="L=%d POS=%d" % (L, pos))


# req: REQ-09, REQ-10, REQ-11, REQ-12
@cocotb.test()
async def test_dim_sweep(dut):
    env = Env(dut)
    await env.start()
    for dim in (0, 3, 7, 1, 6, 2, 5, 4, 0):
        await env.write(3, 0xFFFFFFF8 | dim)
        await env.expect_reg(3, "DIM")
        await env.check_dim(dim)
    await env.write(3, 0)
    await env.load_chars(uniq_chars())
    await env.sync_compare(nscans=2, label="DIM 0 with message")


# req: REQ-12, REQ-13, REQ-14, REQ-19
@cocotb.test()
async def test_slot_length(dut):
    env = Env(dut)
    await env.start()
    await env.idle(2 * env.scan)
    env.require_one = True  # DIM 7 after reset: exactly one AN bit low on every clock
    await env.check_dim(7)
    await env.check_dim(7)
    env.require_one = False


# req: REQ-06, REQ-07, REQ-08
@cocotb.test()
async def test_scroll_inc(dut):
    env = Env(dut)
    await env.start()
    await env.scroll_run(L=16, direction=0, pos0=0, nsteps=40)


# req: REQ-06, REQ-31, REQ-08
@cocotb.test()
async def test_scroll_dec(dut):
    env = Env(dut)
    await env.start()
    await env.scroll_run(L=16, direction=1, pos0=5, nsteps=40)


# req: REQ-06, REQ-07, REQ-31, REQ-05
@cocotb.test()
async def test_scroll_wrap_short(dut):
    env = Env(dut)
    await env.start()
    await env.scroll_run(L=5, direction=0, pos0=3, nsteps=14)
    await env.scroll_run(L=5, direction=1, pos0=0, nsteps=14)


# req: REQ-24, REQ-25, REQ-26, REQ-30, REQ-13
@cocotb.test()
async def test_reset_scan_restart(dut):
    env = Env(dut)
    await env.start()
    slot = env.slot
    chars = uniq_chars()
    for rep, (slot_n, extra, hold) in enumerate(((5, 3, 3), (2, 9, 1), (7, 0, 2))):
        await env.write(0, 2)
        await env.write(1, 5)
        await env.write(2, 3)
        await env.write(3, 2)
        await env.write(0x10, chars[0])
        await env.write(0x17, chars[7])
        await env.write(0x1F, chars[15])
        await env.sync_to_slot0()
        await env.idle(slot_n * slot + extra)  # reset in the middle of a later digit slot
        d = env.dut
        d.CPU_RESETN.value = 0  # asynchronous: at a falling edge, away from any rising edge
        for _ in range(hold):
            await env.tick()
        d.CPU_RESETN.value = 1
        seq = []
        for _ in range(5 * slot):
            await env.tick()
            seq.append(env.an)
        i1 = next((i for i, a in enumerate(seq) if a == 0xFD), None)
        assert i1 is not None and slot - 4 <= i1 <= slot + 8, "rep %d: digit 1 slot starts at %s" % (rep, i1)
        for i in range(i1):
            assert seq[i] in (0xFE, 0xFF), "rep %d: AN 0x%02X before digit 1: scan not restarted at digit 0" % (rep, seq[i])
        for j in range(3 * slot):
            k = (1 + j // slot) % 8
            assert seq[i1 + j] == (0xFF & ~(1 << k)), "rep %d: AN 0x%02X in slot %d" % (rep, seq[i1 + j], k)
        env.cfg = []
        await env.idle(8)
        # the running design was reset: registers and message buffer at reset values
        assert await env.read(0) == 0
        assert await env.read(1) == 8
        assert await env.read(2) == 0
        assert await env.read(3) == 7
        for i in (0, 7, 15):
            assert await env.read(0x10 + i) == 0, "MSG%d not cleared by reset" % i
        await env.sync_compare(nscans=1, label="blank after reset")


# req: REQ-27, REQ-26, REQ-06
@cocotb.test()
async def test_scroll_counter_reset(dut):
    """Reset while the scroll counter is well along; the first step after re-enabling must not come early.
    Reading A: counter counts only while SCROLL=1 and is cleared by reset -> first step SCROLL_CYCLES after enabling.
    Reading B: free-running counter cleared by reset -> steps at multiples of SCROLL_CYCLES after reset release."""
    env = Env(dut)
    await env.start()
    chars = uniq_chars()
    for pre_delay in (0, 330, 100):
        await env.write(0, 1)
        await env.idle(pre_delay)
        await env.reset(hold=2, after=8)
        for i in range(8):
            await env.write(0x10 + i, chars[i])
        await env.idle(2 * env.scan)
        mark = len(env.samples)
        await env.write(0, 1)
        t0 = env.last_tx_end
        await env.idle(max(1, t0 + SC + 100 - env.cycle))
        obs = env.infer(mark, chars, 8)
        changes = [c1 for (c0, p0), (c1, p1) in zip(obs, obs[1:]) if p1 != p0]
        assert changes, "no scroll step seen"
        first = changes[0]
        a_ok = SC - STEP_TOL <= first - t0 <= SC + 64
        m = (first - env.t_release) % SC
        b_ok = m <= 48 or m >= SC - 8
        assert a_ok or b_ok, "pre_delay %d: first step %d clocks after enabling, %d after reset release" % (
            pre_delay, first - t0, first - env.t_release)
        await env.write(0, 0)


# req: REQ-23, REQ-29, REQ-22, REQ-14
@cocotb.test()
async def test_unmapped_low(dut):
    env = Env(dut)
    await env.start()
    chars = uniq_chars()
    await env.load_chars(chars)
    await env.write(1, 7)
    await env.write(2, 3)
    await env.write(3, 4)
    await env.write(0, 2)
    for off in range(0x04, 0x10):
        await env.write(off, 0xFFFFFFFF if off & 1 else 0xA5A5A5A5)
        got = await env.read(off)
        assert got == 0, "offset 0x%02X reads 0x%X" % (off, got)
    for off in MAPPED:
        await env.expect_reg(off, "after unmapped writes")
    await env.sync_compare(nscans=1, label="after unmapped writes")


# req: REQ-32, REQ-33, REQ-22, REQ-14
@cocotb.test()
async def test_unmapped_high(dut):
    env = Env(dut)
    await env.start()
    chars = uniq_chars()
    await env.load_chars(chars)
    await env.write(1, 6)
    await env.write(2, 4)
    await env.write(3, 5)
    await env.write(0, 3 & ~1)
    offs = [0x20, 0x21, 0x22, 0x23, 0x27, 0x2F, 0x30, 0x31, 0x3F, 0x40, 0x41, 0x50, 0x5F, 0x60, 0x61,
            0x70, 0x7E, 0x7F]
    for off in offs:
        await env.write(off, 0xFFFFFFFF if off & 1 else 0x5A5A5A5A)
        got = await env.read(off)
        assert got == 0, "offset 0x%02X reads 0x%X" % (off, got)
    for off in MAPPED:
        await env.expect_reg(off, "after unmapped writes")
    await env.sync_compare(nscans=1, label="after unmapped writes")


# req: REQ-01, REQ-04, REQ-05, REQ-08, REQ-10, REQ-22, REQ-26, REQ-14, REQ-13
@cocotb.test()
async def test_random_registers(dut):
    env = Env(dut)
    await env.start()
    rng = random.Random(_seed() + 300)
    await env.load_chars([rng.randrange(256) for _ in range(16)])
    lraw = 8
    for n in range(32):
        r = rng.random()
        if r < 0.2:
            i = rng.randrange(16)
            await env.write(0x10 + i, rng.getrandbits(32))
        elif r < 0.42:
            lraw = rng.choice([1, 2, 3, 5, 7, 8, 9, 12, 15, 16, 16, 0, 17, 20, 31])
            await env.write(1, (rng.getrandbits(27) << 5) | lraw)
            await env.write(2, rng.getrandbits(32))  # POS always rewritten after LENGTH
        elif r < 0.52:
            await env.write(2, rng.getrandbits(32))
        elif r < 0.64:
            await env.write(3, rng.getrandbits(32))
        elif r < 0.72:
            await env.write(0, rng.getrandbits(32) & ~1)
        elif r < 0.88:
            off = rng.choice(MAPPED)
            if off == 1 and not 1 <= lraw <= 16:
                continue
            await env.expect_reg(off, "random")
        else:
            await env.reset(hold=rng.randrange(1, 4))
            lraw = 8
        if n % 5 == 4:
            await env.sync_compare(nscans=1, settle=2, label="random step %d" % n)
    await env.sync_compare(nscans=2, settle=2, label="random end")
