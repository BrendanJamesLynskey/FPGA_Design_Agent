import os
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

W, D, AF = (int(x) for x in os.environ.get("FIFO_PARAMS", "8,8,6").split(","))
MASK = (1 << W) - 1


def ns(n):
    return Timer(n, "ns")


def val(sig):
    v = sig.value
    assert v.is_resolvable, f"{sig._name} is X/Z: {v}"
    return int(v)


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model(WIDTH=W, DEPTH=D, AF_LEVEL=AF)
        self.last = None

    async def start(self):
        d = self.dut
        d.rst.value = 0
        d.wr_en.value = 0
        d.rd_en.value = 0
        d.wr_data.value = 0
        cocotb.start_soon(Clock(d.clk, 10, "ns").start())
        await ns(1)
        await self.cycle(rst=1)
        await self.cycle(rst=1)

    def check(self, exp, tag):
        d = self.dut
        for name in ("count", "full", "empty", "almost_full"):
            got = val(getattr(d, name))
            assert got == exp[name], f"{tag}: {name} got {got} exp {exp[name]}"
        if exp["empty"] == 0:
            got = val(d.rd_data)
            assert got == exp["rd_data"], f"{tag}: rd_data got {got:#x} exp {exp['rd_data']:#x}"

    async def cycle(self, wr=0, rd=0, data=0, rst=0):
        d = self.dut
        d.rst.value = rst
        d.wr_en.value = wr
        d.rd_en.value = rd
        d.wr_data.value = data
        # zero-latency head: rd_data must not depend on the inputs just applied
        await ns(1)
        if self.last is not None and self.last["empty"] == 0:
            self.check(self.last, "pre-edge")
        await RisingEdge(d.clk)
        await ns(1)
        exp = self.m.step({"rst": rst, "wr_en": wr, "rd_en": rd, "wr_data": data})
        self.check(exp, f"wr={wr} rd={rd} data={data:#x} rst={rst}")
        self.last = exp
        return exp

    async def fill(self, n, base=1):
        for i in range(n):
            await self.cycle(wr=1, data=(base + i) & MASK)

    async def drain(self, n):
        for _ in range(n):
            await self.cycle(rd=1)


# req: REQ-17, REQ-18, REQ-19, REQ-20, REQ-21
@cocotb.test()
async def test_reset_values(dut):
    b = Bench(dut)
    await b.start()
    e = b.last
    assert (e["count"], e["empty"], e["full"], e["almost_full"]) == (0, 1, 0, 0)
    assert b.m.read_reg(0) == 0  # no software registers
    await b.fill(D, 0x10)
    assert b.last["full"] == 1 and b.last["almost_full"] == 1
    # reset with wr_en and rd_en high at the same edge
    e = await b.cycle(wr=1, rd=1, data=0x55, rst=1)
    assert (e["count"], e["empty"], e["full"], e["almost_full"]) == (0, 1, 0, 0)
    # FIFO holds nothing: first write after reset is the first read
    await b.cycle(wr=1, data=0xA5 & MASK)
    await b.cycle()
    assert val(dut.rd_data) == 0xA5 & MASK
    await b.cycle(rd=1)
    assert b.last["empty"] == 1
    # reset when almost-full
    await b.fill(min(AF, D), 3)
    await b.cycle(rst=1)
    assert b.last["count"] == 0 and b.last["almost_full"] == 0
    await b.cycle(rd=1)  # read of empty after reset ignored
    assert b.last["count"] == 0


# req: REQ-01, REQ-02, REQ-05, REQ-07, REQ-08, REQ-13, REQ-14
@cocotb.test()
async def test_write_read_order(dut):
    b = Bench(dut)
    await b.start()
    vals = [(0x31 * (i + 1) + 7) & MASK for i in range(D)]
    for i, v in enumerate(vals):
        e = await b.cycle(wr=1, data=v)
        assert e["count"] == i + 1
        assert val(dut.rd_data) == vals[0]  # head stays oldest
    assert b.last["full"] == 1
    for i, v in enumerate(vals):
        assert val(dut.rd_data) == v
        e = await b.cycle(rd=1)
        assert e["count"] == D - 1 - i
    assert b.last["empty"] == 1
    for _ in range(3):
        await b.cycle()
    assert b.last["count"] == 0


# req: REQ-03, REQ-04, REQ-12, REQ-13
@cocotb.test()
async def test_full_behaviour(dut):
    b = Bench(dut)
    await b.start()
    vals = [(i * 17 + 3) & MASK for i in range(D)]
    for v in vals:
        await b.cycle(wr=1, data=v)
    assert b.last["full"] == 1
    for _ in range(3):
        e = await b.cycle(wr=1, data=0xEE & MASK)
        assert e["count"] == D and e["full"] == 1
    # write+read while full: read accepted, write ignored
    e = await b.cycle(wr=1, rd=1, data=0xDD & MASK)
    assert e["count"] == D - 1 and e["full"] == 0
    got = []
    while b.last["empty"] == 0:
        got.append(val(dut.rd_data))
        await b.cycle(rd=1)
    assert got == vals[1:], f"{got} vs {vals[1:]}"
    await b.fill(D, 0x40)
    await b.cycle(wr=1, rd=1, data=0x99 & MASK)
    await b.cycle(wr=1, data=0x98 & MASK)
    await b.drain(D + 1)
    assert b.last["empty"] == 1


# req: REQ-06, REQ-09, REQ-10, REQ-14
@cocotb.test()
async def test_empty_behaviour(dut):
    b = Bench(dut)
    await b.start()
    for _ in range(3):
        e = await b.cycle(rd=1)
        assert e["count"] == 0 and e["empty"] == 1
    e = await b.cycle(wr=1, rd=1, data=0x5C & MASK)
    assert e["count"] == 1 and e["empty"] == 0
    assert val(dut.rd_data) == 0x5C & MASK
    e = await b.cycle(rd=1)
    assert e["count"] == 0 and e["empty"] == 1
    e = await b.cycle(rd=1)
    assert e["count"] == 0
    e = await b.cycle(wr=1, rd=1, data=0x11 & MASK)
    assert e["count"] == 1
    assert val(dut.rd_data) == 0x11 & MASK


# req: REQ-11, REQ-07, REQ-08
@cocotb.test()
async def test_simultaneous_mid(dut):
    b = Bench(dut)
    await b.start()
    for level in range(1, D):
        await b.fill(level, 0x20)
        c0 = b.last["count"]
        for j in range(D + 2):
            assert val(dut.rd_data) == b.last["rd_data"]
            e = await b.cycle(wr=1, rd=1, data=(0xC0 + j) & MASK)
            assert e["count"] == c0
        await b.drain(c0)
        assert b.last["empty"] == 1


# req: REQ-15, REQ-16
@cocotb.test()
async def test_almost_full(dut):
    b = Bench(dut)
    await b.start()
    for i in range(D):
        e = await b.cycle(wr=1, data=i)
        assert e["almost_full"] == int(e["count"] >= AF)
    for i in range(D):
        e = await b.cycle(rd=1)
        assert e["almost_full"] == int(e["count"] >= AF)
    await b.fill(AF, 1)
    assert b.last["almost_full"] == 1
    e = await b.cycle(wr=1, rd=1, data=9)
    if AF == D:
        # full: write ignored, read accepted -> count D-1 < AF_LEVEL
        assert e["count"] == D - 1 and e["almost_full"] == 0
    else:
        assert e["almost_full"] == 1 and e["count"] == AF
    e = await b.cycle(rd=1)
    assert e["almost_full"] == int(e["count"] >= AF)
    e = await b.cycle(wr=1, data=2)
    assert e["almost_full"] == int(e["count"] >= AF)
    await b.cycle(rst=1)
    assert b.last["almost_full"] == 0


# req: REQ-08, REQ-07
@cocotb.test()
async def test_head_combinational(dut):
    b = Bench(dut)
    await b.start()
    await b.cycle(wr=1, data=0x3C & MASK)
    dut.wr_data.value = 0x7F & MASK
    dut.wr_en.value = 0
    await ns(1)
    assert val(dut.rd_data) == 0x3C & MASK
    await b.cycle(wr=1, data=0x42 & MASK)
    assert val(dut.rd_data) == 0x3C & MASK
    await b.cycle(rd=1)
    assert val(dut.rd_data) == 0x42 & MASK


# req: REQ-02, REQ-05, REQ-07, REQ-08
@cocotb.test()
async def test_pointer_wraparound(dut):
    b = Bench(dut)
    await b.start()
    n = 0
    for _ in range(3 * D):
        await b.cycle(wr=1, data=(n * 5 + 1) & MASK)
        n += 1
        await b.cycle(wr=1, data=(n * 5 + 1) & MASK)
        n += 1
        await b.cycle(rd=1)
        await b.cycle(rd=1)
    assert b.last["empty"] == 1


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16, REQ-17, REQ-18, REQ-19, REQ-20, REQ-21, REQ-22, REQ-23
@cocotb.test()
async def test_random_traffic(dut):
    b = Bench(dut)
    await b.start()
    rng = random.Random(cocotb.RANDOM_SEED)
    phases = [(0.5, 0.5), (0.85, 0.2), (0.2, 0.85), (0.9, 0.9), (0.5, 0.1), (0.1, 0.5)]
    for p_wr, p_rd in phases:
        for _ in range(800):
            rst = 1 if rng.random() < 0.005 else 0
            e = await b.cycle(
                wr=int(rng.random() < p_wr),
                rd=int(rng.random() < p_rd),
                data=rng.getrandbits(W),
                rst=rst,
            )
            assert e["count"] <= D
