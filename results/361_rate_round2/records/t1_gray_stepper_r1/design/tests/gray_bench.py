"""cocotb bench for t1_gray_stepper: lock-step comparison with model.py plus independent checks.

Every clock the bench steps the reference model and compares LED with it.  Register access goes over the
test shell's UART (A5 frame protocol).  A shell write that changes LED is applied to the model on the
clock where the RTL's LED first shows it (the write instant is not observable otherwise); a write with
no visible effect is applied when its transaction ends (only done with AUTO off, so timing is not affected).

Parameters are shortened: DEBOUNCE_CYCLES=20, TICK_CYCLES=2, CLKS_PER_BIT=8 (the model gets the same).
"""
import copy
import random
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model as gmodel  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import FallingEdge, Timer  # noqa: E402

DEB = 20
TICK = 2
CPB = 8
PARAMS = dict(CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=1000, DEBOUNCE_CYCLES=DEB, TICK_CYCLES=TICK)
DESIGN_ID_GRAY = 0x47524159  # "GRAY"
SW_UP = 0x7FFF    # SW[15]=0, other bits 1
SW_DOWN = 0x8000  # SW[15]=1, other bits 0


def gray(b):
    return b ^ (b >> 1)


def rd(sig):
    try:
        return int(sig.value)
    except ValueError:
        return None


def xor8(bs):
    r = 0
    for b in bs:
        r ^= b
    return r


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.clk = dut.CLK100MHZ
        self.model = gmodel.Model(**PARAMS)
        self.inp = {"BTNU": 0, "SW": SW_UP, "CPU_RESETN": 0, "UART_TXD_IN": 1}
        self.cyc = 0
        self.txq = deque()
        self.rx_bytes = []
        self.rx_cnt = None
        self.rx_bits = []
        self.pending = None
        self.prev_led = 0
        self.glog = []          # (cycle, LED[9:0]) at every step-caused change
        self.nchg = 0
        self.resolve_mark = 0
        self.resolve_cyc = 0
        self.resolve_bin = 0
        self.last_btn_cyc = -10**9

    # ---- driving -------------------------------------------------------------------------------
    async def start(self):
        d = self.dut
        d.BTNU.value = 0
        d.SW.value = SW_UP
        d.UART_TXD_IN.value = 1
        d.CPU_RESETN.value = 0
        cocotb.start_soon(Clock(self.clk, 10, "ns").start())

    def set_btn(self, v):
        self.inp["BTNU"] = v
        self.dut.BTNU.value = v
        self.last_btn_cyc = self.cyc

    def set_sw(self, v):
        self.inp["SW"] = v
        self.dut.SW.value = v

    def set_dir(self, d):
        self.set_sw(SW_DOWN if d else SW_UP)

    def set_reset(self, v):
        self.inp["CPU_RESETN"] = v
        self.dut.CPU_RESETN.value = v

    def note_reset(self):
        self.prev_led = 0
        self.nchg = 0
        self.glog = []
        self.resolve_mark = 0
        self.pending = None

    def quiet(self):
        return self.inp["BTNU"] == 0 and self.cyc - self.last_btn_cyc > 3 * DEB + 10

    # ---- one clock -----------------------------------------------------------------------------
    async def tick(self):
        await FallingEdge(self.clk)
        self.cyc += 1
        led = rd(self.dut.LED)
        rxd = rd(self.dut.UART_RXD_OUT)
        m = self.model
        out = m.step(self.inp)
        exp = out["LED"]
        wrote_off = None
        if self.pending is not None and led is not None and led != exp:
            off, val = self.pending
            m.write_reg(off, val)
            self.pending = None
            wrote_off = off
            exp = ((m.read_reg(2) & 1) << 15) | gray(m.read_reg(1))
            self.resolve_mark = len(self.glog)
            self.resolve_cyc = self.cyc
            self.resolve_bin = m.read_reg(1)
        if led is not None:
            assert led == exp, f"cycle {self.cyc}: LED {led:#06x} != model {exp:#06x}"
            assert (led & 0x7C00) == 0, f"cycle {self.cyc}: LED[14:10] not 0: {led:#06x}"
            g = led & 0x3FF
            pg = self.prev_led & 0x3FF
            if self.inp["CPU_RESETN"] and g != pg and wrote_off != 1:
                dd = g ^ pg
                assert dd & (dd - 1) == 0, f"cycle {self.cyc}: more than one LED bit changed {pg:#x}->{g:#x}"
                self.nchg += 1
                self.glog.append((self.cyc, g))
            self.prev_led = led
        self._rx(rxd)
        bit = self.txq.popleft() if self.txq else 1
        self.inp["UART_TXD_IN"] = bit
        self.dut.UART_TXD_IN.value = bit

    def _rx(self, v):
        if v is None:
            return
        if self.rx_cnt is None:
            if v == 0:
                self.rx_cnt = 0
                self.rx_bits = []
            return
        self.rx_cnt += 1
        c = self.rx_cnt - CPB // 2
        if c >= 0 and c % CPB == 0:
            i = c // CPB
            if i == 0:
                if v != 0:
                    self.rx_cnt = None
            elif i <= 8:
                self.rx_bits.append(v)
            else:
                if v == 1:
                    self.rx_bytes.append(sum(b << k for k, b in enumerate(self.rx_bits)))
                self.rx_cnt = None

    async def cycles(self, n):
        for _ in range(n):
            await self.tick()

    async def until(self, pred, maxn):
        for _ in range(maxn):
            if pred():
                return
            await self.tick()
        assert pred(), "condition not reached"

    async def reset(self, n=4):
        self.set_reset(0)
        self.set_btn(0)
        self.txq.clear()
        self.rx_cnt = None
        self.rx_bytes = []
        for _ in range(n):
            await self.tick()
        self.note_reset()
        self.set_reset(1)
        await self.cycles(6)

    # ---- shell ---------------------------------------------------------------------------------
    async def xact(self, cmd, addr, data=0, obs_off=None):
        body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
        req = bytes([0xA5]) + body + bytes([xor8(body)])
        self.rx_bytes = []
        for b in req:
            bits = [0] + [(b >> i) & 1 for i in range(8)] + [1]
            for x in bits:
                for _ in range(CPB):
                    self.txq.append(x)
        obs = set()
        if obs_off is not None:
            obs.add(self.model.read_reg(obs_off))
        n = 0
        while len(self.rx_bytes) < 7:
            await self.tick()
            if obs_off is not None:
                obs.add(self.model.read_reg(obs_off))
            n += 1
            assert n < 30000, "no shell response"
        await self.cycles(2 * CPB)
        r = self.rx_bytes[:7]
        assert r[0] == 0x5A, f"bad response sync {r}"
        assert xor8(r[1:6]) == r[6], f"bad response checksum {r}"
        return r[1], int.from_bytes(bytes(r[2:6]), "little"), obs

    async def shell_read(self, addr):
        st, d, _ = await self.xact(1, addr)
        assert st == 0, f"shell read {addr:#x} status {st}"
        return d

    async def read(self, off):
        st, d, obs = await self.xact(1, 0x80 + off, 0, obs_off=off)
        assert st == 0, f"read off {off:#x} status {st}"
        assert d in obs, f"read off {off:#x} = {d:#x}, model values {sorted(obs)}"
        return d

    async def write(self, off, val):
        m = self.model
        visible = False
        if off == 1:
            visible = gray(val & 0x3FF) != gray(m.read_reg(1))
            self.pending = (1, val)
        elif off == 2:
            visible = (val & 1) != (m.read_reg(2) & 1)
            self.pending = (2, val)
        elif off == 3:
            self.pending = (3, val)
        st, d, _ = await self.xact(2, 0x80 + off, val)
        assert st == 0, f"write off {off:#x} status {st}"
        if self.pending is not None:
            assert not visible, f"write off {off:#x} val {val:#x} never reached LED"
            m.write_reg(*self.pending)
            self.pending = None

    def led(self):
        return rd(self.dut.LED)


async def setup(dut, d=0):
    env = Env(dut)
    await env.start()
    env.set_dir(d)
    await env.reset()
    return env


def check_seq(env, direction, start, entries):
    """Independent check: LED[9:0] after the i-th step is gray(start +/- (i+1))."""
    step = -1 if direction else 1
    for i, (_, g) in enumerate(entries):
        e = gray((start + step * (i + 1)) & 0x3FF)
        assert g == e, f"step {i + 1}: LED {g:#x} expected {e:#x}"


def plan_press(env, rel, W):
    """Use copies of the model to find the delay d so that a press fires `rel` clocks after an auto step."""
    base = env.model
    a = copy.deepcopy(base)
    ticks = []
    prev = a.read_reg(4)
    for k in range(1, 400):
        a.step()
        s = a.read_reg(4)
        if s != prev:
            ticks.append(k)
        prev = s
    c = copy.deepcopy(base)
    c.write_reg(2, 0)
    prev = c.read_reg(4)
    f = None
    for k in range(1, 300):
        c.step({"BTNU": 1})
        s = c.read_reg(4)
        if s != prev:
            f = k
            break
        prev = s
    assert f is not None
    tau = None
    for t in ticks:
        if t + rel - f >= 3:
            tau = t
            break
    assert tau is not None
    d = tau + rel - f
    kend = d + W + 3 * DEB
    dd = copy.deepcopy(base)
    aa = copy.deepcopy(base)
    for k in range(1, kend + 1):
        dd.step({"BTNU": 1 if d < k <= d + W else 0})
        aa.step({"BTNU": 0})
    extra = (dd.read_reg(4) - aa.read_reg(4)) & 0xFFFF
    return d, tau, extra


# =================================================================================================
# req: REQ-14, REQ-15, REQ-16, REQ-17, REQ-18, REQ-38, REQ-34, REQ-20, REQ-21, REQ-22, REQ-23, REQ-24, REQ-25
@cocotb.test()
async def test_reset_defaults(dut):
    env = await setup(dut)
    assert env.led() == 0
    exp = {0: 0, 1: 0, 2: 0, 3: 250, 4: 0}
    for off, v in exp.items():
        assert await env.read(off) == v, f"reset value of offset {off}"
    assert await env.shell_read(0x00) == DESIGN_ID_GRAY
    await env.cycles(200)
    assert env.led() == 0 and env.nchg == 0


# req: REQ-14, REQ-15, REQ-16, REQ-17, REQ-18, REQ-19, REQ-38, REQ-12
@cocotb.test()
async def test_reset_async_and_level(dut):
    env = await setup(dut)
    await env.write(1, 0x2AA)
    await env.write(3, 7)
    env.set_btn(1)
    await env.cycles(DEB + 5)
    env.set_btn(0)
    await env.cycles(3 * DEB)
    assert await env.read(4) == 1
    assert await env.read(1) == 0x2AB
    await env.write(2, 1)
    await env.cycles(100)
    assert (env.led() >> 15) == 1
    # asynchronous pulse: asserted and released between two clock edges
    dut.CPU_RESETN.value = 0
    await Timer(1, "ns")
    assert env.led() == 0, "LED not cleared asynchronously"
    await Timer(1, "ns")
    dut.CPU_RESETN.value = 1
    env.model.reset()
    env.note_reset()
    await env.cycles(10)
    assert env.led() == 0
    for off, v in {0: 0, 1: 0, 2: 0, 3: 250, 4: 0}.items():
        assert await env.read(off) == v
    # level reset in the middle of a press and with auto running
    await env.write(1, 0x155)
    await env.write(3, 3)
    await env.write(2, 1)
    await env.cycles(40)
    env.set_btn(1)
    await env.cycles(DEB // 2)
    env.set_reset(0)
    env.set_btn(0)
    await env.cycles(3)
    assert env.led() == 0
    env.note_reset()
    env.set_reset(1)
    await env.cycles(3 * DEB)
    assert env.led() == 0
    for off, v in {0: 0, 1: 0, 2: 0, 3: 250, 4: 0}.items():
        assert await env.read(off) == v


async def walk(dut, direction):
    env = await setup(dut, direction)
    await env.write(3, 1)
    await env.write(2, 1)
    assert (env.led() >> 15) == 1
    start = env.resolve_bin
    assert start == 0
    mark = env.resolve_mark
    await env.until(lambda: len(env.glog) - mark >= 2100, 8000)
    check_seq(env, direction, start, env.glog[mark:mark + 2100])
    # period: one step every RATE*TICK clocks
    cs = [c for c, _ in env.glog[mark:mark + 2100]]
    assert all(b - a == TICK for a, b in zip(cs, cs[1:]))
    await env.write(2, 0)
    assert (env.led() >> 15) == 0
    steps = await env.read(4)
    assert steps == env.nchg & 0xFFFF
    b = await env.read(1)
    assert b == (start + (-1 if direction else 1) * env.nchg) & 0x3FF
    assert await env.read(0) == gray(b)


# req: REQ-01, REQ-04, REQ-10, REQ-12, REQ-13, REQ-20, REQ-29, REQ-32
@cocotb.test()
async def test_gray_walk_up(dut):
    await walk(dut, 0)


# req: REQ-01, REQ-03, REQ-11, REQ-12, REQ-13, REQ-32
@cocotb.test()
async def test_gray_walk_down(dut):
    await walk(dut, 1)


# req: REQ-02, REQ-03, REQ-04, REQ-29, REQ-21
@cocotb.test()
async def test_button_press(dut):
    env = await setup(dut, 0)

    async def press(width, n_expect=1):
        c0 = env.cyc
        n0 = len(env.glog)
        env.set_btn(1)
        await env.cycles(width)
        env.set_btn(0)
        await env.cycles(3 * DEB)
        assert len(env.glog) - n0 == n_expect, f"{len(env.glog) - n0} steps for one press"
        if n_expect:
            # button_to_led: DEBOUNCE_CYCLES plus at most 3 clocks after the press begins
            lat = env.glog[n0][0] - c0
            assert lat <= DEB + 3, f"latency {lat}"
            assert lat >= DEB, f"latency {lat} shorter than debounce"

    await press(DEB + 3)
    assert await env.read(1) == 1 and await env.read(4) == 1
    assert env.led() == gray(1)
    await press(10 * DEB)            # held: still one step
    assert await env.read(1) == 2 and await env.read(4) == 2
    env.set_dir(1)
    await env.cycles(6)
    assert (await env.read(2)) == 0x100
    await press(DEB)
    assert await env.read(1) == 1 and await env.read(4) == 3
    await env.write(1, 0)
    await press(DEB + 1)             # 0 -> 1023 wrap down
    assert await env.read(1) == 1023 and await env.read(4) == 4
    env.set_dir(0)
    await env.cycles(6)
    await env.write(1, 1023)
    await press(DEB + 2)             # 1023 -> 0 wrap up
    assert await env.read(1) == 0 and await env.read(4) == 5
    for _ in range(3):
        await press(DEB + 4)
    assert await env.read(1) == 3 and await env.read(4) == 8
    assert env.nchg == 8


# req: REQ-05, REQ-02
@cocotb.test()
async def test_debounce_short(dut):
    env = await setup(dut, 0)
    for w in (1, 2, 5, DEB - 2, DEB - 1):
        env.set_btn(1)
        await env.cycles(w)
        env.set_btn(0)
        await env.cycles(3 * DEB)
        assert env.nchg == 0, f"width {w} gave a step"
    # bouncing contact: many short highs separated by one low clock
    for _ in range(6):
        env.set_btn(1)
        await env.cycles(DEB - 1)
        env.set_btn(0)
        await env.cycles(1)
    await env.cycles(3 * DEB)
    assert env.nchg == 0
    # bounce then solid hold: exactly one step
    for _ in range(3):
        env.set_btn(1)
        await env.cycles(3)
        env.set_btn(0)
        await env.cycles(2)
    env.set_btn(1)
    await env.cycles(DEB + 6)
    # a short low glitch after acceptance gives no second step
    env.set_btn(0)
    await env.cycles(3)
    env.set_btn(1)
    await env.cycles(DEB + 6)
    env.set_btn(0)
    await env.cycles(3 * DEB)
    assert env.nchg == 1, f"{env.nchg} steps"
    assert await env.read(4) == 1 and await env.read(1) == 1


# req: REQ-06, REQ-12, REQ-24, REQ-29, REQ-32
@cocotb.test()
async def test_auto_intervals(dut):
    env = await setup(dut, 0)
    for idx, n in enumerate([250, 1, 2, 3, 7, 256, 257]):
        d = idx & 1
        env.set_dir(d)
        await env.cycles(6)
        if idx:
            await env.write(3, n)
        await env.write(2, 1)
        mark = env.resolve_mark
        start = env.resolve_bin
        await env.cycles(5 * n * TICK + 20)
        ent = env.glog[mark:]
        assert len(ent) >= 4, f"rate {n}: {len(ent)} steps"
        cs = [c for c, _ in ent]
        assert all(b - a == n * TICK for a, b in zip(cs, cs[1:])), f"rate {n}: intervals {[b - a for a, b in zip(cs, cs[1:])][:6]}"
        check_seq(env, d, start, ent)
        await env.write(2, 0)
        assert (env.led() >> 15) == 0
        total = env.nchg
        assert await env.read(4) == total & 0xFFFF


# req: REQ-07, REQ-12
@cocotb.test()
async def test_auto_rate_zero(dut):
    env = await setup(dut, 0)
    await env.write(3, 0)
    await env.write(2, 1)
    assert (env.led() >> 15) == 1
    await env.cycles(2000)
    assert env.nchg == 0
    assert await env.read(4) == 0 and await env.read(1) == 0
    await env.write(2, 0)
    # RATE 0 then non-zero: steps start only after RATE is non-zero and AUTO is on
    await env.write(3, 2)
    await env.cycles(200)
    assert env.nchg == 0
    await env.write(2, 1)
    await env.cycles(100)
    assert env.nchg > 5
    await env.write(2, 0)


# req: REQ-08, REQ-09, REQ-29
@cocotb.test()
async def test_button_during_auto(dut):
    env = await setup(dut, 1)
    await env.write(3, 5)           # one step every 10 clocks
    await env.write(2, 1)
    mark = env.resolve_mark
    start = env.resolve_bin
    W = DEB + 8
    d, tau, extra = plan_press(env, 5, W)
    assert extra == 1
    await env.cycles(d)
    env.set_btn(1)
    await env.cycles(W)
    env.set_btn(0)
    await env.cycles(3 * DEB + 40)
    ent = env.glog[mark:]
    cs = [c for c, _ in ent]
    ok = 0
    for i in range(len(cs)):
        rest = cs[:i] + cs[i + 1:]
        if all(b - a == 10 for a, b in zip(rest, rest[1:])):
            ok += 1
    assert ok >= 1, "the automatic interval was moved by the button step"
    check_seq(env, 1, start, ent)
    await env.write(2, 0)
    assert await env.read(4) == env.nchg & 0xFFFF


# req: REQ-30, REQ-31, REQ-09
@cocotb.test()
async def test_coincident_press_and_tick(dut):
    env = await setup(dut, 0)
    for rel in (-2, -1, 0, 1, 2):
        await env.reset()
        await env.write(3, 3)        # one step every 6 clocks
        await env.write(2, 1)
        W = DEB + 8
        mark = env.resolve_mark
        d, tau, extra = plan_press(env, rel, W)
        assert extra == (0 if rel == 0 else 1), f"plan rel {rel}: extra {extra}"
        t0 = env.cyc
        await env.cycles(d)
        env.set_btn(1)
        await env.cycles(W)
        env.set_btn(0)
        await env.cycles(3 * DEB)
        near = [c for c, _ in env.glog[mark:] if t0 + tau - 3 <= c <= t0 + tau + 3]
        assert len(near) == (1 if rel == 0 else 2), f"rel {rel}: LED changes near the step {near}"
        await env.write(2, 0)
        st = await env.read(4)
        assert st == env.nchg & 0xFFFF, f"rel {rel}: STEPS {st} vs {env.nchg} LED changes"


# req: REQ-25, REQ-29
@cocotb.test()
async def test_steps_wrap(dut):
    env = await setup(dut, 0)
    await env.write(3, 1)
    await env.write(2, 1)
    m = env.model
    await env.until(lambda: m.read_reg(4) == 0xFFFF, 140000)
    assert env.nchg >= 65000
    await env.until(lambda: m.read_reg(4) == 3, 100)
    await env.write(2, 0)
    n = env.nchg
    assert n > 65536
    st = await env.read(4)
    assert st == n & 0xFFFF
    assert st < 3000, "STEPS did not wrap"
    assert await env.read(1) == n & 0x3FF


# req: REQ-20, REQ-21, REQ-28, REQ-40, REQ-39, REQ-41, REQ-01
@cocotb.test()
async def test_bin_write(dut):
    env = await setup(dut, 0)
    env.set_btn(1)
    await env.cycles(DEB + 4)
    env.set_btn(0)
    await env.cycles(3 * DEB)
    assert await env.read(4) == 1
    for v, e in [(0x3FF, 0x3FF), (0x400, 0), (0xFFFFFC00, 0), (0x155, 0x155), (0x2AA, 0x2AA),
                 (0x1, 1), (0x80000000 | 0x201, 0x201), (0x155, 0x155)]:
        await env.write(1, v)
        assert env.led() == gray(e), f"write {v:#x}: LED {env.led():#x}"
        assert await env.read(1) == e
        assert await env.read(0) == gray(e)
        assert await env.read(4) == 1, "BIN write changed STEPS"
    # writes to GRAY and STEPS are ignored
    for off in (0, 4):
        await env.write(off, 0x2AA)
        assert await env.read(1) == 0x155
        assert await env.read(4) == 1
    assert await env.read(0) == gray(0x155)
    # the count continues from the written value
    env.set_dir(1)
    await env.cycles(6)
    env.set_btn(1)
    await env.cycles(DEB + 4)
    env.set_btn(0)
    await env.cycles(3 * DEB)
    assert await env.read(1) == 0x154 and await env.read(4) == 2


# req: REQ-22, REQ-23, REQ-24, REQ-25, REQ-26, REQ-27, REQ-39, REQ-41
@cocotb.test()
async def test_registers(dut):
    env = await setup(dut, 0)
    await env.write(3, 0)
    for v, a in [(1, 1), (0x100, 0), (0xFFFFFFFF, 1), (0xFFFFFFFE, 0), (1, 1), (0, 0)]:
        await env.write(2, v)
        c = await env.read(2)
        assert c == a, f"CTRL after write {v:#x}: {c:#x}"
        assert (env.led() >> 15) == a
    await env.write(2, 1)
    env.set_sw(0x8000 | 0x1234)
    await env.cycles(6)
    assert await env.read(2) == 0x101
    await env.write(2, 0)
    assert await env.read(2) == 0x100
    await env.write(2, 0xFFFFFE00)   # bit 8 is read-only
    env.set_sw(0x7FFF)
    await env.cycles(6)
    assert await env.read(2) == 0
    # RATE
    for v, e in [(0, 0), (1, 1), (0xFF, 0xFF), (0x100, 0x100), (0x8000, 0x8000), (0xFFFF, 0xFFFF),
                 (0x12345, 0x2345), (0xFFFF0000, 0), (0x1234, 0x1234)]:
        await env.write(3, v)
        assert await env.read(3) == e
    # unmapped offsets read 0, writes to them and to read-only registers change nothing
    await env.write(1, 0x155)
    await env.write(3, 0x77)
    for off in (5, 6, 7, 9, 0x0A, 0x0C, 0x11, 0x14, 0x21, 0x41, 0x43, 0x7F):
        assert await env.read(off) == 0, f"offset {off:#x}"
    for off in (5, 6, 9, 0x0A, 0x0B, 0x0C, 0x11, 0x12, 0x13, 0x14, 0x21, 0x23, 0x41, 0x42, 0x44, 0x7F):
        await env.write(off, 0x2A5A5)
    await env.write(0, 0xFFFFFFFF)
    await env.write(4, 0xFFFFFFFF)
    assert await env.read(1) == 0x155
    assert await env.read(0) == gray(0x155)
    assert await env.read(2) == 0
    assert await env.read(3) == 0x77
    assert await env.read(4) == 0
    assert env.led() == gray(0x155)


# req: REQ-01, REQ-02, REQ-06, REQ-09, REQ-20, REQ-21, REQ-29, REQ-30, REQ-31, REQ-40
@cocotb.test()
async def test_random_traffic(dut):
    rng = random.Random(cocotb.RANDOM_SEED)
    env = await setup(dut, 0)
    await env.cycles(3 * DEB + 20)
    for _ in range(40):
        auto = env.model.read_reg(2) & 1
        op = rng.choice(["idle", "sw", "press", "press", "read", "read", "press_read", "wbin", "wrate", "ctrl", "ctrl"])
        if op == "idle":
            await env.cycles(rng.randrange(1, 80))
        elif op == "sw":
            env.set_sw(rng.getrandbits(16))
            await env.cycles(rng.randrange(3, 12))
        elif op == "press":
            w = rng.choice([1, DEB - 1, DEB, DEB + 1, 3 * DEB, rng.randrange(1, 2 * DEB)])
            env.set_btn(1)
            await env.cycles(w)
            env.set_btn(0)
            await env.cycles(rng.choice([3, DEB // 2, 3 * DEB]))
        elif op == "read":
            await env.read(rng.choice([0, 1, 2, 3, 4, 4, 1, rng.randrange(5, 0x80)]))
        elif op == "press_read":
            env.set_btn(1)
            await env.read(rng.choice([0, 1, 4]))
            env.set_btn(0)
        elif not env.quiet():
            await env.cycles(1)
        elif op == "wbin" and not auto:
            await env.write(1, rng.choice([0, 0x3FF, 0x1, rng.getrandbits(32)]))
        elif op == "wrate" and not auto:
            await env.write(3, rng.choice([0, 1, 2, 3, 4, 9, 300, rng.getrandbits(32) & 7]))
        elif op == "ctrl":
            await env.write(2, rng.choice([0, 1, 0x100, 0xFFFFFFFF, rng.getrandbits(32)]))
    await env.cycles(3 * DEB + 20)
    if env.model.read_reg(2) & 1:
        await env.write(2, 0)
    await env.cycles(3 * DEB)
    for off in range(5):
        await env.read(off)
