"""cocotb bench for t1_debounce_bank: RTL against model.py, cycle by cycle on LED, register reads at quiet times.

Link/bench parameters are shortened (DEBOUNCE_CYCLES=16, CLKS_PER_BIT=8); the model takes the same values.
"""
import inspect
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import FallingEdge, RisingEdge, Timer  # noqa: E402

import model  # noqa: E402
from model import Model  # noqa: E402

D = 16
CPB = 8
TMO = 2000
PARAMS = dict(DEBOUNCE_CYCLES=D, CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=TMO, BUILD_STAMP=0, DESIGN_ID=1145196107)
WIN = 0x80


def enc(cmd, addr, data=0):
    body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
    chk = 0
    for b in body:
        chk ^= b
    return bytes([0xA5]) + body + bytes([chk])


def dec(frame):
    assert len(frame) == 7 and frame[0] == 0x5A, "bad response frame %r" % (frame,)
    chk = 0
    for b in frame[1:6]:
        chk ^= b
    assert chk == frame[6], "response checksum %r" % (frame,)
    return frame[1], int.from_bytes(frame[2:6], "little")


class Rx:
    def __init__(self):
        self.state = 0
        self.cnt = 0
        self.bits = []
        self.bytes = []

    def feed(self, v):
        if self.state == 0:
            if v == 0:
                self.state = 1
                self.cnt = 0
                self.bits = []
            return
        self.cnt += 1
        if self.cnt % CPB == CPB // 2 and self.cnt >= CPB + CPB // 2:
            self.bits.append(v)
            if len(self.bits) == 9:  # 8 data + stop
                val = sum(b << i for i, b in enumerate(self.bits[:8]))
                self.bytes.append(val)
                self.state = 0


class H:
    def __init__(self, dut):
        self.dut = dut
        self.m = Model(**PARAMS)
        self.btnc = 0
        self.sw = 0
        self.tx = 1
        self.resetn = 0
        self.stable = 0
        self.check = True
        self.log = None
        self.last_led = 0

    # ---- clocking -------------------------------------------------------
    async def start(self):
        cocotb.start_soon(Clock(self.dut.CLK100MHZ, 10, "ns").start())
        self.resetn = 0
        self.check = False
        await FallingEdge(self.dut.CLK100MHZ)
        await self.tick(6)
        self.resetn = 1
        self.check = True
        await self.tick(8)
        self.stable = 0

    async def tick(self, n=1):
        d = self.dut
        for _ in range(n):
            d.BTNC.value = self.btnc
            d.SW.value = self.sw
            d.UART_TXD_IN.value = self.tx
            d.CPU_RESETN.value = self.resetn
            out = self.m.step({"BTNC": self.btnc, "SW": self.sw, "CPU_RESETN": self.resetn})
            await RisingEdge(d.CLK100MHZ)
            await FallingEdge(d.CLK100MHZ)
            self.stable += 1
            led = int(d.LED.value)
            self.last_led = led
            if self.log is not None:
                self.log.append((led, out["LED"]))
            if self.check:
                assert led == out["LED"], "LED %04x != model %04x (btnc=%d sw=%04x)" % (
                    led, out["LED"], self.btnc, self.sw)

    # ---- inputs ---------------------------------------------------------
    def raw_vec(self):
        return (self.sw & 0xFFFE) | self.btnc

    def drive(self, btnc=None, sw=None):
        ch = False
        if btnc is not None and (btnc & 1) != self.btnc:
            self.btnc = btnc & 1
            ch = True
        if sw is not None and (sw & 0xFFFF) != self.sw:
            self.sw = sw & 0xFFFF
            ch = True
        if ch:
            self.stable = 0

    def drive_vec(self, v):
        self.drive(btnc=v & 1, sw=v & 0xFFFE)

    def setk(self, k, v):
        vec = self.raw_vec()
        vec = (vec & ~(1 << k)) | ((v & 1) << k)
        self.drive_vec(vec)

    async def settle(self):
        while self.stable < D + 10:
            await self.tick()

    # ---- shell ----------------------------------------------------------
    async def txn(self, cmd, addr, data=0, hook=None):
        req = enc(cmd, addr, data)
        bits = []
        for b in req:
            bits += [0] + [(b >> i) & 1 for i in range(8)] + [1]
        wave = [lv for lv in bits for _ in range(CPB)]
        rx = Rx()
        i = 0
        limit = len(wave) + 40 * CPB * 10
        while len(rx.bytes) < 7:
            if hook is not None:
                hook(i)
            self.tx = wave[i] if i < len(wave) else 1
            await self.tick()
            rx.feed(int(self.dut.UART_RXD_OUT.value))
            i += 1
            assert i < limit, "no response to %r (got %r)" % (req.hex(), rx.bytes)
        self.tx = 1
        await self.tick(3 * CPB)
        return dec(bytes(rx.bytes))

    async def rd(self, off):
        """Read a window register at a quiet time, compare with the model."""
        await self.settle()
        st, val = await self.txn(1, WIN + off)
        assert st == 0, "read of offset %#x status %d" % (off, st)
        exp = self.m.read_reg(off)
        assert val == exp, "offset %#x: RTL %#x model %#x" % (off, val, exp)
        return val

    async def wr(self, off, val):
        await self.settle()
        st, _ = await self.txn(2, WIN + off, val)
        assert st == 0, "write of offset %#x status %d" % (off, st)
        self.m.write_reg(off, val)

    async def shell_read(self, addr):
        await self.settle()
        return await self.txn(1, addr)


async def new(dut):
    h = H(dut)
    await h.start()
    return h


# req: REQ-13, REQ-23, REQ-24, REQ-21, REQ-11
@cocotb.test()
async def test_reset_values_and_design_id(dut):
    h = await new(dut)
    exp = {0: 0, 1: 0, 2: 0xFFFF, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0}
    for off in range(8):
        v = await h.rd(off)
        assert v == exp[off], "reset value of offset %d: %#x" % (off, v)
    st, did = await h.shell_read(0)
    assert st == 0 and did == 0x44424E4B, "DESIGN_ID %#x" % did
    assert h.last_led == 0


# req: REQ-01, REQ-15, REQ-02, REQ-05, REQ-11
@cocotb.test()
async def test_input_mapping(dut):
    h = await new(dut)
    for k in range(16):
        h.drive_vec(1 << k)
        await h.settle()
        assert h.last_led == 1 << k, "input %d: LED %04x" % (k, h.last_led)
        assert await h.rd(0) == 1 << k
        c = await h.rd(4 + k // 4)
        # earlier inputs of the same COUNT register have risen and fallen (2 changes each); input k has risen once
        exp = 1 << (8 * (k % 4))
        for i in range(k - k % 4, k):
            exp += 2 << (8 * (i % 4))
        assert c == exp, "count of input %d: %#x (expected %#x)" % (k, c, exp)
        h.drive_vec(0)
        await h.settle()
        assert h.last_led == 0
    # SW[0] is unused
    h.drive(sw=1)
    await h.tick(D + 12)
    assert h.last_led == 0
    h.drive(sw=0)
    await h.settle()


# req: REQ-03, REQ-04, REQ-05
@cocotb.test()
async def test_debounce_boundary(dut):
    h = await new(dut)
    await h.settle()
    # latency: D clocks + 2-clock synchroniser + 1 clock to the LED
    h.setk(2, 1)
    t = 0
    while not (h.last_led >> 2) & 1:
        await h.tick()
        t += 1
        assert t < 3 * D
    assert D + 2 <= t <= D + 4, "latency %d" % t
    h.setk(2, 0)
    await h.settle()
    assert h.last_led == 0
    for w in range(1, D + 4):
        k = (w * 5) % 16
        h.setk(k, 1)
        seen = False
        for _ in range(w):
            await h.tick()
            seen |= bool((h.last_led >> k) & 1)
        h.setk(k, 0)
        for _ in range(D + 12):
            await h.tick()
            seen |= bool((h.last_led >> k) & 1)
        assert seen == (w >= D), "pulse width %d on input %d: seen=%s" % (w, k, seen)
        await h.settle()
        assert h.last_led == 0


# req: REQ-02, REQ-03, REQ-04, REQ-16
@cocotb.test()
async def test_bounce_and_isolation(dut):
    h = await new(dut)
    for k in range(16):
        bg = ((0xA5C3 ^ (k * 0x0F0F + k)) & 0xFFFF) & ~(1 << k)
        h.drive_vec(bg)
        await h.settle()
        assert h.last_led == bg
        # short pulse on k: nothing changes anywhere
        h.setk(k, 1)
        for _ in range(D - 2):
            await h.tick()
            assert h.last_led == bg, "pulse on %d disturbed LED %04x" % (k, h.last_led)
        h.setk(k, 0)
        for _ in range(D + 6):
            await h.tick()
            assert h.last_led == bg
        # bounce: high D-1, low 1, repeated: the pending count restarts every time
        for _ in range(3):
            h.setk(k, 1)
            for _ in range(D - 1):
                await h.tick()
                assert h.last_led == bg
            h.setk(k, 0)
            await h.tick()
            assert h.last_led == bg
        # steady high: only bit k changes
        h.setk(k, 1)
        seen = False
        for _ in range(D + 8):
            await h.tick()
            assert (h.last_led & ~(1 << k)) == bg, "other inputs changed"
            seen |= bool((h.last_led >> k) & 1)
        assert seen
        h.setk(k, 0)
        await h.settle()
        assert h.last_led == bg


# req: REQ-06, REQ-07, REQ-08, REQ-09, REQ-12, REQ-17, REQ-18, REQ-19, REQ-21, REQ-26, REQ-27, REQ-31
@cocotb.test()
async def test_edges_and_counts(dut):
    h = await new(dut)

    async def setlvl(k, v):
        h.setk(k, v)
        await h.settle()

    # RISE_EN / FALL_EN read back
    await h.wr(2, 0x5A5A)
    assert await h.rd(2) == 0x5A5A
    await h.wr(3, 0xA5A5)
    assert await h.rd(3) == 0xA5A5
    await h.wr(2, 0xFFFF)
    await h.wr(3, 0)
    assert await h.rd(2) == 0xFFFF and await h.rd(3) == 0

    # default: rising edges only
    await setlvl(5, 1)
    assert await h.rd(1) == 1 << 5
    assert await h.rd(5) == 0x100
    await setlvl(9, 1)
    assert await h.rd(1) == (1 << 5) | (1 << 9)
    await h.wr(1, 0)  # writing 0 leaves flags
    assert await h.rd(1) == 0x220
    await h.wr(1, 0xFFFF & ~(1 << 5))  # clears 9, leaves 5
    assert await h.rd(1) == 0x20
    await h.wr(1, 1 << 5)
    assert await h.rd(1) == 0
    assert await h.rd(6) == 0x100

    # falling edge enabled for input 5
    await h.wr(3, 1 << 5)
    assert await h.rd(3) == 0x20
    await setlvl(5, 0)
    assert await h.rd(1) == 0x20
    assert await h.rd(5) == 0x200
    # rising edge disabled, falling enabled: falling only
    await h.wr(2, 0xFFFF & ~(1 << 5))
    assert await h.rd(2) == 0xFFDF
    await h.wr(1, 1 << 5)
    await setlvl(5, 1)
    assert await h.rd(1) == 0
    assert await h.rd(5) == 0x300
    await setlvl(5, 0)
    assert await h.rd(1) == 0x20
    await h.wr(1, 0xFFFF)
    assert await h.rd(1) == 0
    # both disabled: no flag
    await h.wr(3, 0)
    await setlvl(5, 1)
    await setlvl(5, 0)
    assert await h.rd(1) == 0
    assert await h.rd(5) == 0x600
    # both enabled: both edges
    await h.wr(3, 1 << 5)
    await h.wr(2, 0xFFFF)
    await setlvl(5, 1)
    assert await h.rd(1) == 0x20
    await h.wr(1, 0x20)
    assert await h.rd(1) == 0
    await setlvl(5, 0)
    assert await h.rd(1) == 0x20

    # COUNT writes: clear the four counts of that register only, EDGES untouched
    await setlvl(2, 1)
    await setlvl(13, 1)
    await h.wr(1, 0xFFFF)
    await setlvl(5, 1)  # flag 5 set again
    assert await h.rd(4) == 0x10000
    assert await h.rd(7) == 0x100
    assert await h.rd(1) == 0x20
    await h.wr(5, 0xFFFFFFFF)
    assert await h.rd(5) == 0
    assert await h.rd(1) == 0x20
    assert await h.rd(4) == 0x10000
    assert await h.rd(6) == 0x100
    await h.wr(4, 1)
    assert await h.rd(4) == 0
    assert await h.rd(7) == 0x100
    await h.wr(7, 0)
    assert await h.rd(7) == 0
    await h.wr(6, 0x55)
    assert await h.rd(6) == 0
    assert await h.rd(1) == 0x20


# req: REQ-29, REQ-07
# Reading of REQ-29 asserted: a clean-level event that falls on, or after, the clock of the EDGES clear write leaves the
# flag set; events before the write are cleared. The write clock is not visible at the ports, so the test sweeps the
# event time across the write and asserts a single 0 -> 1 step (set wins on the boundary clock) with both sides present.
@cocotb.test()
async def test_same_clock_set_wins(dut):
    h = await new(dut)
    L = 80 * CPB
    pattern = []
    for p in range(4):
        base = L - D - 20 + 16 * p
        await h.settle()
        await h.wr(1, 0xFFFF)
        assert await h.rd(1) == 0

        def hook(i, base=base):
            kk = i - base
            if 0 <= kk < 16:
                h.setk(kk, 1)

        st, _ = await h.txn(2, WIN + 1, 0xFFFF, hook)
        assert st == 0
        await h.settle()
        st, v = await h.txn(1, WIN + 1)
        assert st == 0
        pattern += [(v >> kk) & 1 for kk in range(16)]
        # bring the model and the RTL back to the same flag state, then inputs low again
        await h.wr(1, 0xFFFF)
        h.drive_vec(0)
        await h.settle()
    first = pattern.index(1) if 1 in pattern else None
    assert first is not None and first > 0, "no 0 -> 1 step in the sweep: %r" % pattern
    assert all(b == 1 for b in pattern[first:]), "flag pattern not monotone: %r" % pattern
    assert all(b == 0 for b in pattern[:first])


# req: REQ-34, REQ-28, REQ-06, REQ-11
@cocotb.test()
async def test_count_wrap(dut):
    h = await new(dut)
    n = 0
    while n < 255:
        n += 1
        h.drive_vec(0xFFFF if n % 2 else 0)
        await h.tick(D + 6)
    for off in range(4, 8):
        assert await h.rd(off) == 0xFFFFFFFF
    assert await h.rd(0) == 0xFFFF
    h.drive_vec(0)
    await h.settle()
    assert await h.rd(4) == 0
    assert await h.rd(7) == 0
    h.drive_vec(0xFFFF)
    await h.settle()
    assert await h.rd(4) == 0x01010101
    assert await h.rd(6) == 0x01010101


async def async_reset(h):
    """Assert CPU_RESETN between clock edges; the LEDs must clear before the next edge."""
    await Timer(1, "ns")
    h.dut.CPU_RESETN.value = 0
    await Timer(1, "ns")
    assert int(h.dut.LED.value) == 0, "reset is not asynchronous"
    h.resetn = 0


# req: REQ-10, REQ-30, REQ-23, REQ-24
@cocotb.test()
async def test_reset_behaviour(dut):
    h = await new(dut)
    # episode A: busy design, asynchronous reset, inputs low at release
    await h.wr(2, 0x00F0)
    await h.wr(3, 0x0F00)
    for k in (7, 2, 10):
        h.setk(k, 1)
        await h.settle()
    h.setk(10, 0)
    await h.settle()
    assert await h.rd(0) == 0x84
    assert await h.rd(1) == 0x480
    assert await h.rd(6) == 0x00020000
    h.setk(3, 1)
    await h.tick(D - 3)
    await async_reset(h)
    h.drive_vec(0)
    await h.tick(5)
    h.resetn = 1
    h.stable = 0
    await h.tick(1)
    exp = {0: 0, 1: 0, 2: 0xFFFF, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0}
    for off in range(8):
        assert await h.rd(off) == exp[off], "after reset offset %d" % off
    assert h.last_led == 0
    # episode B: inputs stay high through reset and release; no stale pending count, flags/counts restart
    h.drive_vec(0x0209)
    await h.tick(D - 3)
    await async_reset(h)
    h.check = False
    await h.tick(5)
    h.resetn = 1
    h.stable = 0
    h.log = []
    await h.tick(D + 16)
    log, h.log = h.log, None
    h.check = True
    for k in (0, 3, 9):
        tm = next(i for i, (_, ml) in enumerate(log) if (ml >> k) & 1)
        tr = next(i for i, (rl, _) in enumerate(log) if (rl >> k) & 1)
        assert tm <= tr <= tm + 5, "input %d rises at %d (model %d) after reset" % (k, tr, tm)
    assert all(rl & ~0x209 == 0 for rl, _ in log)
    await h.settle()
    assert h.last_led == 0x209
    assert await h.rd(0) == 0x209
    assert await h.rd(1) == 0x209
    assert await h.rd(2) == 0xFFFF
    assert await h.rd(3) == 0
    assert await h.rd(4) == 0x01000001
    assert await h.rd(5) == 0
    assert await h.rd(6) == 0x100
    assert await h.rd(7) == 0


# req: REQ-22, REQ-32, REQ-33, REQ-21
@cocotb.test()
async def test_unmapped_and_readonly(dut):
    h = await new(dut)
    await h.wr(2, 0x1234)
    await h.wr(3, 0x0F0F)
    for k in (1, 4, 13):
        h.setk(k, 1)
        await h.settle()
    snap = {}
    for off in range(8):
        snap[off] = await h.rd(off)
    assert snap[2] == 0x1234 and snap[3] == 0x0F0F and snap[0] == 0x2012
    assert snap[1] == (0x2012 & 0x1234)
    offs = [0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x10, 0x44, 0x7F]
    for off in offs:
        assert await h.rd(off) == 0, "offset %#x does not read 0" % off
    for off in offs + [0]:
        await h.wr(off, 0xFFFFFFFF)
    for off in range(8):
        assert await h.rd(off) == snap[off], "offset %d changed by an ignored write" % off


# req: REQ-25, REQ-14, REQ-20, REQ-28
@cocotb.test()
async def test_default_parameters(dut):
    sig = inspect.signature(Model.__init__)
    assert sig.parameters["DEBOUNCE_CYCLES"].default == 2000000
    assert model.Model.__name__ == "Model"
    for name, val in (("DEBOUNCE_CYCLES", D), ("CLKS_PER_BIT", CPB), ("TIMEOUT_CYCLES", TMO), ("BUILD_STAMP", 0)):
        try:
            got = int(getattr(dut, name).value)
        except Exception:
            continue  # parameter not visible in this simulator
        assert got == val, "%s = %d" % (name, got)
    h = await new(dut)
    await h.settle()


# req: REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-16, REQ-17, REQ-26, REQ-27, REQ-19, REQ-31
@cocotb.test()
async def test_random_traffic(dut):
    h = await new(dut)
    rng = random.Random(cocotb.RANDOM_SEED)
    for _ in range(4):
        n = 0
        while n < 1200:
            mode = rng.choice(["glitch", "hold", "burst", "idle"])
            k = rng.randrange(16)
            if mode == "glitch":
                w = rng.randrange(1, D)
                h.setk(k, 1 - ((h.raw_vec() >> k) & 1))
                await h.tick(w)
                h.setk(k, 1 - ((h.raw_vec() >> k) & 1))
                n += w
            elif mode == "hold":
                w = D + rng.randrange(0, 10)
                h.setk(k, 1 - ((h.raw_vec() >> k) & 1))
                await h.tick(w)
                n += w
            elif mode == "burst":
                for _ in range(rng.randrange(3, 12)):
                    h.drive_vec(rng.getrandbits(16))
                    await h.tick(rng.randrange(1, 4))
                    n += 2
            else:
                w = rng.randrange(1, 30)
                await h.tick(w)
                n += w
        await h.settle()
        assert h.last_led == h.raw_vec()
        choice = rng.randrange(4)
        if choice == 0:
            await h.wr(2, rng.getrandbits(16))
        elif choice == 1:
            await h.wr(3, rng.getrandbits(16))
        elif choice == 2:
            await h.wr(1, rng.getrandbits(16))
        else:
            await h.wr(4 + rng.randrange(4), rng.getrandbits(32))
        for off in (0, 1, 2, 3, 4 + rng.randrange(4), 4 + rng.randrange(4)):
            await h.rd(off)
