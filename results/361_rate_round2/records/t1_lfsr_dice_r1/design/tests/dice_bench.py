"""cocotb bench for t1_lfsr_dice_top: RTL checked against model.py through the test shell (UART)."""
import random
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model as dice_model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge  # noqa: E402

# small values for a fast bench (same values for the model); keep equal to the pytest entry
CPB = 8
TIMEOUT = 4000
DEB = 3
RB = 4
PARAMS = dict(CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=TIMEOUT, BUILD_STAMP=0,
              DEBOUNCE_CYCLES=DEB, REFRESH_BITS=RB)
SLOT = 1 << RB
PERIOD = 8 * SLOT
SEGN = ["CA", "CB", "CC", "CD", "CE", "CF", "CG"]
DESIGN_ID = 0x44494345  # "DICE", MSB first
WIN = 0x80


def galois(s, taps):
    n = (s >> 1) ^ (taps if s & 1 else 0)
    return (n & 0xFFFF) or 1


def advance(s, taps, n):
    for _ in range(n):
        s = galois(s, taps)
    return s


def geti(sig):
    try:
        return int(sig.value)
    except ValueError:
        return -1


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = dice_model.Model(**PARAMS)
        self.txq = deque()
        self.rx = []
        self.rxs = 0
        self.rxc = 0
        self.rxbit = 0
        self.rxv = 0
        self.cyc = 0
        self.btn = 0
        self.rstn = 1
        self.cache = {}
        self.armed = False
        self.record = False
        self.trace = []
        self.since_reset = 0
        self.since_btn = 10 ** 9
        self.roll_change = 0
        self.last_roll = 0
        self.seg_by_roll = {}
        self.lit_checked = 0

    # ---------------------------------------------------------------- clocking
    def _set(self, name, v):
        if self.cache.get(name) != v:
            getattr(self.dut, name).value = v
            self.cache[name] = v

    async def tick(self, n=1):
        for _ in range(n):
            lvl = self.txq.popleft() if self.txq else 1
            self._set("UART_TXD_IN", lvl)
            self._set("BTNC", self.btn)
            self._set("CPU_RESETN", self.rstn)
            await RisingEdge(self.dut.CLK100MHZ)
            self.cyc += 1
            out = self.m.step({"BTNC": self.btn, "CPU_RESETN": self.rstn, "UART_TXD_IN": lvl})
            self._observe(out)

    def _rx(self, rxd):
        if self.rxs == 0:
            if rxd == 0:
                self.rxs = 1
                self.rxc = CPB // 2
        elif self.rxs == 1:
            self.rxc -= 1
            if self.rxc <= 0:
                if rxd != 0:
                    self.rxs = 0
                else:
                    self.rxs = 2
                    self.rxc = CPB
                    self.rxbit = 0
                    self.rxv = 0
        else:
            self.rxc -= 1
            if self.rxc <= 0:
                self.rxc = CPB
                if self.rxbit < 8:
                    self.rxv |= rxd << self.rxbit
                    self.rxbit += 1
                else:
                    if rxd == 1:
                        self.rx.append(self.rxv)
                    self.rxs = 0

    def _observe(self, out):
        d = self.dut
        an = geti(d.AN)
        rxd = geti(d.UART_RXD_OUT)
        self._rx(1 if rxd < 0 else rxd)
        self.since_reset = 0 if not self.rstn else self.since_reset + 1
        self.since_btn = 0 if self.btn else self.since_btn + 1
        roll = self.m.read_reg(3)
        if roll != self.last_roll or not self.rstn:
            self.roll_change = self.cyc
            self.last_roll = roll
        if (out["AN"] & 1) == 0:
            self.seg_by_roll[roll] = tuple(out[n] for n in SEGN)
        if not self.armed:
            return
        assert an >= 0, "AN is unknown"
        assert (an >> 1) == 0x7F, f"AN[7:1] not all high: AN={an:#04x}"
        assert geti(d.DP) == 1, "DP not off"
        low = (an & 1) == 0
        seg = tuple(geti(getattr(d, n)) for n in SEGN) if low else None
        if self.record:
            self.trace.append((an, seg))
        if self.since_reset > 4:
            if roll == 0 and self.since_btn > DEB + 8:
                assert an == 0xFF, f"digit 0 lit before the first roll: AN={an:#04x}"
            if low and roll != 0 and self.cyc - self.roll_change > PERIOD + 8 \
                    and roll in self.seg_by_roll:
                assert seg == self.seg_by_roll[roll], \
                    f"segments {seg} for roll {roll}, model {self.seg_by_roll[roll]}"
                self.lit_checked += 1

    # ---------------------------------------------------------------- shell
    async def txn(self, cmd, addr, data=0):
        body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
        chk = 0
        for x in body:
            chk ^= x
        frame = bytes([0xA5]) + body + bytes([chk])
        self.rx = []
        for byte in frame:
            bits = [0] + [(byte >> i) & 1 for i in range(8)] + [1]
            for bit in bits:
                self.txq.extend([bit] * CPB)
        while self.txq:
            await self.tick(1)
        t = 0
        while len(self.rx) < 7 and t < 6000:
            await self.tick(1)
            t += 1
        assert len(self.rx) == 7, f"response of {len(self.rx)} bytes"
        await self.tick(3)
        r = self.rx
        assert r[0] == 0x5A, f"bad response sync {r[0]:#x}"
        x = 0
        for v in r[1:6]:
            x ^= v
        assert x == r[6], "bad response checksum"
        return r[1], int.from_bytes(bytes(r[2:6]), "little")

    async def rd(self, off):
        st, v = await self.txn(1, WIN + off)
        assert st == 0, f"read of window {off:#x} status {st}"
        return v

    async def rd_shell(self, addr):
        st, v = await self.txn(1, addr)
        assert st == 0
        return v

    async def wr(self, off, val):
        st, _ = await self.txn(2, WIN + off, val)
        assert st == 0, f"write of window {off:#x} status {st}"
        self.m.write_reg(off, val)

    async def check_regs(self, offs=range(7)):
        for off in offs:
            v = await self.rd(off)
            exp = self.m.read_reg(off)
            assert v == exp, f"reg {off}: DUT {v:#x} model {exp:#x}"
            if off == 0:
                assert v != 0, "state is 0"

    # ---------------------------------------------------------------- stimulus
    async def press(self, hold=None, rel=None):
        hold = DEB + 2 if hold is None else hold
        rel = DEB + 8 if rel is None else rel
        self.btn = 1
        await self.tick(hold)
        self.btn = 0
        await self.tick(rel)

    async def reset(self, n=5):
        self.rstn = 0
        await self.tick(n)
        self.rstn = 1
        await self.tick(10)

    async def fast_press(self, hold, rel):
        d = self.dut
        clk = d.CLK100MHZ
        m = self.m
        d.BTNC.value = 1
        for _ in range(hold):
            await RisingEdge(clk)
            m.step({"BTNC": 1})
        d.BTNC.value = 0
        for _ in range(rel):
            await RisingEdge(clk)
            m.step({"BTNC": 0})


async def start(dut):
    b = Bench(dut)
    try:
        clk = Clock(dut.CLK100MHZ, 10, unit="ns")
    except TypeError:
        clk = Clock(dut.CLK100MHZ, 10, units="ns")
    cocotb.start_soon(clk.start())
    b.rstn = 0
    await b.tick(6)
    b.armed = True
    b.rstn = 1
    await b.tick(10)
    return b


# ===================================================================== tests

# req: REQ-15, REQ-15b
@cocotb.test()
async def test_top_interface(dut):
    b = await start(dut)
    name = getattr(dut, "_name", None)
    if name:
        assert str(name) == "t1_lfsr_dice_top", name
    for p in ["CLK100MHZ", "CPU_RESETN", "BTNC", "UART_TXD_IN", "UART_RXD_OUT", "AN",
              "CA", "CB", "CC", "CD", "CE", "CF", "CG", "DP"]:
        assert hasattr(dut, p), f"port {p} missing"
    for p, v in PARAMS.items():
        h = getattr(dut, p, None)
        if h is None:
            continue
        try:
            got = int(h.value)
        except Exception:
            continue
        assert got == v, f"parameter {p} = {got}"
    await b.tick(5)


# req: REQ-05, REQ-11, REQ-11b, REQ-11d, REQ-11e, REQ-11c, REQ-12, REQ-12b, REQ-12c, REQ-12d, REQ-04b
@cocotb.test()
async def test_reset_defaults(dut):
    b = await start(dut)
    exp = {0: 0xACE1, 1: 0xACE1, 2: 0xB400, 3: 0, 4: 0, 5: 0, 6: 0}
    for off, e in exp.items():
        v = await b.rd(off)
        assert v == e, f"reset value of {off}: {v:#x} != {e:#x}"
    b.record = True
    b.trace = []
    await b.tick(2 * PERIOD)
    assert all(a == 0xFF for a, _ in b.trace), "digit 0 not dark after reset"
    b.record = False


# req: REQ-14
@cocotb.test()
async def test_design_id(dut):
    b = await start(dut)
    v = await b.rd_shell(0)
    assert v == DESIGN_ID, f"DESIGN_ID {v:#x}"
    ver = await b.rd_shell(1)
    assert ver == 0x00010001


# req: REQ-11, REQ-11b, REQ-11d, REQ-11e, REQ-11c, REQ-05
@cocotb.test()
async def test_reset_midrun(dut):
    b = await start(dut)
    await b.wr(1, 0x1234)
    await b.wr(2, 0x00FF)
    for _ in range(3):
        await b.press()
    await b.tick(20)
    await b.check_regs()
    assert await b.rd(6) == 3
    await b.reset(5)
    exp = {0: 0xACE1, 1: 0xACE1, 2: 0xB400, 3: 0, 4: 0, 5: 0, 6: 0}
    for off, e in exp.items():
        v = await b.rd(off)
        assert v == e, f"after reset reg {off}: {v:#x} != {e:#x}"
    b.record = True
    b.trace = []
    await b.tick(2 * PERIOD)
    b.record = False
    assert all(a == 0xFF for a, _ in b.trace)
    # reset aborts a running burst
    await b.wr(5, 30000)
    await b.reset(5)
    assert await b.rd(5) == 0
    assert await b.rd(0) == 0xACE1
    await b.tick(200)
    assert await b.rd(0) == 0xACE1


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-09, REQ-10, REQ-05
@cocotb.test()
async def test_single_press(dut):
    b = await start(dut)
    s0 = await b.rd(0)
    assert s0 == 0xACE1
    await b.press()
    await b.tick(40)
    s1 = await b.rd(0)
    assert s1 == galois(0xACE1, 0xB400), f"state {s1:#x}"
    roll = await b.rd(3)
    assert roll == s1 % 6 + 1 and 1 <= roll <= 6
    assert await b.rd(4) == roll
    assert await b.rd(6) == 1
    await b.check_regs()


# req: REQ-02, REQ-17, REQ-10
# reading: "stable for DEBOUNCE_CYCLES" is tested with clear margins only (runs of DEB-1 must
# not roll, DEB+2 must roll); the exact off-by-one of the boundary is not asserted.
@cocotb.test()
async def test_debounce(dut):
    b = await start(dut)
    # one short pulse
    await b.press(hold=DEB - 2, rel=DEB + 8)
    # repeated pulses interrupted before DEB clocks: counter must restart
    for _ in range(6):
        b.btn = 1
        await b.tick(DEB - 1)
        b.btn = 0
        await b.tick(1)
    await b.tick(DEB + 10)
    assert await b.rd(6) == 0, "a bouncing press rolled"
    assert await b.rd(3) == 0
    # a long hold gives one roll only
    await b.press(hold=5 * DEB + 7)
    assert await b.rd(6) == 1
    s1 = await b.rd(0)
    assert s1 == galois(0xACE1, 0xB400)
    # new press, then a release shorter than the debounce time and press again: one roll only
    b.btn = 1
    await b.tick(DEB + 2)
    b.btn = 0
    await b.tick(DEB - 1)
    b.btn = 1
    await b.tick(DEB + 2)
    b.btn = 0
    await b.tick(DEB + 10)
    assert await b.rd(6) == 2, "release shorter than debounce gave a second roll"
    # a clean press
    await b.press()
    assert await b.rd(6) == 3
    # one clock low while held: no new roll
    b.btn = 1
    await b.tick(DEB + 2)
    b.btn = 0
    await b.tick(1)
    b.btn = 1
    await b.tick(DEB + 2)
    b.btn = 0
    await b.tick(DEB + 10)
    assert await b.rd(6) == 4
    await b.check_regs()


# req: REQ-09, REQ-10, REQ-03, REQ-12c, REQ-12d, REQ-12b
@cocotb.test()
async def test_history_shift(dut):
    b = await start(dut)
    s = 0xACE1
    rolls = []
    for i in range(6):
        await b.press()
        await b.tick(10)
        s = galois(s, 0xB400)
        rolls.append(s % 6 + 1)
        h = await b.rd(4)
        exp = 0
        for k, r in enumerate(reversed(rolls[-4:])):
            exp |= r << (4 * k)
        assert h == exp, f"history {h:#x} != {exp:#x} after {i + 1} rolls"
        assert await b.rd(3) == rolls[-1]
        assert await b.rd(6) == i + 1
        assert await b.rd(0) == s
    await b.check_regs()


# req: REQ-03, REQ-09, REQ-10
@cocotb.test()
async def test_all_roll_values(dut):
    b = await start(dut)
    s = 0xACE1
    seen = set()
    rolls = []
    n = 0
    while len(seen) < 6 and n < 80:
        await b.press()
        n += 1
        s = galois(s, 0xB400)
        r = s % 6 + 1
        rolls.append(r)
        seen.add(r)
        if n % 4 == 0:
            h = await b.rd(4)
            exp = 0
            for k, x in enumerate(reversed(rolls[-4:])):
                exp |= x << (4 * k)
            assert h == exp
    assert seen == {1, 2, 3, 4, 5, 6}, f"rolls seen {seen}"
    await b.tick(10)
    assert await b.rd(3) == rolls[-1]
    assert await b.rd(6) == n
    await b.check_regs()


# req: REQ-04, REQ-04b, REQ-11c, REQ-16
# timing.latency.roll_to_display
@cocotb.test()
async def test_display_timing(dut):
    b = await start(dut)
    b.record = True
    b.trace = []
    await b.tick(2 * PERIOD)
    assert all(a == 0xFF for a, _ in b.trace), "digit 0 lit before first roll"
    b.trace = []
    b.btn = 1
    first = None
    for i in range(DEB + PERIOD + 12):
        await b.tick(1)
        if first is None and (b.trace[-1][0] & 1) == 0:
            first = i
    b.btn = 0
    assert first is not None, "new roll not displayed within one refresh cycle"
    await b.tick(4 * PERIOD)
    lows = [1 if (a & 1) == 0 else 0 for a, _ in b.trace]
    runs = []
    i = 0
    while i < len(lows):
        if lows[i]:
            j = i
            while j < len(lows) and lows[j]:
                j += 1
            runs.append((i, j - i, i > 0 and j < len(lows)))
            i = j
        else:
            i += 1
    full = [r for r in runs[1:] if r[2]]
    assert len(full) >= 2, runs
    for st, ln, _ in full:
        assert ln == SLOT, f"digit lit {ln} clocks, expected {SLOT}"
    for r0, r1 in zip(full, full[1:]):
        assert r1[0] - r0[0] == PERIOD, f"digit period {r1[0] - r0[0]}"
    b.record = False
    # all six faces, segments compared with the model by the monitor
    n0 = b.lit_checked
    for _ in range(8):
        await b.press()
        await b.tick(2 * PERIOD + 20)
    assert b.lit_checked - n0 >= 8, "segments were not compared"
    assert len(set(b.seg_by_roll.values())) == len(b.seg_by_roll)


# req: REQ-06, REQ-08b, REQ-05b, REQ-13, REQ-13a, REQ-01, REQ-08
@cocotb.test()
async def test_seed_taps_write(dut):
    b = await start(dut)
    await b.wr(1, 0x1234)
    await b.tick(5)
    assert await b.rd(0) == 0x1234
    assert await b.rd(1) == 0x1234
    await b.wr(1, 0xFFFF00AB)  # upper bits ignored
    assert await b.rd(0) == 0xAB
    assert await b.rd(1) == 0xAB
    await b.wr(1, 0)  # zero loads 1
    assert await b.rd(0) == 1
    await b.check_regs([1, 2])
    await b.wr(2, 0xDEAD0F01)
    assert await b.rd(2) == 0x0F01
    await b.wr(1, 0x8001)
    await b.press()
    await b.tick(20)
    s = galois(0x8001, 0x0F01)
    assert await b.rd(0) == s
    assert await b.rd(3) == s % 6 + 1
    await b.wr(2, 0xB400)
    await b.wr(1, 0xFFFF)
    await b.wr(5, 1)
    await b.tick(10)
    assert await b.rd(0) == galois(0xFFFF, 0xB400)
    await b.check_regs()


# req: REQ-08, REQ-08b, REQ-08c, REQ-01
@cocotb.test()
async def test_zero_state_guard(dut):
    b = await start(dut)
    await b.wr(2, 1)
    await b.wr(1, 3)  # (3>>1)^1 = 0 -> must become 1
    await b.wr(5, 1)
    await b.tick(10)
    assert await b.rd(0) == 1
    await b.wr(2, 0)
    await b.wr(1, 2)
    await b.wr(5, 1)
    await b.tick(10)
    assert await b.rd(0) == 1
    await b.wr(5, 1)  # 1>>1 = 0 with taps 0 -> 1
    await b.tick(10)
    assert await b.rd(0) == 1
    await b.press()
    await b.tick(10)
    assert await b.rd(0) == 1
    assert await b.rd(3) == 2
    await b.wr(1, 0x0000)
    assert await b.rd(0) == 1
    await b.wr(2, 0xB400)
    await b.wr(1, 0)
    await b.press()
    await b.tick(10)
    assert await b.rd(0) == galois(1, 0xB400)
    await b.check_regs()


# req: REQ-07, REQ-13d, REQ-08
@cocotb.test()
async def test_step_burst(dut):
    b = await start(dut)
    await b.wr(1, 0x1111)
    await b.wr(5, 0xABCD0000 | 100)  # upper bits ignored
    await b.tick(150)
    s = advance(0x1111, 0xB400, 100)
    assert await b.rd(0) == s
    assert await b.rd(5) == 0
    assert await b.rd(3) == 0 and await b.rd(4) == 0 and await b.rd(6) == 0
    await b.wr(5, 0)
    await b.tick(10)
    assert await b.rd(0) == s
    await b.wr(5, 1)
    await b.tick(10)
    s = galois(s, 0xB400)
    assert await b.rd(0) == s
    await b.check_regs()
    # a roll after bursts uses the current state
    await b.press()
    await b.tick(10)
    s = galois(s, 0xB400)
    assert await b.rd(0) == s
    assert await b.rd(3) == s % 6 + 1
    assert await b.rd(6) == 1


# req: REQ-07, REQ-13d
# timing.latency.step: one step per clock
@cocotb.test()
async def test_step_latency_and_max(dut):
    b = await start(dut)
    await b.wr(5, 60000)
    t1 = b.cyc
    v1 = await b.rd(5)
    t2 = b.cyc
    v2 = await b.rd(5)
    assert 0 < v2 < v1 < 60000
    dt = t2 - t1
    assert abs((v1 - v2) - dt) <= 8, f"{v1 - v2} steps in {dt} clocks"
    await b.wr(1, 0xACE1)  # ends the burst
    assert await b.rd(5) == 0
    await b.tick(50)
    assert await b.rd(0) == 0xACE1
    # N = 65535, the largest burst
    await b.wr(5, 0xFFFF)
    await b.tick(65535 + 60)
    s = advance(0xACE1, 0xB400, 65535)
    assert await b.rd(0) == s
    assert await b.rd(5) == 0
    assert await b.rd(6) == 0 and await b.rd(3) == 0


# req: REQ-13b, REQ-07
# reading: a STEP write replaces the steps left (the burst after it is exactly N); the number of
# steps already taken before the second write depends on the link timing, so it is bounded.
@cocotb.test()
async def test_step_replace(dut):
    b = await start(dut)
    seed = 0x0BAD
    await b.wr(1, seed)
    c0 = b.cyc
    await b.wr(5, 30000)
    await b.wr(5, 5)
    elapsed = b.cyc - c0
    await b.tick(60)
    assert await b.rd(5) == 0
    s = await b.rd(0)
    table = {}
    x = seed
    for k in range(elapsed + 20):
        table.setdefault(x, k)
        x = galois(x, 0xB400)
    assert s in table, f"state {s:#x} is not within {elapsed} steps of the seed (burst added?)"
    idx = table[s]
    assert 5 <= idx <= 5 + elapsed, f"{idx} steps taken"
    assert await b.rd(6) == 0 and await b.rd(3) == 0
    # replace with zero stops the burst
    await b.wr(5, 30000)
    await b.wr(5, 0)
    await b.tick(40)
    s1 = await b.rd(0)
    await b.tick(200)
    assert await b.rd(0) == s1, "burst continued after STEP=0"
    assert await b.rd(5) == 0


# req: REQ-06, REQ-13, REQ-13b
# behaviour.steps[2]: a SEED write ends any burst
@cocotb.test()
async def test_seed_ends_burst(dut):
    b = await start(dut)
    await b.wr(5, 30000)
    await b.wr(1, 0x1234)
    await b.tick(20)
    assert await b.rd(0) == 0x1234
    assert await b.rd(5) == 0
    await b.tick(300)
    assert await b.rd(0) == 0x1234
    await b.check_regs()


# req: REQ-13c, REQ-02, REQ-10, REQ-07
@cocotb.test()
async def test_press_during_burst(dut):
    b = await start(dut)
    await b.wr(1, 0x2222)
    await b.wr(5, 20000)
    await b.press()
    await b.press(hold=3 * DEB)
    await b.tick(20000 + 100)
    assert await b.rd(5) == 0
    assert await b.rd(6) == 0, "press during burst rolled"
    assert await b.rd(3) == 0 and await b.rd(4) == 0
    s = advance(0x2222, 0xB400, 20000)
    assert await b.rd(0) == s, "press during burst stepped"
    await b.press()
    await b.tick(10)
    assert await b.rd(6) == 1
    assert await b.rd(0) == galois(s, 0xB400)
    await b.check_regs()


# req: REQ-12, REQ-13, REQ-13a, REQ-13d
# registers.unmapped and RO writes
@cocotb.test()
async def test_unmapped_and_ro_writes(dut):
    b = await start(dut)
    await b.press()
    await b.tick(10)
    ref = [await b.rd(o) for o in range(7)]
    for off, val in [(0, 0x1234), (3, 5), (4, 0xFFFF), (6, 0x77), (7, 1), (8, 0xFFFFFFFF),
                     (0x10, 0xFFFF), (0x7F, 3)]:
        await b.wr(off, val)
    await b.tick(20)
    for o in range(7):
        assert await b.rd(o) == ref[o], f"register {o} changed by an ignored write"
    for off in (7, 8, 0x10, 0x40, 0x7F):
        assert await b.rd(off) == 0, f"offset {off:#x} not 0"
    await b.check_regs()


# req: REQ-01, REQ-02, REQ-03, REQ-05b, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-13c
@cocotb.test()
async def test_random_traffic(dut):
    b = await start(dut)
    rng = random.Random(getattr(cocotb, "RANDOM_SEED", 1))
    for _ in range(45):
        op = rng.choice(["press", "press", "press", "glitch", "seed", "taps", "step", "read",
                         "read", "reset"] if rng.random() < 0.95 else ["reset"])
        if op == "press":
            await b.press(hold=rng.randint(DEB + 2, 3 * DEB + 3), rel=rng.randint(DEB + 8, 30))
        elif op == "glitch":
            for _ in range(rng.randint(1, 4)):
                b.btn = 1
                await b.tick(rng.randint(1, DEB - 1))
                b.btn = 0
                await b.tick(rng.randint(1, 3))
            await b.tick(DEB + 8)
        elif op == "seed":
            await b.wr(1, rng.choice([0, 1, 0xFFFF, rng.getrandbits(16), rng.getrandbits(32)]))
            await b.tick(5)
        elif op == "taps":
            await b.wr(2, rng.choice([0, 0xB400, 1, 0x8000, rng.getrandbits(16)]))
        elif op == "step":
            n = rng.choice([0, 1, 2, rng.randint(3, 60)])
            await b.wr(5, n)
            await b.tick(n + 10)
        elif op == "read":
            off = rng.randint(0, 6)
            v = await b.rd(off)
            assert v == b.m.read_reg(off), f"reg {off}: {v:#x} vs model {b.m.read_reg(off):#x}"
            if off == 0:
                assert v != 0
        else:
            await b.reset(rng.randint(2, 6))
    await b.tick(30)
    await b.check_regs()


# req: REQ-10, REQ-10b, REQ-10c, REQ-09
@cocotb.test()
async def test_rolls_wrap(dut):
    b = await start(dut)
    hold, rel = DEB + 2, DEB + 3
    for _ in range(65535):
        await b.fast_press(hold, rel)
    b.btn = 0
    b.since_btn = 0
    b.cache["BTNC"] = 0
    await b.tick(20)
    assert await b.rd(6) == 65535, "ROLLS is not 16 bits wide"
    assert b.m.read_reg(6) == 65535
    await b.fast_press(hold, rel)
    b.cache["BTNC"] = 0
    await b.tick(20)
    assert await b.rd(6) == 0, "ROLLS did not wrap"
    await b.fast_press(hold, rel)
    await b.fast_press(hold, rel)
    b.cache["BTNC"] = 0
    await b.tick(20)
    assert await b.rd(6) == 2
    assert await b.rd(4) == b.m.read_reg(4)
    await b.check_regs()
