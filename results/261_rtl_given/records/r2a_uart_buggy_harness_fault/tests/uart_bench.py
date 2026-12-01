"""cocotb bench for uart_rx: RTL vs model.py (cycle lockstep, tolerant to +-2 clocks) plus spec-literal checks.

CLKS_PER_BIT comes from env UART_CPB (set by the pytest entry per run); default 16.
Readings chosen (spec ambiguities):
 - pulse window: [t0 + 9.5*cpb - 1, t0 + 10*cpb], t0 = clock where rx is first driven low.
 - model-vs-RTL pulse timing tolerance: +-2 clocks (spec's stated tolerance).
 - 'data changes only in the clock after valid': a change is accepted in the valid clock or the next one.
"""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import FallingEdge  # noqa: E402

CPB = int(os.environ.get("UART_CPB", "16"))
TOL = 2


def _rng():
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    return random.Random(int(seed) if seed is not None else 1)


class Tb:
    def __init__(self, dut):
        self.dut = dut
        self.cpb = CPB
        self.m = model.Model(CLKS_PER_BIT=CPB)
        self.i = 0
        self.rx = 1
        self.rst = 0
        self.dv, self.df, self.dd = [], [], []
        self.mv, self.mf, self.md = [], [], []
        self.seen = False
        self.frames = []  # (t0, byte, stop, chk_abs)

    async def start(self):
        try:
            cocotb.start_soon(Clock(self.dut.clk, 10, unit="ns").start())
        except TypeError:
            cocotb.start_soon(Clock(self.dut.clk, 10, units="ns").start())
        self.dut.rx.value = 1
        self.dut.rst.value = 1
        await FallingEdge(self.dut.clk)
        for _ in range(4):
            await self.tick(rx=1, rst=1)
        await self.tick(rx=1, rst=0)

    async def tick(self, rx=None, rst=None):
        if rx is not None:
            self.rx = rx
        if rst is not None:
            self.rst = rst
        self.dut.rx.value = self.rx
        self.dut.rst.value = self.rst
        out = self.m.step({"rx": self.rx, "rst": self.rst})
        await FallingEdge(self.dut.clk)
        v = int(self.dut.valid.value)
        f = int(self.dut.frame_err.value)
        d = int(self.dut.data.value)
        if self.rst:
            self.seen = True
        if self.seen:
            assert not (v and f), f"valid and frame_err both high at {self.i}"
            if self.rst:
                assert v == 0 and f == 0, f"pulse during reset at {self.i}"
                assert d == 0, f"data not 0 after reset at {self.i}"
            if self.dd:
                if d != self.dd[-1]:
                    assert v or self.dv[-1], f"data changed without valid at {self.i}"
        self.dv.append(v)
        self.df.append(f)
        self.dd.append(d)
        self.mv.append(out["valid"])
        self.mf.append(out["frame_err"])
        self.md.append(out["data"])
        self.i += 1

    async def idle(self, n, rx=1):
        for _ in range(n):
            await self.tick(rx=rx)

    async def frame(self, byte, stop=1, stretch=None, register=True, chk_abs=True):
        stretch = stretch or {}
        t0 = self.i
        seq = [0] + [(byte >> k) & 1 for k in range(8)] + [stop]
        for idx, b in enumerate(seq):
            for _ in range(self.cpb + stretch.get(idx, 0)):
                await self.tick(rx=b)
        if register:
            self.frames.append((t0, byte, stop, chk_abs and not stretch))
        if stop == 0:
            await self.idle(2)
        return t0

    async def partial(self, byte, nticks):
        seq = [0] + [(byte >> k) & 1 for k in range(8)] + [1]
        n = 0
        t0 = self.i
        for b in seq:
            for _ in range(self.cpb):
                if n >= nticks:
                    return t0
                await self.tick(rx=b)
                n += 1
        return t0

    async def glitch(self, w, high_after):
        for _ in range(w):
            await self.tick(rx=0)
        await self.idle(high_after)

    def finish_checks(self):
        n = len(self.dv)

        def pulses(l):
            return [i for i, x in enumerate(l) if x]

        for name, dl, ml in (("valid", self.dv, self.mv), ("frame_err", self.df, self.mf)):
            dp, mp = pulses(dl), pulses(ml)
            for p in dp:
                assert p == 0 or not dl[p - 1], f"{name} wider than 1 clock at {p}"
            assert len(dp) == len(mp), f"{name} pulse count dut {dp} model {mp}"
            for p, q in zip(dp, mp):
                assert abs(p - q) <= TOL, f"{name} pulse at {p}, model at {q}"
        mset = set(pulses(self.mv))
        for i in range(n):
            if any((j in mset) for j in range(i - 3, i + 4)):
                continue
            assert self.dd[i] == self.md[i], f"data {self.dd[i]:#x} != model {self.md[i]:#x} at {i}"

    def check_events(self):
        n = len(self.dv)
        ev = [(i, "v") if self.dv[i] else (i, "e") for i in range(n) if self.dv[i] or self.df[i]]
        assert len(ev) == len(self.frames), f"events {ev} vs frames {self.frames}"
        c = self.cpb
        for (i, k), (t0, byte, stop, chk) in zip(ev, self.frames):
            assert k == ("v" if stop else "e"), f"wrong pulse kind at {i}: {k}"
            if k == "v":
                assert self.dd[min(i + 2, n - 1)] == byte, f"data {self.dd[min(i + 2, n - 1)]:#x} != {byte:#x}"
            if chk:
                lo, hi = t0 + 19 * c // 2 - 1, t0 + 10 * c
                assert lo <= i <= hi, f"pulse at {i} outside [{lo},{hi}] (t0={t0})"

    async def finish(self):
        await self.idle(4)
        self.finish_checks()
        self.check_events()


async def setup(dut):
    tb = Tb(dut)
    await tb.start()
    return tb


# req: REQ-19, REQ-21, REQ-22, REQ-23, REQ-29
@cocotb.test()
async def test_reset_values(dut):
    tb = await setup(dut)
    assert tb.dd[-1] == 0
    await tb.idle(6 * CPB)
    assert not any(tb.dv) and not any(tb.df)
    assert not any(tb.dd)
    # reset held with rx toggling: outputs stay low
    for k in range(6):
        await tb.tick(rx=k & 1, rst=1)
    await tb.tick(rx=1, rst=0)
    await tb.idle(3 * CPB)
    assert not any(tb.dv) and not any(tb.df)
    await tb.finish()


# req: REQ-01, REQ-02, REQ-07, REQ-08, REQ-09, REQ-10, REQ-14, REQ-15, REQ-20, REQ-26, REQ-27, REQ-28
@cocotb.test()
async def test_basic_frames(dut):
    tb = await setup(dut)
    await tb.idle(3)
    for b in (0x00, 0xFF, 0xA5, 0x5A, 0x01, 0x80, 0x3C, 0xC3):
        await tb.frame(b)
        await tb.idle(2 + (b & 3))
    await tb.finish()


# req: REQ-08
@cocotb.test()
async def test_bit_order(dut):
    tb = await setup(dut)
    await tb.idle(3)
    for b in (0x01, 0x80, 0x02, 0x40, 0x04, 0x20, 0x08, 0x10, 0xAA, 0x55, 0x0F, 0xF0):
        await tb.frame(b)
        await tb.idle(1)
    await tb.finish()


# req: REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16
@cocotb.test()
async def test_frame_error(dut):
    tb = await setup(dut)
    await tb.idle(3)
    await tb.frame(0x5A)
    await tb.idle(3)
    await tb.frame(0xC3, stop=0)
    assert tb.dd[-1] == 0x5A
    await tb.idle(3)
    await tb.frame(0x00, stop=0)
    await tb.frame(0x81)
    await tb.idle(2)
    await tb.frame(0xFF, stop=0)
    await tb.idle(CPB)
    assert tb.dd[-1] == 0x81
    await tb.frame(0x42)
    await tb.finish()


# req: REQ-02, REQ-03, REQ-04, REQ-05, REQ-06
@cocotb.test()
async def test_glitch_abandon(dut):
    tb = await setup(dut)
    await tb.idle(3)
    wmax = max(1, CPB // 2 - 3)
    for w in sorted({1, wmax}):
        for d in (CPB // 2 + 3, CPB, 2 * CPB):
            await tb.glitch(w, max(1, d - w))
            await tb.frame(0x96)
            await tb.idle(2)
        # glitch, then long quiet: no outputs
        await tb.glitch(w, 3 * CPB)
    await tb.frame(0x69)
    await tb.finish()


# req: REQ-17
@cocotb.test()
async def test_back_to_back(dut):
    tb = await setup(dut)
    await tb.idle(3)
    r = _rng()
    for b in [0x00, 0xFF, 0xA5, 0x5A] + [r.randrange(256) for _ in range(10)]:
        await tb.frame(b)  # next start bit directly after the stop bit
    await tb.finish()


# req: REQ-18
@cocotb.test()
async def test_idle_gaps(dut):
    tb = await setup(dut)
    await tb.idle(2)
    for k, g in enumerate([0, 1, 2, 3, CPB - 1, CPB, CPB + 1, 3 * CPB + 1, 500, 7]):
        await tb.idle(g)
        await tb.frame((0x35 * (k + 1)) & 0xFF)
    await tb.finish()


# req: REQ-07
@cocotb.test()
async def test_skewed_sample(dut):
    tb = await setup(dut)
    await tb.idle(3)
    # sender stretches bits: total deviation <= 2 clocks over the frame (1 clock only for tiny CPB)
    stretch = {3: 1, 6: 1} if CPB >= 8 else {5: 1}
    for b in (0xA5, 0x5A, 0xFF, 0x00, 0x3C):
        await tb.frame(b, stretch=stretch)
        await tb.idle(2)
    await tb.finish()


# req: REQ-24, REQ-25, REQ-19, REQ-21, REQ-22, REQ-23, REQ-29
@cocotb.test()
async def test_reset_mid_frame(dut):
    tb = await setup(dut)
    await tb.idle(3)
    await tb.frame(0xFF)
    await tb.idle(2)
    last = 19 * CPB // 2 - 4  # stay clear of the pulse tolerance window
    step = 1 if CPB <= 8 else 3
    for k in range(1, last, step):
        await tb.partial(0xA5, k)
        await tb.tick(rx=1, rst=1)  # one-clock reset mid frame
        assert tb.dd[-1] == 0 and tb.dv[-1] == 0 and tb.df[-1] == 0
        await tb.idle(3 * CPB)
        assert tb.dd[-1] == 0
        await tb.frame(0x96)
        await tb.idle(1)
    # multi-clock reset mid data, rx continuing low
    await tb.partial(0x00, 3 * CPB)
    for _ in range(3):
        await tb.tick(rx=0, rst=1)
    await tb.idle(2 * CPB)
    await tb.frame(0x0F)
    await tb.finish()


# req: REQ-16, REQ-20, REQ-26, REQ-27, REQ-28, REQ-09, REQ-10, REQ-11, REQ-17, REQ-18, REQ-03, REQ-04
@cocotb.test()
async def test_random_traffic(dut):
    tb = await setup(dut)
    r = _rng()
    await tb.idle(3)
    wmax = max(1, CPB // 2 - 3)
    for _ in range(60):
        op = r.random()
        if op < 0.15:
            await tb.glitch(r.randint(1, wmax), CPB // 2 + 3 + r.randint(0, CPB))
        else:
            stop = 0 if op < 0.3 else 1
            await tb.frame(r.randrange(256), stop=stop)
            await tb.idle(r.choice([0, 0, 1, 2, r.randint(0, 2 * CPB)]))
    await tb.finish()
