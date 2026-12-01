"""cocotb bench for uart_rx: RTL checked against the spec windows (and model.py in directed tests)."""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

from model import Model

ENV_CPB = int(os.environ.get("UART_CPB", "16"))


class H:
    def __init__(s, dut):
        s.dut = dut
        try:
            s.cpb = int(dut.CLKS_PER_BIT.value)
        except Exception:
            s.cpb = ENV_CPB
        s.m = Model(CLKS_PER_BIT=s.cpb)
        s.cyc = 0
        s.dev = []
        s.mev = []
        s.exp = []
        s.pd = 0
        s.pv = 0
        s.pf = 0
        s.seen = False

    async def start(s):
        cocotb.start_soon(Clock(s.dut.clk, 10, "ns").start())
        s.dut.rx.value = 1
        s.dut.rst.value = 1
        for _ in range(3):
            await s.tick(1, 1)

    async def tick(s, rx=1, rst=0):
        d = s.dut
        d.rx.value = rx
        d.rst.value = rst
        await RisingEdge(d.clk)
        await Timer(1, "ns")
        s.cyc += 1
        v = int(d.valid.value)
        f = int(d.frame_err.value)
        da = int(d.data.value)
        mo = s.m.step({"rx": rx, "rst": rst})
        if rst:
            s.seen = True
            assert v == 0 and f == 0 and da == 0, f"outputs not clear in reset: {v} {f} {da}"
            s.pv = s.pf = 0
        elif s.seen:
            assert not (v and f), "valid and frame_err together"
            assert not (v and s.pv), "valid longer than one clock"
            assert not (f and s.pf), "frame_err longer than one clock"
            if not v:
                assert da == s.pd, "data changed without valid"
            if v:
                s.dev.append((s.cyc, "v", da))
            if f:
                s.dev.append((s.cyc, "f", da))
            s.pv, s.pf = v, f
        s.pd = da
        if not rst:
            if mo["valid"]:
                s.mev.append((s.cyc, "v", mo["data"]))
            if mo["frame_err"]:
                s.mev.append((s.cyc, "f", mo["data"]))

    async def idle(s, n):
        for _ in range(n):
            await s.tick(1)

    async def send_frame(s, byte, stop=1, gap=0, durs=None):
        c = s.cpb
        durs = durs or [c] * 10
        t0 = s.cyc + 1
        bits = [0] + [(byte >> i) & 1 for i in range(8)] + [stop]
        for b, dn in zip(bits, durs):
            for _ in range(dn):
                await s.tick(b)
        ss = t0 + sum(durs[:9])
        s.exp.append(("v" if stop else "f", byte, ss + durs[9] // 2 - 3, ss + durs[9] + 2))
        await s.idle(gap)

    async def glitch(s, k, gap=None):
        t0 = s.cyc + 1
        for _ in range(k):
            await s.tick(0)
        await s.idle(gap if gap is not None else 2 * s.cpb)
        s.exp.append((None, 0, t0, s.cyc))

    async def aborted(s, byte, nticks, rst_ticks=1, gap=None):
        """send nticks of a frame, then reset (rx high) and stay idle; no pulse allowed."""
        t0 = s.cyc + 1
        bits = [0] + [(byte >> i) & 1 for i in range(8)] + [1]
        seq = [b for b in bits for _ in range(s.cpb)][:nticks]
        for b in seq:
            await s.tick(b)
        for _ in range(rst_ticks):
            await s.tick(1, 1)
        await s.idle(gap if gap is not None else 2 * s.cpb)
        s.exp.append((None, 0, t0, s.cyc))

    def finish(s, model=True):
        for kind, byte, lo, hi in s.exp:
            evs = [e for e in s.dev if lo <= e[0] <= hi]
            if kind is None:
                assert not evs, f"unexpected pulse {evs} in [{lo},{hi}]"
            else:
                assert len(evs) == 1, f"expected one {kind} pulse in [{lo},{hi}], got {evs}"
                assert evs[0][1] == kind, f"wrong pulse kind {evs} want {kind}"
                if kind == "v":
                    assert evs[0][2] == byte, f"data {evs[0][2]:#x} != {byte:#x}"
        n = sum(1 for e in s.exp if e[0] is not None)
        assert len(s.dev) == n, f"{len(s.dev)} pulses, expected {n}: {s.dev}"
        if not model:
            return
        assert len(s.dev) == len(s.mev), f"model {s.mev} vs dut {s.dev}"
        for a, b in zip(s.dev, s.mev):
            assert a[1] == b[1] and a[2] == b[2], f"dut {a} vs model {b}"
            assert abs(a[0] - b[0]) <= 2, f"timing dut {a} vs model {b}"


async def new(dut):
    h = H(dut)
    await h.start()
    await h.idle(3)
    return h


# req: REQ-09, REQ-11, REQ-11b, REQ-11c, REQ-11d
@cocotb.test()
async def test_reset_state(dut):
    h = await new(dut)
    assert int(dut.data.value) == 0
    assert int(dut.valid.value) == 0 and int(dut.frame_err.value) == 0
    await h.idle(3 * h.cpb)
    await h.send_frame(0xA7, gap=2 * h.cpb)
    assert int(dut.data.value) == 0xA7
    for _ in range(2):
        await h.tick(1, 1)
    assert int(dut.data.value) == 0
    await h.idle(2 * h.cpb)
    assert int(dut.data.value) == 0
    h.finish()


# req: REQ-01, REQ-01b, REQ-05, REQ-05b, REQ-08, REQ-13, REQ-14, REQ-14b, REQ-14c
@cocotb.test()
async def test_good_frames(dut):
    h = await new(dut)
    for b in [0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80, 0x3C, 0xC3, 0x5A]:
        await h.send_frame(b, gap=h.cpb + 3)
    await h.idle(2 * h.cpb)
    h.finish()


# req: REQ-05, REQ-05b, REQ-01b
@cocotb.test()
async def test_lsb_first_one_hot(dut):
    h = await new(dut)
    for i in range(8):
        await h.send_frame(1 << i, gap=h.cpb)
        await h.send_frame(0xFF ^ (1 << i), gap=1)
    await h.idle(2 * h.cpb)
    h.finish()


# req: REQ-05, REQ-01, REQ-01b
@cocotb.test()
async def test_bit_timing_skew(dut):
    # bit periods alternate cpb+1 / cpb-1 (drift of at most 1 clock) when cpb allows it
    h = await new(dut)
    c = h.cpb
    d = 1 if c >= 8 else 0
    durs = [c + d if i % 2 == 0 else c - d for i in range(10)]
    for b in [0x96, 0x69, 0xF0]:
        await h.send_frame(b, gap=c, durs=durs)
    await h.idle(2 * c)
    h.finish()


# req: REQ-02, REQ-02b, REQ-02c, REQ-03, REQ-06, REQ-10
@cocotb.test()
async def test_frame_error(dut):
    h = await new(dut)
    c = h.cpb
    await h.send_frame(0x5C, gap=c + 2)          # good byte, data = 0x5C
    await h.send_frame(0xE1, stop=0, gap=2 * c)  # low stop bit: frame_err, data stays 0x5C
    assert int(dut.data.value) == 0x5C
    await h.send_frame(0x00, stop=0, gap=2 * c)
    await h.send_frame(0xFF, stop=0, gap=2 * c)
    await h.send_frame(0x42, gap=c)              # recovers
    await h.idle(2 * c)
    h.finish()


# req: REQ-04, REQ-04b, REQ-04c
@cocotb.test()
async def test_glitch(dut):
    # reading: glitch shorter than CLKS_PER_BIT/2 - 2 is high at the start check (+-2 clocks)
    h = await new(dut)
    c = h.cpb
    for k in range(1, max(1, c // 2 - 3) + 1):
        await h.glitch(k)
        # receiver is idle again: a good frame follows and is received
        await h.send_frame(0x81 ^ k, gap=c)
    await h.idle(2 * c)
    h.finish()


# req: REQ-07
@cocotb.test()
async def test_back_to_back(dut):
    h = await new(dut)
    for b in [0xA5, 0x00, 0xFF, 0x01, 0x80, 0x5A, 0x33, 0xCC]:
        await h.send_frame(b, gap=0)
    await h.idle(2 * h.cpb)
    h.finish()


# req: REQ-08, REQ-07
@cocotb.test()
async def test_idle_gaps(dut):
    h = await new(dut)
    c = h.cpb
    for i, g in enumerate([1, 2, 3, c // 2, c - 1, c, c + 1, 2 * c + 5, 1]):
        await h.send_frame((0x37 * (i + 1)) & 0xFF, gap=g)
    await h.idle(2 * c)
    h.finish()


# req: REQ-12, REQ-12b, REQ-11, REQ-11b, REQ-09
@cocotb.test()
async def test_reset_mid_frame(dut):
    h = await new(dut)
    c = h.cpb
    cuts = [1, 3, c // 2 + 3, c + 3, 4 * c + c // 2, 8 * c + 2, 9 * c + c // 2 - 4]
    for n, cut in enumerate(cuts):
        await h.aborted(0xFF ^ n, cut, rst_ticks=1 + (n % 2))
        # idle after reset: next frame received correctly
        await h.send_frame(0x10 + n, gap=c)
    await h.idle(2 * c)
    h.finish()


# req: REQ-01, REQ-01b, REQ-02, REQ-02b, REQ-02c, REQ-03, REQ-04, REQ-04b, REQ-04c, REQ-05, REQ-06, REQ-07, REQ-08, REQ-10, REQ-12, REQ-12b, REQ-11c, REQ-11d
@cocotb.test()
async def test_random_traffic(dut):
    # checks only spec-stated properties (pulse kind/count/data inside the spec window, one-clock
    # pulses, exclusivity, data stability); no comparison of exact timing against model.py.
    # The spec gives the pulse window only to +-2 clocks (synchroniser), so an aborted frame is cut
    # well inside the data bits (at most 8 bit periods in) and the previous frame's pulse is allowed
    # to complete (idle clocks) before the abort starts.
    h = await new(dut)
    c = h.cpb
    rnd = random.Random(int(os.environ.get("RANDOM_SEED", "1")) * 7919 + c)
    for _ in range(60):
        r = rnd.random()
        if r < 0.55:
            gap = rnd.choice([0, 0, 1, 2, rnd.randint(0, 3 * c)])
            await h.send_frame(rnd.randrange(256), gap=gap)
        elif r < 0.70:
            await h.send_frame(rnd.randrange(256), stop=0, gap=rnd.randint(c, 3 * c))
        elif r < 0.85:
            await h.glitch(rnd.randint(1, max(1, c // 2 - 3)), gap=rnd.randint(c, 3 * c))
        else:
            await h.idle(6)
            await h.aborted(rnd.randrange(256), rnd.randint(1, 8 * c),
                            rst_ticks=rnd.randint(1, 3), gap=rnd.randint(c, 3 * c))
    await h.idle(3 * c)
    h.finish(model=False)
