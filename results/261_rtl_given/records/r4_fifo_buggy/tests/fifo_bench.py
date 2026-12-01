import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.D = int(dut.DEPTH.value) if hasattr(dut, "DEPTH") else 8
        self.W = int(dut.WIDTH.value) if hasattr(dut, "WIDTH") else 8
        self.AF = int(dut.AF_LEVEL.value) if hasattr(dut, "AF_LEVEL") else 6
        self.m = model.Model(WIDTH=self.W, DEPTH=self.D, AF_LEVEL=self.AF)
        self.ncheck = 0

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 10, units="ns").start())
        d.rst.value = 1
        d.wr_en.value = 0
        d.rd_en.value = 0
        d.wr_data.value = 0
        await self.tick(rst=1, n=2)

    async def tick(self, rst=0, wr=0, rd=0, data=0, n=1):
        d = self.dut
        for _ in range(n):
            d.rst.value = rst
            d.wr_en.value = wr
            d.rd_en.value = rd
            d.wr_data.value = data
            exp = self.m.step({"rst": rst, "wr_en": wr, "rd_en": rd, "wr_data": data})
            await RisingEdge(d.clk)
            await Timer(1, units="ns")
            self.check(exp)
        return exp

    def check(self, exp):
        d = self.dut
        got = {
            "full": int(d.full.value),
            "empty": int(d.empty.value),
            "almost_full": int(d.almost_full.value),
            "count": int(d.count.value),
        }
        for k, v in got.items():
            assert v == exp[k], f"{k}: dut {v} model {exp[k]} (exp {exp})"
        assert got["count"] <= self.D
        assert got["full"] == int(got["count"] == self.D)
        assert got["empty"] == int(got["count"] == 0)
        assert got["almost_full"] == int(got["count"] >= self.AF)
        if not exp["empty"]:
            assert int(d.rd_data.value) == exp["rd_data"], (
                f"rd_data dut {int(d.rd_data.value)} model {exp['rd_data']}")
        self.ncheck += 1

    async def fill(self, n, base=1):
        for i in range(n):
            await self.tick(wr=1, data=(base + i) & ((1 << self.W) - 1))

    async def drain(self, n):
        for _ in range(n):
            await self.tick(rd=1)


# req: REQ-15, REQ-16, REQ-17, REQ-03
@cocotb.test()
async def test_reset_state(dut):
    b = Bench(dut)
    await b.start()
    assert int(dut.count.value) == 0 and int(dut.empty.value) == 1
    assert int(dut.full.value) == 0 and int(dut.almost_full.value) == 0
    await b.fill(5, 0x40)
    # reset with wr_en and rd_en high
    await b.tick(rst=1, wr=1, rd=1, data=0x99)
    assert int(dut.count.value) == 0 and int(dut.empty.value) == 1
    assert int(dut.full.value) == 0 and int(dut.almost_full.value) == 0
    await b.tick(wr=1, data=0x11)
    await b.tick(wr=1, data=0x22)
    assert int(dut.rd_data.value) == 0x11
    # reset when full
    await b.fill(b.D, 1)
    await b.tick(rst=1)
    assert int(dut.full.value) == 0 and int(dut.almost_full.value) == 0
    await b.tick(wr=1, data=0x5A)
    assert int(dut.rd_data.value) == 0x5A
    await b.tick(rd=1)
    assert int(dut.empty.value) == 1


# req: REQ-04, REQ-05, REQ-09, REQ-10, REQ-01, REQ-02, REQ-03, REQ-18
@cocotb.test()
async def test_fill_drain_order(dut):
    b = Bench(dut)
    await b.start()
    for rnd in range(2):
        for i in range(b.D):
            await b.tick(wr=1, data=(0x10 * rnd + i + 3) & 0xFF)
        assert int(dut.full.value) == 1
        for i in range(b.D):
            assert int(dut.rd_data.value) == (0x10 * rnd + i + 3) & 0xFF
            await b.tick(rd=1)
        assert int(dut.empty.value) == 1


# req: REQ-01
@cocotb.test()
async def test_almost_full_threshold(dut):
    b = Bench(dut)
    await b.start()
    await b.fill(b.D)
    await b.drain(b.D)
    await b.fill(b.AF - 1)
    assert int(dut.almost_full.value) == 0
    await b.tick(wr=1, data=7)
    assert int(dut.almost_full.value) == 1
    await b.tick(rd=1)
    assert int(dut.almost_full.value) == 0
    await b.tick(wr=1, data=8, rd=1)
    assert int(dut.almost_full.value) == 1
    await b.tick(wr=1, data=9)
    await b.tick(wr=1, data=9)
    await b.tick(wr=1, data=9)
    await b.tick(rd=1, n=3)


# req: REQ-06, REQ-07, REQ-02, REQ-18
@cocotb.test()
async def test_write_when_full(dut):
    b = Bench(dut)
    await b.start()
    await b.fill(b.D, 1)
    for i in range(3):
        await b.tick(wr=1, data=0xE0 + i)
        assert int(dut.count.value) == b.D
    for i in range(b.D):
        assert int(dut.rd_data.value) == i + 1
        await b.tick(rd=1)
    assert int(dut.empty.value) == 1


# req: REQ-08, REQ-03
@cocotb.test()
async def test_read_when_empty(dut):
    b = Bench(dut)
    await b.start()
    await b.tick(rd=1, n=3)
    assert int(dut.count.value) == 0
    # empty + wr + rd: write accepted, read ignored
    await b.tick(wr=1, rd=1, data=0xAB)
    assert int(dut.count.value) == 1
    assert int(dut.empty.value) == 0


# req: REQ-11, REQ-12
@cocotb.test()
async def test_simul_empty(dut):
    b = Bench(dut)
    await b.start()
    await b.tick(wr=1, rd=1, data=0x3C)
    assert int(dut.count.value) == 1
    assert int(dut.rd_data.value) == 0x3C
    await b.tick(rd=1)
    assert int(dut.empty.value) == 1
    await b.tick(wr=1, rd=1, data=0x3D)
    await b.tick(wr=1, rd=1, data=0x3E)
    assert int(dut.rd_data.value) == 0x3D


# req: REQ-13, REQ-09, REQ-10
@cocotb.test()
async def test_simul_middle(dut):
    b = Bench(dut)
    await b.start()
    for n in range(1, b.D):
        await b.tick(rst=1)
        await b.fill(n, 0x20)
        await b.tick(wr=1, rd=1, data=0x77)
        assert int(dut.count.value) == n
        # read order check afterwards
        await b.drain(n)
        assert int(dut.empty.value) == 1


# req: REQ-14, REQ-06, REQ-09
@cocotb.test()
async def test_simul_full(dut):
    b = Bench(dut)
    await b.start()
    await b.fill(b.D, 1)
    await b.tick(wr=1, rd=1, data=0xCC)
    assert int(dut.count.value) == b.D - 1
    assert int(dut.full.value) == 0
    assert int(dut.rd_data.value) == 2
    await b.drain(b.D - 1)
    assert int(dut.empty.value) == 1


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16, REQ-17, REQ-18
@cocotb.test()
async def test_random_traffic(dut):
    b = Bench(dut)
    await b.start()
    rng = random.Random(cocotb.RANDOM_SEED)
    for phase in range(8):
        pw = rng.choice([0.2, 0.5, 0.8, 0.95])
        pr = rng.choice([0.2, 0.5, 0.8, 0.95])
        for _ in range(1500):
            rst = 1 if rng.random() < 0.003 else 0
            await b.tick(rst=rst, wr=int(rng.random() < pw), rd=int(rng.random() < pr),
                         data=rng.randrange(1 << b.W))
