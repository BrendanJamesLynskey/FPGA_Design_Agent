import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

C = (3, -7, 7, -3)


def sx(v, w):
    v &= (1 << w) - 1
    return v - (1 << w) if v >> (w - 1) else v


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.results = []  # (out_valid, out_data) per cycle
        self.n = 0

    async def start(self):
        d = self.dut
        d.rst.value = 1
        d.in_valid.value = 0
        d.in_data.value = 0
        cocotb.start_soon(Clock(d.clk, 10, unit="ns").start())
        self.m.reset()
        for _ in range(3):
            await self.cycle(1, 0, 0)

    async def cycle(self, rst=0, valid=0, data=0):
        d = self.dut
        d.rst.value = rst
        d.in_valid.value = valid
        d.in_data.value = data & 0xFFF
        await RisingEdge(d.clk)
        await Timer(1, unit="ns")
        exp = self.m.step({"rst": rst, "in_valid": valid, "in_data": data & 0xFFF})
        ov = int(d.out_valid.value)
        assert ov == exp["out_valid"], f"cycle {self.n}: out_valid {ov} != {exp['out_valid']}"
        od = None
        if ov:
            od = d.out_data.value.to_signed()
            assert od == exp["out_data"], f"cycle {self.n}: out_data {od} != {exp['out_data']}"
        self.results.append((ov, od))
        self.n += 1
        return ov, od

    async def idle(self, n):
        for _ in range(n):
            await self.cycle(0, 0, random.randint(-2048, 2047))


# req: REQ-01, REQ-03, REQ-09
@cocotb.test()
async def test_smoke_reset(dut):
    b = Bench(dut)
    await b.start()
    await b.idle(6)
    assert all(v == 0 for v, _ in b.results)
    await b.cycle(0, 1, 5)
    await b.idle(5)
    assert sum(v for v, _ in b.results) == 1


# req: REQ-02, REQ-03, REQ-04, REQ-05, REQ-01
@cocotb.test()
async def test_impulse_latency(dut):
    b = Bench(dut)
    await b.start()
    await b.idle(2)
    base = len(b.results)
    await b.cycle(0, 1, 1)  # accepted at edge k = index base
    await b.idle(1)
    for _ in range(8):
        await b.cycle(0, 0, 0)
    await b.idle(4)
    # independent latency check: valid exactly at index base+3
    vs = [i - base for i, (v, _) in enumerate(b.results) if v and i >= base]
    assert vs == [3], vs
    assert b.results[base + 3][1] == C[0]
    # clear history (the earlier impulse is still in it), then full impulse response
    await b.cycle(1, 0, 0)
    base = len(b.results)
    for x in (1, 0, 0, 0):
        await b.cycle(0, 1, x)
    await b.idle(4)
    outs = [(i - base, o) for i, (v, o) in enumerate(b.results) if v and i >= base]
    assert outs == [(3, C[0]), (4, C[1]), (5, C[2]), (6, C[3])], outs


# req: REQ-02, REQ-07, REQ-12, REQ-01
@cocotb.test()
async def test_back_to_back_and_extremes(dut):
    b = Bench(dut)
    await b.start()
    seq = [2047, 2047, 2047, 2047, -2048, -2048, -2048, -2048, 2047, -2048, 2047, -2048,
           0, 0, 0, 0, -1, 1, -1, 1, 2047, -2048, -2048, 2047]
    base = len(b.results)
    for x in seq:
        await b.cycle(0, 1, x)
    await b.idle(5)
    ovs = [v for v, _ in b.results[base:]]
    assert sum(ovs) == len(seq)
    assert ovs[3:3 + len(seq)] == [1] * len(seq)
    lim = 1 << 24
    for v, o in b.results:
        if v:
            assert -lim <= o <= lim
    xs = [-2048, 2047, -2048, 2047, -2048, 2047, -2048, 2047]
    for x in xs:
        await b.cycle(0, 1, x)
    await b.idle(4)


# req: REQ-01, REQ-06, REQ-02, REQ-04
@cocotb.test()
async def test_gaps(dut):
    b = Bench(dut)
    await b.start()
    rnd = random.Random(7)
    for g in range(0, 8):
        for x in (rnd.randint(-2048, 2047), rnd.randint(-2048, 2047), rnd.randint(-2048, 2047)):
            await b.cycle(0, 1, x)
            await b.idle(g)
    await b.idle(6)
    for g in range(0, 6):
        b2 = len(b.results)
        await b.cycle(0, 1, 100)
        await b.idle(g)
        await b.cycle(0, 1, 200)
        await b.idle(6)
        idx = [i for i, (v, _) in enumerate(b.results) if v and i >= b2]
        assert len(idx) == 2 and idx[1] - idx[0] == g + 1, idx
        assert idx[0] - b2 == 3


# req: REQ-01
@cocotb.test()
async def test_history_shifts_only_on_valid(dut):
    b = Bench(dut)
    await b.start()
    for x in (10, -20, 30, -40, 50):
        await b.cycle(0, 1, x)
        await b.cycle(0, 0, 1234 - x)
        await b.cycle(0, 0, -x)
    await b.idle(5)
    vals = [o for v, o in b.results if v]
    assert len(vals) == 5


# req: REQ-03, REQ-08
@cocotb.test()
async def test_history_cleared_by_reset(dut):
    b = Bench(dut)
    await b.start()
    for x in (100, 200, 300, 400):
        await b.cycle(0, 1, x)
    await b.idle(5)
    for n in (1, 2, 3):
        for x in (500, -600, 700, 800):
            await b.cycle(0, 1, x)
        for _ in range(n):
            await b.cycle(1, 0, 0)
        for x in (1, 2, 3, 4, 5):
            await b.cycle(0, 1, x)
        await b.idle(5)


# req: REQ-08, REQ-09, REQ-10
@cocotb.test()
async def test_reset_in_flight(dut):
    b = Bench(dut)
    await b.start()
    for j in range(0, 5):
        for rst_valid in (0, 1):
            await b.idle(3)
            await b.cycle(0, 1, 1000 + j)
            await b.cycle(0, 1, -77)
            for i in range(1, j):
                await b.cycle(0, 1, 55 * i)
            ov, _ = await b.cycle(1, rst_valid, 321)
            assert ov == 0
            ov, _ = await b.cycle(0, 0, 0)
            await b.idle(6)
            assert all(v == 0 for v, _ in b.results[-6:])
    for _ in range(6):
        ov, _ = await b.cycle(1, 1, 99)
        assert ov == 0
    for x in (5, 6, 7, 8):
        await b.cycle(0, 1, x)
    await b.idle(5)


# req: REQ-09, REQ-01
@cocotb.test()
async def test_sample_with_reset_dropped(dut):
    b = Bench(dut)
    await b.start()
    await b.cycle(0, 1, 11)
    await b.cycle(1, 1, 22)  # sample on the rst edge is discarded
    await b.cycle(0, 1, 33)
    await b.idle(6)
    vals = [o for v, o in b.results if v]
    assert vals == [C[0] * 33], vals


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-12
@cocotb.test()
async def test_random_traffic(dut):
    b = Bench(dut)
    await b.start()
    rnd = random.Random(cocotb.RANDOM_SEED)
    p_valid = 0.5
    for phase in range(8):
        p_valid = (0.1, 0.5, 0.9, 1.0)[phase % 4]
        p_rst = 0.0 if phase < 2 else 0.03
        for _ in range(1500):
            rst = 1 if rnd.random() < p_rst else 0
            valid = 1 if rnd.random() < p_valid else 0
            cls = rnd.choice(("zero", "max", "min", "rand", "rand"))
            data = {"zero": 0, "max": 2047, "min": -2048}.get(cls) if cls != "rand" else rnd.randint(-2048, 2047)
            await b.cycle(rst, valid, data)
    await b.idle(5)
    lim = 1 << 24
    assert all(-lim <= o <= lim for v, o in b.results if v)
