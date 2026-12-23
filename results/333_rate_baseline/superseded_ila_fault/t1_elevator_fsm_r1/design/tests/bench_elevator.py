"""cocotb bench for t1_elevator_fsm_top: lock-step comparison with model.py plus independent checks.

Every clock a background coroutine steps the model with the same SW/reset the RTL saw and compares LED.
Independent invariants (LED[13:8]==0, LED[3:0] one-hot, not moving and door open together) are checked each clock.
Readings named: a call for the floor whose door is open is dropped (model); the shell write time vs model
time is not cycle aligned, so lock-step compare is off around shell writes and re-enabled once both are idle.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge, Timer

from model import Model

PARAMS = dict(CLKS_PER_BIT=4, TIMEOUT_CYCLES=2000, BUILD_STAMP=0,
              FLOOR_CYCLES=600, DOOR_CYCLES=400)
F = PARAMS["FLOOR_CYCLES"]
D = PARAMS["DOOR_CYCLES"]
CLKS = PARAMS["CLKS_PER_BIT"]
WIN = 0x80


def sw_bit(floor):
    return 1 << (floor + 1)


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.model = Model(**PARAMS)
        self.sw_req = 0
        self.rst_req = 0
        self.sw_applied = 0
        self.rst_applied = 0
        self.check = True
        self.seen_reset = False
        self.fail = []
        self.led = 0
        self.model_led = 1
        self.stops = []
        self.n = 0
        self._prev15 = 0

    @classmethod
    async def start(cls, dut):
        b = cls(dut)
        dut.SW.value = 0
        dut.CPU_RESETN.value = 0
        dut.UART_TXD_IN.value = 1
        cocotb.start_soon(Clock(dut.CLK100MHZ, 10, "ns").start())
        cocotb.start_soon(b._run())
        await b.tick()
        return b

    async def _run(self):
        dut = self.dut
        while True:
            await RisingEdge(dut.CLK100MHZ)
            await Timer(1, "ns")
            if self.rst_applied == 0:
                self.model.reset()
                self.seen_reset = True
                self._prev15 = 0
                self.model_led = 1
            elif self.seen_reset:
                out = self.model.step({"SW": self.sw_applied})
                self.model_led = out["LED"]
            if self.seen_reset:
                try:
                    led = int(dut.LED.value)
                except ValueError:
                    led = -1
                    self.fail.append("LED not resolved at tick %d" % self.n)
                self.led = led
                if led >= 0:
                    if (led >> 8) & 0x3F:
                        self.fail.append("LED[13:8] nonzero %x tick %d" % (led, self.n))
                    if bin(led & 0xF).count("1") != 1:
                        self.fail.append("LED[3:0] not one-hot %x tick %d" % (led, self.n))
                    if (led >> 14) & (led >> 15) & 1:
                        self.fail.append("moving and door open tick %d" % self.n)
                    if self.rst_applied and self.check and led != self.model_led:
                        self.fail.append("LED %04x != model %04x at tick %d" % (led, self.model_led, self.n))
                    l15 = (led >> 15) & 1
                    if l15 and not self._prev15:
                        self.stops.append((led & 0xF).bit_length() - 1)
                    self._prev15 = l15
            self.sw_applied = self.sw_req
            self.rst_applied = self.rst_req
            dut.SW.value = self.sw_applied
            dut.CPU_RESETN.value = self.rst_applied

    # ------------------------------------------------------------------ helpers
    def raise_fail(self):
        if self.fail:
            msg = "; ".join(self.fail[:5])
            self.fail = []
            raise AssertionError(msg)

    async def tick(self):
        await RisingEdge(self.dut.CLK100MHZ)
        await Timer(2, "ns")
        self.n += 1
        self.raise_fail()

    async def ticks(self, k):
        for _ in range(k):
            await self.tick()

    async def reset(self, n=3):
        self.sw_req = 0
        await self.ticks(3)
        self.rst_req = 0
        await self.ticks(n)
        self.rst_req = 1
        await self.ticks(3)
        self.stops = []

    async def pulse(self, floor, hold=4):
        self.sw_req |= sw_bit(floor)
        await self.ticks(hold)
        self.sw_req &= ~sw_bit(floor)
        await self.ticks(2)

    async def until(self, cond, limit):
        for i in range(limit):
            if cond():
                return i
            await self.tick()
        raise AssertionError("condition not reached in %d ticks" % limit)

    async def wait_idle(self, limit=20000):
        c = 0
        for _ in range(limit):
            await self.tick()
            if self.model.read_reg(3) == 0 and self.model.read_reg(2) == 0:
                c += 1
            else:
                c = 0
            if c >= 10:
                return
        raise AssertionError("never idle")

    # ------------------------------------------------------------------ UART shell
    async def _send_byte(self, byte):
        bits = [0] + [(byte >> i) & 1 for i in range(8)] + [1]
        for bit in bits:
            self.dut.UART_TXD_IN.value = bit
            await ClockCycles(self.dut.CLK100MHZ, CLKS)

    async def _recv_byte(self, limit=40000):
        clk = self.dut.CLK100MHZ
        for _ in range(limit):
            await RisingEdge(clk)
            if int(self.dut.UART_RXD_OUT.value) == 0:
                break
        else:
            raise AssertionError("no UART response")
        await ClockCycles(clk, CLKS + CLKS // 2)
        val = 0
        for i in range(8):
            val |= int(self.dut.UART_RXD_OUT.value) << i
            await ClockCycles(clk, CLKS)
        assert int(self.dut.UART_RXD_OUT.value) == 1, "stop bit low"
        return val

    async def _recv_frame(self):
        return [await self._recv_byte() for _ in range(7)]

    async def txn(self, cmd, addr, data=0):
        body = [cmd, addr] + list(data.to_bytes(4, "little"))
        chk = 0
        for x in body:
            chk ^= x
        frame = [0xA5] + body + [chk]
        rx = cocotb.start_soon(self._recv_frame())
        for byte in frame:
            await self._send_byte(byte)
        resp = await rx
        assert resp[0] == 0x5A, "response sync %x" % resp[0]
        c = 0
        for x in resp[1:6]:
            c ^= x
        assert c == resp[6], "response checksum"
        return resp[1], int.from_bytes(bytes(resp[2:6]), "little")

    async def shell_read(self, addr):
        st, val = await self.txn(1, addr)
        assert st == 0, "read status %d at %x" % (st, addr)
        return val

    async def reg_read(self, off):
        return await self.shell_read(WIN + off)

    async def reg_write(self, off, val):
        st, _ = await self.txn(2, WIN + off, val)
        assert st == 0, "window write status %d" % st

    async def check_reg(self, off):
        before = self.model.read_reg(off)
        v = await self.reg_read(off)
        after = self.model.read_reg(off)
        assert before == after, "test design: reg %d changed during read" % off
        assert v == after, "reg %d RTL %d model %d" % (off, v, after)
        return v

    async def check_all_regs(self):
        return [await self.check_reg(o) for o in range(5)]


def led_floor(led):
    return (led & 0xF).bit_length() - 1


# req: REQ-07, REQ-12, REQ-15, REQ-19, REQ-26, REQ-08
@cocotb.test()
async def test_reset_smoke(dut):
    b = await Bench.start(dut)
    await b.reset()
    await b.ticks(10)
    assert b.led == 0x0001, "LED after reset %x" % b.led
    did = await b.shell_read(0x00)
    assert did == 0x454C4556, "design id %x" % did
    vals = await b.check_all_regs()
    assert vals == [0, 0, 0, 0, 0], vals
    await b.ticks(100)
    assert b.led == 1


# req: REQ-01, REQ-08, REQ-09, REQ-10, REQ-11, REQ-05, REQ-06
@cocotb.test()
async def test_switch_calls(dut):
    b = await Bench.start(dut)
    await b.reset()
    cur = 0
    for n in [2, 0, 3, 1, 3, 0, 1, 2, 2, 0]:
        b.sw_req |= sw_bit(n)
        if n != cur:
            lat = await b.until(lambda: (b.led >> (4 + n)) & 1, 50)
            assert lat <= 5, "call to LED latency %d" % lat
        await b.ticks(4)
        b.sw_req &= ~sw_bit(n)
        await b.wait_idle()
        cur = n
        assert led_floor(b.led) == n, "ended at floor %d, want %d" % (led_floor(b.led), n)
        assert b.led == (1 << n), "LED not just floor: %x" % b.led
    # several calls at once
    b.sw_req |= sw_bit(1) | sw_bit(3)
    await b.ticks(8)
    assert (b.led >> 4) & 0xF != 0
    b.sw_req = 0
    await b.wait_idle()
    # SW[0] and SW[15:5] never call
    b.sw_req = 0xFFE1
    await b.ticks(20)
    assert (b.led >> 4) & 0xF == 0, "stray call %x" % b.led
    b.sw_req = 0
    await b.wait_idle()


# req: REQ-02
@cocotb.test()
async def test_held_switch(dut):
    b = await Bench.start(dut)
    await b.reset()
    b.sw_req = sw_bit(0) | sw_bit(3)
    await b.ticks(3 * F + 2 * D)
    await b.wait_idle()
    await b.ticks(3 * F)
    assert b.stops == [0, 3], "stops %s" % b.stops
    assert b.led == 0b1000, "%x" % b.led
    b.sw_req = 0
    await b.ticks(10)
    b.sw_req = sw_bit(0)
    await b.ticks(10)
    await b.wait_idle()
    await b.ticks(3 * F)
    assert b.stops == [0, 3, 0], "stops %s" % b.stops
    b.sw_req = 0
    await b.ticks(10)


# req: REQ-03, REQ-04, REQ-09, REQ-11, REQ-21, REQ-22
@cocotb.test()
async def test_timing(dut):
    b = await Bench.start(dut)
    await b.reset()
    await b.ticks(5)
    b.sw_req = sw_bit(2)
    await b.until(lambda: (b.led >> 14) & 1, 50)
    b.sw_req = 0
    t0 = b.n
    last = led_floor(b.led)
    changes = []
    while (b.led >> 14) & 1:
        await b.tick()
        fl = led_floor(b.led)
        if fl != last:
            changes.append(b.n - t0)
            last = fl
        assert b.n - t0 < 4 * F
    move_ticks = b.n - t0
    assert abs(move_ticks - 2 * F) <= 2, "moving %d ticks, want %d" % (move_ticks, 2 * F)
    assert len(changes) == 2 and abs(changes[0] - F) <= 2 and abs(changes[1] - 2 * F) <= 2, changes
    assert (b.led >> 15) & 1, "door should open on arrival"
    t1 = b.n
    while (b.led >> 15) & 1:
        assert not (b.led >> 14) & 1
        await b.tick()
        assert b.n - t1 < 2 * D
    assert abs((b.n - t1) - D) <= 2, "door open %d ticks, want %d" % (b.n - t1, D)
    await b.wait_idle()
    assert b.led == 0b100


# req: REQ-05, REQ-06
@cocotb.test()
async def test_direction(dut):
    b = await Bench.start(dut)
    await b.reset()
    # continue up past called floors, stop at 1,2,3 in order
    await b.pulse(3)
    await b.until(lambda: (b.led >> 14) & 1, 50)
    await b.pulse(1)
    await b.pulse(2)
    await b.wait_idle()
    assert b.stops == [1, 2, 3], b.stops
    # down: 2 then 0
    b.stops = []
    await b.pulse(0)
    await b.pulse(2)
    await b.wait_idle()
    assert b.stops == [2, 0], b.stops
    # a call behind is not served before the one ahead
    b.stops = []
    await b.pulse(3)
    await b.until(lambda: (b.led >> 14) & 1, 50)
    await b.pulse(0)
    await b.wait_idle()
    assert b.stops == [3, 0], b.stops
    # at 0: go to 3, then from 3 call 1, and 3 and 2 behind during travel down
    await b.pulse(3)
    await b.wait_idle()
    b.stops = []
    await b.pulse(1)
    await b.until(lambda: (b.led >> 14) & 1, 50)
    await b.pulse(3)
    await b.pulse(2)
    await b.wait_idle()
    assert b.stops == [2, 1, 3], b.stops
    # at 3
    b.stops = []
    await b.pulse(0)
    await b.until(lambda: (b.led >> 14) & 1, 50)
    await b.pulse(1)
    await b.wait_idle()
    assert b.stops == [1, 0], b.stops
    # idle at the middle, then calls both sides
    b.stops = []
    await b.pulse(2)
    await b.wait_idle()
    b.sw_req |= sw_bit(0) | sw_bit(3)
    await b.ticks(5)
    b.sw_req = 0
    await b.wait_idle()
    assert sorted(b.stops[1:]) == [0, 3], b.stops
    await b.ticks(10)


# req: REQ-23, REQ-24, REQ-25
@cocotb.test()
async def test_door_window_calls(dut):
    b = await Bench.start(dut)
    offs = set(range(F - 6, F + 14)) | set(range(F + D - 10, F + D + 14)) | set(range(F + 14, F + D - 10, 23))
    for p in sorted(offs):
        await b.reset()
        await b.ticks(3)
        hist = []
        total = F + D + 60
        for i in range(total):
            if i == 0:
                b.sw_req = sw_bit(1)
            if i == 3:
                b.sw_req &= ~sw_bit(1)
            if i == p:
                b.sw_req |= sw_bit(1)
            if i == p + 4:
                b.sw_req &= ~sw_bit(1)
            await b.tick()
            hist.append(b.led)
        rise = next((i for i, v in enumerate(hist) if (v >> 15) & 1), None)
        assert rise is not None, "door never opened (p=%d)" % p
        fall = next(i for i in range(rise, total) if not (hist[i] >> 15) & 1)
        if p >= rise and p + 8 < rise + D:
            # call for the floor whose door is open: not latched, door timer not restarted
            assert abs((fall - rise) - D) <= 1, "p=%d: door open %d, want %d" % (p, fall - rise, D)
            assert not any((hist[i] >> 5) & 1 for i in range(p, fall)), "p=%d same-floor call latched" % p
            assert not any((hist[i] >> 14) & 1 for i in range(rise, fall))
        await b.wait_idle()
    b.sw_req = 0


# req: REQ-25
@cocotb.test()
async def test_idle_same_floor_call(dut):
    b = await Bench.start(dut)
    await b.reset()
    await b.ticks(5)
    b.sw_req = sw_bit(0)
    lat = await b.until(lambda: (b.led >> 15) & 1, 50)
    assert lat <= 12, "door opened after %d" % lat
    t = b.n
    saw_move = False
    while (b.led >> 15) & 1:
        saw_move |= bool((b.led >> 14) & 1)
        await b.tick()
    assert not saw_move and abs((b.n - t) - D) <= 2
    b.sw_req = 0
    await b.wait_idle()
    assert b.led == 1
    await b.pulse(2)
    await b.wait_idle()
    b.stops = []
    b.sw_req = sw_bit(2)
    await b.until(lambda: (b.led >> 15) & 1, 50)
    t = b.n
    while (b.led >> 15) & 1:
        assert not (b.led >> 14) & 1
        await b.tick()
    assert abs((b.n - t) - D) <= 2
    b.sw_req = 0
    await b.wait_idle()
    assert b.stops == [2] and b.led == 0b100


# req: REQ-13, REQ-19, REQ-20, REQ-27, REQ-28, REQ-15
@cocotb.test()
async def test_shell_registers(dut):
    b = await Bench.start(dut)
    await b.reset()
    await b.ticks(5)
    # in motion: PENDING and STATE are stable during these reads
    b.sw_req = sw_bit(3)
    await b.until(lambda: (b.led >> 14) & 1, 50)
    b.sw_req = 0
    v = await b.check_reg(2)
    assert v == 0b1000
    v = await b.check_reg(3)
    assert v == 1
    await b.wait_idle()
    await b.pulse(1)
    await b.wait_idle()
    vals = await b.check_all_regs()
    assert vals == [1, 1, 0, 0, 5], vals
    # RO writes ignored
    for off, val in [(0, 3), (1, 0), (3, 2), (4, 0xFFFF), (0, 0), (3, 1)]:
        await b.reg_write(off, val)
        await b.ticks(5)
        vals = await b.check_all_regs()
        assert vals == [1, 1, 0, 0, 5], vals
    # unmapped offsets read 0 and ignore writes
    for off in [5, 6, 7, 0x10, 0x40, 0x7E, 0x7F]:
        assert await b.reg_read(off) == 0, "offset %x" % off
        await b.reg_write(off, 0xFFFFFFFF)
        assert await b.reg_read(off) == 0, "offset %x after write" % off
    vals = await b.check_all_regs()
    assert vals == [1, 1, 0, 0, 5], vals
    await b.ticks(20)
    assert b.led == 0b10
    assert await b.shell_read(0x00) == 0x454C4556


# req: REQ-14, REQ-10, REQ-13
@cocotb.test()
async def test_shell_call_write(dut):
    b = await Bench.start(dut)
    await b.reset()
    await b.ticks(5)
    for mask, floor, moves in [(0b0100, 2, 2), (0b1001, 0, 6)]:
        b.check = False
        await b.reg_write(2, mask)
        b.model.write_reg(2, mask)
        await b.ticks(3 * F + 3 * D + 500)
        await b.wait_idle()
        await b.ticks(20)
        assert b.led == b.model_led, "led %x model %x" % (b.led, b.model_led)
        assert b.led == (1 << floor), "led %x" % b.led
        b.check = True
        vals = await b.check_all_regs()
        assert vals == [floor, 1 if floor == 0 else 0, 0, 0, moves], vals
    # shell write to the floor the lift idles at opens the door without moving
    b.check = False
    await b.reg_write(2, 0b0001)
    b.model.write_reg(2, 0b0001)
    await b.ticks(D + 500)
    await b.wait_idle()
    await b.ticks(20)
    assert b.led == b.model_led == 1
    b.check = True
    await b.check_all_regs()


# req: REQ-12, REQ-07
@cocotb.test()
async def test_reset_midrun(dut):
    b = await Bench.start(dut)
    await b.reset()
    await b.pulse(1)
    await b.wait_idle()
    for when in [F // 2, F + 30, 2 * F, 2 * F + 50]:
        await b.reset()
        b.sw_req = sw_bit(3)
        await b.ticks(5)
        b.sw_req = sw_bit(3) | sw_bit(1)
        await b.ticks(5)
        b.sw_req = 0
        await b.ticks(when)
        await b.reset()
        await b.ticks(10)
        assert b.led == 1, "LED after reset %x" % b.led
        await b.ticks(100)
        assert b.led == 1
    await b.pulse(3)
    await b.until(lambda: (b.led >> 15) & 1, 3 * F + 100)
    await b.ticks(50)
    await b.reset()
    await b.ticks(10)
    assert b.led == 1
    vals = await b.check_all_regs()
    assert vals == [0, 0, 0, 0, 0], vals
    await b.ticks(3 * F)
    assert b.led == 1


# req: REQ-01, REQ-02, REQ-05, REQ-06, REQ-08, REQ-09, REQ-10, REQ-11, REQ-23, REQ-24, REQ-25, REQ-26
@cocotb.test()
async def test_random_traffic(dut):
    b = await Bench.start(dut)
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    rnd = random.Random(seed)
    await b.reset()
    for cyc in range(40000):
        r = rnd.random()
        if r < 1 / 60:
            b.sw_req ^= 1 << rnd.randint(1, 4)
        elif r < 1 / 60 + 1 / 400:
            b.sw_req ^= 1 << rnd.choice([0, 5, 6, 9, 15])
        if rnd.random() < 1 / 20000:
            b.sw_req = 0
            await b.ticks(8)
            await b.reset()
        await b.tick()
    b.sw_req = 0
    await b.wait_idle()
    await b.check_all_regs()
