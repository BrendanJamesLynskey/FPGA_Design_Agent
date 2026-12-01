"""cocotb bench for uart_rx: RTL vs model.py plus explicit spec-window checks."""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

from model import Model

CPB = int(os.environ.get("UART_CPB", "16"))
LO = 9 * CPB + CPB // 2 - 3      # earliest pulse after first low cycle (centre-1, minus sync/tolerance)
HI = 10 * CPB + 4                # latest pulse (end of stop bit plus tolerance)


class TB:
    def __init__(self, dut):
        self.dut = dut
        self.m = Model(CLKS_PER_BIT=CPB)
        self.t = 0
        self.rx = 1
        self.rst = 1
        self.log = []   # (t, data, valid, ferr, rst)
        self.mev = []
        self.exp = []   # (start_t, kind, byte)

    async def start(self):
        cocotb.start_soon(Clock(self.dut.clk, 10, "ns").start())
        self.dut.rx.value = 1
        self.dut.rst.value = 1
        for _ in range(3):
            await self.tick(1, 1)
        await self.tick(1, 0)

    async def tick(self, rx=None, rst=None):
        if rx is not None:
            self.rx = rx
        if rst is not None:
            self.rst = rst
        self.dut.rx.value = self.rx
        self.dut.rst.value = self.rst
        await RisingEdge(self.dut.clk)
        await Timer(1, "ns")
        o = self.m.step({"rx": self.rx, "rst": self.rst})
        self.log.append((self.t, int(self.dut.data.value), int(self.dut.valid.value),
                         int(self.dut.frame_err.value), self.rst))
        if o["valid"]:
            self.mev.append(("valid", o["data"]))
        elif o["frame_err"]:
            self.mev.append(("err", None))
        self.t += 1

    async def idle(self, n):
        for _ in range(n):
            await self.tick(1)

    async def frame(self, byte, stop=1, idle=0):
        st = self.t
        bits = [0] + [(byte >> i) & 1 for i in range(8)] + [stop]
        for b in bits:
            for _ in range(CPB):
                await self.tick(b)
        if stop == 0:
            idle = max(idle, 3)
        await self.idle(idle)
        self.exp.append((st, "valid" if stop else "err", byte if stop else None))

    async def glitch(self, n, gap=None):
        for _ in range(n):
            await self.tick(0)
        await self.idle(CPB if gap is None else gap)

    def clear(self):
        self.log.clear()
        self.mev.clear()
        self.exp.clear()

    def check(self):
        ev = []
        prev = False
        for (t, d, v, e, r) in self.log:
            assert not (v and e), f"valid and frame_err together at {t}"
            if r:
                assert v == 0 and e == 0 and d == 0, f"outputs not clear during reset at {t}"
            if v or e:
                assert not prev, f"pulse longer than one clock at {t}"
                ev.append((t, "valid" if v else "err", d))
            prev = bool(v or e)
        exp = self.exp
        assert len(ev) == len(exp), f"expected {len(exp)} pulses, got {len(ev)}: {ev}"
        assert [(k, b) for (_, k, b) in exp] == self.mev, "model disagrees with stimulus expectation"
        for (t, k, d), (st, ek, eb) in zip(ev, exp):
            assert k == ek, f"frame at {st}: expected {ek} got {k}"
            assert st + LO <= t <= st + HI, f"pulse at {t} outside window of frame {st}"
            if k == "valid":
                assert d == eb, f"data {d:#x} != {eb:#x}"
        # data holds its value except across the pulse window of a good frame
        for (t, d, v, e, r) in self.log:
            good = 0
            dc = False
            for (st, k, b) in exp:
                if k != "valid":
                    continue
                if t > st + HI:
                    good = b
                elif t >= st + LO:
                    dc = True
            if not dc:
                assert d == good, f"data {d:#x} expected {good:#x} at {t}"


# req: REQ-16, REQ-17, REQ-18, REQ-19, REQ-23, REQ-20
@cocotb.test()
async def test_reset_state(dut):
    tb = TB(dut)
    await tb.start()
    await tb.idle(4 * CPB)
    tb.check()
    await tb.frame(0xA5, idle=8)
    tb.check()
    tb.clear()
    await tb.tick(1, 1)
    await tb.tick(1, 0)
    await tb.idle(3 * CPB)
    tb.check()          # no pulses, data 0 after reset
    assert tb.log[0][1:4] == (0, 0, 0)


# req: REQ-01, REQ-02, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-12, REQ-13, REQ-15, REQ-22
@cocotb.test()
async def test_basic_frames(dut):
    tb = TB(dut)
    await tb.start()
    for b in (0x00, 0xFF, 0x01, 0x80, 0x55, 0xAA, 0xA5, 0x5A, 0xC3):
        await tb.idle(random.randint(0, 3 * CPB))
        await tb.frame(b, idle=2)
    await tb.idle(2 * CPB)
    tb.check()


# req: REQ-14, REQ-07, REQ-08, REQ-22
@cocotb.test()
async def test_back_to_back(dut):
    tb = TB(dut)
    await tb.start()
    await tb.idle(3)
    for b in (0x12, 0x00, 0xFF, 0x81, 0x7E, 0x33):
        await tb.frame(b, idle=0)   # start bit directly after stop bit
    await tb.idle(2 * CPB)
    tb.check()


# req: REQ-09, REQ-10, REQ-11, REQ-13
@cocotb.test()
async def test_frame_error(dut):
    tb = TB(dut)
    await tb.start()
    await tb.idle(5)
    await tb.frame(0x00, stop=0, idle=4)       # error with initial data 0
    await tb.frame(0x6B, idle=3)
    await tb.frame(0xFF, stop=0, idle=5)       # data must keep 0x6B
    await tb.frame(0xFF, stop=0, idle=5)
    await tb.frame(0x24, idle=0)
    await tb.idle(2 * CPB)
    tb.check()


# req: REQ-02, REQ-03
@cocotb.test()
async def test_false_start(dut):
    if CPB < 8:
        return  # a +-2 clock check window is not separable from a glitch below 8
    tb = TB(dut)
    await tb.start()
    await tb.idle(5)
    for n in range(1, CPB // 4 + 1):
        await tb.glitch(n)
        await tb.frame(0x5C, idle=3)
    await tb.glitch(1)
    await tb.glitch(2)
    await tb.idle(2 * CPB)
    tb.check()


# req: REQ-04, REQ-05, REQ-06
@cocotb.test()
async def test_sample_point(dut):
    # data bits are correct only within +-3 clocks of their centre and inverted elsewhere
    if CPB < 16:
        return
    tb = TB(dut)
    await tb.start()
    await tb.idle(4)
    for byte in (0xA5, 0x5A, 0x01, 0x80, 0xE7):
        st = tb.t
        for _ in range(CPB):
            await tb.tick(0)
        for i in range(8):
            b = (byte >> i) & 1
            for j in range(CPB):
                await tb.tick(b if abs(j - CPB // 2) <= 3 else 1 - b)
        for _ in range(CPB):
            await tb.tick(1)
        await tb.idle(6)
        tb.exp.append((st, "valid", byte))
    await tb.idle(CPB)
    tb.check()


# req: REQ-16, REQ-17, REQ-18, REQ-20, REQ-21
@cocotb.test()
async def test_reset_midframe(dut):
    tb = TB(dut)
    await tb.start()
    offs = list(range(CPB + 3, 8 * CPB, 7)) + list(range(8 * CPB, 10 * CPB + 4))
    for off in offs:
        await tb.frame(0x3C, idle=6)
        assert tb.log[-1][1] == 0x3C
        tb.log.clear()
        st = tb.t
        rbits = [0] * CPB + [1] * (9 * CPB + 8)
        for j, b in enumerate(rbits):
            await tb.tick(b, 1 if j == off else 0)   # rx keeps moving in the reset clock
        await tb.idle(2 * CPB)
        tr = st + off
        for (t, d, v, e, r) in tb.log:
            if t == tr:
                assert (d, v, e) == (0, 0, 0), f"reset clock outputs at off {off}"
            elif t > tr:
                assert (d, v, e) == (0, 0, 0), f"output after reset at off {off}, t={t}"
            else:
                assert not (v and e)
        tb.clear()
        await tb.frame(0x96, idle=6)    # receiver is back in idle and works
        tb.check()
        tb.clear()
    # multi-clock reset in the middle of a frame
    await tb.frame(0x77, idle=6)
    tb.clear()
    for j in range(CPB * 4):
        await tb.tick(0 if j < CPB else 1, 1 if CPB * 2 <= j < CPB * 2 + 3 else 0)
    await tb.idle(2 * CPB)
    assert all(v == 0 and e == 0 and (d == 0 or t < CPB * 2) for (t, d, v, e, r) in
               [(x[0] - tb.log[0][0], *x[1:]) for x in tb.log])


# req: REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-22
@cocotb.test()
async def test_random_traffic(dut):
    tb = TB(dut)
    await tb.start()
    await tb.idle(3)
    for _ in range(60):
        r = random.random()
        idle = random.choice([0, 0, 1, 2, 5, random.randint(0, 3 * CPB)])
        if r < 0.7:
            await tb.frame(random.randint(0, 255), idle=idle)
        elif r < 0.85:
            await tb.frame(random.randint(0, 255), stop=0, idle=idle)
        elif CPB >= 8:
            await tb.glitch(random.randint(1, CPB // 4), gap=CPB + idle)
        else:
            await tb.frame(random.randint(0, 255), idle=idle)
    await tb.idle(2 * CPB)
    tb.check()
