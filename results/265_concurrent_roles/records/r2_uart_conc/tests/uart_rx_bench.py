"""cocotb bench for uart_rx: DUT compared with model.py, tolerant to the +-2 clock slack of the spec."""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock as _Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer as _Timer  # noqa: E402

CPB = int(os.environ.get("BENCH_CPB", "16"))
TOL = 3


def Clock(sig, period):
    try:
        return _Clock(sig, period, unit="ns")
    except TypeError:
        return _Clock(sig, period, units="ns")


def Timer(t):
    try:
        return _Timer(t, unit="ns")
    except TypeError:
        return _Timer(t, units="ns")


def val(sig):
    try:
        return int(sig.value)
    except ValueError:
        raise AssertionError(f"{sig._name} is X/Z")


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model(CLKS_PER_BIT=CPB)
        self.dv, self.df, self.dd = [], [], []
        self.mv, self.mf, self.md = [], [], []
        self.rst_seen = []

    async def start(self):
        cocotb.start_soon(Clock(self.dut.clk, 10).start())
        self.dut.rx.value = 1
        self.dut.rst.value = 1
        await self.play([(1, 1)] * 3)

    async def cyc(self, rx, rst=0):
        self.dut.rx.value = rx
        self.dut.rst.value = rst
        mo = self.m.step({"rx": rx, "rst": rst})
        await RisingEdge(self.dut.clk)
        await Timer(1)
        v, f, d = val(self.dut.valid), val(self.dut.frame_err), val(self.dut.data)
        if rst:
            assert v == 0 and f == 0, "valid/frame_err must be low during reset"
            assert d == 0, "data must be 0 after reset"
        assert not (v and f), "valid and frame_err together"
        self.dv.append(v)
        self.df.append(f)
        self.dd.append(d)
        self.mv.append(mo["valid"])
        self.mf.append(mo["frame_err"])
        self.md.append(mo["data"])
        self.rst_seen.append(rst)

    async def play(self, seq):
        for s in seq:
            if isinstance(s, tuple):
                await self.cyc(s[0], s[1])
            else:
                await self.cyc(s)

    def events(self, v, f, lo=0):
        return [(i, "v" if v[i] else "f") for i in range(lo, len(v)) if v[i] or f[i]]

    def check(self, lo=0, expect=None):
        """Compare the DUT trace with the model from index lo."""
        ev = self.events(self.dv, self.df, lo)
        me = self.events(self.mv, self.mf, lo)
        for i in range(lo + 1, len(self.dv)):
            assert not (self.dv[i] and self.dv[i - 1]), f"valid wider than 1 clock at {i}"
            assert not (self.df[i] and self.df[i - 1]), f"frame_err wider than 1 clock at {i}"
        assert [k for _, k in ev] == [k for _, k in me], f"event kinds dut={ev} model={me}"
        for (a, _), (b, _) in zip(ev, me):
            assert abs(a - b) <= TOL, f"event timing dut={ev} model={me}"
        for (a, k), (b, _) in zip(ev, me):
            assert self.dd[a] == self.md[b], f"data {self.dd[a]:#x} != model {self.md[b]:#x}"
        # data only changes within 2 clocks before a valid pulse (or at reset)
        for i in range(lo + 1, len(self.dd)):
            if self.dd[i] != self.dd[i - 1] and not self.rst_seen[i]:
                assert any(self.dv[j] for j in range(i, min(i + 3, len(self.dv)))), \
                    f"data changed without valid at {i}"
        if expect is not None:
            assert [k for _, k in ev] == expect, f"expected {expect}, got {ev}"
        return ev


def frame(byte, stop=1, bitw=None):
    w = bitw or CPB
    s = [0] * w
    for i in range(8):
        s += [(byte >> i) & 1] * w
    s += [stop] * w
    return s


def frame_slack(byte, w):
    """Frame whose first 3 bit cells (start, bit0, bit1) have width w and the rest CPB:
    total drift is at most 3 clocks, well inside half a bit."""
    widths = [w] * 3 + [CPB] * 7
    bits = [0] + [(byte >> i) & 1 for i in range(8)] + [1]
    s = []
    for bit, wd in zip(bits, widths):
        s += [bit] * wd
    return s


def idle(n):
    return [1] * n


def glitch_max():
    return CPB // 2 - 3


async def setup(dut):
    b = Bench(dut)
    await b.start()
    return b


# req: REQ-13, REQ-14, REQ-15, REQ-16, REQ-17
@cocotb.test()
async def test_reset_values(dut):
    b = await setup(dut)
    assert b.dd[-1] == 0
    await b.play(idle(4 * CPB))
    assert sum(b.dv) == 0 and sum(b.df) == 0 and set(b.dd) == {0}
    b.check()
    await b.play(frame(0xC3) + idle(CPB))
    assert b.dd[-1] == 0xC3
    await b.play([(1, 1)])
    assert b.dd[-1] == 0 and b.dv[-1] == 0 and b.df[-1] == 0
    await b.play(idle(2 * CPB))
    assert b.dd[-1] == 0 and sum(b.dv[-2 * CPB:]) == 0 and sum(b.df[-2 * CPB:]) == 0
    b.check()


# req: REQ-01, REQ-02, REQ-09, REQ-12, REQ-20, REQ-21
@cocotb.test()
async def test_good_frames(dut):
    b = await setup(dut)
    for byte in (0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80, 0xA5, 0x3C, 0x96):
        lo = len(b.dv)
        await b.play(idle(CPB // 2 + 3))
        t0 = len(b.dv)
        await b.play(frame(byte) + idle(2 * CPB))
        ev = b.check(lo, expect=["v"])
        e = ev[0][0]
        assert t0 + 9 * CPB + CPB // 2 - 1 - TOL <= e <= t0 + 10 * CPB + TOL, f"pulse at {e}, start {t0}"
        assert b.dd[e] == byte, f"data {b.dd[e]:#x} != {byte:#x}"
        assert b.dd[-1] == byte
        assert sum(b.dv[lo:]) == 1 and sum(b.df[lo:]) == 0


# req: REQ-09, REQ-20
@cocotb.test()
async def test_bit_period_slack(dut):
    # bit periods slightly off (total drift 3 clocks, inside half a bit) are still received
    b = await setup(dut)
    for byte, w in ((0xB5, CPB + 1), (0x4A, CPB - 1)):
        if CPB < 8:
            w = CPB
        lo = len(b.dv)
        await b.play(idle(CPB) + frame_slack(byte, w) + idle(2 * CPB))
        ev = b.events(b.dv, b.df, lo)
        assert len(ev) == 1 and ev[0][1] == "v" and b.dd[ev[0][0]] == byte
    # a one-clock low blip reaches the 2-flop synchroniser but is a glitch: no output
    lo = len(b.dv)
    await b.play(idle(CPB) + [0] + idle(3 * CPB))
    assert sum(b.dv[lo:]) == 0 and sum(b.df[lo:]) == 0


# req: REQ-03, REQ-04, REQ-05, REQ-06, REQ-10
@cocotb.test()
async def test_stop_error(dut):
    b = await setup(dut)
    await b.play(idle(CPB) + frame(0x5A) + idle(CPB))
    for byte in (0x00, 0xF0, 0x27):
        lo = len(b.dv)
        await b.play(idle(CPB) + frame(byte, stop=0) + idle(2 * CPB))
        ev = b.check(lo, expect=["f"])
        assert sum(b.dv[lo:]) == 0 and sum(b.df[lo:]) == 1
        assert all(d == 0x5A for d in b.dd[lo:]), "data changed on a framing error"
        t0 = lo + CPB
        e = ev[0][0]
        assert t0 + 9 * CPB + CPB // 2 - 1 - TOL <= e <= t0 + 10 * CPB + TOL
    lo = len(b.dv)
    await b.play(idle(CPB) + frame(0x11) + idle(CPB))
    b.check(lo, expect=["v"])
    assert b.dd[-1] == 0x11
    assert not any(v and f for v, f in zip(b.dv, b.df))


# req: REQ-07, REQ-08
@cocotb.test()
async def test_glitch(dut):
    b = await setup(dut)
    if glitch_max() < 1:
        dut._log.info("CLKS_PER_BIT too small for a glitch wider than the tolerance")
        return
    await b.play(frame(0x77) + idle(CPB))
    for g in range(1, glitch_max() + 1):
        for gap in (CPB // 2 + 3, CPB // 2 + 4, CPB, 2 * CPB):
            lo = len(b.dv)
            await b.play(idle(CPB) + [0] * g + idle(gap) + frame(0x6B ^ g) + idle(CPB))
            b.check(lo, expect=["v"])
            assert b.dd[-1] == 0x6B ^ g
            assert sum(b.df[lo:]) == 0
    lo = len(b.dv)
    await b.play(idle(CPB) + [0] * glitch_max() + idle(4 * CPB))
    b.check(lo, expect=[])
    assert sum(b.dv[lo:]) == 0 and sum(b.df[lo:]) == 0


# req: REQ-11, REQ-12
@cocotb.test()
async def test_back_to_back(dut):
    b = await setup(dut)
    bytes_ = [0xA5, 0x5A, 0x00, 0xFF, 0x81, 0x7E]
    lo = len(b.dv)
    seq = idle(CPB)
    for x in bytes_:
        seq += frame(x)
    await b.play(seq + idle(2 * CPB))
    ev = b.check(lo, expect=["v"] * len(bytes_))
    assert [b.dd[e] for e, _ in ev] == bytes_
    for (a, _), (c, _) in zip(ev, ev[1:]):
        assert abs((c - a) - 10 * CPB) <= TOL + 1
    for gap in (0, 1, CPB // 2, CPB, 3 * CPB + 1):
        lo = len(b.dv)
        await b.play(frame(0x2D) + idle(gap) + frame(0xD2) + idle(2 * CPB))
        ev = b.check(lo, expect=["v", "v"])
        assert [b.dd[e] for e, _ in ev] == [0x2D, 0xD2]


# req: REQ-18, REQ-19, REQ-14, REQ-15
@cocotb.test()
async def test_reset_midframe(dut):
    b = await setup(dut)
    # reset must arrive clearly before the stop-bit centre (pulse is allowed from centre-1,
    # plus synchroniser delay), otherwise a pulse is legitimate and not abandoned
    kmax = 9 * CPB + CPB // 2 - 4
    step = 1 if CPB <= 8 else 3
    for k in range(2, kmax + 1, step):
        lo = len(b.dv)
        f = frame(0xC9 if k % 2 else 0x36)
        await b.play(idle(CPB) + f[:k])
        await b.play([(1, 1)])
        # line stays high: a design that kept its frame would sample a high stop and pulse
        await b.play(idle(3 * CPB))
        b.check(lo, expect=[])
        assert sum(b.dv[lo:]) == 0 and sum(b.df[lo:]) == 0
        assert b.dd[-1] == 0
    lo = len(b.dv)
    await b.play(idle(CPB) + frame(0xE1) + idle(CPB))
    b.check(lo, expect=["v"])


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-10, REQ-11, REQ-12, REQ-16, REQ-17, REQ-18, REQ-19
@cocotb.test()
async def test_random_traffic(dut):
    rnd = random.Random(getattr(cocotb, "RANDOM_SEED", 1))
    b = await setup(dut)
    for rep in range(40):
        lo = len(b.dv)
        seq = idle(rnd.choice([CPB, CPB + 3, 2 * CPB]))
        for _ in range(rnd.randint(1, 4)):
            kind = rnd.choice(["good", "good", "good", "bad", "glitch"])
            byte = rnd.randrange(256)
            if kind == "good":
                seq += frame(byte)
                seq += idle(rnd.choice([0, 0, 1, CPB // 2, CPB, 2 * CPB]))
            elif kind == "bad":
                seq += frame(byte, stop=0)
                seq += idle(rnd.choice([2, CPB, 2 * CPB]))
            elif glitch_max() >= 1:
                seq += idle(2) + [0] * rnd.randint(1, glitch_max()) + idle(CPB // 2 + 3 + rnd.randint(0, CPB))
            else:
                seq += idle(CPB)
        seq += idle(2 * CPB)
        if rnd.random() < 0.25:
            k = rnd.randrange(len(seq) // 2, len(seq))
            await b.play(seq[:k])
            await b.play([(1, 1)])
            await b.play(idle(2 * CPB))
            lo = len(b.dv)
            await b.play(frame(0x42) + idle(CPB))
            b.check(lo, expect=["v"])
        else:
            await b.play(seq)
            b.check(lo)
