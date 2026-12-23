"""cocotb bench for t1_elevator_fsm: RTL against model.py (the blind reference model).

Every clock the bench drives the inputs on the falling edge, samples the outputs after the rising edge and
steps the model once with the same inputs; LED must equal the model's LED on every clock.  The shell is driven
bit by bit over UART_TXD_IN / UART_RXD_OUT and checked against the model's registers.

Shell register window: shell address 0x80 + spec offset.
Readings named here (spec leaves them open, the model fixes them and the bench asserts them):
 * a switch edge for the floor the car is in during DOOR is cleared in the same clock (clear wins);
 * a call latches at any time and is looked at only on the next arrival / idle decision;
 * a shell write is aligned to the model within 0..3 clocks of the first LED difference, before or after
   the model step (the model's write_reg timing is not an RTL timing).
"""
import collections
import copy
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model as model_mod  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import FallingEdge, RisingEdge, ReadOnly, Timer  # noqa: E402

F = 20      # FLOOR_CYCLES in the bench build
D = 30      # DOOR_CYCLES in the bench build
CPB = 8     # CLKS_PER_BIT in the bench build
TO = 2000   # TIMEOUT_CYCLES in the bench build
PARAMS = dict(CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=TO, BUILD_STAMP=0, FLOOR_CYCLES=F, DOOR_CYCLES=D)

FLOOR_OF = {1: 0, 2: 1, 4: 2, 8: 3}


def _val(sig):
    try:
        return int(sig.value)
    except ValueError:
        return None


def runs_high(vals, bit):
    out, n = [], 0
    for v in vals:
        if (v >> bit) & 1:
            n += 1
        elif n:
            out.append(n)
            n = 0
    if n:
        out.append(n)
    return out


def stops(vals):
    """Floors at which LED[15] rises."""
    res, prev = [], 0
    for v in vals:
        d = (v >> 15) & 1
        if d and not prev:
            res.append(FLOOR_OF[v & 0xF])
        prev = d
    return res


def compose_led(m):
    led = (1 << m.read_reg(0)) | (m.read_reg(2) << 4)
    st = m.read_reg(3)
    if st == 1:
        led |= 1 << 14
    if st == 2:
        led |= 1 << 15
    return led


class Traffic:
    def __init__(self, rng):
        self.rng = rng
        self.sw = 0
        self.cnt = 0

    def next(self):
        r = self.rng
        if self.cnt <= 0:
            x = r.random()
            if x < 0.55:
                self.sw ^= 1 << (1 + r.randrange(4))
            elif x < 0.70:
                self.sw ^= 1 << r.choice([0, 5, 6, 7, 8, 12, 15])
            elif x < 0.78:
                self.sw = r.getrandbits(16)
            elif x < 0.88:
                self.sw = 0
                self.cnt = r.choice([150, 300])
                return self.sw
            else:
                self.sw &= ~(0xF << 1)
            self.cnt = r.choice([1, 1, 2, 2, 3, 4, 6, 10, 25, 60, 120])
        self.cnt -= 1
        return self.sw


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model_mod.Model(**PARAMS)
        self.hist = collections.deque(maxlen=8)
        self.pending_writes = []
        self.sw = 0
        self.resetn = 0
        self.txd = 1
        self.model_on = True
        self.ledlog = []
        self.trace = None
        self.trace_off = None
        self.last_trace = None
        self.mid_led = None
        self.ticks = 0

    @classmethod
    async def create(cls, dut):
        b = cls(dut)
        dut.CPU_RESETN.value = 0
        dut.SW.value = 0
        dut.UART_TXD_IN.value = 1
        cocotb.start_soon(Clock(dut.CLK100MHZ, 10, "ns").start())
        await b.reset_seq()
        return b

    # ------------------------------------------------------------------ clocking
    async def tick(self, sw=None, resetn=None, txd=None, mid=False, glitch=False):
        dut = self.dut
        await FallingEdge(dut.CLK100MHZ)
        if sw is not None:
            self.sw = sw & 0xFFFF
        if resetn is not None:
            self.resetn = resetn
        if txd is not None:
            self.txd = txd
        dut.SW.value = self.sw
        dut.UART_TXD_IN.value = self.txd
        if glitch:
            dut.CPU_RESETN.value = 0
            await Timer(2, "ns")
            dut.CPU_RESETN.value = 1
        else:
            dut.CPU_RESETN.value = self.resetn
            if mid:
                await Timer(1, "ns")
                self.mid_led = _val(dut.LED)
        await RisingEdge(dut.CLK100MHZ)
        await ReadOnly()
        led = _val(dut.LED)
        rxd = _val(dut.UART_RXD_OUT)
        self.ticks += 1
        self.ledlog.append(led if led is not None else 0)
        if led is not None:
            self._invariants(led)
        if self.model_on:
            if glitch:
                self.m.reset()
            pre = copy.deepcopy(self.m)
            inp = {"SW": self.sw, "CPU_RESETN": 1 if glitch else self.resetn}
            out = self.m.step(inp)
            self.hist.append(dict(pre=pre, inp=inp, led=led))
            if led is not None:
                self._compare(led, out["LED"])
            if self.trace is not None:
                self.trace.append(self.m.read_reg(self.trace_off))
        return led, rxd

    def _invariants(self, led):
        assert bin(led & 0xF).count("1") == 1, f"LED[3:0] not one-hot: {led:#06x}"
        assert (led >> 8) & 0x3F == 0, f"LED[13:8] not zero: {led:#06x}"
        assert not ((led >> 14) & 1 and (led >> 15) & 1), f"moving and door together: {led:#06x}"

    def _compare(self, led, exp):
        if led == exp:
            return
        if self.pending_writes and self._align():
            return
        raise AssertionError(f"tick {self.ticks}: LED rtl={led:#06x} model={exp:#06x}")

    def _align(self):
        off, val = self.pending_writes[0]
        hist = list(self.hist)
        for form in ("pre", "post"):
            for d in range(0, 4):
                if d >= len(hist):
                    break
                seg = hist[-(d + 1):]
                m2 = copy.deepcopy(seg[0]["pre"])
                ok = True
                for idx, h in enumerate(seg):
                    if form == "pre" and idx == 0:
                        m2.write_reg(off, val)
                    out = m2.step(h["inp"])
                    led = out["LED"]
                    if form == "post" and idx == 0:
                        m2.write_reg(off, val)
                        led = compose_led(m2)
                    if h["led"] is not None and led != h["led"]:
                        ok = False
                        break
                if ok:
                    self.m = m2
                    self.pending_writes.pop(0)
                    return True
        return False

    # ------------------------------------------------------------------ helpers
    async def reset_seq(self):
        self.model_on = True
        self.pending_writes = []
        self.trace = None
        for _ in range(3):
            await self.tick(sw=0, resetn=0, txd=1)
        await self.tick(resetn=1)
        for _ in range(8):
            await self.tick()

    async def idle(self, n):
        for _ in range(n):
            await self.tick()

    async def press(self, floors, hold=1):
        mask = sum(1 << (1 + f) for f in floors)
        for _ in range(hold):
            await self.tick(sw=self.sw | mask)
        await self.tick(sw=self.sw & ~mask)

    async def quiet(self, limit=6000):
        n = 0
        for _ in range(limit):
            await self.tick()
            if self.m.read_reg(3) == 0 and self.m.read_reg(2) == 0:
                n += 1
            else:
                n = 0
            if n >= 10:
                return
        raise AssertionError("lift did not become quiet")

    async def go_to(self, floor):
        await self.press([floor])
        await self.quiet()

    def mark(self):
        return len(self.ledlog)

    # ------------------------------------------------------------------ shell
    async def transact(self, cmd, addr, data=0, sw_fn=None):
        body = bytes([cmd, addr]) + data.to_bytes(4, "little")
        chk = 0
        for x in body:
            chk ^= x
        req = bytes([0xA5]) + body + bytes([chk])
        bits = [1] * 4
        for byte in req:
            for lvl in [0] + [(byte >> j) & 1 for j in range(8)] + [1]:
                bits += [lvl] * CPB
        chk_idx = 4 + 7 * 10 * CPB
        trace_idx = chk_idx + 8 * CPB
        off = addr - 0x80 if 0x80 <= addr <= 0xFF else None
        self.trace = None
        rx_state, rx_t0, rx_bits, rx_bytes = 0, 0, [], []
        samples, first_low = [], None
        limit = len(bits) + 7 * 10 * CPB + 60 * CPB
        final_trace = None
        i = 0
        while True:
            assert i < limit, "no shell response"
            txd = bits[i] if i < len(bits) else 1
            sw = sw_fn(i) if sw_fn else None
            if i == trace_idx and off is not None and cmd == 1:
                self.trace_off = off
                self.trace = [self.m.read_reg(off)]
            _, rxd = await self.tick(sw=sw, txd=txd)
            assert rxd is not None
            samples.append(rxd)
            if rx_state == 0:
                if rxd == 0:
                    assert i > chk_idx, "shell transmitted before the frame was complete"
                    if first_low is None:
                        first_low = i
                        final_trace = self.trace
                        self.trace = None
                    rx_state, rx_t0, rx_bits = 1, i, []
            else:
                k = i - rx_t0
                if k % CPB == CPB // 2:
                    bn = k // CPB
                    if bn == 0:
                        assert rxd == 0
                    elif bn <= 8:
                        rx_bits.append(rxd)
                    else:
                        assert rxd == 1, "response stop bit low"
                        rx_bytes.append(sum(v << j for j, v in enumerate(rx_bits)))
                        rx_state = 0
            if len(rx_bytes) == 7:
                break
            i += 1
        self.trace = None
        # bit timing of the first response byte 0x5A: runs low2 high1 low1 high2 low1 high1 low1 (in bits)
        seg = samples[first_low:first_low + 10 * CPB]
        runs = []
        for v in seg:
            if runs and runs[-1][0] == v:
                runs[-1][1] += 1
            else:
                runs.append([v, 1])
        got = [r[1] for r in runs[:7]]
        assert got == [2 * CPB, CPB, CPB, 2 * CPB, CPB, CPB, CPB], f"UART bit period != CLKS_PER_BIT: {got}"
        assert rx_bytes[0] == 0x5A, f"response sync {rx_bytes[0]:#x}"
        x = 0
        for v in rx_bytes[1:6]:
            x ^= v
        assert x == rx_bytes[6], "response checksum"
        for _ in range(12):
            await self.tick(sw=sw_fn(i + 1) if sw_fn else None)
            i += 1
        status = rx_bytes[1]
        value = int.from_bytes(bytes(rx_bytes[2:6]), "little")
        self.last_trace = final_trace
        return status, value

    async def shell_read(self, off, expect=None, sw_fn=None, addr=None):
        addr = (0x80 + off) if addr is None else addr
        st, data = await self.transact(1, addr, 0, sw_fn)
        assert st == 0, f"read {addr:#x} status {st}"
        if expect is not None:
            assert data == expect, f"read {addr:#x}: {data:#x} != expected {expect:#x}"
        if 0x80 <= addr <= 0x84:
            allowed = set(self.last_trace or [])
            assert data in allowed, f"read {addr:#x}: {data:#x} not in model values {sorted(allowed)}"
        elif addr >= 0x85:
            assert data == 0, f"unmapped read {addr:#x} = {data:#x}"
        return data

    async def shell_write(self, off, val, effect=False, addr=None, sw_fn=None):
        addr = (0x80 + off) if addr is None else addr
        if effect:
            self.pending_writes.append((off, val))
        st, data = await self.transact(2, addr, val, sw_fn)
        assert st == 0, f"write {addr:#x} status {st}"
        assert data == val, f"write echo {data:#x}"
        for _ in range(6):
            await self.tick()
        assert not self.pending_writes, "shell write had no visible effect"
        return st

    async def aimed_read(self, off, floors, i0):
        mask = sum(1 << (1 + f) for f in floors)

        def fn(i):
            if i0 <= i < i0 + 2:
                return mask
            if i == i0 + 2:
                return 0
            return None
        return await self.shell_read(off, sw_fn=fn)

    async def random_reset(self):
        for _ in range(3):
            await self.tick(sw=0)
        await self.tick(resetn=0, mid=True)
        if self.mid_led is not None:
            assert self.mid_led == 0x0001, f"reset not asynchronous: LED={self.mid_led:#06x}"
        await self.tick(resetn=0)
        await self.tick(resetn=1)
        await self.idle(8)


# ====================================================================== tests

# req: REQ-07, REQ-12, REQ-21, REQ-26, REQ-30, REQ-32
@cocotb.test()
async def test_reset_async_values(dut):
    b = await Bench.create(dut)
    assert b.ledlog[-1] == 0x0001
    for off in range(5):
        await b.shell_read(off, expect=0)
    for round_ in range(2):
        await b.go_to(3)
        await b.press([1, 0])
        await b.idle(F + 5)
        assert (b.ledlog[-1] >> 14) & 1, "expected the car to be moving"
        assert b.m.read_reg(1) == 1 and b.m.read_reg(2) != 0 and b.m.read_reg(4) >= 3
        if round_ == 0:
            # asserted between clock edges: the registers clear at once
            await b.tick(resetn=0, mid=True)
            assert b.mid_led == 0x0001, f"LED after async reset {b.mid_led}"
            await b.tick(resetn=0)
            await b.tick(resetn=1)
        else:
            # a reset pulse that never sees a clock edge still resets (asynchronous assertion)
            await b.tick(glitch=True)
        await b.idle(8)
        assert b.ledlog[-1] == 0x0001
        for off in (0, 1, 2, 3, 4):
            await b.shell_read(off, expect=0)


# req: REQ-33, REQ-12, REQ-01
@cocotb.test()
async def test_reset_clears_edge_detector(dut):
    b = await Bench.create(dut)
    bit = 1 << 3  # SW[3] = floor 2
    for _ in range(2):
        b.model_on = True
        await b.tick(sw=bit)
        await b.idle(10)          # held: edge consumed, previous value is 1
        b.model_on = False
        await b.tick(resetn=0)
        await b.tick(resetn=0)
        await b.tick(resetn=1)    # switch still up, released from reset
        seen = False
        for _ in range(6):
            await b.tick()
            if b.ledlog[-1] & (1 << 6):
                seen = True
                break
        assert seen, "held switch after reset placed no call (edge detector previous value not 0)"
        await b.idle(5)
        await b.reset_seq()       # resynchronise the model, switches released


# req: REQ-01, REQ-02
@cocotb.test()
async def test_switch_edge_latency_and_hold(dut):
    b = await Bench.create(dut)
    # latency: call visible within 3 clocks of the switch rising
    for k in (1, 2, 3):
        await b.quiet()
        await b.go_to(0)
        m0 = b.mark()
        await b.tick(sw=1 << (1 + k))
        await b.idle(2)
        assert any(v & (1 << (4 + k)) for v in b.ledlog[m0:m0 + 3]), f"call {k} not in LED within 3 clocks"
        await b.tick(sw=0)
        await b.quiet()
    # pulse widths 1, 2, 3, 6 for every switch from every floor
    for hold in (1, 2, 3, 6):
        for k in range(4):
            await b.quiet()
            await b.press([k], hold=hold)
            await b.quiet()
    # unused switches place no call
    await b.quiet()
    fl = b.ledlog[-1]
    for bitno in (0, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15):
        await b.tick(sw=1 << bitno)
        await b.idle(5)
    await b.tick(sw=0xFFE1)
    await b.idle(10)
    await b.tick(sw=0)
    await b.idle(10)
    assert b.ledlog[-1] == fl, "unused switch changed the display"
    # held switch: one call only
    await b.go_to(0)
    await b.tick(sw=1 << 2)
    await b.idle(F + D + 80)
    assert all(v == 0x0002 for v in b.ledlog[-40:]), "held switch re-called after the call was cleared"
    m0 = b.mark()
    await b.tick(sw=0)
    await b.idle(6)
    await b.tick(sw=1 << 2)       # down and up again: a new call at the floor, door opens
    await b.idle(6)
    assert any((v >> 15) & 1 for v in b.ledlog[m0:]), "second edge did not call"
    await b.quiet()
    # all four held for a long time
    await b.tick(sw=0xF << 1)
    await b.idle(3 * F + 3 * D + 100)
    await b.tick(sw=0)
    await b.quiet()


# req: REQ-03, REQ-04, REQ-08, REQ-09, REQ-10, REQ-11, REQ-31
@cocotb.test()
async def test_travel_and_door_timing(dut):
    b = await Bench.create(dut)
    await b.quiet()
    # one floor
    m0 = b.mark()
    await b.press([1])
    await b.quiet()
    seg = b.ledlog[m0:]
    assert runs_high(seg, 14) == [F], runs_high(seg, 14)
    assert runs_high(seg, 15) == [D], runs_high(seg, 15)
    assert stops(seg) == [1]
    # two calls up: stop at 2 then 3
    m0 = b.mark()
    await b.press([2, 3])
    await b.quiet()
    seg = b.ledlog[m0:]
    assert runs_high(seg, 14) == [F, F], runs_high(seg, 14)
    assert runs_high(seg, 15) == [D, D]
    assert stops(seg) == [2, 3]
    # three floors down
    m0 = b.mark()
    await b.press([0])
    await b.quiet()
    seg = b.ledlog[m0:]
    assert runs_high(seg, 14) == [3 * F], runs_high(seg, 14)
    assert runs_high(seg, 15) == [D]
    assert stops(seg) == [0]
    # a call placed on the way is served on the way
    m0 = b.mark()
    await b.press([3])
    await b.idle(6)
    await b.press([1])
    await b.quiet()
    seg = b.ledlog[m0:]
    assert stops(seg) == [1, 3], stops(seg)
    assert runs_high(seg, 15) == [D, D]
    assert runs_high(seg, 14) == [F, 2 * F], runs_high(seg, 14)
    # display of each call bit: from a different floor
    for k in range(4):
        await b.go_to((k + 2) % 4)
        m0 = b.mark()
        await b.press([k])
        await b.idle(2)
        seg = b.ledlog[m0:]
        assert any(v & (1 << (4 + k)) for v in seg[:4]), f"LED[{4 + k}] not lit for call {k}"
        assert all(((v >> 4) & 0xF) in (0, 1 << k) for v in seg), "other call LEDs lit"
        await b.quiet()
    # several outstanding calls shown together
    await b.go_to(0)
    await b.press([1, 2, 3])
    await b.idle(3)
    assert (b.ledlog[-1] >> 4) & 0xF == 0b1110
    await b.quiet()
    assert all(((v >> 4) & 0xF) == 0 for v in b.ledlog[-5:])


# req: REQ-05, REQ-06, REQ-29, REQ-31, REQ-23, REQ-13, REQ-04
@cocotb.test()
async def test_direction_rules(dut):
    b = await Bench.create(dut)
    await b.quiet()

    async def scenario(floors, expect_stops, mid=None):
        m0 = b.mark()
        await b.press(floors)
        if mid:
            await b.idle(mid[0])
            await b.press(mid[1])
        await b.quiet()
        seg = b.ledlog[m0:]
        assert stops(seg) == expect_stops, f"stops {stops(seg)} != {expect_stops}"
        return seg

    # s1: both calls further up, served in order, direction kept
    await scenario([2, 3], [2, 3])
    assert b.m.read_reg(1) == 0
    # s2: at 3, calls below: reverse once, serve 1 then 0
    await scenario([0, 1], [1, 0])
    await b.shell_read(1, expect=1)
    # s2b: idle keeps DIR
    await b.idle(200)
    await b.shell_read(1, expect=1)
    await b.shell_read(0, expect=0)
    await b.shell_read(3, expect=0)
    # s3: call at the current floor while idle: door opens, DIR unchanged
    seg = await scenario([0], [0])
    assert runs_high(seg, 15) == [D]
    await b.shell_read(1, expect=1)
    # s4: reversal back to up
    await scenario([2], [2])
    await b.shell_read(1, expect=0)
    await b.shell_read(0, expect=2)
    # s5: at 2 dir up: 3 (further, up) and 0 (behind) together: 3 first then 0
    await scenario([3, 0], [3, 0])
    await b.shell_read(1, expect=1)
    # s6: a call for the floor just left is served after the car turns round
    await scenario([1], [1])
    await scenario([3], [3, 1], mid=(6, [1]))
    # s6b: a call behind the direction of travel waits until nothing lies further ahead
    await b.go_to(0)
    await scenario([3], [3, 0], mid=(F + 5, [0]))
    # s7: call for the current floor during door-open restarts nothing
    await b.go_to(1)
    m0 = b.mark()
    await b.press([1])
    await b.idle(8)
    await b.press([1])
    await b.quiet()
    seg = b.ledlog[m0:]
    assert runs_high(seg, 15) == [D], runs_high(seg, 15)
    assert stops(seg) == [1]
    # s8: from 1 with direction up, call 0 and 2 together: 2 first (further in direction), then 0
    d = b.m.read_reg(1)
    await scenario([0, 2], [2, 0] if d == 0 else [0, 2])
    # nothing outstanding: idle, door shut
    await b.idle(50)
    assert b.ledlog[-1] & 0xC000 == 0 and (b.ledlog[-1] >> 4) & 0xF == 0


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-31, REQ-10
@cocotb.test()
async def test_call_window_sweep(dut):
    """A second call at every clock offset k after a first call (window F+D+7 covers the idle decision, each
    arrival, the door-open phase and the door closing).  Reading asserted: a call at the current floor during door
    is cleared in that same clock; the model's reading is compared clock for clock."""
    b = await Bench.create(dut)
    await b.quiet()
    span = F + D + 8
    for first in (1, 3):
        for second in range(4):
            for k in range(span):
                await b.quiet()
                await b.press([first])
                await b.idle(k)
                await b.press([second])
    # first call at the floor the car is in (idle, door opens), second at each clock of the door phase
    for second in (0, 1):
        await b.go_to(second)
        for k in range(D + 6):
            await b.quiet()
            await b.press([second])
            await b.idle(k)
            await b.press([second])
    await b.quiet()


# req: REQ-17, REQ-16, REQ-21
@cocotb.test()
async def test_shell_design_id_and_baud(dut):
    b = await Bench.create(dut)
    # bit period of every response is checked inside transact (CLKS_PER_BIT of this build)
    data = await b.shell_read(0, addr=0x00)
    assert data == int.from_bytes(b"ELEV", "big"), f"DESIGN_ID {data:#010x}"
    for off in range(5):
        await b.shell_read(off, expect=0)


# req: REQ-13, REQ-14, REQ-21, REQ-23, REQ-24, REQ-30
@cocotb.test()
async def test_shell_register_reads(dut):
    b = await Bench.create(dut)
    await b.quiet()
    # idle, stable: exact values at every floor
    for f in (2, 3, 1, 0):
        await b.go_to(f)
        await b.shell_read(0, expect=f)
        await b.shell_read(4, expect=b.m.read_reg(4))
        await b.shell_read(3, expect=0)
    await b.shell_read(1, expect=b.m.read_reg(1))
    await b.shell_read(2, expect=0)
    assert b.m.read_reg(4) >= 6
    # unmapped offsets read 0
    for off in (5, 6, 0x20, 0x7F):
        await b.shell_read(off, expect=0)
    # STATE read while the car moves / the door is open (phase swept so the read lands in each state)
    observed = set()
    for i0 in range(560, 720, 5):
        await b.quiet()
        cur = b.m.read_reg(0)
        tgt = cur - 1 if cur > 0 else cur + 1
        observed.add(await b.aimed_read(3, [tgt], i0))
    assert observed & {1, 2}, f"STATE values seen {observed}"
    # PENDING read while calls are outstanding
    seen = set()
    for i0 in range(575, 650, 5):
        await b.go_to(0)
        seen.add(await b.aimed_read(2, [2, 3], i0))
    assert any(seen), f"PENDING values seen {seen}"
    # FLOOR / MOVES / DIR read while moving
    for i0 in range(590, 650, 10):
        for off in (0, 4, 1):
            await b.go_to(0)
            await b.aimed_read(off, [3], i0)


# req: REQ-15, REQ-22, REQ-25, REQ-21
@cocotb.test()
async def test_shell_writes(dut):
    b = await Bench.create(dut)
    await b.quiet()
    # a write of 1 to bit k calls floor k
    await b.shell_write(2, 0b0100, effect=True)
    await b.quiet()
    await b.shell_read(0, expect=2)
    # call for the floor the car is at, idle: door opens
    m0 = b.mark()
    await b.shell_write(2, 0b0100, effect=True)
    await b.quiet()
    assert runs_high(b.ledlog[m0:], 15) == [D]
    # several bits at once; bits above 3 are ignored
    m0 = b.mark()
    await b.shell_write(2, 0xFFFF_FF09, effect=True)
    await b.quiet()
    seg = b.ledlog[m0:]
    assert stops(seg) == [3, 0], stops(seg)
    # writing 0 places nothing
    for v in (0, 0xFFFF_FFF0):
        await b.shell_write(2, v, effect=False)
    # RO registers and unmapped offsets ignore writes
    before = [b.m.read_reg(o) for o in range(5)]
    for off in (0, 1, 3, 4, 5, 0x20, 0x7F):
        await b.shell_write(off, 0xF, effect=False)
    await b.quiet()
    after = [b.m.read_reg(o) for o in range(5)]
    assert before == after
    for off in range(5):
        await b.shell_read(off, expect=b.m.read_reg(off))
    # a write while the car moves or the door is open (switch call timed to overlap the write)
    for i0 in (600, 625, 640, 655):
        await b.go_to(0)

        def fn(i, i0=i0):
            if i0 <= i < i0 + 2:
                return 1 << 4
            if i == i0 + 2:
                return 0
            return None
        await b.shell_write(2, 0b0010, effect=True, sw_fn=fn)
        await b.quiet()
        await b.shell_read(0, expect=b.m.read_reg(0))


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-26, REQ-29, REQ-31
@cocotb.test()
async def test_random_traffic(dut):
    try:
        seed = int(cocotb.RANDOM_SEED)
    except Exception:
        seed = 1
    rng = random.Random(seed)
    b = await Bench.create(dut)
    tr = Traffic(rng)
    for step in range(5):
        for _ in range(4000):
            await b.tick(sw=tr.next())
        # shell reads under traffic: value within the model's values over the read window
        for _ in range(2):
            off = rng.choice([0, 1, 2, 3, 4, 4, 3, 7])
            await b.shell_read(off, sw_fn=lambda i: tr.next())
        if step % 2 == 1:
            await b.random_reset()
            tr = Traffic(rng)
    await b.tick(sw=0)
    await b.quiet()
