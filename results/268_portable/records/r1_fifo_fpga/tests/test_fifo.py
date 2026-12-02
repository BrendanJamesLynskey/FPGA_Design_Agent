import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

WIDTH, DEPTH, AF = 8, 8, 6


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model(WIDTH=WIDTH, DEPTH=DEPTH, AF_LEVEL=AF)
        self.clk_started = False

    async def start(self):
        if not self.clk_started:
            cocotb.start_soon(Clock(self.dut.clk, 10, unit="ns").start())
            self.clk_started = True
            self.dut.rst.value = 1
            self.dut.wr_en.value = 0
            self.dut.rd_en.value = 0
            self.dut.wr_data.value = 0
            await RisingEdge(self.dut.clk)
            await Timer(1, "ns")
        self.m.reset()
        await self.cycle(rst=1)

    async def cycle(self, wr=0, rd=0, data=0, rst=0):
        d = self.dut
        d.rst.value = rst
        d.wr_en.value = wr
        d.rd_en.value = rd
        d.wr_data.value = data
        # pre-edge combinational check of head (FWFT, no latency)
        await Timer(1, "ns")
        exp_pre = self.m._outputs()
        if not exp_pre["empty"]:
            assert int(d.rd_data.value) == exp_pre["rd_data"], "rd_data pre-edge"
        await RisingEdge(d.clk)
        await Timer(1, "ns")
        exp = self.m.step({"rst": rst, "wr_en": wr, "rd_en": rd, "wr_data": data})
        self.check(exp)
        return exp

    def check(self, exp):
        d = self.dut
        assert int(d.count.value) == exp["count"], f"count {int(d.count.value)} != {exp['count']}"
        assert int(d.full.value) == exp["full"], "full"
        assert int(d.empty.value) == exp["empty"], "empty"
        assert int(d.almost_full.value) == exp["almost_full"], "almost_full"
        if not exp["empty"]:
            assert int(d.rd_data.value) == exp["rd_data"], "rd_data"

    async def fill(self, n, base=0x10):
        for i in range(n):
            await self.cycle(wr=1, data=(base + i) & 0xFF)


# req: REQ-13, REQ-02, REQ-01, REQ-03, REQ-14
@cocotb.test()
async def test_reset_values(dut):
    b = Bench(dut)
    await b.start()
    exp = b.m._outputs()
    assert exp["count"] == 0 and exp["empty"] == 1 and exp["full"] == 0 and exp["almost_full"] == 0
    for _ in range(3):
        await b.cycle()


# req: REQ-13, REQ-14, REQ-08, REQ-09
@cocotb.test()
async def test_reset_midway_clears(dut):
    b = Bench(dut)
    await b.start()
    await b.fill(7)
    # reset wins over wr_en/rd_en in the same clock
    await b.cycle(wr=1, rd=1, data=0x55, rst=1)
    assert int(dut.count.value) == 0
    assert int(dut.empty.value) == 1 and int(dut.full.value) == 0 and int(dut.almost_full.value) == 0
    # multi-clock reset with requests
    await b.cycle(wr=1, data=0x66, rst=1)
    await b.cycle(rd=1, rst=1)
    await b.cycle(wr=1, data=0xA1)  # first entry written is the head
    assert int(dut.rd_data.value) == 0xA1
    await b.cycle(wr=1, data=0xA2)
    await b.cycle(rd=1)
    assert int(dut.rd_data.value) == 0xA2


# req: REQ-04, REQ-06, REQ-08, REQ-09
@cocotb.test()
async def test_write_read_order(dut):
    b = Bench(dut)
    await b.start()
    vals = [0x11, 0xFF, 0x00, 0x5A, 0xA5, 0x01, 0x80, 0x7F]
    for v in vals:
        await b.cycle(wr=1, data=v)
        assert int(dut.rd_data.value) == vals[0]
    for v in vals:
        assert int(dut.rd_data.value) == v
        await b.cycle(rd=1)
    assert int(dut.empty.value) == 1


# req: REQ-01, REQ-03, REQ-15, REQ-04, REQ-06
@cocotb.test()
async def test_flags_each_level(dut):
    b = Bench(dut)
    await b.start()
    for i in range(DEPTH):
        await b.cycle(wr=1, data=i)
        assert int(dut.almost_full.value) == int(i + 1 >= AF)
    assert int(dut.full.value) == 1
    for i in range(DEPTH):
        await b.cycle(rd=1)
        assert int(dut.almost_full.value) == int(DEPTH - i - 1 >= AF)
    assert int(dut.empty.value) == 1


# req: REQ-05, REQ-01, REQ-15, REQ-08
@cocotb.test()
async def test_write_when_full_ignored(dut):
    b = Bench(dut)
    await b.start()
    await b.fill(DEPTH, 0x20)
    for k in range(4):
        await b.cycle(wr=1, data=0xE0 + k)
        assert int(dut.count.value) == DEPTH
    for i in range(DEPTH):
        assert int(dut.rd_data.value) == 0x20 + i
        await b.cycle(rd=1)


# req: REQ-07, REQ-02
@cocotb.test()
async def test_read_when_empty_ignored(dut):
    b = Bench(dut)
    await b.start()
    for _ in range(4):
        await b.cycle(rd=1)
        assert int(dut.count.value) == 0
    await b.cycle(wr=1, data=0x42)
    assert int(dut.rd_data.value) == 0x42


# req: REQ-10, REQ-07, REQ-04
@cocotb.test()
async def test_simul_empty(dut):
    b = Bench(dut)
    await b.start()
    await b.cycle(wr=1, rd=1, data=0x77)
    assert int(dut.count.value) == 1
    assert int(dut.rd_data.value) == 0x77
    await b.cycle(rd=1)
    assert int(dut.count.value) == 0


# req: REQ-11, REQ-08, REQ-09
@cocotb.test()
async def test_simul_middle(dut):
    b = Bench(dut)
    for n in range(1, DEPTH):
        await b.start()
        await b.fill(n, 0x30)
        for k in range(3):
            await b.cycle(wr=1, rd=1, data=0xC0 + k)
            assert int(dut.count.value) == n
        for _ in range(n):
            await b.cycle(rd=1)


# req: REQ-12, REQ-05, REQ-06
@cocotb.test()
async def test_simul_full(dut):
    b = Bench(dut)
    await b.start()
    await b.fill(DEPTH, 0x40)
    await b.cycle(wr=1, rd=1, data=0xBB)
    assert int(dut.count.value) == DEPTH - 1
    assert int(dut.full.value) == 0
    assert int(dut.rd_data.value) == 0x41
    # discarded write must not have been stored
    for _ in range(DEPTH - 1):
        await b.cycle(rd=1)
    assert int(dut.empty.value) == 1


# req: REQ-08, REQ-09, REQ-14, REQ-04, REQ-06
@cocotb.test()
async def test_wraparound(dut):
    b = Bench(dut)
    await b.start()
    for r in range(40):
        await b.cycle(wr=1, rd=1 if r > 2 else 0, data=(r * 37) & 0xFF)
    await b.cycle(rd=1)


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15
@cocotb.test()
async def test_random_traffic(dut):
    b = Bench(dut)
    await b.start()
    rng = random.Random(cocotb.RANDOM_SEED)
    phases = [(0.5, 0.5), (0.9, 0.2), (0.2, 0.9), (0.95, 0.95), (0.7, 0.7)]
    for pw, pr in phases:
        for _ in range(1500):
            rst = 1 if rng.random() < 0.005 else 0
            await b.cycle(
                wr=int(rng.random() < pw),
                rd=int(rng.random() < pr),
                data=rng.randrange(256),
                rst=rst,
            )
