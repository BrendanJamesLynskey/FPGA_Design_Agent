"""cocotb bench for t1_lfsr_dice: RTL against model.py through the real UART test shell.

Small timing parameters (same values in the pytest entry): CLKS_PER_BIT=8, TIMEOUT_CYCLES=1000,
DEBOUNCE_CYCLES=2, REFRESH_BITS=4.

The model is stepped in lock step with the clock (button and reset). UART writes reach the model when the
response has been received, so model and RTL are compared only after the design is quiet (settle()).
"""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

CPB = 8
D = 2
R = 4
P = 8 << R          # digit-scan period in clocks
LIT = 1 << R        # clocks digit 0 is lit per scan
MP = dict(CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=1000, DEBOUNCE_CYCLES=D, REFRESH_BITS=R)
SEG = {1: 0x06, 2: 0x5B, 3: 0x4F, 4: 0x66, 5: 0x6D, 6: 0x7D}   # bit0 = a ... bit6 = g, 1 = lit
SEGSET = set(SEG.values())
MASK = {0: 0xFFFF, 1: 0xFFFF, 2: 0xFFFF, 3: 7, 4: 0xFFFF, 5: 0xFFFF, 6: 0xFFFF}
RESET_VALUES = {0: 0xACE1, 1: 0xACE1, 2: 0xB400, 3: 0, 4: 0, 5: 0, 6: 0}
DESIGN_ID = int.from_bytes(b"DICE", "big")


def adv(s, n, taps=0xB400):
    """State after n LFSR steps, computed with a fresh model (independent of the lock-step one)."""
    m = Model(**MP)
    m.write_reg(2, taps)
    m.write_reg(1, s)
    m.write_reg(5, n)
    for _ in range(n):
        m.step({"CPU_RESETN": 1, "BTNC": 0})
    return m.read_reg(0)


def roll_of(s):
    return (s % 6) + 1


def seed_for_roll(target, start=0x100, avoid=None):
    for s in range(start, start + 20000):
        r = roll_of(adv(s, 1))
        if r == target if avoid is None else r != avoid:
            return s
    raise AssertionError("no seed")


def rnd16(rng):
    return [0, 1, 0xFFFF, rng.randrange(0x10000)][rng.randrange(4)]


class Tb:
    def __init__(self, dut):
        self.dut = dut
        self.clk = dut.CLK100MHZ
        self.m = Model(**MP)
        self.n = 0
        self.btn = 0
        self.rstn = 0
        self.sched = {}
        self.armed = False
        self.strict = True
        self.trace = None
        self.last_btn_n = -10 ** 9
        self.last_roll_n = -10 ** 9
        self.rst_run = 0
        self.an = 0xFF
        self.code = 0
        self.req_start = 0

    @classmethod
    async def start(cls, dut):
        tb = cls(dut)
        dut.BTNC.value = 0
        dut.UART_TXD_IN.value = 1
        dut.CPU_RESETN.value = 0
        cocotb.start_soon(Clock(dut.CLK100MHZ, 10, "ns").start())
        await tb.do_reset()
        return tb

    # ---- inputs ----
    def set_btn(self, v):
        self.btn = v
        self.dut.BTNC.value = v

    def set_rstn(self, v):
        self.rstn = v
        self.dut.CPU_RESETN.value = v

    def set_txd(self, v):
        self.dut.UART_TXD_IN.value = v

    async def do_reset(self, cycles=4):
        self.set_btn(0)
        self.set_txd(1)
        self.set_rstn(0)
        await self.tick(cycles)
        self.set_rstn(1)
        await self.tick(6)
        self.armed = True
        self.last_btn_n = -10 ** 9

    # ---- clock ----
    async def tick(self, n=1):
        for _ in range(n):
            await RisingEdge(self.clk)
            await Timer(1, "ns")
            self.n += 1
            if self.btn:
                self.last_btn_n = self.n
            m = self.m
            old = m.roll
            m.step({"BTNC": self.btn, "CPU_RESETN": self.rstn})
            if m.roll != old:
                self.last_roll_n = self.n
            self.rst_run = self.rst_run + 1 if not self.rstn else 0
            self.sample()
            if self.n in self.sched:
                self.set_btn(self.sched.pop(self.n))

    def sample(self):
        d = self.dut
        try:
            an = int(d.AN.value)
            dp = int(d.DP.value)
            code = 0
            for i, nm in enumerate(("CA", "CB", "CC", "CD", "CE", "CF", "CG")):
                if int(getattr(d, nm).value) == 0:
                    code |= 1 << i
        except ValueError:
            # outputs are unresolved (X) until the first reset edge; tolerated only before the bench is armed
            if self.armed:
                raise
            return
        self.an, self.code = an, code
        if self.trace is not None:
            self.trace.append((self.n, an, code))
        if not self.armed:
            return
        assert (an >> 1) == 0x7F, f"AN[7:1] not all high: AN={an:#04x} at tick {self.n}"
        assert dp == 1, f"DP not off at tick {self.n}"
        if self.rst_run >= 3:
            assert an == 0xFF, f"display not dark in reset, AN={an:#04x} tick {self.n}"
        if not (an & 1):
            assert code in SEGSET, f"digit 0 lit with segment code {code:#04x} at tick {self.n}"
            if self.strict:
                m = self.m
                settled = self.n - self.last_roll_n > 6
                assert m.roll != 0 or not settled or self.n - self.last_btn_n <= D + 8, \
                    f"digit 0 lit while ROLL = 0 at tick {self.n}"
                if m.roll != 0 and settled:
                    assert code == SEG[m.roll], f"digit shows {code:#04x}, expected roll {m.roll} at tick {self.n}"

    async def settle(self, extra=4):
        guard = 0
        while self.m.left > 0 or self.m.pulse or self.btn or self.n - self.last_btn_n < D + 10:
            await self.tick()
            guard += 1
            assert guard < 30000, "model never settled"
        await self.tick(extra)

    # ---- UART host ----
    async def send_byte(self, b):
        for v in [0] + [(b >> i) & 1 for i in range(8)] + [1]:
            self.set_txd(v)
            await self.tick(CPB)

    async def recv_byte(self, timeout):
        t = 0
        while int(self.dut.UART_RXD_OUT.value) != 0:
            await self.tick()
            t += 1
            assert t <= timeout, "no UART response"
        s = [0]
        for _ in range(10 * CPB - 1):
            await self.tick()
            s.append(int(self.dut.UART_RXD_OUT.value))
        for i in range(10):
            chunk = s[i * CPB:(i + 1) * CPB]
            assert len(set(chunk)) == 1, f"UART bit {i} is not CLKS_PER_BIT={CPB} clocks wide: {chunk}"
        assert s[0] == 0, "start bit"
        assert s[9 * CPB] == 1, "stop bit"
        return sum(s[(i + 1) * CPB] << i for i in range(8))

    async def transact(self, cmd, addr, data=0):
        body = bytes([cmd, addr]) + data.to_bytes(4, "little")
        chk = 0
        for b in body:
            chk ^= b
        req = bytes([0xA5]) + body + bytes([chk])
        self.req_start = self.n
        for b in req:
            await self.send_byte(b)
        frame = []
        for i in range(7):
            frame.append(await self.recv_byte(4000 if i == 0 else 20 * CPB))
        await self.tick(2)
        assert frame[0] == 0x5A, f"response sync {frame[0]:#04x}"
        c = 0
        for b in frame[1:6]:
            c ^= b
        assert c == frame[6], "response checksum"
        return frame[1], int.from_bytes(bytes(frame[2:6]), "little")

    async def read(self, off):
        st, v = await self.transact(0x01, 0x80 + off)
        assert st == 0, f"read window {off:#x} status {st}"
        if off in MASK:
            assert v & ~MASK[off] == 0, f"reg {off} upper bits set: {v:#010x}"
        else:
            assert v == 0, f"unmapped offset {off:#x} reads {v:#x}"
        return v

    async def write(self, off, val):
        st, _ = await self.transact(0x02, 0x80 + off, val)
        assert st == 0, f"write window {off:#x} status {st}"
        self.m.write_reg(off, val)

    async def check_regs(self, offs=range(7)):
        await self.settle()
        for off in offs:
            v = await self.read(off)
            e = self.m.read_reg(off)
            assert v == e, f"reg {off}: RTL {v:#x} model {e:#x}"

    async def press(self, hold, gap=3):
        self.set_btn(1)
        await self.tick(hold)
        self.set_btn(0)
        await self.tick(gap)


# ---------------------------------------------------------------------------------------------------------

# req: REQ-09, REQ-19, REQ-20, REQ-21, REQ-35
@cocotb.test()
async def test_reset_values(dut):
    tb = await Tb.start(dut)
    await tb.tick(2 * P)
    for off, exp in RESET_VALUES.items():
        v = await tb.read(off)
        assert v == exp, f"reset value of reg {off}: {v:#x} != {exp:#x}"
        assert v == tb.m.read_reg(off)


# structural: the bench drives and reads every top port by its spec name, so the port list is checked by use
# req: REQ-26, REQ-27, REQ-28, REQ-29, REQ-30, REQ-38
@cocotb.test()
async def test_top_interface_structural(dut):
    for nm in ("CLK100MHZ", "CPU_RESETN", "BTNC", "CA", "CB", "CC", "CD", "CE", "CF", "CG", "DP", "AN",
               "UART_TXD_IN", "UART_RXD_OUT"):
        assert hasattr(dut, nm), f"top has no port {nm}"
    tb = await Tb.start(dut)
    await tb.tick(5)


# req: REQ-24, REQ-25
@cocotb.test()
async def test_design_id_and_baud(dut):
    tb = await Tb.start(dut)
    v = await tb.transact(0x01, 0x00)     # shell DESIGN_ID; bit widths are checked in recv_byte
    assert v == (0, DESIGN_ID), f"design id {v[1]:#010x}, expected 'DICE'"
    # a request with a bad checksum is answered (framing of both directions is 8N1 at CLKS_PER_BIT)
    for b in (0xA5, 0x01, 0x00, 0, 0, 0, 0, 0x55):
        await tb.send_byte(b)
    frame = [await tb.recv_byte(4000) for _ in range(7)]
    assert frame[0] == 0x5A and frame[1] == 0x01, f"bad-checksum answer {frame}"


# req: REQ-21, REQ-10, REQ-34, REQ-31
@cocotb.test()
async def test_regs_rw_and_ro(dut):
    tb = await Tb.start(dut)
    await tb.check_regs()
    for off in (0, 3, 4, 6):              # RO registers: writes ignored
        await tb.write(off, 0xFFFF)
    await tb.check_regs()
    await tb.write(1, 0x12345678)          # SEED, upper bits dropped
    assert await tb.read(1) == 0x5678
    assert await tb.read(0) == 0x5678
    await tb.write(2, 0xFFFF1234)
    assert await tb.read(2) == 0x1234
    await tb.write(5, 0)
    assert await tb.read(5) == 0
    await tb.check_regs()


# req: REQ-22, REQ-33
@cocotb.test()
async def test_unmapped_offsets(dut):
    tb = await Tb.start(dut)
    rng = random.Random(7)
    offs = (7, 8, 0x0F, 0x10, 0x3F, 0x40, 0x7E, 0x7F)
    for off in offs:
        assert await tb.read(off) == 0
    for off in offs:
        await tb.write(off, rng.randrange(1, 1 << 32))
    for off in offs:
        assert await tb.read(off) == 0
    await tb.check_regs()


# req: REQ-01, REQ-31, REQ-11, REQ-12
@cocotb.test()
async def test_lfsr_steps_and_taps(dut):
    tb = await Tb.start(dut)
    await tb.write(5, 1)                    # one step from the reset state with the reset taps
    await tb.settle()
    assert await tb.read(0) == 0xE270       # (0xACE1 >> 1) ^ 0xB400
    cases = [(0xB400, 0xACE1, 40), (0xFFFF, 0x8001, 5), (0x0001, 0x0003, 9), (0x1234, 0x4321, 17),
             (0xB400, 0x0001, 3), (0xB400, 0xFFFF, 64), (0x0000, 0x1234, 4)]
    for taps, seed, n in cases:
        await tb.write(2, taps)
        await tb.write(1, seed)
        await tb.write(5, n)
        await tb.settle()
        s = await tb.read(0)
        assert s == adv(seed, n, taps), f"taps {taps:#x} seed {seed:#x} n {n}: {s:#x}"
        assert s != 0
        assert s == tb.m.read_reg(0)
        assert await tb.read(5) == 0
    await tb.check_regs()


# req: REQ-12, REQ-13, REQ-14
@cocotb.test()
async def test_zero_guard(dut):
    tb = await Tb.start(dut)
    # S = (taps << 1) | 1 would step to 0
    await tb.write(2, 0x1234)
    await tb.write(1, 0x2469)
    await tb.write(5, 1)
    await tb.settle()
    assert await tb.read(0) == 1
    await tb.write(2, 0)
    await tb.write(1, 1)
    await tb.write(5, 1)
    await tb.settle()
    assert await tb.read(0) == 1
    await tb.write(1, 0x8000)
    await tb.write(5, 40)                   # walks down to 1, then the guard keeps it at 1
    await tb.settle()
    assert await tb.read(0) == 1
    await tb.write(2, 0xB400)
    await tb.write(1, 0)                    # SEED 0 loads 1
    assert await tb.read(0) == 1
    assert await tb.read(1) == 0
    await tb.write(5, 1)
    await tb.settle()
    assert await tb.read(0) == 0xB400
    await tb.check_regs()


# req: REQ-02, REQ-04, REQ-15, REQ-16, REQ-10
@cocotb.test()
async def test_roll_button(dut):
    tb = await Tb.start(dut)
    await tb.tick(10)
    hist = 0
    for i in range(8):
        hold = [D, D + 1, 5 * D, 40][i % 4]     # 40 = held button: one roll only
        s0 = await tb.read(0)
        await tb.press(hold)
        await tb.settle()
        s = await tb.read(0)
        roll = await tb.read(3)
        h = await tb.read(4)
        rolls = await tb.read(6)
        assert s == adv(s0, 1), "one press = one LFSR step"
        assert 1 <= roll <= 6 and roll == roll_of(s), f"roll {roll} state {s:#x}"
        hist = ((hist << 4) | roll) & 0xFFFF
        assert h == hist, f"history {h:#x} expected {hist:#x}"
        assert rolls == i + 1
    await tb.check_regs()


# req: REQ-03, REQ-02
@cocotb.test()
async def test_short_press_no_roll(dut):
    tb = await Tb.start(dut)
    await tb.tick(10)
    short = max(1, D - 1)
    for _ in range(3):
        await tb.press(short, gap=4)
    for _ in range(8):                       # bounce: short high, one low, short high ...
        tb.set_btn(1)
        await tb.tick(short)
        tb.set_btn(0)
        await tb.tick(1)
    await tb.tick(30)
    await tb.settle()
    assert await tb.read(6) == 0
    assert await tb.read(3) == 0
    assert await tb.read(4) == 0
    assert await tb.read(0) == 0xACE1
    # reading of the boundary: a level of exactly DEBOUNCE_CYCLES clocks is a debounced press (model's reading)
    await tb.press(D)
    await tb.settle()
    assert await tb.read(6) == 1
    assert await tb.read(0) == adv(0xACE1, 1)


# req: REQ-10, REQ-17, REQ-11, REQ-15, REQ-16
@cocotb.test()
async def test_seed_and_steps_keep_history(dut):
    tb = await Tb.start(dut)
    for _ in range(3):
        await tb.press(D + 2)
        await tb.settle()
    h = await tb.read(4)
    r = await tb.read(6)
    roll = await tb.read(3)
    assert r == 3 and (h & 0xF) == roll
    await tb.write(1, 0x7777)
    await tb.write(2, 0x00FF)
    await tb.write(5, 9)
    await tb.settle()
    assert await tb.read(4) == h
    assert await tb.read(6) == r
    assert await tb.read(3) == roll
    assert await tb.read(0) == adv(0x7777, 9, 0x00FF)
    await tb.check_regs()


# req: REQ-05, REQ-06, REQ-07, REQ-08, REQ-27
@cocotb.test()
async def test_display(dut):
    tb = await Tb.start(dut)
    for _ in range(3 * P):                   # ROLL = 0: strict sampling demands digit 0 dark
        await tb.tick()
        assert tb.an == 0xFF
    for target in range(1, 7):
        seed = seed_for_roll(target, 0x100 + 11 * target)
        await tb.write(1, seed)
        await tb.press(D + 1)
        await tb.settle()
        assert tb.m.roll == target
        assert await tb.read(3) == target
        tb.trace = []
        await tb.tick(3 * P)
        trace, tb.trace = tb.trace, None
        lit = [(n, c) for n, an, c in trace if not an & 1]
        assert len(lit) == 3 * LIT, f"digit 0 lit {len(lit)} of {3 * P} clocks"
        assert all(c == SEG[target] for _, c in lit), f"segments for roll {target}"
        assert all((an >> 1) == 0x7F for _, an, _ in trace)
        starts, runs, cur = [], [], []
        for n, an, c in trace:
            if not an & 1:
                if not cur:
                    starts.append(n)
                cur.append(n)
            elif cur:
                runs.append(cur)
                cur = []
        for run in runs:
            if run[0] != trace[0][0]:
                assert len(run) == LIT, f"digit 0 lit for {len(run)} clocks, expected {LIT}"
        full = [s for s in starts if s != trace[0][0]]
        assert all(b - a == P for a, b in zip(full, full[1:])), "digit period is 8 * 2^REFRESH_BITS"
        assert len(full) >= 2


# req: REQ-02, REQ-05
@cocotb.test()
async def test_roll_to_display_latency(dut):
    tb = await Tb.start(dut)
    await tb.tick(10)
    await tb.write(1, seed_for_roll(1))
    await tb.press(D + 1)
    await tb.settle()
    old = tb.m.roll
    await tb.write(1, seed_for_roll(0, 0x300, avoid=old))
    await tb.settle()
    prev = tb.an & 1
    guard = 0
    while True:
        await tb.tick()
        if prev == 1 and (tb.an & 1) == 0:
            ws = tb.n
            break
        prev = tb.an & 1
        guard += 1
        assert guard < 3 * P
    # place the roll update in the middle of the next digit-0 window
    t = ws + P + LIT // 2 - D - 3
    await tb.tick(t - tb.n)
    tb.trace = []
    await tb.press(D + 1)
    await tb.tick(ws + P + LIT + 4 - tb.n)
    trace, tb.trace = tb.trace, None
    new = SEG[tb.m.roll]
    assert new != SEG[old]
    win = [(n, c) for n, an, c in trace if not an & 1 and ws + P <= n < ws + P + LIT]
    changed = [n for n, c in win if c == new]
    assert changed, "new roll never shown in the digit window"
    c0 = changed[0]
    assert all(c == SEG[old] for n, c in win if n < c0), "old roll not shown before the update"
    assert abs(c0 - tb.last_roll_n) <= 1, \
        f"display changed at tick {c0}, model updates ROLL at {tb.last_roll_n} (press + DEBOUNCE_CYCLES + 3)"


# req: REQ-11, REQ-23
@cocotb.test()
async def test_burst_rate_and_press_in_burst(dut):
    tb = await Tb.start(dut)
    tb.strict = False
    N = 6000
    await tb.write(5, N)
    left1 = await tb.read(5)
    a = tb.req_start
    left2 = await tb.read(5)
    b = tb.req_start
    assert 1000 < left2 < left1 < N, f"steps left {left1}, {left2}"
    assert left1 - left2 == b - a, f"one step per clock: {left1 - left2} steps in {b - a} clocks"
    await tb.press(D + 3)                   # a press inside the burst is lost
    await tb.settle()
    assert await tb.read(5) == 0
    assert await tb.read(6) == 0
    assert await tb.read(3) == 0
    assert await tb.read(4) == 0
    assert await tb.read(0) == adv(0xACE1, N), "exactly N steps, none for the press"


# Reading for a pulse that lands in the same clock as the STEP write: two readings (the roll still happens and
# the burst follows, or the write wins and the press is lost). The test accepts both: N or N+1 lost offsets.
# req: REQ-23, REQ-11
@cocotb.test()
async def test_press_burst_window_sweep(dut):
    tb = await Tb.start(dut)
    tb.strict = False
    N = 5
    st = await tb.read(0)
    rolls = await tb.read(6)
    lost, rolled = [], []
    for off in range(-(D + 9), N + 10):
        E = tb.n + 80 * CPB                  # tick of the last request clock
        t_press = E + off - 1                # first clock that samples the press is E + off
        tb.sched[t_press] = 1
        tb.sched[t_press + D + 2] = 0
        await tb.write(5, N)
        await tb.tick(4)
        assert not tb.sched, "press schedule not consumed"
        nr = await tb.read(6)
        ns = await tb.read(0)
        d = (nr - rolls) & 0xFFFF
        if d == 0:
            assert ns == adv(st, N), f"offset {off}: lost press but state {ns:#x}"
            lost.append(off)
        else:
            assert d == 1, f"offset {off}: {d} rolls"
            assert ns == adv(st, N + 1), f"offset {off}: roll must step once more"
            rolled.append(off)
        st, rolls = ns, nr
    assert N <= len(lost) <= N + 1, f"presses lost in a burst of {N}: {lost}"
    assert lost == list(range(lost[0], lost[0] + len(lost))), f"lost presses not contiguous: {lost}"
    assert any(o < lost[0] for o in rolled) and any(o > lost[-1] for o in rolled)


# req: REQ-10
@cocotb.test()
async def test_seed_write_ends_burst(dut):
    tb = await Tb.start(dut)
    await tb.write(5, 6000)
    await tb.write(1, 0x1234)
    assert await tb.read(0) == 0x1234, "burst continued after the SEED write"
    assert await tb.read(5) == 0
    assert await tb.read(0) == 0x1234
    await tb.check_regs()


# req: REQ-18, REQ-19, REQ-20, REQ-35, REQ-36, REQ-37
@cocotb.test()
async def test_reset_behaviour(dut):
    tb = await Tb.start(dut)
    await tb.write(1, seed_for_roll(3))
    await tb.write(2, 0x1234)
    await tb.press(D + 1)
    await tb.press(D + 1)
    await tb.settle()
    assert await tb.read(6) == 2
    await tb.tick(P)                        # roll shown
    await tb.write(5, 6000)                 # burst running
    # asynchronous assertion, between clock edges (the bench is 1 ns after an edge)
    tb.set_rstn(0)
    await tb.tick(4)
    await tb.tick(3 * P)                    # darkness checked every clock (rst_run >= 3) in sample()
    tb.set_rstn(1)
    await tb.tick(8)
    for _ in range(2 * P):
        await tb.tick()
        assert tb.an == 0xFF, "display must stay dark after reset until a roll"
    for off, exp in RESET_VALUES.items():
        assert await tb.read(off) == exp, f"reg {off} after reset"
    assert await tb.read(0) == 0xACE1, "burst must not continue after reset"
    # a reset pulse shorter than a clock period still resets (asynchronous assertion)
    await tb.write(1, 0x4321)
    await tb.write(2, 0x00F0)
    await tb.press(D + 1)
    await tb.settle()
    assert await tb.read(6) == 1
    await Timer(1, "ns")
    tb.dut.CPU_RESETN.value = 0
    await Timer(3, "ns")
    tb.dut.CPU_RESETN.value = 1
    tb.m.reset()
    await tb.tick(12)
    for off, exp in RESET_VALUES.items():
        assert await tb.read(off) == exp, f"reg {off} after a sub-clock reset pulse"


# req: REQ-16, REQ-32
@cocotb.test()
async def test_rolls_wrap(dut):
    tb = await Tb.start(dut)
    await tb.tick(5)
    m, btn, clk = tb.m, tb.dut.BTNC, tb.clk
    cnt, prev, cycles = 0, m.rolls, 0
    pat = [1] * D + [0]
    target = 65536 + 4
    while cnt < target:
        for b in pat:
            btn.value = b
            await RisingEdge(clk)
            m.step({"BTNC": b, "CPU_RESETN": 1})
            cycles += 1
            if m.rolls != prev:
                cnt += 1
                prev = m.rolls
    btn.value = 0
    tb.btn = 0
    tb.n += cycles
    await Timer(1, "ns")
    tb.last_btn_n = tb.n
    tb.last_roll_n = tb.n
    await tb.settle()
    assert cnt >= 65536
    v = await tb.read(6)
    assert v == m.rolls and v < 100, f"ROLLS after wrap: {v}, model {m.rolls}"
    await tb.check_regs()


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-10, REQ-11, REQ-12, REQ-15, REQ-16, REQ-17, REQ-22, REQ-31, REQ-34
@cocotb.test()
async def test_random_traffic(dut):
    seed = getattr(cocotb, "RANDOM_SEED", None)
    if seed is None:
        seed = int(os.environ.get("RANDOM_SEED", "1"))
    rng = random.Random(seed)
    dut._log.info(f"random seed {seed}")
    tb = await Tb.start(dut)
    await tb.tick(10)
    for i in range(30):
        op = rng.choice(["seed", "taps", "step", "press", "press", "ro", "unmapped"])
        if op == "seed":
            await tb.write(1, rnd16(rng) | (rng.randrange(0x10000) << 16 if rng.random() < 0.3 else 0))
        elif op == "taps":
            await tb.write(2, rnd16(rng))
        elif op == "step":
            n = rng.choice([0, 1, 2, 7, rng.randint(1, 40)])
            await tb.write(5, n | (rng.randrange(0x10000) << 16 if rng.random() < 0.2 else 0))
        elif op == "press":
            await tb.press(rng.choice([max(1, D - 1), D, D + 1, 3 * D, 25]), gap=rng.choice([1, 3, 6]))
        elif op == "ro":
            await tb.write(rng.choice([0, 3, 4, 6]), rng.randrange(1 << 32))
        else:
            off = rng.randint(7, 0x7F)
            await tb.write(off, rng.randrange(1 << 32))
            assert await tb.read(off) == 0
        await tb.settle()
        s = await tb.read(0)
        assert s != 0, "S is never 0"
        assert s == tb.m.read_reg(0), f"op {op}: STATE {s:#x} model {tb.m.read_reg(0):#x}"
        if i % 10 == 9:
            await tb.check_regs()
    await tb.check_regs()
