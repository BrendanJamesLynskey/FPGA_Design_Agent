import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

P = dict(WIDTH=8, DEPTH=8, AF_LEVEL=6)
D = P["DEPTH"]


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = Model(**P)
        self.n = 0

    async def start(self):
        cocotb.start_soon(Clock(self.dut.clk, 10, units="ns").start())
        self.dut.rst.value = 1
        self.dut.wr_en.value = 0
        self.dut.rd_en.value = 0
        self.dut.wr_data.value = 0
        await self.cycle(rst=1)
        await self.cycle(rst=1)

    async def cycle(self, wr=0, rd=0, data=0, rst=0):
        d = self.dut
        d.rst.value = rst
        d.wr_en.value = wr
        d.rd_en.value = rd
        d.wr_data.value = data
        exp = self.m.step({"rst": rst, "wr_en": wr, "rd_en": rd, "wr_data": data})
        await RisingEdge(d.clk)
        await Timer(1, units="ns")
        self.n += 1
        for k in ("full", "empty", "almost_full", "count"):
            got = int(getattr(d, k).value)
            assert got == exp[k], f"cycle {self.n}: {k} rtl={got} model={exp[k]}"
        if not exp["empty"]:
            got = int(d.rd_data.value)
            assert got == exp["rd_data"], f"cycle {self.n}: rd_data rtl={got} model={exp['rd_data']}"
        return exp


# req: REQ-14, REQ-15, REQ-16, REQ-13, REQ-12
@cocotb.test()
async def test_reset_smoke(dut):
    b = Bench(dut)
    await b.start()
    e = await b.cycle()
    assert e["count"] == 0 and e["empty"] == 1 and e["full"] == 0 and e["almost_full"] == 0
    for i in range(3):
        await b.cycle(wr=1, data=i + 1)
    await b.cycle(rst=1)  # reset after contents
    for _ in range(3):
        e = await b.cycle()
        assert e["empty"] == 1 and e["count"] == 0
    # entries gone: fill one and read it back
    await b.cycle(wr=1, data=0x5A)
    e = await b.cycle(rd=1)
    assert e["empty"] == 1


# req: REQ-01, REQ-05, REQ-06, REQ-11, REQ-12, REQ-13
@cocotb.test()
async def test_fill_drain_order(dut):
    b = Bench(dut)
    await b.start()
    for i in range(D):
        await b.cycle(wr=1, data=0x10 + i)
    for i in range(D):
        await b.cycle(rd=1)
    assert b.m.q == []
    for i in range(D):
        await b.cycle(wr=1, data=0xA0 + i)
    await b.cycle()
    for i in range(D):
        await b.cycle(rd=1)


# req: REQ-02, REQ-03
@cocotb.test()
async def test_write_when_full(dut):
    b = Bench(dut)
    await b.start()
    for i in range(D):
        await b.cycle(wr=1, data=i + 1)
    e = await b.cycle(wr=1, data=0xEE)  # rd_en low
    assert e["count"] == D and e["full"] == 1
    e = await b.cycle(wr=1, data=0xEF)
    assert e["count"] == D
    for i in range(D):
        await b.cycle(rd=1)  # order check via model comparison of rd_data


# req: REQ-04
@cocotb.test()
async def test_read_when_empty(dut):
    b = Bench(dut)
    await b.start()
    e = await b.cycle(rd=1)
    assert e["count"] == 0 and e["empty"] == 1
    await b.cycle(rd=1)
    await b.cycle(wr=1, data=0x33)
    await b.cycle(rd=1)
    e = await b.cycle(rd=1)
    assert e["count"] == 0


# req: REQ-07, REQ-08
@cocotb.test()
async def test_simul_empty(dut):
    b = Bench(dut)
    await b.start()
    e = await b.cycle(wr=1, rd=1, data=0x77)
    assert e["count"] == 1 and e["rd_data"] == 0x77 and e["empty"] == 0
    # repeat from empty again
    await b.cycle(rd=1)
    e = await b.cycle(wr=1, rd=1, data=0x88)
    assert e["count"] == 1 and e["rd_data"] == 0x88


# req: REQ-09
@cocotb.test()
async def test_simul_middle(dut):
    b = Bench(dut)
    await b.start()
    for k in range(1, D):
        await b.cycle(wr=1, data=k)
    # now count D-1; go down to 1 testing each middle count
    for k in range(D - 1, 0, -1):
        e = await b.cycle(wr=1, rd=1, data=0xC0 + k)
        assert e["count"] == k
        await b.cycle(rd=1)


# req: REQ-10
@cocotb.test()
async def test_simul_full(dut):
    b = Bench(dut)
    await b.start()
    for i in range(D):
        await b.cycle(wr=1, data=i + 1)
    e = await b.cycle(wr=1, rd=1, data=0xDD)
    assert e["count"] == D - 1 and e["full"] == 0
    assert b.m.q[-1] != 0xDD or D == 1
    for _ in range(D):
        await b.cycle(rd=1)


# req: REQ-11
@cocotb.test()
async def test_almost_full_levels(dut):
    b = Bench(dut)
    await b.start()
    for i in range(D):
        e = await b.cycle(wr=1, data=i)
        assert e["almost_full"] == int(e["count"] >= P["AF_LEVEL"])
    for i in range(D):
        e = await b.cycle(rd=1)
        assert e["almost_full"] == int(e["count"] >= P["AF_LEVEL"])


# req: REQ-17, REQ-14, REQ-16
@cocotb.test()
async def test_reset_wins_write(dut):
    b = Bench(dut)
    await b.start()
    e = await b.cycle(rst=1, wr=1, data=0x99)
    assert e["count"] == 0 and e["empty"] == 1
    e = await b.cycle(rst=1, wr=1, rd=1, data=0x98)
    assert e["count"] == 0
    e = await b.cycle()
    assert e["empty"] == 1 and e["count"] == 0
    # reset when full and almost_full high
    for i in range(D):
        await b.cycle(wr=1, data=i)
    e = await b.cycle(rst=1, wr=1, data=1)
    assert e["full"] == 0 and e["almost_full"] == 0 and e["count"] == 0
    await b.cycle()


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16, REQ-17
@cocotb.test()
async def test_random_traffic(dut):
    b = Bench(dut)
    await b.start()
    rnd = random.Random(cocotb.RANDOM_SEED)
    for phase in range(6):
        pw, pr = [(0.5, 0.5), (0.8, 0.2), (0.2, 0.8), (0.95, 0.5), (0.5, 0.95), (1.0, 1.0)][phase]
        for _ in range(1500):
            rst = int(rnd.random() < 0.005)
            await b.cycle(
                wr=int(rnd.random() < pw),
                rd=int(rnd.random() < pr),
                data=rnd.getrandbits(8),
                rst=rst,
            )
