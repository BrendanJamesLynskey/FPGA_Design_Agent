"""cocotb bench for t1_gray_stepper_top, checked against model.py (blind reference model).

Small time constants (same values in the pytest entry and in the model):
  CLKS_PER_BIT=8, TIMEOUT_CYCLES=2000, DEBOUNCE_CYCLES=20, TICK_CYCLES=2.
The design is driven only through its ports: BTNU, SW, CPU_RESETN, UART (the test shell, window 0x80+offset).
The model is stepped in lock step on every clock with the same inputs and is compared at settled points
(button/auto timing is checked against the spec, not against model phase).
"""
import inspect
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402,F401
from model import Model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import ClockCycles, RisingEdge, Timer  # noqa: E402

PARAMS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=2000, BUILD_STAMP=0x1234ABCD,
              DEBOUNCE_CYCLES=20, TICK_CYCLES=2)
CPB = PARAMS["CLKS_PER_BIT"]
DEB = PARAMS["DEBOUNCE_CYCLES"]
TICK = PARAMS["TICK_CYCLES"]

R_GRAY, R_BIN, R_CTRL, R_RATE, R_STEPS = 0, 1, 2, 3, 4


def g2b(g):
    b = g & 0x3FF
    b ^= b >> 1
    b ^= b >> 2
    b ^= b >> 4
    b ^= b >> 8
    return b & 0x3FF


def b2g(b):
    return (b ^ (b >> 1)) & 0x3FF


def popcount(x):
    return bin(x).count("1")


def xor8(bs):
    r = 0
    for x in bs:
        r ^= x
    return r


def enc_req(cmd, addr, data=0):
    body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
    return bytes([0xA5]) + body + bytes([xor8(body)])


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = Model(**PARAMS)
        self.t = 0
        self.inp = {"BTNU": 0, "SW": 0, "UART_TXD_IN": 1, "CPU_RESETN": 1}
        self.sampling = False
        self.led = 0
        self.mled = 0
        self.prev_g = None
        self.prev_l15 = None
        self.events = []      # (t, bin_before, bin_after, gray_xor)
        self.l15_events = []  # (t, value)
        self.chk1 = False
        self.rx_st = 0
        self.rx_cnt = 0
        self.rx_idx = 0
        self.rx_sh = 0
        self.rxq = []
        self.first_start = None
        self.frame_err = 0
        self.req_end = 0
        self.req_start = 0
        self.clk_task = None
        self.last_resp = b""

    # ---- clock -------------------------------------------------------
    def start_clock(self):
        clk = Clock(self.dut.CLK100MHZ, 10, "ns")
        r = clk.start()
        self.clk_task = cocotb.start_soon(r) if inspect.iscoroutine(r) else r

    def stop_clock(self):
        t = self.clk_task
        fn = getattr(t, "cancel", None) or getattr(t, "kill")
        fn()

    # ---- inputs ------------------------------------------------------
    def set_btn(self, v):
        self.inp["BTNU"] = v
        self.dut.BTNU.value = v

    def set_sw(self, v):
        self.inp["SW"] = v
        self.dut.SW.value = v

    def set_rstn(self, v):
        self.inp["CPU_RESETN"] = v
        self.dut.CPU_RESETN.value = v

    def set_txd(self, v):
        self.inp["UART_TXD_IN"] = v
        self.dut.UART_TXD_IN.value = v

    # ---- one clock ---------------------------------------------------
    async def tick(self, n=1):
        dut = self.dut
        for _ in range(n):
            await RisingEdge(dut.CLK100MHZ)
            self.t += 1
            if self.sampling:
                led = int(dut.LED.value)
                rxd = int(dut.UART_RXD_OUT.value)
                self.led = led
                assert (led >> 10) & 0x1F == 0, f"LED[14:10] not zero: {led:#06x} at t={self.t}"
                g = led & 0x3FF
                if self.prev_g is not None and g != self.prev_g:
                    self.events.append((self.t, g2b(self.prev_g), g2b(g), g ^ self.prev_g))
                    if self.chk1:
                        assert popcount(g ^ self.prev_g) == 1, (
                            f"LED[9:0] changed {popcount(g ^ self.prev_g)} bits: "
                            f"{self.prev_g:#05x}->{g:#05x} at t={self.t}")
                self.prev_g = g
                l15 = (led >> 15) & 1
                if self.prev_l15 is not None and l15 != self.prev_l15:
                    self.l15_events.append((self.t, l15))
                self.prev_l15 = l15
                self._rx(rxd)
            mo = self.m.step(self.inp)
            self.mled = mo["LED"]

    def _rx(self, rxd):
        if self.rx_st == 0:
            if rxd == 0:
                self.rx_st = 1
                self.rx_cnt = CPB // 2
                if not self.rxq and self.first_start is None:
                    self.first_start = self.t
        else:
            self.rx_cnt -= 1
            if self.rx_cnt == 0:
                if self.rx_st == 1:
                    if rxd != 0:
                        self.rx_st = 0
                    else:
                        self.rx_st = 2
                        self.rx_idx = 0
                        self.rx_sh = 0
                        self.rx_cnt = CPB
                elif self.rx_st == 2:
                    self.rx_sh |= rxd << self.rx_idx
                    self.rx_idx += 1
                    self.rx_cnt = CPB
                    if self.rx_idx == 8:
                        self.rx_st = 3
                elif self.rx_st == 3:
                    if rxd == 1:
                        self.rxq.append(self.rx_sh)
                    else:
                        self.frame_err += 1
                    self.rx_st = 0

    # ---- UART shell --------------------------------------------------
    async def send(self, data):
        for byte in data:
            bits = [0] + [(byte >> i) & 1 for i in range(8)] + [1]
            for bit in bits:
                self.set_txd(bit)
                await self.tick(CPB)
        self.set_txd(1)

    async def raw(self, req, timeout=4000):
        """Send request bytes, return the 7 response bytes."""
        self.rxq.clear()
        self.rx_st = 0
        self.first_start = None
        self.req_start = self.t
        await self.send(req)
        self.req_end = self.t
        waited = 0
        while len(self.rxq) < 7:
            await self.tick(1)
            waited += 1
            assert waited < timeout, f"no response to {req.hex()} (got {bytes(self.rxq).hex()})"
        resp = bytes(self.rxq[:7])
        self.last_resp = resp
        await self.tick(2 * CPB)
        return resp

    async def xfer(self, cmd, addr, data=0):
        resp = await self.raw(enc_req(cmd, addr, data))
        assert resp[0] == 0x5A, f"bad response sync {resp.hex()}"
        assert xor8(resp[1:6]) == resp[6], f"bad response checksum {resp.hex()}"
        return resp[1], int.from_bytes(resp[2:6], "little")

    async def rd(self, off):
        st, d = await self.xfer(1, 0x80 + off)
        assert st == 0, f"read of window offset {off:#x} status {st}"
        return d

    async def wr(self, off, val):
        st, _ = await self.xfer(2, 0x80 + off, val)
        assert st == 0, f"write of window offset {off:#x} status {st}"
        self.m.write_reg(off, val & 0xFFFFFFFF)

    async def cmp_regs(self, offs=(0, 1, 2, 3, 4)):
        for o in offs:
            v = await self.rd(o)
            e = self.m.read_reg(o)
            assert v == e, f"register {o}: read {v:#x}, model {e:#x}"

    def check_led(self, why=""):
        assert self.led == self.mled, f"LED {self.led:#06x} != model {self.mled:#06x} {why}"

    # ---- helpers -----------------------------------------------------
    async def press(self, hold=None, rel=None):
        hold = DEB + 6 if hold is None else hold
        rel = DEB + 6 if rel is None else rel
        self.set_btn(1)
        await self.tick(hold)
        self.set_btn(0)
        await self.tick(rel)

    async def reset_pulse(self, n=4):
        self.set_rstn(0)
        await self.tick(n)
        self.set_rstn(1)
        await self.tick(6)

    def clear_events(self):
        self.events.clear()
        self.l15_events.clear()


async def setup(dut):
    b = Bench(dut)
    dut.CPU_RESETN.value = 0
    dut.BTNU.value = 0
    dut.SW.value = 0
    dut.UART_TXD_IN.value = 1
    b.set_rstn(0)
    b.start_clock()
    await b.tick(4)
    b.set_rstn(1)
    await b.tick(6)
    b.sampling = True
    await b.tick(4 * CPB)
    return b


def make_rng():
    seed = getattr(cocotb, "RANDOM_SEED", None)
    if seed is None:
        seed = getattr(cocotb, "random_seed", 1)
    return random.Random(int(seed))


# ======================================================================
# req: REQ-35
@cocotb.test()
async def test_top_identity(dut):
    """The simulated top is named t1_gray_stepper_top."""
    b = await setup(dut)
    name = getattr(dut, "_name", None) or str(dut)
    assert "t1_gray_stepper_top" in str(name), name
    b.check_led("after reset")


# req: REQ-13, REQ-14, REQ-15, REQ-16, REQ-17, REQ-18, REQ-23, REQ-24, REQ-29
@cocotb.test()
async def test_power_on_reset(dut):
    """Reset values read over the shell; LED is 0 after reset."""
    b = await setup(dut)
    assert b.led == 0
    assert await b.rd(R_GRAY) == 0
    assert await b.rd(R_BIN) == 0
    assert await b.rd(R_CTRL) == 0
    assert await b.rd(R_RATE) == 250
    assert await b.rd(R_STEPS) == 0
    await b.cmp_regs()


# req: REQ-15, REQ-16, REQ-17, REQ-18, REQ-13, REQ-14
@cocotb.test()
async def test_reset_mid_operation(dut):
    """Reset while BIN, AUTO, RATE and STEPS are all non-default: every register returns to its reset value."""
    b = await setup(dut)
    b.set_sw(0)
    await b.press()
    await b.press()
    await b.wr(R_BIN, 0x2A5)
    await b.wr(R_RATE, 0)
    await b.wr(R_CTRL, 1)
    await b.wr(R_RATE, 7)
    await b.tick(5)
    assert (b.led >> 15) == 1
    # reset with auto running (period 14): LED must show 0 and AUTO 0 afterwards
    await b.reset_pulse(5)
    assert b.led == 0, f"LED after reset {b.led:#06x}"
    assert await b.rd(R_BIN) == 0
    assert await b.rd(R_GRAY) == 0
    assert await b.rd(R_CTRL) == 0
    assert await b.rd(R_RATE) == 250
    assert await b.rd(R_STEPS) == 0
    await b.cmp_regs()
    # STEPS reset after more steps too
    await b.press()
    assert await b.rd(R_STEPS) == 1
    await b.reset_pulse(3)
    assert await b.rd(R_STEPS) == 0
    assert await b.rd(R_BIN) == 0


# req: REQ-19, REQ-20, REQ-16
@cocotb.test()
async def test_reset_counters(dut):
    """Tick and rate counters return to 0 on reset: nothing steps afterwards, and the first automatic step comes one
    full period (250*TICK_CYCLES) after the CTRL write."""
    b = await setup(dut)
    await b.wr(R_RATE, 3)
    await b.wr(R_CTRL, 1)
    await b.tick(40)   # the tick counter is part-way through a period
    await b.reset_pulse(4)
    b.clear_events()
    await b.tick(3 * 250 * TICK)
    assert not b.events, f"step after reset with AUTO=0: {b.events[:3]}"
    assert b.led == 0
    P = 250 * TICK
    b.clear_events()
    await b.wr(R_CTRL, 1)   # default RATE=250
    t_end = b.req_end
    while not b.events:
        await b.tick(1)
        assert b.t < t_end + 2 * P, "no automatic step after enabling AUTO at the default rate"
    first = b.events[0][0]
    assert P - 100 <= first - t_end <= P + 100, f"first step {first - t_end} clocks after the CTRL write, period {P}"
    await b.wr(R_CTRL, 0)


# req: REQ-21, REQ-22, REQ-15, REQ-16
@cocotb.test()
async def test_async_reset(dut):
    """Reset asserts with no clock edge (clock stopped), also as a glitch shorter than a clock; release is
    asynchronous to the clock and the design then runs normally."""
    b = await setup(dut)
    await b.wr(R_BIN, 0x2AA)
    await b.wr(R_RATE, 0)
    await b.wr(R_CTRL, 1)
    await b.tick(10)
    assert b.led == (b2g(0x2AA) | 0x8000), f"{b.led:#06x}"
    # 1. no clock at all
    b.stop_clock()
    await Timer(7, "ns")
    b.set_rstn(0)
    await Timer(1, "ns")
    assert int(dut.LED.value) == 0, f"LED {int(dut.LED.value):#06x} 1 ns after reset with the clock stopped"
    await Timer(5, "ns")
    b.start_clock()
    await b.tick(5)
    await RisingEdge(dut.CLK100MHZ)
    await Timer(3, "ns")        # release in the middle of a clock period
    b.set_rstn(1)
    await b.tick(9)
    assert b.led == 0
    assert await b.rd(R_BIN) == 0
    assert await b.rd(R_CTRL) == 0
    assert await b.rd(R_RATE) == 250
    # 2. a glitch of 2 ns between two clock edges
    await b.wr(R_BIN, 0x155)
    await b.wr(R_RATE, 0)
    await b.wr(R_CTRL, 1)
    await b.tick(4)
    assert b.led == (b2g(0x155) | 0x8000)
    await RisingEdge(dut.CLK100MHZ)
    await Timer(2, "ns")
    dut.CPU_RESETN.value = 0
    await Timer(2, "ns")
    dut.CPU_RESETN.value = 1
    await Timer(1, "ns")
    assert int(dut.LED.value) == 0, f"LED {int(dut.LED.value):#06x} after a reset glitch between clock edges"
    b.m.step({"CPU_RESETN": 0})
    await b.tick(10)
    await b.cmp_regs()
    assert b.led == 0
    # 3. the design works after the asynchronous release
    await b.press()
    b.check_led("after a press")
    assert b.led & 0x3FF == 1
    await b.cmp_regs()


# req: REQ-01, REQ-37, REQ-13, REQ-14, REQ-29
@cocotb.test()
async def test_button_up(dut):
    """Each accepted press with SW[15]=0 adds exactly 1; release gives no step."""
    b = await setup(dut)
    b.set_sw(0)
    await b.tick(6)
    b.chk1 = True
    for i in range(1, 12):
        b.clear_events()
        b.set_btn(1)
        await b.tick(DEB + 6)
        assert len(b.events) == 1, f"press {i}: {len(b.events)} LED events"
        assert b.events[0][2] == i
        b.set_btn(0)
        await b.tick(DEB + 12)
        assert len(b.events) == 1, "release produced a step"
        b.check_led(f"press {i}")
        assert b.led == b2g(i)
    await b.cmp_regs()
    assert await b.rd(R_STEPS) == 11
    # a long hold gives one step only
    b.clear_events()
    b.set_btn(1)
    await b.tick(10 * DEB)
    assert len(b.events) == 1
    b.set_btn(0)
    await b.tick(DEB + 10)
    assert len(b.events) == 1
    await b.cmp_regs()


# req: REQ-02
@cocotb.test()
async def test_button_down(dut):
    """Each accepted press with SW[15]=1 subtracts exactly 1, wrapping 0 -> 1023."""
    b = await setup(dut)
    b.set_sw(0x8000)
    await b.tick(6)
    b.chk1 = True
    exp = 0
    for i in range(1, 10):
        b.clear_events()
        await b.press()
        exp = (exp - 1) & 0x3FF
        assert len(b.events) == 1, f"press {i}: {len(b.events)} LED events"
        assert b.events[0][2] == exp
        b.check_led(f"press {i}")
        assert b.led == b2g(exp)
    await b.cmp_regs()
    assert await b.rd(R_BIN) == (1024 - 9)
    assert await b.rd(R_STEPS) == 9


# req: REQ-01, REQ-02, REQ-27
@cocotb.test()
async def test_direction_sampling(dut):
    """Direction is taken from SW[15] when the step is taken; SW[15] alone never steps; DIR reads SW[15]."""
    b = await setup(dut)
    await b.wr(R_BIN, 100)
    # SW[15] changes alone: no step
    b.clear_events()
    for v in (0x8000, 0x0000, 0xFFFF, 0x7FFF, 0x8000, 0):
        b.set_sw(v)
        await b.tick(10)
    assert not b.events, "SW[15] change caused a step"
    assert await b.rd(R_STEPS) == 0
    # DIR bit follows SW[15], other switches do not matter, write access ignored
    for v, d in ((0x7FFF, 0), (0x8000, 1), (0x0001, 0), (0xFFFF, 1), (0x0000, 0)):
        b.set_sw(v)
        await b.tick(8)
        ctrl = await b.rd(R_CTRL)
        assert ctrl == d << 8, f"SW={v:#06x} CTRL={ctrl:#x}"
        await b.cmp_regs([R_CTRL])
    b.set_sw(0)
    await b.tick(8)
    await b.wr(R_CTRL, 0x100)
    assert await b.rd(R_CTRL) == 0
    b.set_sw(0x8000)
    await b.tick(8)
    await b.wr(R_CTRL, 0x000)
    assert await b.rd(R_CTRL) == 0x100
    await b.wr(R_CTRL, 0xFFFFFFFE)
    assert await b.rd(R_CTRL) == 0x100
    # change SW[15] early in the debounce window of a press: the step uses the new value
    b.set_sw(0)
    await b.tick(8)
    await b.wr(R_BIN, 100)
    b.clear_events()
    b.set_btn(1)
    await b.tick(5)
    b.set_sw(0x8000)
    await b.tick(DEB + 10)
    b.set_btn(0)
    await b.tick(DEB + 10)
    assert len(b.events) == 1 and b.events[0][2] == 99, f"events {b.events}"
    # and the other way round
    b.clear_events()
    b.set_btn(1)
    await b.tick(5)
    b.set_sw(0)
    await b.tick(DEB + 10)
    b.set_btn(0)
    await b.tick(DEB + 10)
    assert len(b.events) == 1 and b.events[0][2] == 100, f"events {b.events}"
    b.check_led()
    await b.cmp_regs()


# req: REQ-03, REQ-01
@cocotb.test()
async def test_bounce(dut):
    """Bounces shorter than DEBOUNCE_CYCLES: isolated glitches give no step, a bouncing press gives one."""
    b = await setup(dut)
    b.set_sw(0)
    await b.tick(6)
    # isolated glitches of 1 .. DEB-2 clocks (a pulse of DEB-1 is at the edge of the rule and not asserted)
    b.clear_events()
    for g in range(1, DEB - 1):
        b.set_btn(1)
        await b.tick(g)
        b.set_btn(0)
        await b.tick(DEB + 8)
    assert not b.events, f"glitch caused a step: {b.events[:3]}"
    assert b.led == 0
    # a bouncing press: 1 step
    b.clear_events()
    for lvl, dur in ((1, 3), (0, 2), (1, 4), (0, 3), (1, 2), (0, 1), (1, 1), (0, 2)):
        b.set_btn(lvl)
        await b.tick(dur)
    b.set_btn(1)
    await b.tick(DEB + 10)
    assert len(b.events) == 1, f"bouncing press gave {len(b.events)} steps"
    # a bouncing release: no extra step
    for lvl, dur in ((0, 3), (1, 2), (0, 2), (1, 3), (0, 1), (1, 2)):
        b.set_btn(lvl)
        await b.tick(dur)
    b.set_btn(0)
    await b.tick(DEB + 10)
    assert len(b.events) == 1, f"bouncing release changed the count: {len(b.events)} events"
    # second bouncing press
    for lvl, dur in ((1, 2), (0, 2), (1, 3), (0, 1)):
        b.set_btn(lvl)
        await b.tick(dur)
    b.set_btn(1)
    await b.tick(DEB + 10)
    b.set_btn(0)
    await b.tick(DEB + 10)
    assert len(b.events) == 2, f"{len(b.events)} steps for two presses"
    b.check_led()
    assert await b.rd(R_STEPS) == 2
    assert await b.rd(R_BIN) == 2
    await b.cmp_regs()


# req: REQ-03, REQ-01
@cocotb.test()
async def test_button_latency(dut):
    """From a stable press to the LED change: DEBOUNCE_CYCLES plus at most 3 clocks (one clock of sampling margin)."""
    b = await setup(dut)
    b.set_sw(0)
    await b.tick(6)
    lats = []
    for i in range(4):
        b.clear_events()
        await b.tick(i)    # vary the phase relative to the clock-side logic
        t_set = b.t
        b.set_btn(1)
        await b.tick(DEB + 12)
        assert len(b.events) == 1
        lats.append(b.events[0][0] - t_set)
        b.set_btn(0)
        await b.tick(DEB + 12)
    for lat in lats:
        assert DEB <= lat <= DEB + 4, f"press to LED latency {lat} clocks, DEBOUNCE_CYCLES={DEB}"


# req: REQ-04, REQ-13, REQ-29
@cocotb.test()
async def test_auto_period(dut):
    """Automatic steps are exactly RATE*TICK_CYCLES clocks apart, up and down; AUTO off stops them; STEPS counts them."""
    b = await setup(dut)
    for rate, sw in ((3, 0), (25, 0x8000), (1, 0), (7, 0x8000)):
        P = rate * TICK
        sign = -1 if sw else 1
        b.set_sw(sw)
        await b.tick(6)
        await b.wr(R_CTRL, 0)
        await b.wr(R_RATE, rate)
        s0 = await b.rd(R_STEPS)
        b.clear_events()
        await b.wr(R_CTRL, 1)
        while len(b.events) < 8:
            await b.tick(1)
            assert b.t - b.req_end < 20 * P + 2000
        assert (b.led >> 15) == 1
        await b.wr(R_CTRL, 0)
        stop_t = b.req_end
        assert (b.led >> 15) == 0
        await b.tick(3 * P + 5)
        evs = b.events
        assert len(evs) >= 8
        assert all(e[0] <= stop_t + 20 for e in evs), "automatic step after AUTO was cleared"
        for e in evs:
            assert ((e[2] - e[1]) * sign) & 0x3FF == 1, f"step of {(e[2] - e[1]) & 0x3FF} in direction {sign}"
        for a, c in zip(evs, evs[1:]):
            assert c[0] - a[0] == P, f"RATE={rate}: steps {c[0] - a[0]} clocks apart, expected {P}"
        s1 = await b.rd(R_STEPS)
        assert (s1 - s0) & 0xFFFF == len(evs), f"STEPS {s0}->{s1}, {len(evs)} LED steps"


# req: REQ-04, REQ-28, REQ-26
@cocotb.test()
async def test_auto_rate_change(dut):
    """Changing RATE while running gives the new spacing; RATE=0 stops; AUTO and RATE read back."""
    b = await setup(dut)
    await b.wr(R_RATE, 3)
    await b.wr(R_CTRL, 1)
    assert await b.rd(R_CTRL) == 1
    await b.wr(R_RATE, 5)
    t_w = b.req_end
    b.clear_events()
    await b.tick(200)
    evs = [e for e in b.events if e[0] > t_w + 20]
    assert len(evs) >= 10
    for a, c in zip(evs, evs[1:]):
        assert c[0] - a[0] == 5 * TICK, f"spacing {c[0] - a[0]}"
    await b.wr(R_RATE, 0)
    t_w = b.req_end
    b.clear_events()
    await b.tick(400)
    assert not [e for e in b.events if e[0] > t_w + 20], "step after RATE was set to 0"
    assert await b.rd(R_CTRL) == 1
    assert await b.rd(R_RATE) == 0
    assert (b.led >> 15) == 1
    await b.wr(R_CTRL, 0)


# req: REQ-05, REQ-13
@cocotb.test()
async def test_rate_zero(dut):
    """RATE=0: AUTO=1 takes no step; RATE stays 0 until written."""
    b = await setup(dut)
    await b.wr(R_RATE, 0)
    b.clear_events()
    await b.wr(R_CTRL, 1)
    await b.tick(2000)
    assert (b.led >> 15) == 1
    assert not b.events, f"automatic step with RATE=0: {b.events[:3]}"
    assert await b.rd(R_STEPS) == 0
    assert await b.rd(R_RATE) == 0
    assert await b.rd(R_BIN) == 0
    b.set_sw(0x8000)
    await b.tick(1200)
    assert not b.events
    # a press still steps in this state
    await b.press()
    assert len(b.events) == 1 and b.events[0][2] == 1023
    await b.cmp_regs()
    await b.wr(R_CTRL, 0)


# req: REQ-06, REQ-07, REQ-04, REQ-01, REQ-02
@cocotb.test()
async def test_auto_with_button(dut):
    """Button presses in automatic mode, at every phase around an automatic step: each press adds one step,
    each automatic step still falls on its grid (t_a + k*RATE*TICK_CYCLES), none is lost, also when both coincide.
    Reading chosen where a press and an automatic step fall on one clock: both are taken (one event of 2 or
    two successive events)."""
    b = await setup(dut)
    for sw15 in (0, 1):
        sign = -1 if sw15 else 1
        rate = 25
        P = rate * TICK
        b.set_sw(sw15 << 15)
        await b.tick(6)
        await b.wr(R_CTRL, 0)
        await b.wr(R_RATE, rate)
        b.clear_events()
        await b.wr(R_CTRL, 1)
        assert b.events
        t_a = b.events[-1][0]
        n = 12
        k = -(-(b.t + 60 + DEB + 20 - t_a) // P)
        g0 = t_a + k * P
        for i in range(n):
            g = g0 + 3 * P * i
            S = g - DEB - 7 + i
            assert S > b.t
            await b.tick(S - b.t)
            b.set_btn(1)
            await b.tick(DEB + 10)
            b.set_btn(0)
        t_end = g0 + 3 * P * (n - 1) + 2 * P + 25
        await b.tick(t_end - b.t)
        grids = [t_a + j * P for j in range((t_end - t_a) // P + 1)]
        evs = [e for e in b.events if t_a <= e[0] <= t_end]
        by_t = {}
        for e in evs:
            assert e[0] not in by_t
            by_t[e[0]] = ((e[2] - e[1]) * sign) & 0x3FF
        for gt in grids:
            assert gt in by_t, f"no step at automatic grid point {gt} (period shifted or step lost)"
            assert by_t[gt] in (1, 2), f"step of {by_t[gt]} at grid point"
        for tt, d in by_t.items():
            if tt not in grids:
                assert d == 1, f"non-grid step of {d} at {tt}"
        total = sum(by_t.values())
        assert total == len(grids) + n, f"{total} steps, expected {len(grids)} automatic + {n} presses"
        await b.wr(R_CTRL, 0)
        await b.tick(2 * P)


async def auto_sweep(b, sw15):
    sign = -1 if sw15 else 1
    b.set_sw(sw15 << 15)
    await b.tick(6)
    await b.wr(R_CTRL, 0)
    await b.wr(R_RATE, 1)       # period TICK_CYCLES = 2 clocks
    await b.wr(R_BIN, 0)
    await b.tick(4)
    b.clear_events()
    b.chk1 = True
    await b.wr(R_CTRL, 1)
    while len(b.events) < 1200:
        await b.tick(50)
    await b.wr(R_CTRL, 0)
    b.chk1 = False
    evs = list(b.events)
    P = 1 * TICK
    prev_bin = 0
    visited = {0}
    wraps = 0
    for e in evs:
        assert e[1] == prev_bin
        assert ((e[2] - e[1]) * sign) & 0x3FF == 1, f"step {e}"
        assert popcount(e[3]) == 1
        visited.add(e[2])
        if (sign == 1 and e[1] == 1023 and e[2] == 0) or (sign == -1 and e[1] == 0 and e[2] == 1023):
            wraps += 1
        prev_bin = e[2]
    for a, c in zip(evs, evs[1:]):
        assert c[0] - a[0] == P, f"steps {c[0] - a[0]} apart, expected {P}"
    assert len(visited) == 1024, f"visited {len(visited)} codes"
    assert wraps >= 1


# req: REQ-08, REQ-09, REQ-11
@cocotb.test()
async def test_gray_sweep_auto_up(dut):
    """More than 1024 consecutive up steps (automatic, period 2): each changes exactly one LED[9:0] bit, every code
    visited, wrap 1023 -> 0 included."""
    b = await setup(dut)
    await auto_sweep(b, 0)


# req: REQ-08, REQ-10, REQ-12
@cocotb.test()
async def test_gray_sweep_auto_down(dut):
    """More than 1024 consecutive down steps: one bit per step, every code, wrap 0 -> 1023 included."""
    b = await setup(dut)
    await auto_sweep(b, 1)


async def button_sweep(b, sw15):
    sign = -1 if sw15 else 1
    b.set_sw(sw15 << 15)
    await b.tick(6)
    b.check_led()
    prev = 0
    visited = {0}
    b.clear_events()
    b.chk1 = True
    for i in range(1024):
        await b.press(DEB + 6, DEB + 6)
        cur = g2b(b.led & 0x3FF)
        assert cur == (prev + sign) & 0x3FF, f"step {i}: {prev}->{cur}"
        assert popcount(b2g(cur) ^ b2g(prev)) == 1
        b.check_led(f"step {i}")
        assert len(b.events) == i + 1
        visited.add(cur)
        prev = cur
    b.chk1 = False
    assert len(visited) == 1024
    assert prev == 0
    assert await b.rd(R_STEPS) == 1024
    await b.cmp_regs()


# req: REQ-01, REQ-08, REQ-09, REQ-11
@cocotb.test()
async def test_gray_sweep_button_up(dut):
    """All 1024 up steps by BTNU, each checked for one LED bit and against the model."""
    b = await setup(dut)
    await button_sweep(b, 0)


# req: REQ-02, REQ-08, REQ-10, REQ-12
@cocotb.test()
async def test_gray_sweep_button_down(dut):
    """All 1024 down steps by BTNU, each checked for one LED bit and against the model."""
    b = await setup(dut)
    await button_sweep(b, 1)


# req: REQ-09, REQ-10, REQ-08
@cocotb.test()
async def test_wrap_points(dut):
    """Wrap 1023 -> 0 and 0 -> 1023 by button, one LED bit each, starting from shell-written BIN."""
    b = await setup(dut)
    b.set_sw(0)
    await b.tick(6)
    await b.wr(R_BIN, 1021)
    await b.tick(4)
    b.chk1 = True
    seq = []
    for _ in range(5):
        await b.press()
        seq.append(g2b(b.led & 0x3FF))
        b.check_led()
    assert seq == [1022, 1023, 0, 1, 2], seq
    b.chk1 = False
    b.set_sw(0x8000)
    await b.tick(6)
    await b.wr(R_BIN, 2)
    await b.tick(4)
    b.chk1 = True
    seq = []
    for _ in range(5):
        await b.press()
        seq.append(g2b(b.led & 0x3FF))
        b.check_led()
    assert seq == [1, 0, 1023, 1022, 1021], seq
    assert popcount(b2g(1023) ^ b2g(0)) == 1
    assert await b.rd(R_GRAY) == b2g(1021)
    b.chk1 = False
    await b.cmp_regs()


# req: REQ-13, REQ-14, REQ-26
@cocotb.test()
async def test_led_outputs(dut):
    """LED[15] equals AUTO, LED[14:10] stay 0 for BIN across its range (checked on every clock)."""
    b = await setup(dut)
    await b.wr(R_RATE, 0)
    for v in (0x3FF, 0x200, 0x155, 0x2AA, 0x000):
        for auto in (1, 0, 1, 0):
            await b.wr(R_CTRL, auto)
            await b.tick(3)
            assert (b.led >> 15) == auto
            assert (b.led >> 10) & 0x1F == 0
        await b.wr(R_BIN, v)
        await b.tick(3)
        assert b.led & 0x3FF == b2g(v)
        assert (b.led >> 10) & 0x1F == 0
        b.check_led()
    await b.wr(R_CTRL, 0xFFFFFFFF)
    await b.tick(3)
    assert b.led >> 15 == 1
    await b.wr(R_CTRL, 0xFFFFFFFE)
    await b.tick(3)
    assert b.led >> 15 == 0
    await b.cmp_regs()


# req: REQ-23, REQ-24, REQ-25, REQ-26, REQ-27, REQ-28, REQ-29, REQ-31, REQ-32, REQ-38, REQ-39
@cocotb.test()
async def test_registers_access(dut):
    """Register map through the shell against the model: reads, masks, RO and unmapped writes ignored."""
    b = await setup(dut)
    await b.cmp_regs()
    b.set_sw(0)
    await b.tick(6)
    for _ in range(3):
        await b.press()
    assert await b.rd(R_STEPS) == 3
    # BIN writes: value masked to 10 bits, STEPS untouched
    for v in (0, 1, 0x3FF, 0x400, 0x7FF, 0xFFFFFFFF, 0x80000001, 0x155, 0x2AA, 0x3FE):
        await b.wr(R_BIN, v)
        await b.tick(3)
        b.check_led(f"BIN={v:#x}")
        assert await b.rd(R_BIN) == v & 0x3FF
        assert await b.rd(R_GRAY) == b2g(v & 0x3FF)
        assert await b.rd(R_STEPS) == 3, "BIN write changed STEPS"
    await b.cmp_regs()
    # read-only registers
    await b.wr(R_GRAY, 0x3FF)
    await b.wr(R_GRAY, 0)
    await b.wr(R_STEPS, 0xFFFF)
    await b.wr(R_STEPS, 0)
    await b.tick(3)
    await b.cmp_regs()
    assert await b.rd(R_STEPS) == 3
    assert await b.rd(R_BIN) == 0x3FE
    # CTRL (RATE=0 so AUTO does not step)
    await b.wr(R_RATE, 0)
    for v in (1, 0x100, 0x101, 0xFFFFFFFF, 0xFFFFFFFE, 0x2, 0):
        await b.wr(R_CTRL, v)
        await b.tick(3)
        assert (b.led >> 15) == (v & 1)
        assert await b.rd(R_CTRL) == (v & 1)
        await b.cmp_regs([R_CTRL])
    # RATE
    for v in (0xFFFF, 0x12345, 0x10000, 0xFFFFFFFF, 1, 0, 250):
        await b.wr(R_RATE, v)
        r = await b.rd(R_RATE)
        assert r == v & 0xFFFF, f"RATE write {v:#x} read {r:#x}"
        await b.cmp_regs([R_RATE])
    # DIR bit
    b.set_sw(0xFFFF)
    await b.tick(6)
    assert await b.rd(R_CTRL) == 0x100
    b.set_sw(0)
    await b.tick(6)
    # unmapped window offsets
    for o in (5, 6, 7, 8, 0x10, 0x20, 0x40, 0x7E, 0x7F):
        assert await b.rd(o) == 0, f"offset {o:#x}"
        await b.wr(o, 0xFFFFFFFF)
        assert await b.rd(o) == 0, f"offset {o:#x} after write"
    await b.cmp_regs()
    assert b.led & 0x3FF == b2g(0x3FE)


# req: REQ-33, REQ-34, REQ-36
@cocotb.test()
async def test_shell_protocol(dut):
    """Design ID GRAY, line protocol bytes of PROTOCOL.md, error codes, BUILD_STAMP parameter, SCRATCH."""
    b = await setup(dut)
    resp = await b.raw(bytes.fromhex("A5 01 00 00 00 00 00 01"))
    body = bytes([0x00, 0x59, 0x41, 0x52, 0x47])
    assert resp == bytes([0x5A]) + body + bytes([xor8(body)]), resp.hex()
    st, d = await b.xfer(1, 0x00)
    assert st == 0 and d == 0x47524159, f"ID {d:#x}"
    assert d.to_bytes(4, "big") == b"GRAY"
    st, d = await b.xfer(1, 0x01)
    assert st == 0 and (d >> 16) == 1, f"shell version {d:#x}"
    st, d = await b.xfer(1, 0x02)
    assert st == 0 and d == PARAMS["BUILD_STAMP"], f"BUILD_STAMP {d:#x}"
    resp = await b.raw(bytes.fromhex("A5 02 03 78 56 34 12 09"))
    assert resp == bytes.fromhex("5A 00 78 56 34 12 08"), resp.hex()
    st, d = await b.xfer(1, 0x03)
    assert st == 0 and d == 0x12345678
    # bad checksum
    resp = await b.raw(bytes.fromhex("A5 01 00 00 00 00 00 55"))
    assert resp == bytes.fromhex("5A 01 00 00 00 00 01"), resp.hex()
    # write to the read-only ID
    resp = await b.raw(bytes.fromhex("A5 02 00 00 00 00 00 02"))
    assert resp == bytes.fromhex("5A 04 00 00 00 00 04"), resp.hex()
    st, d = await b.xfer(1, 0x00)
    assert d == 0x47524159
    # reserved address, bad command
    st, d = await b.xfer(1, 0x06)
    assert st == 3 and d == 0
    st, d = await b.xfer(7, 0x80)
    assert st == 2 and d == 0
    # window access works and a frame after an error is answered
    st, d = await b.xfer(1, 0x83)
    assert st == 0 and d == 250
    assert b.frame_err == 0
    await b.cmp_regs()


# req: REQ-25, REQ-26, REQ-28
@cocotb.test()
async def test_shell_write_latency(dut):
    """The LED changes within 2 clocks of the accepted write (the response starts after the write; allow 3)."""
    b = await setup(dut)
    await b.wr(R_RATE, 0)
    b.clear_events()
    await b.wr(R_BIN, 0x155)
    assert b.events, "no LED change after the BIN write"
    te = b.events[0][0]
    assert b.req_start < te
    assert b.first_start is not None
    assert te <= b.first_start + 3, f"LED changed at {te}, response starts at {b.first_start}"
    b.clear_events()
    await b.wr(R_CTRL, 1)
    assert b.l15_events, "LED[15] did not change after the CTRL write"
    assert b.l15_events[0][1] == 1
    assert b.l15_events[0][0] <= b.first_start + 3, "LED[15] late"
    await b.wr(R_CTRL, 0)
    assert b.l15_events[-1][1] == 0


# req: REQ-30, REQ-29
@cocotb.test()
async def test_steps_wrap(dut):
    """STEPS counts automatic steps (period 2) through 65535 -> 0 and agrees with elapsed time modulo 65536."""
    b = await setup(dut)
    await b.wr(R_RATE, 1)
    await b.wr(R_CTRL, 1)
    s_prev = await b.rd(R_STEPS)
    t_prev = b.req_end
    wrapped = False
    for _ in range(12):
        rem = 65536 - s_prev
        wait = 40000 if rem * TICK > 42000 else max(0, rem * TICK + 300 - 1300)
        if wait > 0:
            await ClockCycles(dut.CLK100MHZ, wait)
            b.t += wait
        s_new = await b.rd(R_STEPS)
        t_new = b.req_end
        assert s_new < 65536
        exp = (s_prev + (t_new - t_prev) // TICK) & 0xFFFF
        diff = (s_new - exp + 32768) % 65536 - 32768
        assert abs(diff) <= 4, f"STEPS {s_prev}->{s_new} in {t_new - t_prev} clocks, expected about {exp}"
        if s_new < s_prev:
            wrapped = True
            assert s_new < 3000
            break
        s_prev, t_prev = s_new, t_new
    assert wrapped, "STEPS never wrapped"
    await b.wr(R_CTRL, 0)
    s_a = await b.rd(R_STEPS)
    await b.tick(50)
    assert await b.rd(R_STEPS) == s_a


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-13, REQ-14, REQ-15, REQ-23, REQ-24, REQ-25, REQ-26, REQ-27, REQ-28, REQ-29, REQ-31, REQ-32, REQ-39
@cocotb.test()
async def test_random_traffic(dut):
    """Constrained-random mix of presses (with bounce), SW changes, shell reads and writes, compared with the model.
    AUTO and a non-zero RATE are never active together (the automatic phase is checked by the directed tests)."""
    b = await setup(dut)
    rng = make_rng()
    auto = 0
    rate = 250
    classes = (0, 1, 0x3FF, 0x400, 0xFFFFFFFF)
    for it in range(45):
        op = rng.choice(["press", "press", "press", "bin", "ctrl", "rate", "sw", "read", "read", "unmapped", "bounce"])
        if op == "press":
            await b.press(DEB + rng.randint(4, 10), DEB + rng.randint(4, 10))
        elif op == "bounce":
            for _ in range(rng.randint(1, 3)):
                b.set_btn(1)
                await b.tick(rng.randint(1, 3))
                b.set_btn(0)
                await b.tick(rng.randint(1, 3))
            await b.tick(DEB + 8)
        elif op == "bin":
            v = rng.choice(classes) if rng.random() < 0.4 else rng.getrandbits(32)
            await b.wr(R_BIN, v)
        elif op == "ctrl":
            v = rng.choice(classes) if rng.random() < 0.3 else rng.getrandbits(32)
            if rate != 0:
                v &= ~1
            auto = v & 1
            await b.wr(R_CTRL, v)
        elif op == "rate":
            v = rng.choice(classes + (250, 0xFFFF)) if rng.random() < 0.6 else rng.getrandbits(32)
            if auto and (v & 0xFFFF) != 0:
                v = 0
            rate = v & 0xFFFF
            await b.wr(R_RATE, v)
        elif op == "sw":
            b.set_sw(rng.getrandbits(16))
            await b.tick(8)
        elif op == "read":
            o = rng.randint(0, 4)
            v = await b.rd(o)
            assert v == b.m.read_reg(o), f"iteration {it}: register {o} read {v:#x}, model {b.m.read_reg(o):#x}"
        else:
            o = rng.randint(5, 0x7F)
            assert await b.rd(o) == 0
            await b.wr(o, rng.getrandbits(32))
        await b.tick(4)
        b.check_led(f"iteration {it} op {op}")
    await b.cmp_regs()
