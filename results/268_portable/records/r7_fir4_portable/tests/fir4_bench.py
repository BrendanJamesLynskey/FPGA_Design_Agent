import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge  # noqa: E402

COEFS = [int(c) for c in os.environ.get("FIR_COEFFS", "3,-7,7,-3").split(",")]
OW_MASK = (1 << 26) - 1


def mk_model():
    m = model.Model(C0=COEFS[0], C1=COEFS[1], C2=COEFS[2], C3=COEFS[3])
    m.reset()
    return m


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = mk_model()
        self.cycle = 0
        self.valid_count = 0

    async def start(self):
        cocotb.start_soon(Clock(self.dut.clk, 10, unit="ns").start())
        self.dut.rst.value = 1
        self.dut.in_valid.value = 0
        self.dut.in_data.value = 0
        await FallingEdge(self.dut.clk)

    async def tick(self, rst=0, v=0, d=0):
        dut = self.dut
        dut.rst.value = rst
        dut.in_valid.value = v
        dut.in_data.value = d & 0xFFF
        exp = self.m.step({"rst": rst, "in_valid": v, "in_data": d & 0xFFF})
        await RisingEdge(dut.clk)
        await ReadOnly()
        ov = int(dut.out_valid.value)
        assert ov == exp["out_valid"], f"cycle {self.cycle}: out_valid {ov} != {exp['out_valid']}"
        if ov:
            od = int(dut.out_data.value) & OW_MASK
            assert od == exp["out_data"], f"cycle {self.cycle}: out_data {od} != {exp['out_data']}"
            self.valid_count += 1
        self.cycle += 1
        await FallingEdge(dut.clk)
        return ov, (int(dut.out_data.value) if ov else None)

    async def reset(self, n=2):
        for _ in range(n):
            await self.tick(rst=1)

    async def idle(self, n):
        for _ in range(n):
            await self.tick()


async def setup(dut):
    b = Bench(dut)
    await b.start()
    await b.reset()
    return b


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-09
@cocotb.test()
async def test_smoke_impulse(dut):
    b = await setup(dut)
    # single sample: valid exactly 3 edges after the accepting edge, then once only
    seen = []
    await b.tick(v=1, d=1)
    for i in range(1, 8):
        ov, od = await b.tick()
        seen.append(ov)
    assert seen == [0, 0, 1, 0, 0, 0, 0], seen
    assert b.valid_count == 1


# req: REQ-03, REQ-06, REQ-01
@cocotb.test()
async def test_back_to_back(dut):
    b = await setup(dut)
    vals = [100, -100, 2047, -2048, 0, 1, -1, 55, -77, 1234, -1234, 3]
    for x in vals:
        await b.tick(v=1, d=x)
    await b.idle(5)
    assert b.valid_count == len(vals)


# req: REQ-05, REQ-01, REQ-02
@cocotb.test()
async def test_gaps(dut):
    b = await setup(dut)
    x = 10
    for g in range(0, 8):
        await b.tick(v=1, d=x)
        x += 17
        await b.idle(g)
    await b.tick(v=1, d=-5)
    await b.idle(6)
    assert b.valid_count == 9


# req: REQ-05
@cocotb.test()
async def test_gap_history_frozen(dut):
    # history must not shift during gaps; in_data changes during gaps are ignored
    b = await setup(dut)
    for x in [5, 6, 7, 8]:
        await b.tick(v=1, d=x)
        for _ in range(3):
            await b.tick(v=0, d=random.randint(-2048, 2047))
    await b.idle(5)
    assert b.valid_count == 4


# req: REQ-04, REQ-03
@cocotb.test()
async def test_zero_history(dut):
    b = await setup(dut)
    for x in [1000, 0, 0, 0, 0, -1000]:
        await b.tick(v=1, d=x)
    await b.idle(5)


# req: REQ-03, REQ-10, REQ-11
@cocotb.test()
async def test_extremes(dut):
    b = await setup(dut)
    outs = []
    for x in [-2048] * 5 + [2047] * 5 + [-2048, 2047] * 4:
        ov, od = await b.tick(v=1, d=x)
        if ov:
            outs.append(od & OW_MASK)
    for _ in range(5):
        ov, od = await b.tick()
        if ov:
            outs.append(od & OW_MASK)
    assert len(outs) == 18
    if COEFS == [-2048] * 4:
        # outputs: n=3 (4 samples of -2048 in history) is index 3; 4 samples of 2047 at index 8
        assert outs[3] == 16777216, outs[3]
        assert outs[8] == (-16769024) & OW_MASK, outs[8]


# req: REQ-07, REQ-08, REQ-09
@cocotb.test()
async def test_reset_inflight(dut):
    b = await setup(dut)
    for off in range(0, 5):
        for same_edge_sample in (0, 1):
            await b.reset(1)
            for x in [11, 22, 33]:
                await b.tick(v=1, d=x)
            await b.idle(off)
            await b.tick(rst=1, v=same_edge_sample, d=999)
            await b.idle(6)
            # after reset history is zero: probe with fresh samples
            for x in [7, 8, 9, 10]:
                await b.tick(v=1, d=x)
            await b.idle(5)


# req: REQ-07, REQ-08
@cocotb.test()
async def test_reset_held_with_valid(dut):
    b = await setup(dut)
    await b.tick(v=1, d=100)
    for _ in range(4):
        await b.tick(rst=1, v=1, d=500)
    await b.idle(5)
    for x in [1, 2, 3]:
        await b.tick(v=1, d=x)
    await b.idle(5)


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09
@cocotb.test()
async def test_random_traffic(dut):
    b = await setup(dut)
    rng = random.Random(cocotb.RANDOM_SEED)
    classes = [0, 1, -1, 2047, -2048]
    for phase in range(4):
        p_valid = [0.9, 0.5, 0.1, 1.0][phase]
        p_rst = [0.01, 0.02, 0.05, 0.0][phase]
        for _ in range(1500):
            r = 1 if rng.random() < p_rst else 0
            v = 1 if rng.random() < p_valid else 0
            d = rng.choice(classes) if rng.random() < 0.3 else rng.randint(-2048, 2047)
            await b.tick(rst=r, v=v, d=d)
        await b.idle(5)
    assert b.valid_count > 100
