"""cocotb bench for uart_rx: lockstep against model.py with the spec's +-2 clock tolerance."""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import FallingEdge  # noqa: E402

TOL = 2


def cpb_of(dut):
    v = os.environ.get("UART_CPB")
    if v:
        return int(v)
    try:
        return int(dut.CLKS_PER_BIT.value)
    except Exception:
        return 16


class B:
    def __init__(s, dut):
        s.dut = dut
        s.cpb = cpb_of(dut)
        s.m = model.Model(CLKS_PER_BIT=s.cpb)
        s.t = 0
        s.log = []  # (t, rst, data, valid, ferr, mdata, mvalid, mferr)
        s.pd = None
        s.pv = 0
        s.pf = 0

    async def tick(s, rx=1, rst=0):
        s.dut.rx.value = rx
        s.dut.rst.value = rst
        mo = s.m.step({"rx": rx, "rst": rst})
        await FallingEdge(s.dut.clk)
        d = int(s.dut.data.value)
        v = int(s.dut.valid.value)
        f = int(s.dut.frame_err.value)
        t = s.t
        s.t += 1
        s.log.append((t, rst, d, v, f, mo["data"], mo["valid"], mo["frame_err"]))
        assert not (v and f), f"valid and frame_err together at {t}"
        if rst:
            assert v == 0 and f == 0, f"valid/frame_err high during reset at {t}"
            assert d == 0, f"data not 0 after reset at {t}"
        else:
            if s.pd is not None and d != s.pd:
                assert v == 1, f"data changed without valid at {t}"
            assert not (v and s.pv), f"valid wider than 1 clock at {t}"
            assert not (f and s.pf), f"frame_err wider than 1 clock at {t}"
        s.pd, s.pv, s.pf = d, v, f

    async def idle(s, n):
        for _ in range(n):
            await s.tick(1)

    async def frame(s, byte, stop=1, idle=0, d=None):
        cpb = s.cpb
        levels = [0] + [(byte >> i) & 1 for i in range(8)] + [stop]
        if d is None:
            d = [0] * 11
        t0 = s.t
        for i, l in enumerate(levels):
            n = (i + 1) * cpb + d[i + 1] - (i * cpb + d[i])
            for _ in range(n):
                await s.tick(l)
        await s.idle(idle)
        return t0

    async def glitch(s, L, idle):
        for _ in range(L):
            await s.tick(0)
        await s.idle(idle)

    def events(s, which, from_t=0):
        out = []
        for (t, rst, d, v, f, md, mv, mf) in s.log:
            if t < from_t:
                continue
            if which == "dut":
                if v:
                    out.append((t, "v", d))
                if f:
                    out.append((t, "f", d))
            else:
                if mv:
                    out.append((t, "v", md))
                if mf:
                    out.append((t, "f", md))
        return out

    def check_events(s, from_t=0):
        de = s.events("dut", from_t)
        me = s.events("model", from_t)
        assert len(de) == len(me), f"event count dut {de} model {me}"
        for a, b in zip(de, me):
            assert a[1] == b[1], f"kind mismatch {a} {b}"
            assert abs(a[0] - b[0]) <= TOL, f"timing mismatch {a} {b}"
            if a[1] == "v":
                assert a[2] == b[2], f"data mismatch {a} {b}"
        mark = set()
        for e in de + me:
            for k in range(-3, 4):
                mark.add(e[0] + k)
        for (t, rst, d, v, f, md, mv, mf) in s.log:
            if t >= from_t and t not in mark:
                assert d == md, f"quiet data mismatch at {t}: {d} vs {md}"

    def check_frame(s, t0, kind, data=None, prev=None):
        """kind 'v', 'f' or None; exactly one pulse of that kind inside the allowed window."""
        cpb = s.cpb
        lo = t0 + (19 * cpb) // 2 - 3
        hi = t0 + 10 * cpb + 2
        seg = s.log[t0 + cpb: hi + 1]
        evs = [(e[0], e[3], e[4], e[2]) for e in seg if e[3] or e[4]]
        if kind is None:
            assert not evs, f"unexpected pulse {evs}"
            return
        assert len(evs) == 1, f"frame at {t0}: pulses {evs}"
        t, v, f, d = evs[0]
        assert lo <= t <= hi, f"pulse at {t} outside [{lo},{hi}]"
        if kind == "v":
            assert v and not f
            assert d == data, f"data {d:#x} expected {data:#x}"
        else:
            assert f and not v
            assert d == prev, f"data changed on frame_err: {d} vs {prev}"


async def setup(dut):
    dut.rx.value = 1
    dut.rst.value = 1
    cocotb.start_soon(Clock(dut.clk, 10, "ns").start())
    await FallingEdge(dut.clk)
    b = B(dut)
    for _ in range(3):
        await b.tick(1, 1)
    return b


# req: REQ-01, REQ-02, REQ-07, REQ-13, REQ-18, REQ-24
@cocotb.test()
async def test_basic_frames(dut):
    b = await setup(dut)
    checks = []
    for byte in [0x00, 0xFF, 0x01, 0x80, 0xA5, 0x5A, 0x55, 0xAA, 0x3C]:
        t0 = await b.frame(byte, idle=3)
        checks.append((t0, byte))
    await b.idle(5)
    for t0, byte in checks:
        b.check_frame(t0, "v", data=byte)
    b.check_events()


# req: REQ-03, REQ-02
@cocotb.test()
async def test_bit_order(dut):
    b = await setup(dut)
    checks = []
    for i in range(8):
        for byte in (1 << i, 0xFF ^ (1 << i)):
            t0 = await b.frame(byte, idle=3)
            checks.append((t0, byte))
    await b.idle(5)
    for t0, byte in checks:
        b.check_frame(t0, "v", data=byte)
    b.check_events()


# req: REQ-15, REQ-01, REQ-02
@cocotb.test()
async def test_back_to_back(dut):
    b = await setup(dut)
    n = 200 if b.cpb <= 4 else (96 if b.cpb <= 16 else 24)
    bytes_ = [0x00, 0xFF, 0x55, 0xAA] + [random.randint(0, 255) for _ in range(n)]
    checks = []
    for byte in bytes_:
        t0 = await b.frame(byte, idle=0)  # next start bit directly after the stop bit
        checks.append((t0, byte))
    await b.idle(6)
    for t0, byte in checks:
        b.check_frame(t0, "v", data=byte)
    b.check_events()


# req: REQ-16, REQ-02
@cocotb.test()
async def test_idle_gaps(dut):
    b = await setup(dut)
    cpb = b.cpb
    checks = []
    n = 40 if cpb <= 16 else 14
    for _ in range(n):
        byte = random.randint(0, 255)
        t0 = await b.frame(byte, idle=random.choice([0, 1, 2, 3, cpb // 2, cpb, 3 * cpb + 1]) + 3)
        checks.append((t0, byte))
    await b.idle(5)
    for t0, byte in checks:
        b.check_frame(t0, "v", data=byte)
    b.check_events()


# req: REQ-04, REQ-05, REQ-06, REQ-07, REQ-14, REQ-18
@cocotb.test()
async def test_frame_err(dut):
    b = await setup(dut)
    t0 = await b.frame(0x3C, idle=3)
    b.check_frame_list = []
    checks = [(t0, "v", 0x3C, None)]
    prev = 0x3C
    for byte, idle in [(0x00, 1), (0xFF, 2), (0xA5, 5), (0x81, 1)]:
        t0 = await b.frame(byte, stop=0, idle=idle + 3)
        checks.append((t0, "f", None, prev))
    t0 = await b.frame(0x7E, idle=3)
    checks.append((t0, "v", 0x7E, None))
    await b.idle(5)
    for t0, kind, data, pv in checks:
        b.check_frame(t0, kind, data=data, prev=pv)
    b.check_events()


# req: REQ-08, REQ-09, REQ-10, REQ-11
@cocotb.test()
async def test_glitch(dut):
    b = await setup(dut)
    cpb = b.cpb
    half = cpb // 2
    Ls = sorted({L for L in (1, 2, 3, half // 2, half - 3) if 1 <= L <= half - 3})
    for L in Ls:
        t = b.t
        await b.glitch(L, idle=cpb)
        assert not any(e[3] or e[4] for e in b.log[t:b.t]), f"pulse after glitch L={L}"
        byte = random.randint(0, 255)
        t0 = await b.frame(byte, idle=4)
        await b.idle(4)
        b.check_frame(t0, "v", data=byte)
    await b.idle(5)
    b.check_events()


# req: REQ-11
@cocotb.test()
async def test_start_check(dut):
    # Low pulses clearly longer than CLKS_PER_BIT/2 + 2 pass the start check and
    # run on as a frame (all-ones data, high stop): the model gives valid 0xFF.
    b = await setup(dut)
    cpb = b.cpb
    half = cpb // 2
    for L in (half + 4, half + 5, half + 6):
        t = b.t
        await b.glitch(L, idle=10 * cpb + 6)
        assert any(e[3] for e in b.log[t:b.t]), f"no valid for long start L={L}"
    byte = 0x42
    t0 = await b.frame(byte, idle=5)
    b.check_frame(t0, "v", data=byte)
    b.check_events()


# req: REQ-12, REQ-02, REQ-13
@cocotb.test()
async def test_jitter_frames(dut):
    b = await setup(dut)
    cpb = b.cpb
    n = 30 if cpb <= 16 else 10
    checks = []
    if cpb >= 16:
        # +-2 clocks of total offset on every bit boundary
        for off in (2, -2):
            byte = random.randint(0, 255)
            t0 = await b.frame(byte, idle=4, d=[0] + [off] * 9 + [0])
            checks.append(byte)
        for _ in range(n):
            d = [0] + [random.choice((-1, 0, 1)) for _ in range(9)] + [0]
            byte = random.randint(0, 255)
            await b.frame(byte, idle=random.randint(0, 3), d=d)
    else:
        for _ in range(n):
            await b.frame(random.randint(0, 255), idle=random.randint(0, 3))
    await b.idle(6)
    b.check_events()


# req: REQ-25, REQ-01, REQ-02, REQ-04, REQ-13, REQ-14
@cocotb.test()
async def test_cpb_mixed_frames(dut):
    b = await setup(dut)
    checks = []
    prev = 0
    for _ in range(12):
        byte = random.randint(0, 255)
        bad = random.random() < 0.3
        t0 = await b.frame(byte, stop=0 if bad else 1, idle=4)
        if bad:
            checks.append((t0, "f", None, prev))
        else:
            checks.append((t0, "v", byte, None))
            prev = byte
    await b.idle(5)
    for t0, kind, data, pv in checks:
        b.check_frame(t0, kind, data=data, prev=pv)
    b.check_events()


# req: REQ-17, REQ-19, REQ-20, REQ-21, REQ-26
@cocotb.test()
async def test_reset_basic(dut):
    b = await setup(dut)
    cpb = b.cpb
    await b.idle(3 * cpb)
    assert not any(e[3] or e[4] for e in b.log), "pulse after reset before any frame"
    assert all(e[2] == 0 for e in b.log), "data not 0 after reset"
    t0 = await b.frame(0xC3, idle=4)
    await b.idle(4)
    b.check_frame(t0, "v", data=0xC3)
    await b.idle(5)
    await b.tick(1, 1)  # one clock reset with data non-zero
    await b.idle(cpb)
    for _ in range(2):  # two clock reset
        await b.tick(1, 1)
    await b.idle(cpb)
    assert b.log[-1][2] == 0
    t0 = await b.frame(0x11, idle=4)
    await b.idle(4)
    b.check_frame(t0, "v", data=0x11)
    b.check_events()


# req: REQ-22, REQ-23, REQ-19, REQ-20, REQ-17
@cocotb.test()
async def test_reset_mid_frame(dut):
    # rx is held high from the reset clock on: a line low at reset release is
    # not exercised (spec resolved question defers it; the model's choice).
    b = await setup(dut)
    cpb = b.cpb
    stride = 1 if cpb <= 16 else 9
    await b.frame(0xC3, idle=4)
    await b.idle(4)
    for k in range(1, 10 * cpb + 4, stride):
        byte = random.randint(1, 255)
        levels = [0] + [(byte >> i) & 1 for i in range(8)] + [1]
        seq = []
        for l in levels:
            seq += [l] * cpb
        seq += [1] * 4
        tr = None
        for i, l in enumerate(seq):
            if i == k:
                tr = b.t
                await b.tick(1, 1)
                break
            await b.tick(l)
        await b.idle(4 + cpb)
        nb = random.randint(1, 255)
        t0 = await b.frame(nb, idle=4)
        await b.idle(4)
        b.check_frame(t0, "v", data=nb)
        b.check_events(from_t=tr)


# req: REQ-01, REQ-02, REQ-04, REQ-07, REQ-08, REQ-09, REQ-10, REQ-15, REQ-16, REQ-18
@cocotb.test()
async def test_random_traffic(dut):
    b = await setup(dut)
    cpb = b.cpb
    half = cpb // 2
    n = 60 if cpb <= 16 else 20
    for _ in range(n):
        r = random.random()
        if r < 0.55:
            d = None
            if cpb >= 16 and random.random() < 0.3:
                d = [0] + [random.choice((-1, 0, 1)) for _ in range(9)] + [0]
            await b.frame(random.randint(0, 255), idle=random.randint(0, 2 * cpb), d=d)
        elif r < 0.75:
            await b.frame(random.randint(0, 255), stop=0, idle=random.randint(1, cpb))
        elif r < 0.9 and half - 3 >= 1:
            await b.idle(2)
            await b.glitch(random.randint(1, half - 3), idle=cpb + random.randint(0, 3))
        else:
            await b.idle(random.randint(1, cpb))
    await b.idle(12)
    b.check_events()
