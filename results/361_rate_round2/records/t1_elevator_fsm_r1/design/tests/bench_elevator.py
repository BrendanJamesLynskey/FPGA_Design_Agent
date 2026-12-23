"""cocotb bench for t1_elevator_fsm_top: lockstep comparison of LED with model.py on every clock,
register reads/writes over the test-shell UART, explicit spec literals for the key behaviours.

Clocking convention: inputs are driven ~1 ns after a rising edge, outputs are sampled ~1 ns after the next one;
the model is stepped once per clock with the inputs that were applied to that edge.

Shell writes: the call lands in the design at a fixed number of clocks (DELTA) after the first request bit is
driven.  DELTA is calibrated once with a write to an idle lift; the model write_reg is applied at that clock.

Boundary reading (call landing exactly when the door opens or closes): not asserted explicitly, the model's
reading is compared in lockstep; every other landing offset is asserted explicitly (test_call_ignored_door_open).
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

import model  # noqa: E402,F401
from model import Model  # noqa: E402

PARAMS = dict(FLOOR_CYCLES=2, DOOR_CYCLES=2, CLKS_PER_BIT=4, TIMEOUT_CYCLES=2000)
F = PARAMS["FLOOR_CYCLES"]
D = PARAMS["DOOR_CYCLES"]
CPB = PARAMS["CLKS_PER_BIT"]
WIN = 0x80
DELTA = None  # clocks from first request bit to the call landing (calibrated)


def SW(k):
    """switch bit for floor k"""
    return 1 << (k + 1)


def frame(cmd, addr, data=0):
    body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
    c = 0
    for x in body:
        c ^= x
    return bytes([0xA5]) + body + bytes([c])


def uart_bits(data):
    out = []
    for byte in data:
        out += [0] + [(byte >> i) & 1 for i in range(8)] + [1]
    return [b for b in out for _ in range(CPB)]


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = Model(**PARAMS)
        self.sw = 0
        self.rst = 0
        self.n = 0
        self.txq = []
        self.rx_cnt = None
        self.rx_bits = []
        self.rx_bytes = []
        self.wr_at = None
        self.wr_val = 0
        self.window = None
        self.win_off = 0
        self.led = 0
        self.watch = False
        self.first_change = None
        self.clear_events()

    def clear_events(self):
        self.stops = []
        self.door_rise = []
        self.move_lit = 0
        self.door_lit = 0
        self.move_runs = []
        self.door_runs = []
        self.cur_move = 0
        self.cur_door = 0

    @classmethod
    async def create(cls, dut):
        global DELTA
        b = cls(dut)
        dut.SW.value = 0
        dut.CPU_RESETN.value = 0
        dut.UART_TXD_IN.value = 1
        cocotb.start_soon(Clock(dut.CLK100MHZ, 10, "ns").start(start_high=False))
        await b.reset_seq(check=False)
        if DELTA is None:
            b.watch = True
            _, _, _, t0 = await b.xact(2, WIN + 2, 0x8, check=False)
            assert b.first_change is not None, "calibration write never produced a call"
            DELTA = b.first_change - t0
            assert 1 <= DELTA < 2000, DELTA
            b.watch = False
            b.m = Model(**PARAMS)
            b.sw = 0
        await b.reset_seq()
        b.clear_events()
        return b

    # ---------------------------------------------------------------- clocking
    def read_led(self, check):
        try:
            return int(self.dut.LED.value)
        except ValueError:
            if check:
                raise AssertionError("LED not resolvable (X/Z) at clock %d" % self.n)
            return 0

    async def tick(self, sw=None, rst=None, check=True):
        if sw is not None:
            self.sw = sw & 0xFFFF
        if rst is not None:
            self.rst = rst
        d = self.dut
        d.UART_TXD_IN.value = self.txq.pop(0) if self.txq else 1
        d.SW.value = self.sw
        d.CPU_RESETN.value = self.rst
        await RisingEdge(d.CLK100MHZ)
        await Timer(1, "ns")
        idx = self.n
        self.n += 1
        if self.wr_at is not None and idx == self.wr_at:
            self.m.write_reg(2, self.wr_val)
            self.wr_at = None
        exp = self.m.step({"SW": self.sw, "CPU_RESETN": self.rst})
        led = self.read_led(check)
        prev = self.led
        self.led = led
        if self.window is not None:
            self.window.add(self.m.read_reg(self.win_off))
        if self.watch and self.first_change is None and (led >> 4) & 0xF:
            self.first_change = idx
        if led & 0x4000:
            self.move_lit += 1
            self.cur_move += 1
        elif self.cur_move:
            self.move_runs.append(self.cur_move)
            self.cur_move = 0
        if led & 0x8000:
            self.door_lit += 1
            self.cur_door += 1
            if not prev & 0x8000:
                self.stops.append(self.floor())
                self.door_rise.append(idx)
        elif self.cur_door:
            self.door_runs.append(self.cur_door)
            self.cur_door = 0
        try:
            rv = int(d.UART_RXD_OUT.value)
        except ValueError:
            rv = 1
        if self.rx_cnt is None:
            if rv == 0:
                self.rx_cnt = 0
                self.rx_bits = []
        else:
            self.rx_cnt += 1
        if self.rx_cnt is not None and self.rx_cnt % CPB == CPB // 2:
            self.rx_bits.append(rv)
            if len(self.rx_bits) == 10:
                bits = self.rx_bits
                if bits[0] == 0 and bits[9] == 1:
                    self.rx_bytes.append(sum(bits[1 + i] << i for i in range(8)))
                self.rx_cnt = None
        if check:
            assert led == exp["LED"], (
                "LED mismatch at clock %d: rtl=0x%04x model=0x%04x (model floor=%d state=%d pending=0x%x)"
                % (idx, led, exp["LED"], self.m.floor, self.m.state, self.m.pending))
            assert bin(led & 0xF).count("1") == 1, "LED[3:0] not one-hot at clock %d" % idx
            assert led & 0x3F00 == 0, "unused LEDs lit at clock %d" % idx
            assert not (led & 0x4000 and led & 0x8000), "moving and door both lit"
        return led

    def floor(self):
        return (self.led & 0xF).bit_length() - 1

    async def idle(self, n, sw=None, check=True):
        for i in range(n):
            await self.tick(sw=sw if i == 0 else None, check=check)

    async def until(self, pred, maxn=3000, check=True):
        for _ in range(maxn):
            if pred(self):
                return
            await self.tick(check=check)
        assert pred(self), "timeout waiting for condition"

    async def settle(self, quiet=6, maxn=4000, check=True):
        q = 0
        for _ in range(maxn):
            await self.tick(check=check)
            q = q + 1 if (self.led & 0xC0F0) == 0 else 0
            if q >= quiet:
                return
        raise AssertionError("lift did not settle")

    async def reset_seq(self, n_low=3, n_high=4, check=True):
        for _ in range(n_low):
            await self.tick(rst=0, check=check)
        for _ in range(n_high):
            await self.tick(rst=1, check=check)
        self.clear_events()

    async def pulse(self, floors, hold=3):
        mask = sum(SW(k) for k in floors)
        await self.tick(sw=self.sw | mask)
        for _ in range(hold - 1):
            await self.tick()
        await self.tick(sw=self.sw & ~mask)

    # ------------------------------------------------------------------ shell
    async def xact(self, cmd, addr, data=0, drv=None, check=True):
        self.txq = uart_bits(frame(cmd, addr, data))
        self.rx_bytes = []
        self.rx_cnt = None
        t0 = self.n
        if cmd == 1 and addr >= WIN:
            self.win_off = addr - WIN
            self.window = {self.m.read_reg(self.win_off)}
        if cmd == 2 and addr == WIN + 2 and DELTA is not None:
            self.wr_at = t0 + DELTA
            self.wr_val = data
        i = 0
        while len(self.rx_bytes) < 7:
            await self.tick(sw=drv(self, i) if drv else None, check=check)
            i += 1
            assert i < 4000, "no response from the shell"
        r = self.rx_bytes[:7]
        assert r[0] == 0x5A, r
        c = 0
        for x in r[1:6]:
            c ^= x
        assert c == r[6], "response checksum"
        win = self.window
        self.window = None
        for j in range(2 * CPB):
            await self.tick(sw=drv(self, i + j) if drv else None, check=check)
        assert self.wr_at is None or cmd != 2, "shell write never landed"
        return r[1], int.from_bytes(bytes(r[2:6]), "little"), win, t0

    async def reg(self, off, drv=None):
        st, val, win, _ = await self.xact(1, WIN + off, drv=drv)
        assert st == 0, "status %d reading window %d" % (st, off)
        assert val in win, "reg %d read %d, model values over the access %s" % (off, val, sorted(win))
        return val

    async def shell_call(self, mask):
        st, val, _, _ = await self.xact(2, WIN + 2, mask)
        assert st == 0 and val == mask, (st, val)


# ====================================================================== tests

# req: REQ-07, REQ-13, REQ-15, REQ-16, REQ-20, REQ-22, REQ-23, REQ-27
@cocotb.test()
async def test_reset_values_and_registers(dut):
    b = await Bench.create(dut)
    assert b.led == 0x0001, "after reset: floor 0, door shut, no calls"
    for _ in range(30):  # idle lift with no calls stays put, door shut
        await b.tick()
        assert b.led == 0x0001
    for off in range(5):
        assert await b.reg(off) == 0, "reset value of register %d" % off
    st, v, _, _ = await b.xact(1, 0x00)
    assert st == 0 and v == 0x454C4556, "DESIGN_ID must read ELEV, got 0x%08x" % v
    st, v, _, _ = await b.xact(1, 0x01)
    assert st == 0 and v == 0x00010001
    for addr in (0x85, 0x86, 0x90, 0xFF):
        assert await b.reg(addr - WIN) == 0, "unmapped offset reads 0"
    for off in (0, 1, 3, 4, 5, 0x10, 0x7F):  # RO and unmapped writes ignored
        await b.xact(2, WIN + off, 0xFFFFFFFF)
    for off in range(5):
        assert await b.reg(off) == 0
    assert b.led == 0x0001


# req: REQ-01, REQ-10, REQ-29
@cocotb.test()
async def test_switch_edge_calls(dut):
    b = await Bench.create(dut)
    # switches other than SW[4:1] never place a call
    for sw in (0x0001, 0x0020, 0x8000, 0x7FE0, 0xFFE1):
        for _ in range(5):
            await b.tick(sw=sw)
            assert b.led == 0x0001, "unused switch changed the lift"
    await b.idle(5, sw=0)
    for k in (1, 3, 2, 0, 3, 0):
        fl = b.floor()
        raise_idx = b.n
        await b.tick(sw=b.sw | SW(k))
        seen = None
        for _ in range(6):
            if (b.led >> (4 + k)) & 1 or b.led & 0x8000:
                seen = seen or b.n - 1
            await b.tick()
        assert seen is not None, "call %d not seen on LED[7:4]" % k
        assert 2 <= seen - raise_idx <= 5, "switch to call LED latency %d" % (seen - raise_idx)
        await b.tick(sw=0)
        await b.settle()
        assert b.floor() == k, "lift ends at called floor %d from %d" % (k, fl)
    # all four at once: calls 1..3 visible together on LED[7:5]
    await b.tick(sw=SW(0) | SW(1) | SW(2) | SW(3))
    mx = 0
    for _ in range(8):
        await b.tick()
        mx |= (b.led >> 4) & 0xF
    assert mx & 0xE == 0xE, "calls 1..3 visible on LED[7:5] (saw 0x%x)" % mx
    await b.tick(sw=0)
    await b.settle()
    assert b.led == 0x0001 << b.floor()


# req: REQ-02
@cocotb.test()
async def test_held_switch_one_call(dut):
    b = await Bench.create(dut)
    await b.tick(sw=SW(2))  # held up
    await b.idle(120)
    assert b.stops == [2], "held switch gives one visit, got %s" % b.stops
    assert b.led == 0x0004 and b.move_runs == [2 * F]
    await b.tick(sw=0)
    await b.idle(6)
    await b.tick(sw=SW(2))  # down and up again: a second call (idle at that floor -> door reopens)
    await b.idle(60)
    assert b.stops == [2, 2], b.stops
    # other switches held as well: one visit each, then nothing more
    await b.tick(sw=SW(2) | SW(0) | SW(3))
    await b.idle(200)
    n_after = len(b.stops)
    assert sorted(b.stops[2:]) == [0, 3], b.stops
    await b.idle(100)
    assert len(b.stops) == n_after, "held switches placed no further call"
    assert (b.led >> 4) & 0xF == 0


# req: REQ-03, REQ-04
@cocotb.test()
async def test_direction_rules(dut):
    b = await Bench.create(dut)
    # S0: keep going up through 1,2,3 then reverse and serve 2,1,0
    await b.pulse([1, 2, 3])
    await b.settle()
    assert b.stops == [1, 2, 3], b.stops
    assert await b.reg(1) == 0
    await b.pulse([2, 1, 0])
    await b.settle()
    assert b.stops == [1, 2, 3, 2, 1, 0], b.stops
    assert await b.reg(1) == 1, "DIR down after the downward run"
    # S1: arrived at 2 going up; calls 3 and 1: 3 first (keep direction), then 1
    await b.reset_seq()
    await b.pulse([2])
    await b.settle()
    await b.pulse([1, 3])
    await b.settle()
    assert b.stops == [2, 3, 1], b.stops
    assert await b.reg(1) == 1
    # S2: arrived at 2 going down; calls 3 and 1: 1 first
    await b.reset_seq()
    await b.pulse([3])
    await b.settle()
    await b.pulse([2])
    await b.settle()
    await b.pulse([3, 1])
    await b.settle()
    assert b.stops == [3, 2, 1, 3], b.stops
    # S3: arrived at 1 going up; calls 0 and 2: 2 first
    await b.reset_seq()
    await b.pulse([1])
    await b.settle()
    await b.pulse([0, 2])
    await b.settle()
    assert b.stops == [1, 2, 0], b.stops
    # S4: arrived at 1 going down; calls 0 and 2: 0 first (a call waits until reached)
    await b.reset_seq()
    await b.pulse([2])
    await b.settle()
    await b.pulse([1])
    await b.settle()
    await b.pulse([0, 2])
    await b.settle()
    assert b.stops == [2, 1, 0, 2], b.stops
    # S5: calls placed while moving (the model decides the order, lockstep)
    await b.reset_seq()
    await b.pulse([3])
    await b.until(lambda x: x.led & 0x4000)
    await b.pulse([0, 2, 1])
    await b.settle()
    assert b.led & 0xF0 == 0


# req: REQ-05, REQ-06, REQ-08, REQ-09, REQ-10, REQ-11
@cocotb.test()
async def test_travel_and_door_timing(dut):
    b = await Bench.create(dut)
    await b.pulse([1])
    await b.settle()
    assert b.move_runs == [F] and b.door_runs == [D], (b.move_runs, b.door_runs)
    await b.pulse([3])
    await b.settle()
    assert b.move_runs == [F, 2 * F], b.move_runs
    assert b.door_runs == [D, D]
    await b.pulse([0])
    await b.settle()
    assert b.move_runs == [F, 2 * F, 3 * F], b.move_runs
    assert b.door_runs == [D, D, D]
    assert b.move_lit == 6 * F and b.door_lit == 3 * D
    st = await b.reg(3)
    assert st == 0
    assert b.led == 0x0001, "settled: floor 0 only, door shut, not moving"


# req: REQ-24, REQ-25
@cocotb.test()
async def test_idle_call_current_floor(dut):
    b = await Bench.create(dut)
    await b.pulse([0])  # idle at floor 0, door shut
    await b.settle()
    assert b.stops == [0] and b.door_runs == [D] and b.move_runs == [] and b.move_lit == 0
    assert await b.reg(3) == 0 and await b.reg(4) == 0
    await b.pulse([2])
    await b.settle()
    assert await b.reg(4) == 2
    b.clear_events()
    await b.pulse([2])
    await b.settle()
    assert b.stops == [2] and b.door_runs == [D] and b.move_lit == 0
    assert await b.reg(4) == 2 and await b.reg(0) == 2
    b.clear_events()
    await b.shell_call(0x4)  # same through the shell
    await b.settle()
    assert b.stops == [2] and b.door_runs == [D] and b.move_lit == 0
    assert await b.reg(4) == 2


# req: REQ-26
@cocotb.test()
async def test_call_ignored_door_open(dut):
    b = await Bench.create(dut)
    # measure the fixed delays
    await b.idle(4, sw=0)
    b.watch, b.first_change = True, None
    s = b.n
    await b.tick(sw=SW(1))
    await b.tick(sw=0)
    await b.settle()
    L = b.first_change - s
    a = b.door_rise[0] - s
    b.watch = False
    await b.reset_seq()
    b.watch, b.first_change = True, None
    t0 = b.n
    await b.shell_call(0x2)
    W = b.first_change
    assert W == t0 + DELTA
    a2 = b.door_rise[0] - W
    b.watch = False
    await b.settle()

    # p = clocks between the door opening and the second call landing. p == 0 and p == D are the boundary
    # clocks (decided by the model, lockstep only); every other offset is asserted explicitly.
    def expect(p):
        if p <= -1 or 1 <= p <= D - 1:
            return [1]
        if p >= D + 1:
            return [1, 1]
        return None

    # (S) first call by switch, second by shell write landing p clocks after the door opened
    # (for p < 0 the shell call lands first and opens the door earlier than the switch alone would)
    for p in range(-3, D + 4):
        await b.reset_seq()
        t0 = b.n
        Wl = t0 + DELTA
        s0 = Wl - a - p
        assert s0 > t0

        def drv(bb, i, s0=s0, t0=t0):
            idx = t0 + i
            if idx == s0:
                return bb.sw | SW(1)
            if idx == s0 + 3:
                return bb.sw & ~SW(1)
            return None
        await b.xact(2, WIN + 2, 0x2, drv=drv)
        await b.settle()
        assert b.door_rise[0] <= s0 + a
        if p >= 0:
            assert b.door_rise[0] == s0 + a
        e = expect(p)
        if e is not None:
            assert b.stops == e, "shell call landing %d after door opened: stops %s" % (p, b.stops)
        assert b.led == 0x0002
    # (W) first call by shell write, second by switch landing p clocks after the door opened
    for p in range(1, D + 4):
        await b.reset_seq()
        t0 = b.n
        Wl = t0 + DELTA
        A = Wl + a2
        r = A + p - L
        if r <= Wl:
            continue

        def drv2(bb, i, r=r, t0=t0):
            idx = t0 + i
            if idx == r:
                return bb.sw | SW(1)
            if idx == r + 3:
                return bb.sw & ~SW(1)
            return None
        await b.xact(2, WIN + 2, 0x2, drv=drv2)
        await b.settle()
        assert b.door_rise[0] == A
        e = expect(p)
        if e is not None:
            assert b.stops == e, "switch call landing %d after door opened: stops %s" % (p, b.stops)
        assert (b.led >> 4) & 0xF == 0
    # while the door is open other floors can still be called
    await b.reset_seq()
    await b.pulse([1])
    await b.until(lambda x: x.led & 0x8000)
    await b.tick(sw=SW(3))
    await b.tick(sw=0)
    await b.settle()
    assert b.stops[:2] == [1, 3], b.stops


# req: REQ-14, REQ-30
@cocotb.test()
async def test_shell_writes_place_calls(dut):
    b = await Bench.create(dut)
    await b.shell_call(0x8)
    await b.settle()
    assert b.stops == [3] and b.floor() == 3
    assert await b.reg(2) == 0 and await b.reg(4) == 3
    await b.shell_call(0x5)  # floors 0 and 2, lift at 3 going up: reverse, 2 then 0
    await b.settle()
    assert b.stops == [3, 2, 0], b.stops
    for k in (0, 1, 2, 3, 1, 3, 0):
        b.clear_events()
        await b.shell_call(1 << k)
        await b.settle()
        assert b.stops == [k] and b.floor() == k, (k, b.stops)
    b.clear_events()
    await b.shell_call(0x0)  # no bit set: no call
    await b.idle(30)
    assert b.stops == [] and (b.led >> 4) & 0xF == 0
    await b.shell_call(0xF)  # all four
    await b.settle()
    assert sorted(b.stops) == [0, 1, 2, 3], b.stops
    assert await b.reg(2) == 0


# req: REQ-12, REQ-18, REQ-19, REQ-20, REQ-21, REQ-07
@cocotb.test()
async def test_reset_async_and_release(dut):
    b = await Bench.create(dut)

    async def async_assert_check():
        dut.CPU_RESETN.value = 0
        await Timer(2, "ns")  # no clock edge inside this wait: the assertion must act at once
        assert int(dut.LED.value) == 0x0001, "reset did not act at once: LED=0x%04x" % int(dut.LED.value)

    async def regs_zero():
        for off in range(5):
            assert await b.reg(off) == 0, "register %d after reset" % off

    # (a) reset while moving down with MOVES and DIR non-zero
    await b.pulse([3])
    await b.settle()
    assert await b.reg(4) == 3
    await b.pulse([0])
    await b.until(lambda x: x.led & 0x4000 and x.floor() < 3)
    await b.tick()
    await async_assert_check()
    await b.reset_seq()
    await regs_zero()
    assert b.led == 0x0001
    # (b) reset while the door is open
    await b.pulse([2])
    await b.until(lambda x: x.led & 0x8000)
    await async_assert_check()
    await b.reset_seq()
    await regs_zero()
    # (c) a reset pulse that spans no clock edge still takes effect (asynchronous)
    await b.pulse([3])
    await b.until(lambda x: x.led & 0x4000)
    dut.CPU_RESETN.value = 0
    await Timer(2, "ns")
    dut.CPU_RESETN.value = 1
    await Timer(1, "ns")
    assert int(dut.LED.value) == 0x0001, "glitch reset ignored"
    b.m = Model(**PARAMS)
    b.rst = 1
    b.sw = 0
    await b.idle(25)
    assert b.led == 0x0001, "lift restarted from reset, no calls"
    await regs_zero()
    # (d) switch still held up across a reset: the edge detector's previous value is cleared, so a call follows
    await b.reset_seq()
    await b.tick(sw=SW(2))
    await b.settle()
    assert b.floor() == 2
    await b.idle(4, sw=SW(2))
    await b.reset_seq(check=False, n_high=1)
    seen = False
    for _ in range(20):
        await b.tick(check=False)
        seen = seen or bool((b.led >> 6) & 1)
    assert seen, "held switch gives a new call after reset (previous value cleared)"
    await b.settle(check=False)
    assert b.floor() == 2
    # (e) switch low across reset: no call
    await b.tick(sw=0, check=False)
    await b.idle(6, check=False)
    b.m = Model(**PARAMS)
    await b.reset_seq()
    await b.idle(20)
    assert b.led == 0x0001
    # (f) release in the middle of a clock period with a switch raised at the same time
    for _ in range(3):
        await b.tick(rst=0)
    await Timer(5, "ns")
    dut.CPU_RESETN.value = 1
    b.rst = 1
    seen_at = None
    await b.tick(sw=SW(1), check=False)
    for t in range(1, 14):
        if (b.led >> 5) & 1 and seen_at is None:
            seen_at = t
        await b.tick(check=False)
    assert seen_at is not None and seen_at >= 2, "call after reset release: %s" % seen_at
    await b.settle(check=False)
    assert b.floor() == 1


# req: REQ-17
@cocotb.test()
async def test_moves_count(dut):
    b = await Bench.create(dut)
    expected = 0
    for tgt, delta, dr in [(3, 3, 0), (1, 2, 1), (1, 0, 1), (0, 1, 1), (2, 2, 0), (3, 1, 0)]:
        await b.pulse([tgt])
        await b.settle()
        expected += delta
        assert await b.reg(4) == expected, "MOVES after going to %d" % tgt
        assert await b.reg(0) == tgt
        assert await b.reg(1) == dr, "DIR after going to %d" % tgt


# req: REQ-27, REQ-28
@cocotb.test()
async def test_moves_wrap(dut):
    b = await Bench.create(dut)
    await b.pulse([3])
    n = 0
    while b.m.moves < 65526:
        sw = None
        if b.led & 0x4000:
            want = b.sw
            for e in (0, 3):
                bit = SW(e)
                if (b.led >> (4 + e)) & 1:
                    want &= ~bit
                elif not b.sw & bit:
                    want |= bit
            if want != b.sw:
                sw = want
        elif (b.led & 0xC0F0) == 0:  # idle and nothing pending: restart the ping-pong
            sw = (b.sw & ~0x12) if b.sw & 0x12 else (b.sw | SW(0 if b.floor() == 3 else 3))
        await b.tick(sw=sw)
        n += 1
        assert n < 320000, "wrap run too long"
    await b.tick(sw=0)
    await b.settle()
    cnt = b.m.moves
    assert 65526 <= cnt < 65536
    reads = []
    for _ in range(40):
        v = await b.reg(4)
        assert v == cnt, "MOVES read %d, expected %d" % (v, cnt)
        reads.append(v)
        if cnt == 1 and 0 in reads:
            break
        f = b.floor()
        tgt = f + 1 if f < 3 else f - 1
        await b.pulse([tgt])
        await b.settle()
        cnt = (cnt + 1) & 0xFFFF
    assert 65535 in reads and reads[reads.index(65535) + 1:][:2] == [0, 1], "MOVES wrap 65535 -> 0: %s" % reads[-6:]


# req: REQ-01, REQ-03, REQ-04, REQ-10, REQ-14, REQ-26, REQ-30, REQ-12
@cocotb.test()
async def test_random_traffic(dut):
    rng = random.Random(cocotb.RANDOM_SEED)
    b = await Bench.create(dut)

    def rdrv(bb, i):
        if rng.random() < 0.08:
            bit = rng.choice([1, 2, 3, 4, 1, 2, 3, 4, 0, 5, 9, 15])
            return bb.sw ^ (1 << bit)
        return None

    for rnd in range(40):
        act = rng.choice(["ticks", "ticks", "read", "write", "reset", "ro"])
        if act == "ticks":
            for i in range(rng.randrange(20, 200)):
                await b.tick(sw=rdrv(b, i))
        elif act == "read":
            await b.reg(rng.randrange(0, 8), drv=rdrv)
        elif act == "write":
            await b.xact(2, WIN + 2, rng.randrange(0, 16), drv=rdrv)
        elif act == "ro":
            await b.xact(2, WIN + rng.choice([0, 1, 3, 4, 5, 9]), rng.getrandbits(32), drv=rdrv)
        else:
            await b.tick(sw=0)
            await b.idle(4)
            await b.reset_seq(n_low=rng.randrange(1, 5), n_high=6)
            await b.idle(4)
    await b.tick(sw=0)
    await b.settle()
    for off in range(5):
        await b.reg(off)
