"""cocotb bench for uart_rx: RTL compared with model.py (timing tolerance +-2 clocks)."""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

TOL = 2


def get_cpb(dut):
    v = os.environ.get("UART_CPB")
    if v:
        return int(v)
    try:
        return int(dut.CLKS_PER_BIT.value)
    except Exception:
        return 16


def _val(sig):
    try:
        return int(sig.value)
    except Exception:
        return None


class TB:
    def __init__(self, dut):
        self.dut = dut
        self.cpb = get_cpb(dut)
        self.m = model.Model(CLKS_PER_BIT=self.cpb)
        self.rx = 1
        self.n = 0
        self.rtl = []
        self.mod = []
        seed = getattr(cocotb, "RANDOM_SEED", 1)
        self.rng = random.Random(seed)

    async def start(self):
        cocotb.start_soon(Clock(self.dut.clk, 10, "ns").start())
        self.dut.rx.value = 1
        self.dut.rst.value = 1
        await Timer(1, "ns")
        for _ in range(4):
            await self.cycle(rx=1, rst=1)
        for _ in range(3):
            await self.cycle(rx=1)

    async def cycle(self, rx=None, rst=0):
        if rx is not None:
            self.rx = rx
        self.dut.rx.value = self.rx
        self.dut.rst.value = rst
        mo = self.m.step({"rx": self.rx, "rst": rst})
        await RisingEdge(self.dut.clk)
        await Timer(1, "ns")
        ro = {k: _val(getattr(self.dut, k)) for k in ("data", "valid", "frame_err")}
        i = self.n
        self.n += 1
        self.rtl.append(ro)
        self.mod.append(dict(mo))
        assert ro["valid"] is not None and ro["frame_err"] is not None and ro["data"] is not None, f"X output @{i}"
        if rst:
            assert ro["valid"] == 0 and ro["frame_err"] == 0, f"pulse during reset @{i} {ro}"
            assert ro["data"] == 0, f"data not 0 after reset @{i} {ro}"
        assert not (ro["valid"] and ro["frame_err"]), f"valid and frame_err together @{i}"

    async def idle(self, n):
        for _ in range(n):
            await self.cycle(rx=1)

    async def send(self, byte, stop=1):
        cpb = self.cpb
        for _ in range(cpb):
            await self.cycle(rx=0)
        for b in range(8):
            for _ in range(cpb):
                await self.cycle(rx=(byte >> b) & 1)
        for _ in range(cpb):
            await self.cycle(rx=stop)

    async def glitch(self, g):
        for _ in range(g):
            await self.cycle(rx=0)
        await self.cycle(rx=1)
        await self.idle(self.cpb)

    @staticmethod
    def events(tr):
        ev = []
        for i, o in enumerate(tr):
            for kind in ("valid", "frame_err"):
                if o[kind]:
                    assert i == 0 or not tr[i - 1][kind], f"{kind} high 2 clocks @{i}"
                    ev.append((i, kind))
        return ev

    def finish(self, kinds=None, bytes_=None):
        """Compare RTL trace to model and (optionally) to the expected result."""
        re_ = self.events(self.rtl)
        me = self.events(self.mod)
        assert [k for _, k in re_] == [k for _, k in me], f"event kinds RTL {re_} model {me}"
        for (a, _), (b, _) in zip(re_, me):
            assert abs(a - b) <= TOL, f"pulse timing RTL {re_} model {me}"
        if kinds is not None:
            assert [k for _, k in re_] == kinds, f"expected {kinds} got {re_}"
        vi = [i for i, k in re_ if k == "valid"]
        if bytes_ is not None:
            assert len(vi) == len(bytes_)
            for j, i in enumerate(vi):
                nxt = i + 3
                if nxt < len(self.rtl):
                    assert self.rtl[nxt]["data"] == bytes_[j], \
                        f"data {self.rtl[nxt]['data']:02x} != {bytes_[j]:02x} after pulse @{i}"
        mevi = [i for i, _ in me]
        for i, (r, m) in enumerate(zip(self.rtl, self.mod)):
            if any(abs(i - e) <= 3 for e in mevi):
                continue
            assert r["data"] == m["data"], f"data {r['data']:02x} != model {m['data']:02x} @{i}"
        return re_


async def mk(dut):
    tb = TB(dut)
    await tb.start()
    return tb


# req: REQ-15, REQ-17, REQ-18, REQ-19, REQ-20
@cocotb.test()
async def test_reset_smoke(dut):
    tb = await mk(dut)
    await tb.idle(6 * tb.cpb)
    assert all(o["data"] == 0 and not o["valid"] and not o["frame_err"] for o in tb.rtl)
    tb.finish(kinds=[])


# req: REQ-01, REQ-02, REQ-03, REQ-16
@cocotb.test()
async def test_good_frames(dut):
    tb = await mk(dut)
    bytes_ = [0x00, 0xFF, 0x55, 0xAA, 0xA5, 0x3C, 0x00, 0x81]
    for b in bytes_:
        await tb.send(b)
        await tb.idle(3 + b % 4)
    await tb.idle(tb.cpb)
    tb.finish(kinds=["valid"] * len(bytes_), bytes_=bytes_)


# req: REQ-03
@cocotb.test()
async def test_bit_order(dut):
    tb = await mk(dut)
    bytes_ = [1 << i for i in range(8)] + [0xFE, 0x7F, 0x0F, 0xF0]
    for b in bytes_:
        await tb.send(b)
        await tb.idle(4)
    await tb.idle(tb.cpb)
    tb.finish(kinds=["valid"] * len(bytes_), bytes_=bytes_)


# req: REQ-04, REQ-05, REQ-06, REQ-16
@cocotb.test()
async def test_frame_error(dut):
    tb = await mk(dut)
    await tb.send(0x5A)
    await tb.idle(4)
    await tb.send(0xFF, stop=0)   # data must stay 0x5A
    await tb.idle(tb.cpb)
    await tb.send(0x00, stop=0)
    await tb.idle(tb.cpb)
    await tb.send(0xC3)
    await tb.idle(tb.cpb)
    tb.finish(kinds=["valid", "frame_err", "frame_err", "valid"], bytes_=[0x5A, 0xC3])
    assert all(o["data"] in (0, 0x5A, 0xC3) for o in tb.rtl)


# req: REQ-08, REQ-09, REQ-10
@cocotb.test()
async def test_glitch(dut):
    tb = await mk(dut)
    cpb = tb.cpb
    gl = sorted({1, 2, max(1, cpb // 2 - 3)}) if cpb >= 8 else [1]
    exp = []
    for g in gl:
        await tb.glitch(g)
        await tb.send(0x96)
        exp.append(0x96)
        await tb.idle(4)
    # glitch directly followed (one bit time later) by a frame
    await tb.cycle(rx=0)
    await tb.idle(cpb - 1)
    await tb.send(0x69)
    exp.append(0x69)
    await tb.idle(cpb)
    tb.finish(kinds=["valid"] * len(exp), bytes_=exp)


# req: REQ-13
@cocotb.test()
async def test_back_to_back(dut):
    tb = await mk(dut)
    bytes_ = [0x12, 0xED, 0x00, 0xFF, 0x81, 0x7E]
    for b in bytes_:
        await tb.send(b)   # next start bit follows the stop bit directly
    await tb.idle(tb.cpb)
    tb.finish(kinds=["valid"] * len(bytes_), bytes_=bytes_)


# req: REQ-14
@cocotb.test()
async def test_idle_gaps(dut):
    tb = await mk(dut)
    cpb = tb.cpb
    gaps = [0, 1, 2, 3, cpb // 2, cpb - 1, cpb, cpb + 1, 3 * cpb + 5, 40 * cpb]
    bytes_ = []
    for i, gp in enumerate(gaps):
        await tb.idle(gp)
        b = (0x35 * (i + 1)) & 0xFF
        await tb.send(b)
        bytes_.append(b)
    await tb.idle(cpb)
    tb.finish(kinds=["valid"] * len(bytes_), bytes_=bytes_)


# req: REQ-11, REQ-12, REQ-23
@cocotb.test()
async def test_pulse_window(dut):
    tb = await mk(dut)
    cpb = tb.cpb
    for b, stop in ((0xB4, 1), (0x4B, 0), (0xFF, 1)):
        await tb.idle(5)
        fall = tb.n
        await tb.send(b, stop=stop)
        await tb.idle(cpb)
        ev = [e for e in tb.events(tb.rtl) if fall <= e[0] < fall + 11 * cpb]
        assert len(ev) == 1 and ev[0][1] == ("valid" if stop else "frame_err"), ev
        lo = fall + (19 * cpb) // 2 - 2
        hi = fall + 10 * cpb + 4
        assert lo <= ev[0][0] <= hi, f"pulse {ev[0][0]} outside [{lo},{hi}] fall {fall}"
    tb.finish()


# req: REQ-21, REQ-22, REQ-17, REQ-18
@cocotb.test()
async def test_reset_midframe(dut):
    tb = await mk(dut)
    cpb = tb.cpb
    last = (19 * cpb) // 2 - 4
    pts = sorted({1, 3, cpb // 2 + 3, cpb + cpb // 2, 5 * cpb, 8 * cpb + 3, last})
    exp = []
    for k in pts:
        # after the start bit the line stays high, so a receiver that survived
        # the reset would still produce a pulse at the stop centre
        await tb.idle(3)
        for _ in range(min(k, cpb)):
            await tb.cycle(rx=0)
        for _ in range(k - min(k, cpb)):
            await tb.cycle(rx=1)
        await tb.cycle(rx=1, rst=1)
        await tb.idle(12 * cpb)
        await tb.send(0xC5)
        exp.append(0xC5)
        await tb.idle(3)
    # multi-clock reset after a good frame: data returns to 0
    await tb.send(0x11)
    await tb.idle(2)
    for _ in range(3):
        await tb.cycle(rx=1, rst=1)
    assert tb.rtl[-1]["data"] == 0
    await tb.idle(3 * cpb)
    exp = exp + [0x11]
    ev = tb.finish()
    assert len([e for e in ev if e[1] == "valid"]) == len(exp)
    assert [k for _, k in ev] == ["valid"] * len(exp)


# req: REQ-24, REQ-01, REQ-02
@cocotb.test()
async def test_cpb_param(dut):
    tb = await mk(dut)
    bytes_ = [0xA3, 0x5C, 0x00, 0xFF]
    for b in bytes_:
        await tb.send(b)
    await tb.idle(tb.cpb)
    await tb.send(0x77, stop=0)
    await tb.idle(tb.cpb)
    await tb.glitch(1)
    await tb.send(0x1E)
    await tb.idle(tb.cpb)
    tb.finish(kinds=["valid"] * 4 + ["frame_err", "valid"], bytes_=bytes_ + [0x1E])


# req: REQ-01, REQ-02, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-13, REQ-14, REQ-16, REQ-21, REQ-22
@cocotb.test()
async def test_random_traffic(dut):
    tb = await mk(dut)
    cpb = tb.cpb
    rng = tb.rng
    for _ in range(40):
        r = rng.random()
        if r < 0.55:
            await tb.send(rng.randrange(256))
        elif r < 0.7:
            await tb.send(rng.randrange(256), stop=0)
            await tb.idle(3)
        elif r < 0.82:
            await tb.glitch(rng.randint(1, max(1, cpb // 2 - 3)))
        elif r < 0.92:
            k = rng.randint(1, (19 * cpb) // 2 - 4)
            for _ in range(min(k, cpb)):
                await tb.cycle(rx=0)
            for _ in range(k - min(k, cpb)):
                await tb.cycle(rx=rng.randrange(2))
            await tb.cycle(rx=1, rst=1)
            await tb.idle(3)
        else:
            await tb.idle(rng.randint(0, 3 * cpb))
        if rng.random() < 0.5:
            await tb.idle(rng.randint(0, 6))
        else:
            await tb.idle(3)
    await tb.idle(2 * cpb)
    ev = tb.finish()
    assert len(ev) > 0
