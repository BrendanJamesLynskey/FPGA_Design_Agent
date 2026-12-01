"""cocotb bench for uart_rx: lock-step with model.py, events compared with +-2 clocks."""
import os
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

N = int(os.environ.get("CPB", "16"))
TOL = 2


def frame(byte, stop=1, n=None):
    n = n or N
    bits = [0] + [(byte >> i) & 1 for i in range(8)] + [stop]
    return [b for b in bits for _ in range(n)]


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model(CLKS_PER_BIT=N)
        self.i = 0
        self.d = []   # (data, valid, ferr) DUT per cycle
        self.md = []  # model
        self.rst = []

    async def start(self):
        cocotb.start_soon(Clock(self.dut.clk, 10, "ns").start())
        for _ in range(4):
            await self.cyc(1, 1)

    async def cyc(self, rx, rst=0):
        dut = self.dut
        dut.rx.value = rx
        dut.rst.value = rst
        await RisingEdge(dut.clk)
        await Timer(1, "ns")
        cur = (int(dut.data.value), int(dut.valid.value), int(dut.frame_err.value))
        o = self.m.step({"rx": rx, "rst": rst})
        mo = (o["data"], o["valid"], o["frame_err"])
        assert not (cur[1] and cur[2]), "valid and frame_err together"
        if rst:
            assert cur[1] == 0 and cur[2] == 0, "pulse while rst high"
        self.d.append(cur)
        self.md.append(mo)
        self.rst.append(rst)
        self.i += 1

    async def run(self, levels, rst_at=None):
        for k, b in enumerate(levels):
            await self.cyc(b, 1 if (rst_at and k in rst_at) else 0)

    async def idle(self, n):
        for _ in range(n):
            await self.cyc(1)

    def events(self, lst):
        ev = []
        for i, (dd, v, e) in enumerate(lst):
            if v:
                ev.append((i, "v"))
            if e:
                ev.append((i, "e"))
        return ev

    def finish(self):
        de, me = self.events(self.d), self.events(self.md)
        assert len(de) == len(me), f"event count dut {de} model {me}"
        for (di, dk), (mi, mk) in zip(de, me):
            assert dk == mk, f"kind {dk} vs {mk}"
            assert abs(di - mi) <= TOL, f"timing dut {di} model {mi}"
            ddat = self.d[min(di + 1, len(self.d) - 1)][0]
            assert ddat == self.md[mi][0], f"data {ddat:#x} vs {self.md[mi][0]:#x}"
        for i in range(1, len(self.d)):
            if self.d[i][0] != self.d[i - 1][0]:
                ok = any(self.d[j][1] for j in range(max(0, i - 1), min(len(self.d), i + 2)))
                assert ok, "data changed without valid"
        for i in range(1, len(self.d)):
            for k in (1, 2):
                assert not (self.d[i][k] and self.d[i - 1][k]), "pulse longer than 1 clock"
        return de


# req: REQ-01, REQ-02, REQ-07, REQ-08, REQ-09, REQ-13, REQ-16, REQ-17, REQ-21, REQ-22, REQ-03, REQ-06, REQ-25
@cocotb.test()
async def test_basic_frames(dut):
    b = Bench(dut)
    await b.start()
    assert b.d[-1] == (0, 0, 0), "data/valid/frame_err not zero after reset"
    await b.idle(3 * N)
    assert all(x == (0, 0, 0) for x in b.d), "outputs not quiet after reset"
    for byte in (0x00, 0xFF, 0xA5, 0x5A, 0x01, 0x80, 0x37):
        t0 = b.i
        await b.run(frame(byte))
        await b.idle(2 * N + byte % 5)
        lo, hi = t0 + 9 * N + N // 2 - 1, t0 + 10 * N + 2
        pulses = [i for i, (_, v, _) in enumerate(b.d) if v and i >= t0]
        assert len(pulses) == 1 and lo <= pulses[0] <= hi, f"pulse {pulses} window {lo}..{hi}"
        assert b.d[pulses[0] + 1][0] == byte
    b.finish()


# req: REQ-15, REQ-07, REQ-08, REQ-09, REQ-06
@cocotb.test()
async def test_back_to_back(dut):
    b = Bench(dut)
    await b.start()
    await b.idle(N)
    seq = []
    data = [0x55, 0xAA, 0x00, 0xFF, 0x12, 0x34, 0x81]
    for x in data:
        seq += frame(x)
    await b.run(seq)
    await b.idle(2 * N)
    ev = b.finish()
    assert len(ev) == len(data) and all(k == "v" for _, k in ev)
    assert [b.d[i + 1][0] for i, _ in ev] == data


# req: REQ-03, REQ-04, REQ-05, REQ-24, REQ-02
@cocotb.test()
async def test_glitch(dut):
    b = Bench(dut)
    await b.start()
    await b.idle(2 * N)
    g = 1 if N <= 6 else N // 4
    for w in range(1, g + 1):
        await b.run([0] * w)
        await b.idle(3 * N)
    # a good frame after the glitches still works
    await b.run(frame(0xC3))
    await b.idle(2 * N)
    ev = b.finish()
    assert len(ev) == 1 and ev[0][1] == "v"
    assert all(e == 0 for _, _, e in b.d)


# req: REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-18
@cocotb.test()
async def test_framing_error(dut):
    b = Bench(dut)
    await b.start()
    await b.idle(N)
    await b.run(frame(0x3C))
    await b.idle(N)
    await b.run(frame(0xE7, stop=0))
    await b.idle(N)
    await b.run(frame(0x99, stop=0))
    await b.run([1] * N)
    await b.run(frame(0x42))
    # stuck low then released: one error only
    await b.run([0] * (12 * N))
    await b.idle(3 * N)
    await b.run(frame(0x24))
    await b.idle(2 * N)
    ev = b.finish()
    kinds = [k for _, k in ev]
    assert kinds[:5] == ["v", "e", "e", "v", "e"][:len(kinds[:5])], kinds
    assert b.d[-1][0] == 0x24


# req: REQ-17, REQ-19, REQ-20, REQ-21, REQ-22, REQ-23, REQ-24
@cocotb.test()
async def test_reset(dut):
    b = Bench(dut)
    await b.start()
    await b.idle(N)
    await b.run(frame(0x6B))
    await b.idle(N)
    assert b.d[-1][0] == 0x6B
    # reset (3 clocks, rx high) clears data and returns to idle
    for _ in range(3):
        await b.cyc(1, 1)
    assert b.d[-1] == (0, 0, 0)
    await b.idle(2 * N)
    assert b.d[-1] == (0, 0, 0)
    # 1-clock reset at many points of a frame with 0xFF data (rx high around the reset)
    pts = sorted(set(list(range(N + 3, 10 * N + 1, max(1, N // 3 + 1))) + [9 * N + N // 2, 9 * N + N // 2 - 1,
                                                                            9 * N + N // 2 + 1, 10 * N - 1]))
    for p in pts:
        await b.run(frame(0xFF), rst_at={p})
        await b.idle(2 * N)
        await b.run(frame(0x5C))
        await b.idle(N)
    # reset during start bit, 3 clocks long
    for p in range(1, N):
        await b.run([0] * p)
        for _ in range(3):
            await b.cyc(1, 1)
        await b.idle(2 * N)
    # reset held while a frame is driven: no pulses
    await b.run(frame(0x77), rst_at=set(range(0, 10 * N)))
    await b.idle(N)
    b.finish()
    assert all(v == 0 and e == 0 for (_, v, e), r in zip(b.d, b.rst) if r)


# req: REQ-25, REQ-16, REQ-07, REQ-08, REQ-09, REQ-06
@cocotb.test()
async def test_cpb_frames(dut):
    b = Bench(dut)
    await b.start()
    await b.idle(N)
    for byte in range(0, 256, 17):
        await b.run(frame(byte))
        await b.idle(random.randint(0, 2 * N))
    await b.idle(2 * N)
    ev = b.finish()
    assert len(ev) == len(range(0, 256, 17))


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16, REQ-18, REQ-21, REQ-22
@cocotb.test()
async def test_random_traffic(dut):
    b = Bench(dut)
    await b.start()
    await b.idle(N)
    g = 1 if N <= 6 else N // 4
    for _ in range(120):
        r = random.random()
        if r < 0.1:
            await b.run([0] * random.randint(1, g))
            await b.idle(3 * N)
        else:
            await b.run(frame(random.randrange(256), stop=0 if random.random() < 0.12 else 1))
            if random.random() < 0.5:
                await b.idle(random.randint(0, 3 * N))
            else:
                await b.idle(1 if N > 4 else 0)
    await b.idle(3 * N)
    b.finish()
