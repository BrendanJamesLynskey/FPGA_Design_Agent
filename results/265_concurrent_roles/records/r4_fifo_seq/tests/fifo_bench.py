import os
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
        self.W = int(dut.WIDTH.value) if hasattr(dut, "WIDTH") else 8
        self.D = int(dut.DEPTH.value) if hasattr(dut, "DEPTH") else 8
        self.AF = int(dut.AF_LEVEL.value) if hasattr(dut, "AF_LEVEL") else 6
        self.m = model.Model(WIDTH=self.W, DEPTH=self.D, AF_LEVEL=self.AF)
        self.cycles = 0

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 10, unit="ns").start())
        d.rst.value = 1
        d.wr_en.value = 0
        d.rd_en.value = 0
        d.wr_data.value = 0
        await self.cycle(rst=1)
        await self.cycle(rst=1)

    async def cycle(self, wr=0, rd=0, data=0, rst=0):
        d = self.dut
        d.rst.value = rst
        d.wr_en.value = wr
        d.rd_en.value = rd
        d.wr_data.value = data
        await RisingEdge(d.clk)
        await Timer(1, "ns")
        exp = self.m.step({"rst": rst, "wr_en": wr, "wr_data": data, "rd_en": rd})
        self.cycles += 1
        got = {k: int(getattr(d, k).value) for k in ("full", "empty", "almost_full", "count")}
        for k, v in got.items():
            assert v == exp[k], f"cycle {self.cycles}: {k} dut={v} model={exp[k]} (wr={wr} rd={rd} rst={rst})"
        if not exp["empty"]:
            r = int(d.rd_data.value)
            assert r == exp["rd_data"], f"cycle {self.cycles}: rd_data dut={r:#x} model={exp['rd_data']:#x}"
        return exp

    async def idle(self, n=1):
        for _ in range(n):
            await self.cycle()

    async def fill(self, base=0x10):
        for i in range(self.D):
            await self.cycle(wr=1, data=(base + i) & ((1 << self.W) - 1))

    async def drain(self):
        while not self.m._out()["empty"]:
            await self.cycle(rd=1)


async def setup(dut):
    b = Bench(dut)
    await b.start()
    return b


# req: REQ-14, REQ-16, REQ-17, REQ-18, REQ-19
@cocotb.test()
async def test_reset_smoke(dut):
    b = await setup(dut)
    o = b.m._out()
    assert o["count"] == 0 and o["empty"] == 1 and o["full"] == 0 and o["almost_full"] == 0
    await b.idle(3)
    assert int(dut.empty.value) == 1 and int(dut.count.value) == 0
    assert int(dut.full.value) == 0 and int(dut.almost_full.value) == 0


# req: REQ-01, REQ-02, REQ-05, REQ-08, REQ-13, REQ-14
@cocotb.test()
async def test_write_read_basic(dut):
    b = await setup(dut)
    await b.cycle(wr=1, data=0xA5)
    assert int(dut.count.value) == 1 and int(dut.rd_data.value) == 0xA5
    await b.cycle(wr=1, data=0x3C)
    assert int(dut.count.value) == 2 and int(dut.rd_data.value) == 0xA5
    await b.cycle(rd=1)
    assert int(dut.count.value) == 1 and int(dut.rd_data.value) == 0x3C
    await b.cycle(rd=1)
    assert int(dut.empty.value) == 1
    await b.fill()
    assert int(dut.full.value) == 1 and int(dut.count.value) == b.D
    await b.drain()
    assert int(dut.empty.value) == 1


# req: REQ-03, REQ-04, REQ-13, REQ-07
@cocotb.test()
async def test_full_write_ignored(dut):
    b = await setup(dut)
    await b.fill(0x20)
    for i in range(3):
        await b.cycle(wr=1, data=0xEE - i)  # ignored, full
        assert int(dut.count.value) == b.D
    await b.drain()  # model comparison checks no extra entries and order


# req: REQ-06, REQ-14
@cocotb.test()
async def test_read_empty_ignored(dut):
    b = await setup(dut)
    for _ in range(3):
        await b.cycle(rd=1)
        assert int(dut.count.value) == 0
    await b.cycle(wr=1, data=0x77, rd=1)  # empty+wr+rd (REQ-06 boundary)
    assert int(dut.count.value) == 1
    await b.cycle(rd=1)
    assert int(dut.empty.value) == 1
    await b.cycle(rd=1)


# req: REQ-09, REQ-10, REQ-11, REQ-12, REQ-03, REQ-06
@cocotb.test()
async def test_simultaneous(dut):
    b = await setup(dut)
    # empty + wr + rd
    await b.cycle(wr=1, rd=1, data=0x42)
    assert int(dut.count.value) == 1 and int(dut.rd_data.value) == 0x42
    # middle: both accepted, count unchanged
    await b.cycle(wr=1, data=0x43)
    await b.cycle(wr=1, rd=1, data=0x44)
    assert int(dut.count.value) == 2 and int(dut.rd_data.value) == 0x43
    for i in range(5):
        await b.cycle(wr=1, rd=1, data=0x50 + i)
    await b.drain()
    # full + wr + rd
    await b.fill(0x60)
    await b.cycle(wr=1, rd=1, data=0x99)
    assert int(dut.count.value) == b.D - 1 and int(dut.full.value) == 0
    assert int(dut.rd_data.value) == 0x61
    await b.drain()


# req: REQ-07, REQ-08, REQ-01, REQ-05
@cocotb.test()
async def test_order_wraparound(dut):
    b = await setup(dut)
    v = 1
    for _ in range(4):
        for _ in range(b.D - 2):
            await b.cycle(wr=1, data=v & 0xFF)
            v += 7
        for _ in range(b.D - 3):
            await b.cycle(rd=1)
    for _ in range(3 * b.D):
        await b.cycle(wr=1, rd=1, data=v & 0xFF)
        v += 5
    await b.drain()


# req: REQ-08
@cocotb.test()
async def test_head_zero_latency(dut):
    b = await setup(dut)
    await b.cycle(wr=1, data=0x5A)
    # no clock needed: head visible right after the accepting edge
    assert int(dut.rd_data.value) == 0x5A
    await b.cycle(wr=1, data=0x6B)
    await b.cycle(rd=1)
    assert int(dut.rd_data.value) == 0x6B


# req: REQ-15, REQ-13, REQ-02, REQ-05
@cocotb.test()
async def test_almost_full_threshold(dut):
    b = await setup(dut)
    for i in range(b.D):
        await b.cycle(wr=1, data=i)
        assert int(dut.almost_full.value) == int(i + 1 >= b.AF)
    for i in range(b.D):
        await b.cycle(rd=1)
        assert int(dut.almost_full.value) == int(b.D - i - 1 >= b.AF)
    # hover around the threshold with simultaneous operations
    for i in range(b.AF):
        await b.cycle(wr=1, data=i)
    for i in range(6):
        await b.cycle(wr=1, rd=1, data=i)
        await b.cycle(rd=1)
        await b.cycle(wr=1, data=i)


# req: REQ-16, REQ-17, REQ-18, REQ-19
@cocotb.test()
async def test_reset_mid_operation(dut):
    b = await setup(dut)
    await b.fill(0x30)
    assert int(dut.almost_full.value) == 1
    await b.cycle(rst=1, wr=1, rd=1, data=0xFF)  # reset wins over wr/rd
    assert int(dut.count.value) == 0 and int(dut.empty.value) == 1
    assert int(dut.full.value) == 0 and int(dut.almost_full.value) == 0
    await b.cycle(wr=1, data=0x11)
    await b.cycle(wr=1, data=0x12)
    await b.drain()  # no stale entries
    for n in range(2):
        await b.fill(0x70)
        await b.cycle(rst=1)
        await b.cycle(rst=1, wr=1, data=0x01)
        await b.idle(2)


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16, REQ-17, REQ-18, REQ-19
@cocotb.test()
async def test_random_traffic(dut):
    b = await setup(dut)
    rng = random.Random(cocotb.RANDOM_SEED)
    for phase in range(8):
        pw = rng.choice([0.2, 0.5, 0.8, 0.95])
        pr = rng.choice([0.2, 0.5, 0.8, 0.95])
        for _ in range(400):
            rst = 1 if rng.random() < 0.005 else 0
            await b.cycle(
                wr=int(rng.random() < pw),
                rd=int(rng.random() < pr),
                data=rng.getrandbits(b.W),
                rst=rst,
            )
