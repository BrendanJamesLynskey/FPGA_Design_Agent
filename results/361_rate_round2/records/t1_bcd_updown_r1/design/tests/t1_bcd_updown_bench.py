"""cocotb bench for t1_bcd_updown: the RTL is checked against model.py (lock-step)
and against independent arithmetic written here from the spec.

Reading notes (spec wording that allows two readings):
* "up and down land on the same clock": the bench asserts that two presses whose
  accepted events fall on different clocks (offset 1 or 2) both act; only the
  same-clock case cancels.  The other reading (a window of a few clocks cancels)
  is not asserted.
* press_to_count latency "DEBOUNCE_CYCLES plus a fixed number (proposed at most 4)":
  the bench asserts DEB <= n <= DEB + 10 clocks from the press to the LED change.
* Button/LED comparisons are made at settle points (DEB + 10 clocks after an edge),
  never cycle-exact, because the RTL pipeline depth is not fixed by the spec.
* SW[2:1] = 00/01/10/11 -> step 1/2/5/10, so SW value 0b000/0b010/0b100/0b110.
"""
import os
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402,F401
from model import Model  # noqa: E402

CPB = 8
DEB = 8
RB = 4
PARAMS = dict(CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=0, BUILD_STAMP=0,
              DEBOUNCE_CYCLES=DEB, REFRESH_BITS=RB)
SETTLE = DEB + 10

SEG = [0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F]
STEPS = [1, 2, 5, 10]
CATH = ["CA", "CB", "CC", "CD", "CE", "CF", "CG"]
PORTS = ["CLK100MHZ", "CPU_RESETN", "BTNU", "BTND", "SW", "LED", "AN", "CA", "CB",
         "CC", "CD", "CE", "CF", "CG", "DP", "UART_TXD_IN", "UART_RXD_OUT"]


def bcd(c):
    return (((c // 1000) % 10) << 12) | (((c // 100) % 10) << 8) | \
           (((c // 10) % 10) << 4) | (c % 10)


def expect(c, direction, st):
    v = c + st if direction == "BTNU" else c - st
    return v % 10000, (v >= 10000 or v < 0)


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = Model(**PARAMS)
        self.inp = {"CPU_RESETN": 0, "BTNU": 0, "BTND": 0, "SW": 0,
                    "UART_TXD_IN": 1}
        self.driven = {}
        self.live = False
        self.collect = None
        self.watch = None
        self.cycles = 0

    # ---- pins and clock -------------------------------------------------
    def drive(self, **kw):
        for k, v in kw.items():
            self.inp[k] = v
            if self.driven.get(k) != v:
                getattr(self.dut, k).value = v
                self.driven[k] = v

    async def init(self):
        self.drive(**self.inp)
        cocotb.start_soon(Clock(self.dut.CLK100MHZ, 10, "ns").start())
        await Timer(2, "ns")
        for _ in range(4):
            await self.tick()
        self.live = True
        await self.tick(CPU_RESETN=1)
        await self.idle(6)

    async def tick(self, **kw):
        self.drive(**kw)
        await RisingEdge(self.dut.CLK100MHZ)
        self.m.step(dict(self.inp))
        self.cycles += 1
        await Timer(1, "ns")
        if self.live:
            self.monitor()

    async def idle(self, n):
        for _ in range(n):
            await self.tick()

    def monitor(self):
        d = self.dut
        an = int(d.AN.value)
        led = int(d.LED.value)
        assert an >> 4 == 0xF, f"AN[7:4] not off: {an:#x}"
        assert led >> 14 == 0, f"LED[15:14] not 0: {led:#x}"
        assert (led & 0x3FFF) <= 9999, f"LED above 9999: {led}"
        low = (~an) & 0xF
        assert low in (0, 1, 2, 4, 8), f"AN[3:0] not one-cold: {an:#x}"
        if self.watch is not None:
            self.watch.append(int(d.UART_RXD_OUT.value))
        if self.collect is not None:
            seg = 0
            for i, n in enumerate(CATH):
                seg |= (1 - int(getattr(d, n).value)) << i
            idx = None if low == 0 else low.bit_length() - 1
            self.collect.append((idx, seg))

    def led(self):
        return int(self.dut.LED.value)

    def check_led(self, msg=""):
        exp = self.m.count & 0x3FFF
        assert self.led() == exp, f"LED {self.led()} != model count {exp} {msg}"

    # ---- buttons ---------------------------------------------------------
    async def set_sw(self, sw):
        await self.tick(SW=sw)
        await self.idle(4)

    async def click(self, btn, sw=None, hold=None, rel=None):
        if sw is not None:
            await self.set_sw(sw)
        hold = SETTLE if hold is None else hold
        rel = SETTLE if rel is None else rel
        await self.tick(**{btn: 1})
        await self.idle(hold - 1)
        self.check_led(f"after hold of {btn}")
        await self.tick(**{btn: 0})
        await self.idle(rel - 1)
        self.check_led(f"after release of {btn}")

    async def bounce_press(self, btn, rng, nb=3, final_hold=None):
        """nb short bounces (each < DEB-2 clocks high), then a stable press."""
        for _ in range(nb):
            w = rng.randint(1, DEB - 3)
            await self.tick(**{btn: 1})
            await self.idle(w - 1)
            await self.tick(**{btn: 0})
            await self.idle(rng.randint(1, 3))
        await self.click(btn, hold=final_hold)

    async def both(self, offset, hold=None):
        """offset 0: same clock; >0: BTNU first, BTND `offset` clocks later; <0 the reverse."""
        hold = SETTLE if hold is None else hold
        first, second = ("BTNU", "BTND") if offset >= 0 else ("BTND", "BTNU")
        k = abs(offset)
        if k == 0:
            await self.tick(BTNU=1, BTND=1)
            await self.idle(hold - 1)
        else:
            await self.tick(**{first: 1})
            await self.idle(k - 1)
            await self.tick(**{second: 1})
            await self.idle(hold)
        self.check_led(f"both offset {offset}")
        await self.tick(BTNU=0, BTND=0)
        await self.idle(SETTLE)
        self.check_led(f"both released offset {offset}")

    # ---- shell -----------------------------------------------------------
    async def tx_byte(self, b):
        bits = [0] + [(b >> i) & 1 for i in range(8)] + [1]
        for bit in bits:
            for _ in range(CPB):
                await self.tick(UART_TXD_IN=bit)

    async def rx_byte(self, timeout=60000):
        n = 0
        while int(self.dut.UART_RXD_OUT.value) != 0:
            await self.tick()
            n += 1
            assert n < timeout, "no response byte from the shell"
        t0 = self.cycles
        val = 0
        for k in range(10):
            target = t0 + k * CPB + CPB // 2
            while self.cycles < target:
                await self.tick()
            v = int(self.dut.UART_RXD_OUT.value)
            if k == 0:
                assert v == 0, "start bit glitch"
            elif k == 9:
                assert v == 1, "stop bit low"
            else:
                val |= v << (k - 1)
        return val

    def frame(self, cmd, addr, data=0):
        body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
        chk = 0
        for x in body:
            chk ^= x
        return bytes([0xA5]) + body + bytes([chk])

    async def txn(self, cmd, addr, data=0, gap_after=None, gap=0):
        req = self.frame(cmd, addr, data)
        for i, b in enumerate(req):
            await self.tx_byte(b)
            if gap_after is not None and i == gap_after:
                await self.idle(gap)
        resp = []
        for _ in range(7):
            resp.append(await self.rx_byte())
        await self.idle(CPB * 2)
        assert resp[0] == 0x5A, f"response sync {resp[0]:#x}"
        chk = 0
        for x in resp[1:6]:
            chk ^= x
        assert chk == resp[6], "response checksum"
        return resp[1], int.from_bytes(bytes(resp[2:6]), "little")

    async def rd(self, off):
        st, d = await self.txn(1, 0x80 + off)
        assert st == 0, f"read of window {off:#x} status {st}"
        return d

    async def wr(self, off, val):
        st, _ = await self.txn(2, 0x80 + off, val)
        assert st == 0, f"write of window {off:#x} status {st}"
        self.m.write_reg(off, val)

    async def check_regs(self):
        for off in (0, 1, 2, 3):
            v = await self.rd(off)
            assert v == self.m.read_reg(off), \
                f"reg {off}: dut {v:#x} model {self.m.read_reg(off):#x}"
        return

    async def start(dut):
        pass


async def new(dut):
    b = Bench(dut)
    await b.init()
    return b


# req: REQ-19, REQ-20, REQ-30
@cocotb.test()
async def test_top_ports(dut):
    """structural: every port of the spec exists on the top; the shortened
    DEBOUNCE_CYCLES / REFRESH_BITS / CLKS_PER_BIT overrides take effect (other tests)."""
    for n in PORTS:
        assert hasattr(dut, n), f"port {n} missing"
    b = await new(dut)
    b.check_led("init")


# req: REQ-11, REQ-24, REQ-12, REQ-13, REQ-15, REQ-16, REQ-17
@cocotb.test()
async def test_smoke_reset_values(dut):
    b = await new(dut)
    assert b.led() == 0
    await b.check_regs()
    did = await b.rd(0) if False else None
    st, d = await b.txn(1, 0x00)
    assert st == 0 and d == 0x42434455, f"DESIGN_ID {d:#x} (BCDU)"
    st, d = await b.txn(1, 0x01)
    assert st == 0 and d == 0x00010001


# req: REQ-01, REQ-02, REQ-03, REQ-10
@cocotb.test()
async def test_press_up_down_steps(dut):
    b = await new(dut)
    for idx in range(4):
        noise = [0, 1, 0x8, 0xFFF8][idx]  # bits other than SW[2:1] are ignored
        sw = (idx << 1) | noise
        st = STEPS[idx]
        c0 = b.m.count
        await b.click("BTNU", sw=sw)
        assert b.led() == c0 + st, f"up step {st}: {b.led()}"
        await b.click("BTNU")
        assert b.led() == c0 + 2 * st
        await b.click("BTND")
        assert b.led() == c0 + st
        await b.click("BTND")
        assert b.led() == c0
    await b.check_regs()


# req: REQ-03
@cocotb.test()
async def test_step_sampled_at_accept(dut):
    b = await new(dut)
    # switches change while the press is being debounced: the value at acceptance counts
    await b.set_sw(0)
    await b.tick(BTNU=1)
    await b.idle(2)
    await b.tick(SW=0b110)          # SW[2:1] = 11 -> step 10, well before acceptance
    await b.idle(SETTLE)
    assert b.led() == 10, f"step at accept: {b.led()}"
    # switches change after the acceptance, press still held: nothing more happens
    await b.tick(SW=0b000)
    await b.idle(SETTLE)
    assert b.led() == 10
    await b.tick(BTNU=0)
    await b.idle(SETTLE)
    assert b.led() == 10
    # reverse: switches at 5 at press start, 1 at acceptance
    await b.set_sw(0b100)
    await b.tick(BTND=1)
    await b.idle(2)
    await b.tick(SW=0b000)
    await b.idle(SETTLE)
    assert b.led() == 9, f"step at accept (down): {b.led()}"
    await b.tick(BTND=0)
    await b.idle(SETTLE)
    b.check_led()


# req: REQ-01, REQ-02
@cocotb.test()
async def test_press_exactly_once(dut):
    b = await new(dut)
    await b.set_sw(0b100)  # step 5
    await b.click("BTNU", hold=8 * DEB)
    assert b.led() == 5, "held press must act once"
    await b.click("BTND", hold=8 * DEB)
    assert b.led() == 0
    await b.click("BTNU", hold=SETTLE)
    # up held for a long time, down pressed later: down acts alone, up does not repeat
    await b.tick(BTNU=1)
    await b.idle(SETTLE)
    assert b.led() == 10
    await b.tick(BTND=1)
    await b.idle(SETTLE)
    assert b.led() == 5
    await b.tick(BTND=0)
    await b.idle(SETTLE)
    await b.tick(BTNU=0)
    await b.idle(SETTLE)
    assert b.led() == 5
    # short release (shorter than the debounce) between two holds: no second event
    await b.tick(BTNU=1)
    await b.idle(SETTLE)
    assert b.led() == 10
    await b.tick(BTNU=0)
    await b.idle(1)
    await b.tick(BTNU=1)
    await b.idle(SETTLE)
    assert b.led() == 10, "release below the debounce time must not re-arm"
    await b.tick(BTNU=0)
    await b.idle(SETTLE)
    b.check_led()


# req: REQ-04, REQ-01
@cocotb.test()
async def test_bounce_no_event(dut):
    b = await new(dut)
    rng = random.Random(1234)
    await b.set_sw(0b110)  # step 10
    for btn in ("BTNU", "BTND"):
        for w in (1, 2, DEB // 2, DEB - 2):
            await b.tick(**{btn: 1})
            await b.idle(w - 1)
            await b.tick(**{btn: 0})
            await b.idle(SETTLE)
            assert b.led() == 0, f"{btn} pulse of {w} clocks acted"
    # train of short pulses with short gaps, longer than the debounce in total
    for btn in ("BTNU", "BTND"):
        for _ in range(12):
            await b.tick(**{btn: 1})
            await b.idle(rng.randint(0, DEB - 4))
            await b.tick(**{btn: 0})
            await b.idle(rng.randint(0, 1))
        await b.idle(SETTLE)
        assert b.led() == 0, f"bounce train on {btn} acted"
    # bounce followed by a stable press: exactly one event
    await b.bounce_press("BTNU", rng, nb=4)
    assert b.led() == 10
    # bounce on the held press (short low glitch): no event
    await b.tick(BTNU=1)
    await b.idle(SETTLE)
    assert b.led() == 20
    await b.tick(BTNU=0)
    await b.idle(2)
    await b.tick(BTNU=1)
    await b.idle(SETTLE)
    assert b.led() == 20
    await b.tick(BTNU=0)
    await b.idle(SETTLE)
    b.check_led()


# req: REQ-01, REQ-10
@cocotb.test()
async def test_press_latency(dut):
    b = await new(dut)
    await b.tick(BTNU=1)
    n = 1
    while b.led() == 0 and n < DEB + 40:
        await b.tick()
        n += 1
    assert b.led() == 1, "no count change after a stable press"
    # press_to_count: DEBOUNCE_CYCLES plus a fixed number (proposed at most 4)
    assert DEB <= n <= DEB + 10, f"press-to-LED latency {n} clocks for DEB={DEB}"
    await b.tick(BTNU=0)
    await b.idle(SETTLE)
    b.check_led()


# req: REQ-05, REQ-21, REQ-06, REQ-23
@cocotb.test()
async def test_wrap_cases(dut):
    b = await new(dut)
    cases = [(9998, "BTNU", 2), (3, "BTND", 2), (9995, "BTNU", 2), (9994, "BTNU", 2),
             (0, "BTND", 0), (5, "BTND", 2), (4, "BTND", 2), (9990, "BTNU", 3),
             (9989, "BTNU", 3), (9999, "BTNU", 0), (9999, "BTNU", 3), (0, "BTND", 3),
             (9, "BTND", 3), (10, "BTND", 3), (1234, "BTNU", 1), (1234, "BTND", 1),
             (9999, "BTND", 3), (0, "BTNU", 3)]
    wraps = 0
    for i, (start, btn, swi) in enumerate(cases):
        await b.wr(0, start)
        b.check_led("after write")
        exp_c, w = expect(start, btn, STEPS[swi])
        await b.click(btn, sw=(swi << 1) | (i & 1))
        assert b.led() == exp_c, f"{start} {btn} step {STEPS[swi]}: {b.led()} != {exp_c}"
        wraps += 1 if w else 0
        if i % 4 == 3 or i == len(cases) - 1:
            got = await b.rd(2)
            assert got == wraps & 0xFF, f"wraps {got} != {wraps}"
            c = await b.rd(0)
            assert c == exp_c
            assert await b.rd(1) == bcd(exp_c)


# req: REQ-06, REQ-22, REQ-15
@cocotb.test()
async def test_wrap_counter_rollover(dut):
    b = await new(dut)
    await b.set_sw(0)
    await b.wr(0, 9999)
    count = 9999
    for i in range(1, 259):
        btn = "BTNU" if count == 9999 else "BTND"
        await b.click(btn, hold=DEB + 8, rel=DEB + 8)
        count = 0 if count == 9999 else 9999
        assert b.led() == count
        if i in (255, 256, 258):
            got = await b.rd(2)
            assert got == i & 0xFF, f"after {i} wraps the register reads {got}"


# req: REQ-31, REQ-32, REQ-33
@cocotb.test()
async def test_simultaneous_press(dut):
    b = await new(dut)
    await b.set_sw(0b100)  # step 5
    # same clock: neither acts (middle of the range, and both wrap edges)
    for start in (1234, 9999, 2, 0):
        await b.wr(0, start)
        await b.both(0)
        assert b.led() == start, f"same-clock press changed count {start} -> {b.led()}"
        assert await b.rd(0) == start
        assert await b.rd(2) == 0, "wraps changed on a cancelled press"
    # longer overlap, both held
    await b.wr(0, 9999)
    await b.both(0, hold=6 * DEB)
    assert b.led() == 9999
    # up held first and accepted long before, then down: down acts alone
    await b.wr(0, 100)
    await b.tick(BTNU=1)
    await b.idle(SETTLE)
    assert b.led() == 105
    await b.tick(BTND=1)
    await b.idle(SETTLE)
    assert b.led() == 100
    await b.tick(BTNU=0, BTND=0)
    await b.idle(SETTLE)
    # offsets of one and two clocks are different clocks: both act, in order
    exp_wraps = 0
    for off in (1, -1, 2, -2):
        await b.set_sw(0)
        await b.wr(0, 9999)
        await b.wr(2, 0)
        await b.both(off)
        # up first: 9999+1 wraps -> 0, down: 0-1 wraps -> 9999 (2 wraps)
        # down first: 9999-1 = 9998, up: 9999 (no wrap)
        if off > 0:
            assert b.led() == 9999 and await b.rd(2) == 2, f"offset {off}"
        else:
            assert b.led() == 9999 and await b.rd(2) == 0, f"offset {off}"
    await b.check_regs()


# req: REQ-12, REQ-13, REQ-14, REQ-27
@cocotb.test()
async def test_shell_count_bcd(dut):
    b = await new(dut)
    await b.wr(0, 9999)
    await b.click("BTNU", sw=0)   # count 0, wraps 1
    assert await b.rd(2) == 1
    for v in (0, 9, 10, 99, 100, 1000, 1234, 9999):
        await b.wr(0, v)
        assert await b.rd(0) == v, f"COUNT read after write {v}"
        assert await b.rd(1) == bcd(v), f"BCD of {v}"
        assert b.led() == v
    assert await b.rd(2) == 1, "count write must not change the wrap count"
    await b.wr(0, 1234)
    for bad in (10000, 10001, 16389, 0xFFFFFFFF, 0x10000 + 7):
        await b.wr(0, bad)
        assert await b.rd(0) == 1234, f"write of {bad} must be ignored"
        assert b.led() == 1234
    assert await b.rd(2) == 1
    await b.wr(0, 0)
    assert await b.rd(0) == 0


# req: REQ-15, REQ-16, REQ-17, REQ-28, REQ-34, REQ-12
@cocotb.test()
async def test_shell_window(dut):
    b = await new(dut)
    for idx in range(4):
        for noise in (0, 1, 0xFFF8):
            await b.tick(SW=(idx << 1) | noise)
            await b.idle(4)
            assert await b.rd(3) == STEPS[idx], f"STEP for SW[2:1]={idx}"
    await b.set_sw(0b100)  # step 5
    await b.wr(0, 9999)
    await b.click("BTNU")                      # wraps = 1, count 4
    assert await b.rd(2) == 1
    await b.wr(0, 4321)
    # unmapped window offsets read 0, writes ignored
    for off in (4, 5, 0x10, 0x7F):
        assert await b.rd(off) == 0, f"offset {off:#x} must read 0"
        await b.wr(off, 0xDEADBEEF)
    # writes to the RO registers BCD and STEP are ignored
    await b.wr(1, 0x1111)
    await b.wr(3, 7)
    assert await b.rd(0) == 4321
    assert await b.rd(1) == bcd(4321)
    assert await b.rd(3) == 5
    assert await b.rd(2) == 1
    # any write to WRAPS sets it to 0 and leaves the count alone
    await b.wr(2, 0x5A)
    assert await b.rd(2) == 0
    assert await b.rd(0) == 4321
    await b.wr(0, 9999)
    await b.click("BTNU")
    assert await b.rd(2) == 1
    await b.wr(2, 0)
    assert await b.rd(2) == 0
    # the shell waits without limit for the next byte of a frame
    st, d = await b.txn(1, 0x83, gap_after=3, gap=6000)
    assert st == 0 and d == 5, "frame split by a long pause"
    # design ID
    st, d = await b.txn(1, 0x00)
    assert st == 0 and d == 0x42434455


# req: REQ-07, REQ-08, REQ-09, REQ-29
@cocotb.test()
async def test_display_digits(dut):
    b = await new(dut)
    period = 1 << RB
    for v in (0, 7, 10, 99, 305, 1000, 1234, 9999, 5000, 0):
        await b.wr(0, v)
        await b.idle(2 * 4 * period)
        b.collect = []
        await b.idle(8 * period)
        tr = b.collect
        b.collect = None
        digs = [(v // 10 ** i) % 10 for i in range(4)]
        lit = {0} | {i for i in range(1, 4) if v >= 10 ** i}
        seen = set()
        for idx, seg in tr:
            if idx is None:
                continue
            if idx in lit:
                assert seg == SEG[digs[idx]], f"count {v}: digit {idx} seg {seg:#x}"
                seen.add(idx)
            else:
                assert seg == 0, f"count {v}: leading zero shown on digit {idx}"
        assert seen == lit, f"count {v}: lit digits {seen} expected {lit}"
        # run lengths of each lit digit
        runs = []
        cur, n = None, 0
        for idx, _ in tr:
            if idx == cur:
                n += 1
            else:
                runs.append((cur, n))
                cur, n = idx, 1
        runs.append((cur, n))
        for idx, n in runs[1:-1]:
            if idx is not None and idx in lit:
                assert n == period, f"count {v}: digit {idx} lit {n} clocks, want {period}"


# req: REQ-11, REQ-24, REQ-25, REQ-26
@cocotb.test()
async def test_reset_behaviour(dut):
    b = await new(dut)
    await b.set_sw(0)
    await b.wr(0, 9999)
    await b.click("BTNU")              # count 0, wraps 1
    await b.wr(0, 4321)
    assert await b.rd(2) == 1
    # asserts at once (between clock edges), button held through the reset
    b.drive(CPU_RESETN=0)
    await Timer(1, "ns")
    assert b.led() == 0, "reset must clear the count at once"
    await b.tick(BTNU=1)
    for _ in range(DEB + 5):
        await b.tick()
        assert b.led() == 0
    # release with the button still held: debounce starts afresh
    await b.tick(CPU_RESETN=1)
    for _ in range(DEB - 4):
        await b.tick()
        assert b.led() == 0, "press accepted too early after reset"
    await b.idle(SETTLE)
    b.check_led("after reset release")
    assert b.led() == 1
    await b.tick(BTNU=0)
    await b.idle(SETTLE)
    await b.wr(0, 0)
    # reset in the middle of a debounce: the debounce state is cleared
    await b.wr(0, 0)
    await b.tick(BTND=1)
    await b.idle(DEB - 4)
    b.drive(CPU_RESETN=0)
    await Timer(1, "ns")
    await b.idle(3)
    await b.tick(CPU_RESETN=1)
    for _ in range(DEB - 4):
        await b.tick()
        assert b.led() == 0, "stale debounce counter survived the reset"
    await b.idle(SETTLE)
    assert b.led() == 9999
    await b.tick(BTND=0)
    await b.idle(SETTLE)
    # reset clears count and wraps
    await b.wr(0, 777)
    assert await b.rd(2) == 1
    b.drive(CPU_RESETN=0)
    await Timer(1, "ns")
    assert b.led() == 0
    await b.idle(4)
    await b.tick(CPU_RESETN=1)
    await b.idle(6)
    await b.check_regs()
    assert b.m.count == 0 and b.m.wraps == 0
    # reset pulse shorter than a clock period: still asserts at once
    await b.wr(0, 555)
    await Timer(2, "ns")
    b.drive(CPU_RESETN=0)
    await Timer(1, "ns")
    assert b.led() == 0, "asynchronous assert without a clock edge"
    b.drive(CPU_RESETN=1)
    b.m.reset()
    await b.idle(8)
    assert b.led() == 0
    await b.check_regs()


# req: REQ-18
@cocotb.test()
async def test_uart_baud(dut):
    b = await new(dut)
    b.watch = []
    st, d = await b.txn(1, 0x83)
    log = b.watch
    b.watch = None
    assert st == 0 and d == 1
    runs = []
    for v in log:
        if runs and runs[-1][0] == v:
            runs[-1][1] += 1
        else:
            runs.append([v, 1])
    while runs and runs[0][0] == 1:
        runs.pop(0)
    # first response byte 0x5A: start+b0 low, then 1,0,11,0,1,0 -> widths 2,1,1,2,1,1,1 bits
    got = [r[1] for r in runs[:7]]
    assert got == [w * CPB for w in (2, 1, 1, 2, 1, 1, 1)], f"bit widths {got}, CPB {CPB}"


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16, REQ-21, REQ-23, REQ-27, REQ-28, REQ-31, REQ-32, REQ-33, REQ-34, REQ-10, REQ-22
@cocotb.test()
async def test_random_traffic(dut):
    b = await new(dut)
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    rng = random.Random(seed)
    for step in range(70):
        r = rng.random()
        if rng.random() < 0.25:
            await b.wr(0, rng.choice([9999, 9998, 9990, 9989, 0, 1, 5, 9, 10, 4, 3,
                                      rng.randint(0, 9999)]))
        sw = rng.getrandbits(16)
        if r < 0.35:
            await b.click(rng.choice(["BTNU", "BTND"]), sw=sw)
        elif r < 0.45:
            await b.click(rng.choice(["BTNU", "BTND"]), sw=sw,
                          hold=rng.randint(SETTLE, 5 * DEB))
        elif r < 0.55:
            await b.set_sw(sw)
            await b.bounce_press(rng.choice(["BTNU", "BTND"]), rng, nb=rng.randint(1, 4))
        elif r < 0.67:
            await b.set_sw(sw)
            await b.both(rng.randint(-2, 2))
        elif r < 0.73:
            await b.wr(0, rng.choice([rng.randint(0, 9999), rng.randint(10000, 0xFFFFFFFF),
                                      10000, 9999, 0]))
        elif r < 0.77:
            await b.wr(2, rng.getrandbits(32))
        elif r < 0.85:
            off = rng.choice([0, 1, 2, 3, 4, 0x20, 0x7F])
            got = await b.rd(off)
            assert got == b.m.read_reg(off), f"read {off:#x}: {got:#x}"
        elif r < 0.9:
            await b.wr(rng.choice([1, 3, 4, 0x40]), rng.getrandbits(32))
            await b.check_regs()
        else:
            await b.check_regs()
        b.check_led(f"random step {step}")
    await b.check_regs()
