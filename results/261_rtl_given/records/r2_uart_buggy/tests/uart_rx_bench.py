"""cocotb bench for the 8N1 UART receiver, checked against model.py.

Timing convention: tick index t counts clock edges; rx driven low before edge t0 is the
start of a frame.  The model pulse then appears at t0 + 2 + 9.5*CPB.  The RTL may differ from the
model by a few clocks (spec: +-2), so events are compared with a tolerance of 3 clocks
and also against the spec window (stop centre - 1 .. end of stop bit, plus the 2 clock
synchroniser and the +-2 tolerance on the upper side).
Reading chosen: a low stop bit followed by a still-low line is NOT a start (resolved question).
Reset is synchronous: the outputs are only checked after the start-up reset edges (the first
3 ticks of a bench race with the rst write and leftover state; nothing is promised there).
"""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402
import model  # noqa: E402
from model import Model  # noqa: E402

TOL = 3


def get_cpb(dut):
    try:
        return int(dut.CLKS_PER_BIT.value)
    except Exception:
        pass
    try:
        return int(os.environ["BENCH_CPB"])
    except Exception:
        return 16


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.cpb = get_cpb(dut)
        self.m = Model(CLKS_PER_BIT=self.cpb)
        self.t = 0
        self.rx = 1
        self.dev = []
        self.mev = []
        self.windows = []
        self.prev_d = 0

    async def start(self):
        self.dut.rx.value = 1
        self.dut.rst.value = 1
        cocotb.start_soon(Clock(self.dut.clk, 10, "ns").start())
        self.m.reset()
        self.prev_d = 0
        for _ in range(3):
            await self.tick(1, 1)
        self.clear()

    def clear(self):
        self.dev = []
        self.mev = []
        self.windows = []

    async def tick(self, rx=None, rst=0):
        if rx is None:
            rx = self.rx
        self.rx = rx
        self.dut.rx.value = rx
        self.dut.rst.value = rst
        await RisingEdge(self.dut.clk)
        await Timer(1, "ns")
        mo = self.m.step({"rx": rx, "rst": rst})
        d = int(self.dut.data.value)
        v = int(self.dut.valid.value)
        e = int(self.dut.frame_err.value)
        t = self.t
        self.t += 1
        if t < 3:
            # start-up reset edges: nothing promised yet (synchronous reset, leftover state)
            self.prev_d = 0
            return
        assert not (v and e), f"t={t}: valid and frame_err together"
        if rst:
            assert (d, v, e) == (0, 0, 0), f"t={t}: outputs in reset data={d} v={v} e={e}"
            self.prev_d = 0
            return
        if v:
            self.dev.append((t, "v", d))
        if e:
            self.dev.append((t, "e", d))
        if mo["valid"]:
            self.mev.append((t, "v", mo["data"]))
        if mo["frame_err"]:
            self.mev.append((t, "e", mo["data"]))
        if d != self.prev_d:
            assert v, f"t={t}: data changed {self.prev_d:#x}->{d:#x} without valid"
        self.prev_d = d

    async def idle(self, n):
        for _ in range(n):
            await self.tick(1)

    def levels(self, byte, stop=1, jitter=False):
        c = self.cpb
        lv = [0] * c
        for i in range(8):
            lv += [(byte >> i) & 1] * c
        lv += [stop] * c
        if jitter and c >= 8:
            for b in range(1, 10):
                if random.random() < 0.5:
                    lv[b * c] = lv[b * c - 1]
        return lv

    async def send_frame(self, byte, stop=1, jitter=False):
        c = self.cpb
        t0 = self.t
        self.windows.append((t0 + 9 * c + c // 2 - 1, t0 + 10 * c + 4))
        for l in self.levels(byte, stop, jitter):
            await self.tick(l)

    def check_events(self, label, windows=True):
        d, m = self.dev, self.mev
        assert len(d) == len(m), f"{label}: dut events {d} model events {m}"
        for a, b in zip(d, m):
            assert a[1] == b[1], f"{label}: kind {a} vs {b}"
            assert a[2] == b[2], f"{label}: data {a} vs {b}"
            assert abs(a[0] - b[0]) <= TOL, f"{label}: timing {a} vs {b}"
        if windows and len(self.windows) == len(d):
            for (lo, hi), a in zip(self.windows, d):
                assert lo <= a[0] <= hi, f"{label}: pulse {a} outside window {lo}..{hi}"
        self.clear()


async def setup(dut):
    b = Bench(dut)
    await b.start()
    return b


# req: REQ-18, REQ-20, REQ-21, REQ-22, REQ-27
@cocotb.test()
async def test_reset_state(dut):
    b = await setup(dut)
    assert int(dut.data.value) == 0
    assert int(dut.valid.value) == 0 and int(dut.frame_err.value) == 0
    await b.idle(3 * b.cpb)
    assert b.dev == [] and b.mev == []
    # a good frame, then reset again: data returns to 0, outputs low during reset
    await b.send_frame(0xA5)
    await b.idle(b.cpb)
    b.check_events("pre-reset frame")
    assert int(dut.data.value) == 0xA5
    for _ in range(3):
        await b.tick(1, 1)
    assert int(dut.data.value) == 0
    await b.idle(3 * b.cpb)
    assert b.dev == []
    assert int(dut.data.value) == 0


# req: REQ-01, REQ-02, REQ-06, REQ-08, REQ-09, REQ-13, REQ-17, REQ-25
@cocotb.test()
async def test_basic_bytes(dut):
    b = await setup(dut)
    gaps = [1, 3, b.cpb // 2, b.cpb, 2 * b.cpb + 1, 5 * b.cpb, 7]
    for i, byte in enumerate([0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80, 0xA5, 0x3C, 0xC3]):
        await b.idle(gaps[i % len(gaps)])
        await b.send_frame(byte)
        await b.idle(b.cpb)
        b.check_events(f"byte {byte:#x}")
    # jittered bit edges (one clock late) still sample at the centre
    for byte in (0x96, 0x69, 0xF0, 0x0F):
        await b.idle(3)
        await b.send_frame(byte, jitter=True)
        await b.idle(b.cpb)
        b.check_events(f"jitter {byte:#x}")


# req: REQ-07
@cocotb.test()
async def test_bit_order(dut):
    b = await setup(dut)
    for i in range(8):
        for byte in (1 << i, (~(1 << i)) & 0xFF):
            await b.idle(2)
            await b.send_frame(byte)
            await b.idle(b.cpb)
            assert b.dev and b.dev[0][2] == byte, f"byte {byte:#x} got {b.dev}"
            b.check_events(f"order {byte:#x}")


# req: REQ-10, REQ-11, REQ-12, REQ-14, REQ-19, REQ-15, REQ-02
@cocotb.test()
async def test_frame_error(dut):
    b = await setup(dut)
    # bad frame with no previous good byte: data stays 0
    await b.send_frame(0x3C, stop=0)
    await b.idle(b.cpb)
    assert [e[1] for e in b.dev] == ["e"] and b.dev[0][2] == 0
    b.check_events("err first")
    await b.send_frame(0xA5)
    await b.idle(2)
    await b.send_frame(0x5A, stop=0)
    await b.idle(b.cpb)
    assert [e[1] for e in b.dev] == ["v", "e"]
    assert b.dev[1][2] == 0xA5 and int(dut.data.value) == 0xA5
    b.check_events("good then err")
    # low stop bit followed by a line that stays low: no start without a rising edge
    await b.send_frame(0x00, stop=0)
    for _ in range(2 * b.cpb):
        await b.tick(0)
    await b.idle(2 * b.cpb)
    await b.send_frame(0x77)
    await b.idle(b.cpb)
    b.check_events("low line after error", windows=False)
    # several bad frames then good frame
    for byte in (0xFF, 0x00, 0x81):
        await b.idle(2)
        await b.send_frame(byte, stop=0)
    await b.idle(2)
    await b.send_frame(0x12)
    await b.idle(b.cpb)
    b.check_events("bad run")


# req: REQ-01, REQ-03, REQ-04, REQ-05
@cocotb.test()
async def test_false_start(dut):
    b = await setup(dut)
    c = b.cpb
    for w in range(1, c // 2 - 2):
        await b.idle(c)
        for _ in range(w):
            await b.tick(0)
        await b.idle(c)
        assert b.dev == [], f"glitch width {w}: output {b.dev}"
    # recovery: good frame after glitches
    await b.send_frame(0xC5)
    await b.idle(c)
    b.check_events("after glitches")
    # a low pulse that lasts past the check point is a real start (line high afterwards -> 0xFF)
    if c >= 8:
        w = c // 2 + 3
        await b.idle(c)
        for _ in range(w):
            await b.tick(0)
        await b.idle(11 * c)
        b.check_events("long glitch", windows=False)
        await b.send_frame(0x42)
        await b.idle(c)
        b.check_events("after long glitch")


# req: REQ-23, REQ-24, REQ-18, REQ-20, REQ-21
@cocotb.test()
async def test_reset_mid_frame(dut):
    b = await setup(dut)
    c = b.cpb
    step = 1 if c <= 16 else 3
    for o in range(0, 10 * c + 4, step):
        await b.idle(2)
        byte = random.getrandbits(8) | 1
        lv = b.levels(byte)
        for l in lv[:o]:
            await b.tick(l)
        await b.tick(1, 1)  # reset for one clock, rx idle high
        b.clear()
        await b.idle(c + 4)
        assert b.dev == [], f"offset {o}: pulse after reset {b.dev}"
        assert int(dut.data.value) == 0
        await b.send_frame(byte ^ 0x5A)
        await b.idle(c)
        b.check_events(f"reset at {o}")


# req: REQ-16, REQ-17
@cocotb.test()
async def test_back_to_back(dut):
    b = await setup(dut)
    await b.idle(4)
    for _ in range(10):
        await b.send_frame(random.getrandbits(8))
    await b.idle(b.cpb)
    assert len(b.dev) == 10
    b.check_events("back to back")
    await b.send_frame(0x81)
    await b.send_frame(0x7E)
    await b.send_frame(0x00)
    await b.send_frame(0xFF)
    await b.idle(b.cpb)
    b.check_events("back to back 2")


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16, REQ-17, REQ-19, REQ-22, REQ-25, REQ-27
@cocotb.test()
async def test_random_traffic(dut):
    b = await setup(dut)
    c = b.cpb
    for n in range(150):
        r = random.random()
        gap = random.choice([0, 0, 1, 3, c // 2, c, 2 * c + 1, random.randint(0, 3 * c)])
        if r < 0.1 and c >= 8:
            await b.idle(c)
            for _ in range(random.randint(1, c // 2 - 3)):
                await b.tick(0)
            await b.idle(c)
        bad = random.random() < 0.15
        if bad and gap < 2:
            gap = 2
        await b.idle(gap)
        await b.send_frame(random.getrandbits(8), stop=0 if bad else 1, jitter=random.random() < 0.5)
        if bad:
            await b.idle(2)
        if n % 10 == 9:
            await b.idle(c)
            b.check_events(f"random {n}", windows=False)
    await b.idle(2 * c)
    b.check_events("random end", windows=False)
