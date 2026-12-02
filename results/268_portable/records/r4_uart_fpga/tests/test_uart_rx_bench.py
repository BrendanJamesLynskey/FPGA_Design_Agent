"""cocotb bench for uart_rx (8N1 receiver) checked against model.py.

Timing convention: tick k drives rx_k, then samples the outputs after the clock edge.
The model's synchronised line at tick k is rx_(k-2); for a falling edge driven at tick t0 the
start check reads rx_(t0+N/2), data bit i is read at rx_(t0+N/2+(i+1)N), the stop bit at
rx_(t0+N/2+9N), and the output pulse is visible at tick t0+2+9.5N.
"""
import inspect
import os
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402


def get_n(dut):
    v = os.environ.get("UART_CLKS_PER_BIT")
    if v:
        return int(v)
    try:
        return int(dut.CLKS_PER_BIT.value)
    except Exception:
        return 16


def _make_clock(sig):
    try:
        if "unit" in inspect.signature(Clock.__init__).parameters:
            return Clock(sig, 10, unit="ns")
    except Exception:
        pass
    return Clock(sig, 10, units="ns")


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.N = get_n(dut)
        self.m = model.Model(CLKS_PER_BIT=self.N)
        self.cyc = 0
        self.ev = []      # DUT events (cycle, kind, data)
        self.mev = []     # model events
        self.frames = []  # (t0, kind, byte) expected
        self.pv = 0
        self.pe = 0
        self.mpv = 0
        self.mpe = 0
        self.pdata = None
        self.armed_checks = False
        self.out = (0, 0, 0)

    async def start(self):
        cocotb.start_soon(_make_clock(self.dut.clk).start())
        self.dut.rx.value = 1
        self.dut.rst.value = 1
        for _ in range(3):
            await self.tick(1, 1)
        for _ in range(6):
            await self.tick(1, 0)

    async def tick(self, rx, rst=0):
        d = self.dut
        d.rx.value = rx
        d.rst.value = rst
        await RisingEdge(d.clk)
        await Timer(1, "ns")
        data = int(d.data.value)
        valid = int(d.valid.value)
        ferr = int(d.frame_err.value)
        mo = self.m.step({"rx": rx, "rst": rst})
        c = self.cyc
        self.cyc += 1
        if rst:
            self.armed_checks = True
            assert (data, valid, ferr) == (0, 0, 0), f"outputs not clear after reset tick {c}: {data} {valid} {ferr}"
        if self.armed_checks:
            assert not (valid and ferr), f"valid and frame_err together at {c}"
            assert not (valid and self.pv), f"valid wider than 1 clock at {c}"
            assert not (ferr and self.pe), f"frame_err wider than 1 clock at {c}"
            # data may change on reset (it clears to 0) or on a valid pulse only
            if not rst and self.pdata is not None and data != self.pdata:
                assert valid, f"data changed without valid at {c}"
            if valid and not self.pv:
                self.ev.append((c, "v", data))
            if ferr and not self.pe:
                self.ev.append((c, "e", data))
        if mo["valid"] and not self.mpv:
            self.mev.append((c, "v", mo["data"]))
        if mo["frame_err"] and not self.mpe:
            self.mev.append((c, "e", mo["data"]))
        self.pv, self.pe, self.pdata = valid, ferr, data
        self.mpv, self.mpe = mo["valid"], mo["frame_err"]
        self.out = (data, valid, ferr)
        return self.out

    async def idle(self, n, rx=1):
        for _ in range(n):
            await self.tick(rx)

    async def wave(self, w):
        for v in w:
            await self.tick(v)

    @staticmethod
    def bits(byte, stop=1):
        return [0] + [(byte >> i) & 1 for i in range(8)] + [stop]

    async def frame(self, byte, stop=1, expect=True):
        t0 = self.cyc
        for b in self.bits(byte, stop):
            for _ in range(self.N):
                await self.tick(b)
        if expect:
            self.frames.append((t0, "v" if stop else "e", byte))
        return t0

    def narrow_wave(self, byte, stop=1):
        """Each bit holds its value only in a window of +-w clocks around its sampling clock."""
        N = self.N
        w = max(1, min(2, N // 2 - 1))
        B = [(byte >> i) & 1 for i in range(8)] + [stop]
        S = [N // 2 + (i + 1) * N for i in range(9)]
        out = []
        for j in range(10 * N):
            v = None
            for i in range(9):
                if abs(j - S[i]) <= w:
                    v = B[i]
            if v is None:
                if j < S[0] - w:
                    v = 0
                elif j > S[8] + w:
                    v = 1
                else:
                    i = max(i for i in range(9) if j > S[i] + w)
                    v = 1 - B[i]
            out.append(v)
        return out

    def finish(self, tol=2, check_window=True):
        N = self.N
        want = [k for (_, k, _) in self.frames]
        got = [k for (_, k, _) in self.ev]
        assert want == got, f"event kinds {self.ev} vs expected {self.frames}"
        for (t0, k, byte), (c, gk, gd) in zip(self.frames, self.ev):
            if k == "v":
                assert gd == byte, f"data {gd:#x} != {byte:#x}"
            if check_window:
                lo = t0 + 2 + 9 * N + N // 2 - 1 - 2
                hi = t0 + 2 + 10 * N
                assert lo <= c <= hi, f"pulse at {c} outside [{lo},{hi}] (t0={t0})"
        assert len(self.ev) == len(self.mev), f"dut events {self.ev} model {self.mev}"
        for a, m in zip(self.ev, self.mev):
            assert a[1] == m[1] and a[2] == m[2], f"event mismatch {a} {m}"
            assert abs(a[0] - m[0]) <= tol, f"event timing {a} vs model {m}"


# req: REQ-12, REQ-14, REQ-15
@cocotb.test()
async def test_reset_values(dut):
    b = Bench(dut)
    await b.start()
    assert b.out == (0, 0, 0)
    await b.idle(5 * b.N)
    assert b.out == (0, 0, 0)
    assert b.ev == []
    # line held low through reset release: defaulted reading (spec.yaml resolved_questions):
    # a low rx at release is a start only after rx has been seen high once
    for _ in range(3):
        await b.tick(0, 1)
        assert b.out == (0, 0, 0)
    await b.idle(3 * b.N, rx=0)
    assert b.out == (0, 0, 0)
    await b.idle(6)
    await b.frame(0x3C)
    await b.idle(4)
    b.finish()


# req: REQ-01, REQ-02, REQ-08, REQ-09
@cocotb.test()
async def test_good_frames(dut):
    b = Bench(dut)
    await b.start()
    for byte in (0xA5, 0x5A, 0x00, 0xFF, 0x01, 0x80):
        await b.frame(byte)
        await b.idle(3)
        assert b.out[0] == byte
        await b.idle(b.N)
    b.finish()


# req: REQ-07, REQ-02, REQ-03, REQ-08, REQ-09
@cocotb.test()
async def test_sample_positions(dut):
    b = Bench(dut)
    await b.start()
    for byte in (0xA5, 0x5A, 0x3C, 0xC3):
        t0 = b.cyc
        await b.wave(b.narrow_wave(byte, 1))
        b.frames.append((t0, "v", byte))
        await b.idle(b.N)
    t0 = b.cyc
    await b.wave(b.narrow_wave(0x96, 0))   # stop bit low only at its centre
    b.frames.append((t0, "e", 0x96))
    await b.idle(2 * b.N)
    b.finish()


# req: REQ-18
@cocotb.test()
async def test_sync_latency(dut):
    b = Bench(dut)
    await b.start()
    for byte in (0x55, 0xE1):
        await b.frame(byte)
        await b.idle(b.N)
    b.finish(tol=1)


# req: REQ-03, REQ-04, REQ-08, REQ-09, REQ-13
@cocotb.test()
async def test_framing_error(dut):
    b = Bench(dut)
    await b.start()
    await b.frame(0x77)
    await b.idle(b.N)
    await b.frame(0xC4, stop=0)
    await b.idle(b.N)
    assert b.out[0] == 0x77
    await b.frame(0x00, stop=0)
    await b.idle(b.N)
    await b.frame(0xFF, stop=0)
    await b.idle(b.N)
    # line stays low for 3 more bit times after a bad stop (break), then recovers
    await b.frame(0x12, stop=0)
    await b.idle(3 * b.N, rx=0)
    await b.idle(4)
    await b.frame(0x9D)
    await b.idle(b.N)
    assert b.out[0] == 0x9D
    b.finish()


# req: REQ-05, REQ-06
@cocotb.test()
async def test_false_start(dut):
    b = Bench(dut)
    await b.start()
    N = b.N
    for k in range(1, N // 2 - 1):     # low for k clocks: high again at the check (k <= N/2-2)
        n0 = len(b.ev)
        await b.idle(k, rx=0)
        await b.idle(N + 4)
        assert len(b.ev) == n0, f"output pulse after {k}-clock low glitch"
        assert b.out[0] == 0 and b.out[1] == 0 and b.out[2] == 0
    await b.frame(0xB2)
    await b.idle(N)
    if N // 2 - 2 >= 1:
        await b.idle(N // 2 - 2, rx=0)
        await b.idle(N)
    await b.frame(0x4F)
    await b.idle(N)
    b.finish()


# req: REQ-11, REQ-01, REQ-02
@cocotb.test()
async def test_back_to_back(dut):
    b = Bench(dut)
    await b.start()
    for byte in (0x00, 0xFF, 0xA5, 0x5A, 0x81, 0x7E, 0x01, 0x80, 0xF0, 0x0F):
        await b.frame(byte)
    await b.idle(b.N)
    b.finish()


# req: REQ-12, REQ-14, REQ-15, REQ-16, REQ-17
@cocotb.test()
async def test_reset_mid_frame(dut):
    b = Bench(dut)
    await b.start()
    N = b.N
    await b.frame(0xC3)
    await b.idle(N)
    assert b.out[0] == 0xC3
    w = b.bits(0x96)
    wave = [v for v in w for _ in range(N)]
    last = 9 * N + N // 2 - 4
    for k in range(1, last):
        n0 = len(b.ev)
        await b.wave(wave[:k])
        await b.tick(1, 1)      # reset for exactly one clock
        assert b.out == (0, 0, 0)
        await b.idle(2 * N + 4)
        assert len(b.ev) == n0, f"pulse after reset at {k}"
        assert b.out == (0, 0, 0)
        if k % 16 == 5:
            await b.frame(0x5A)
            await b.idle(2)
            assert b.out[0] == 0x5A
            await b.idle(N)
            await b.tick(1, 1)
            assert b.out == (0, 0, 0)
            await b.idle(6)
    # multi-clock reset mid frame
    await b.wave(wave[:3 * N])
    for _ in range(3):
        await b.tick(1, 1)
    assert b.out == (0, 0, 0)
    await b.idle(2 * N)
    await b.frame(0xE7)
    await b.idle(N)
    b.finish()


# req: REQ-19, REQ-02, REQ-01
@cocotb.test()
async def test_all_bytes_cpb(dut):
    b = Bench(dut)
    await b.start()
    vals = [0x00, 0xFF] + [1 << i for i in range(8)] + [0xFF ^ (1 << i) for i in range(8)]
    for v in vals:
        await b.frame(v)
        await b.idle(2)
    await b.idle(b.N)
    b.finish()


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-10, REQ-11, REQ-13, REQ-19
@cocotb.test()
async def test_random_traffic(dut):
    b = Bench(dut)
    await b.start()
    N = b.N
    rnd = random.Random(cocotb.RANDOM_SEED)
    gap = 0
    for _ in range(60):
        await b.idle(gap)
        r = rnd.random()
        if r < 0.1:
            if N // 2 - 2 >= 1:
                await b.idle(rnd.randint(1, N // 2 - 2), rx=0)
            gap = N
        elif r < 0.25:
            await b.frame(rnd.randrange(256), stop=0)
            gap = rnd.randint(4, 2 * N)
        else:
            await b.frame(rnd.choice([rnd.randrange(256), 0, 255]))
            gap = rnd.choice([0, 0, 1, 2, 3, rnd.randint(0, 3 * N)])
    await b.idle(N + 4)
    b.finish()
