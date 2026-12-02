"""cocotb bench for uart_rx: RTL against model.py plus direct expectations.

Timing reading (named, since the spec gives a tolerance of +-2 clocks): the RTL pulse is compared with the
model's pulse within +-2 clocks, and with the spec window [stop centre - 1, end of stop + 2] measured on the
rx drive timeline (+2 for the 2-flop synchroniser tolerance).
"""
import os
import random
import sys
from pathlib import Path

import cocotb
from cocotb.triggers import RisingEdge, FallingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

CPB = int(os.environ.get("UART_CPB", "16"))
TOL = 2


async def clk_gen(dut):
    while True:
        dut.clk.value = 1
        await Timer(5, "ns")
        dut.clk.value = 0
        await Timer(5, "ns")


class Bench:
    def __init__(self, dut, cpb=CPB):
        self.dut = dut
        self.cpb = cpb
        self.m = model.Model(CLKS_PER_BIT=cpb)
        self.t = 0
        self.rx = 1
        self.rst = 1
        self.dev = []   # (t, kind, data)
        self.mev = []
        self.exp = []   # (lo, hi, kind, data)
        self.dd = []
        self.md = []
        self.last_good = 0
        self.pv = 0
        self.pf = 0

    async def start(self):
        self.dut.clk.value = 0
        self.dut.rx.value = 1
        self.dut.rst.value = 1
        cocotb.start_soon(clk_gen(self.dut))
        await FallingEdge(self.dut.clk)
        for _ in range(4):
            await self.tick(1, 1)
        await self.tick(1, 0)

    async def tick(self, rx=None, rst=None):
        if rx is not None:
            self.rx = rx
        if rst is not None:
            self.rst = rst
        d = self.dut
        d.rx.value = self.rx
        d.rst.value = self.rst
        await RisingEdge(d.clk)
        await FallingEdge(d.clk)
        mo = self.m.step({"rx": self.rx, "rst": self.rst})
        data = int(d.data.value)
        v = int(d.valid.value)
        f = int(d.frame_err.value)
        t = self.t
        assert not (v and f), f"valid and frame_err together at {t}"
        if self.rst:
            self.last_good = 0
            assert v == 0 and f == 0, f"valid/frame_err high during reset at {t}"
            assert data == 0, f"data {data:#x} not 0 after reset at {t}"
        if v and self.pv:
            raise AssertionError(f"valid longer than 1 clock at {t}")
        if f and self.pf:
            raise AssertionError(f"frame_err longer than 1 clock at {t}")
        self.pv, self.pf = v, f
        if v:
            self.dev.append((t, "v", data))
        if f:
            self.dev.append((t, "f", data))
        if mo["valid"]:
            self.mev.append((t, "v", mo["data"]))
        if mo["frame_err"]:
            self.mev.append((t, "f", mo["data"]))
        self.dd.append(data)
        self.md.append(mo["data"])
        self.t += 1

    async def idle(self, n):
        for _ in range(n):
            await self.tick(1)

    async def hold(self, v, n):
        for _ in range(n):
            await self.tick(v)

    def expect_frame(self, t0, byte, stop):
        c = self.cpb
        lo = t0 + 9 * c + c // 2 - 1
        hi = t0 + 10 * c + TOL
        if stop:
            self.last_good = byte
            self.exp.append((lo, hi, "v", byte))
        else:
            self.exp.append((lo, hi, "f", self.last_good))

    async def send_frame(self, byte, stop=1, expect=True, eye=False, blip=False):
        c = self.cpb
        t0 = self.t
        if blip:
            await self.hold(0, 2)
            await self.tick(1)
            await self.hold(0, c - 3)
        else:
            await self.hold(0, c)
        for i in range(8):
            bit = (byte >> i) & 1
            if eye:
                for k in range(c):
                    inside = abs(k - c // 2) <= 2
                    await self.tick(bit if inside else 1 - bit)
            else:
                await self.hold(bit, c)
        await self.hold(stop, c)
        if expect:
            self.expect_frame(t0, byte, stop)
        return t0

    def finish(self):
        assert len(self.dev) == len(self.exp), f"events {self.dev} expected {self.exp}"
        for (t, k, d), (lo, hi, ek, ed) in zip(self.dev, self.exp):
            assert k == ek, f"kind {k} expected {ek} at {t}"
            assert d == ed, f"data {d:#x} expected {ed:#x} at {t}"
            assert lo <= t <= hi, f"pulse at {t} outside window [{lo},{hi}]"
        assert len(self.dev) == len(self.mev), f"dut {self.dev} model {self.mev}"
        for (t, k, d), (mt, mk, md) in zip(self.dev, self.mev):
            assert k == mk and d == md, f"dut {(t, k, d)} model {(mt, mk, md)}"
            assert abs(t - mt) <= TOL, f"dut pulse {t} model pulse {mt}"
        mts = [e[0] for e in self.mev]
        for t in range(len(self.dd)):
            if any(abs(t - x) <= TOL + 1 for x in mts):
                continue
            assert self.dd[t] == self.md[t], f"data {self.dd[t]:#x} model {self.md[t]:#x} at {t}"


async def setup(dut):
    b = Bench(dut)
    await b.start()
    return b


def nbytes():
    return 10 if CPB <= 16 else 3


BYTES = [0x00, 0xFF, 0x55, 0xAA, 0xA5, 0x5A, 0x01, 0x80, 0x7F, 0xFE]


# req: REQ-16, REQ-17, REQ-18, REQ-19, REQ-24
@cocotb.test()
async def test_reset_state(dut):
    b = await setup(dut)
    await b.idle(6 * CPB)
    assert int(dut.data.value) == 0 and int(dut.valid.value) == 0 and int(dut.frame_err.value) == 0
    b.finish()
    assert not b.dev


# req: REQ-01, REQ-02, REQ-10, REQ-11, REQ-12, REQ-15, REQ-23
@cocotb.test()
async def test_good_frames(dut):
    b = await setup(dut)
    c = CPB
    gaps = [0, 1, 5, c // 2, c, 7 * c + 3]
    for i, byte in enumerate(BYTES[: nbytes()]):
        await b.send_frame(byte)
        await b.idle(gaps[i % len(gaps)])
    await b.idle(2 * c)
    b.finish()
    assert len(b.dev) == nbytes()


# req: REQ-03, REQ-02
@cocotb.test()
async def test_lsb_first_onehot(dut):
    b = await setup(dut)
    for i in (range(8) if CPB <= 16 else (0, 7)):
        await b.send_frame(1 << i)
        await b.idle(3)
    await b.send_frame(0x0F)
    await b.idle(3)
    await b.send_frame(0xF0)
    await b.idle(2 * CPB)
    b.finish()


# req: REQ-04, REQ-05, REQ-06, REQ-11, REQ-12
@cocotb.test()
async def test_frame_error(dut):
    b = await setup(dut)
    c = CPB
    await b.send_frame(0x00, stop=0)   # data keeps reset value 0
    await b.idle(4)
    await b.send_frame(0xC3, stop=1)
    await b.idle(4)
    await b.send_frame(0xFF, stop=0)   # data keeps 0xC3
    await b.idle(4)
    await b.send_frame(0x00, stop=0)
    await b.idle(4)
    await b.send_frame(0x3C, stop=1)
    await b.idle(2 * c)
    b.finish()
    kinds = [e[1] for e in b.dev]
    assert kinds == ["f", "v", "f", "f", "v"]


# req: REQ-14, REQ-01, REQ-02
@cocotb.test()
async def test_back_to_back(dut):
    b = await setup(dut)
    nb = 6 if CPB <= 16 else 3
    for byte in [0xA5, 0x5A, 0x00, 0xFF, 0x81, 0x18][:nb]:
        await b.send_frame(byte)
    await b.idle(2 * CPB)
    b.finish()
    assert len(b.dev) == nb


# req: REQ-07, REQ-08, REQ-09
@cocotb.test()
async def test_glitch_start(dut):
    b = await setup(dut)
    c = CPB
    if c >= 8:
        widths = sorted({1, max(1, c // 4), c // 2 - 3}) if c > 16 else list(range(1, c // 2 - 2))
        for w in widths:
            n0 = len(b.dev)
            await b.hold(0, w)
            await b.idle(c)
            assert len(b.dev) == n0, "pulse after glitch"
            await b.send_frame(0x96 ^ (w & 0xFF))
            await b.idle(c)
        # glitch right after a frame
        await b.send_frame(0x41)
        await b.hold(0, 1)
        await b.idle(c)
        await b.send_frame(0x82)
    else:
        await b.send_frame(0x12)
    await b.idle(2 * c)
    b.finish()


# req: REQ-10, REQ-03
@cocotb.test()
async def test_eye_sampling(dut):
    b = await setup(dut)
    if CPB >= 8:
        for byte in [0xA5, 0x5A, 0x0F, 0xC3][: 4 if CPB <= 16 else 1]:
            await b.send_frame(byte, eye=True)
            await b.idle(3)
    else:
        await b.send_frame(0xA5)
    await b.idle(2 * CPB)
    b.finish()


# req: REQ-20, REQ-21, REQ-16, REQ-17, REQ-18, REQ-06
@cocotb.test()
async def test_reset_mid_frame(dut):
    b = await setup(dut)
    c = CPB
    lo, hi = c + 3, int(9.5 * c) - 2
    step = max(1, -(-(hi - lo) // 40))
    offs = sorted(set(list(range(lo, hi + 1, step)) + [hi - 2, hi - 1, hi]))
    for n, off in enumerate(offs):
        await b.send_frame(0x3C)
        await b.idle(3)
        # frame of ones: start low, data and stop high, so rx is high when reset hits
        for k in range(off):
            await b.tick(0 if k < c else 1)
        await b.tick(1, 1)
        if n % 5 == 4:
            await b.tick(1, 1)
            await b.tick(1, 1)
        await b.tick(1, 0)
        await b.idle(3)
        await b.send_frame(0xA5, stop=(0 if n % 2 else 1))
        await b.idle(3)
    # reset while idle after a good frame
    await b.send_frame(0x77)
    await b.idle(5)
    await b.tick(1, 1)
    await b.tick(1, 0)
    await b.idle(2 * c)
    b.finish()


# req: REQ-22, REQ-07, REQ-08
@cocotb.test()
async def test_sync_glitch(dut):
    b = await setup(dut)
    c = CPB
    # a single-clock low pulse crosses the synchroniser and is abandoned at the start check
    await b.idle(5)
    await b.tick(0)
    await b.idle(c)
    await b.send_frame(0xB2)
    await b.idle(c)
    if c >= 8:
        # a one-clock high blip inside the start bit does not disturb the frame
        await b.send_frame(0x6D, blip=True)
    await b.idle(2 * c)
    b.finish()


# req: REQ-23, REQ-15, REQ-01, REQ-02
@cocotb.test()
async def test_cpb_frames(dut):
    b = await setup(dut)
    for byte in [0x00, 0xFF, 0x81]:
        await b.send_frame(byte)
        await b.idle(7)
    await b.idle(2 * CPB)
    b.finish()
    assert len(b.dev) == 3


# req: REQ-01, REQ-02, REQ-04, REQ-05, REQ-06, REQ-09, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15
@cocotb.test()
async def test_random_traffic(dut):
    b = await setup(dut)
    c = CPB
    rnd = random.Random(cocotb.RANDOM_SEED)
    n = 40 if c <= 16 else 5
    for _ in range(n):
        r = rnd.random()
        if r < 0.1 and c >= 8:
            await b.hold(0, rnd.randint(1, max(1, c // 2 - 3)))
            await b.idle(c)
            continue
        byte = rnd.randrange(256)
        stop = 0 if rnd.random() < 0.15 else 1
        await b.send_frame(byte, stop=stop, eye=(c >= 8 and rnd.random() < 0.3))
        gap = rnd.choice([0, 0, 1, 2, c // 2, c, 3 * c + rnd.randrange(c)])
        if stop == 0:
            gap = max(gap, 2)
        await b.idle(gap)
    await b.idle(2 * c)
    b.finish()
