import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

WIDTH = 8
DEPTH = 8
AF = 6


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model(WIDTH=WIDTH, DEPTH=DEPTH, AF_LEVEL=AF)
        self.checked = 0

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 10, unit="ns").start())
        d.rst.value = 1
        d.wr_en.value = 0
        d.rd_en.value = 0
        d.wr_data.value = 0
        await RisingEdge(d.clk)
        await Timer(1, unit="ns")
        self.m.step({"rst": 1})
        await self.cycle(rst=1)
        await self.cycle()

    async def cycle(self, wr=0, rd=0, data=0, rst=0):
        d = self.dut
        d.rst.value = rst
        d.wr_en.value = wr
        d.rd_en.value = rd
        d.wr_data.value = data
        exp = self.m.step({"rst": rst, "wr_en": wr, "rd_en": rd, "wr_data": data})
        await RisingEdge(d.clk)
        await Timer(1, unit="ns")
        got = {
            "full": int(d.full.value),
            "empty": int(d.empty.value),
            "almost_full": int(d.almost_full.value),
            "count": int(d.count.value),
        }
        for k, v in got.items():
            assert v == exp[k], f"{k}: rtl {v} model {exp[k]} (wr={wr} rd={rd} rst={rst})"
        if not exp["empty"]:
            assert int(d.rd_data.value) == exp["rd_data"], \
                f"rd_data rtl {int(d.rd_data.value)} model {exp['rd_data']}"
        self.checked += 1
        return exp


# req: REQ-11
@cocotb.test()
async def test_reset_state(dut):
    e = Env(dut)
    await e.start()
    assert int(dut.count.value) == 0
    assert int(dut.empty.value) == 1
    assert int(dut.full.value) == 0
    assert int(dut.almost_full.value) == 0
    # reset in the middle of operation, one clock of rst
    for i in range(7):
        await e.cycle(wr=1, data=i + 1)
    assert int(dut.almost_full.value) == 1
    await e.cycle(rst=1, wr=1, rd=1, data=0x55)
    assert int(dut.count.value) == 0 and int(dut.empty.value) == 1
    assert int(dut.full.value) == 0 and int(dut.almost_full.value) == 0
    # no entries held: new write is the head
    await e.cycle(wr=1, data=0xA1)
    await e.cycle()
    assert int(dut.rd_data.value) == 0xA1
    # reset while full
    for i in range(10):
        await e.cycle(wr=1, data=i)
    await e.cycle(rst=1)
    assert int(dut.full.value) == 0 and int(dut.empty.value) == 1


# req: REQ-01, REQ-08, REQ-12, REQ-10, REQ-07
@cocotb.test()
async def test_fill_and_full_write_ignored(dut):
    e = Env(dut)
    await e.start()
    for i in range(DEPTH):
        await e.cycle(wr=1, data=0x10 + i)
    assert int(dut.full.value) == 1 and int(dut.count.value) == DEPTH
    # writes while full ignored, with and without rd_en low
    for i in range(4):
        await e.cycle(wr=1, data=0xF0 + i)
    assert int(dut.count.value) == DEPTH
    # no wr_en: nothing accepted
    await e.cycle(wr=0, data=0x77)
    # drain and check original contents
    for i in range(DEPTH):
        assert int(dut.rd_data.value) == 0x10 + i
        await e.cycle(rd=1)
    assert int(dut.empty.value) == 1


# req: REQ-02, REQ-13, REQ-09
@cocotb.test()
async def test_empty_read_ignored(dut):
    e = Env(dut)
    await e.start()
    for _ in range(4):
        await e.cycle(rd=1)
        assert int(dut.count.value) == 0 and int(dut.empty.value) == 1
    await e.cycle(wr=1, data=0x3C)
    assert int(dut.empty.value) == 0
    await e.cycle(rd=1)
    assert int(dut.empty.value) == 1
    for _ in range(3):
        await e.cycle(rd=1)
    assert int(dut.count.value) == 0
    await e.cycle(wr=1, data=0x42)
    assert int(dut.rd_data.value) == 0x42


# req: REQ-03, REQ-04
@cocotb.test()
async def test_order_and_fwft(dut):
    e = Env(dut)
    await e.start()
    # wrap pointers several times
    seq = 0
    pend = []
    for rnd in range(5):
        for _ in range(5):
            seq += 1
            await e.cycle(wr=1, data=seq & 0xFF)
            pend.append(seq & 0xFF)
            assert int(dut.rd_data.value) == pend[0]
        for _ in range(5):
            assert int(dut.rd_data.value) == pend[0]
            await e.cycle(rd=1)
            pend.pop(0)
    assert not pend


# req: REQ-05
@cocotb.test()
async def test_simul_empty(dut):
    e = Env(dut)
    await e.start()
    await e.cycle(wr=1, rd=1, data=0x9B)
    assert int(dut.count.value) == 1
    assert int(dut.rd_data.value) == 0x9B
    assert int(dut.empty.value) == 0
    await e.cycle(rd=1)
    await e.cycle(wr=1, rd=1, data=0x11)
    assert int(dut.count.value) == 1 and int(dut.rd_data.value) == 0x11


# req: REQ-06, REQ-03, REQ-04
@cocotb.test()
async def test_simul_middle(dut):
    e = Env(dut)
    await e.start()
    for n in range(1, DEPTH):
        # bring to level n (n < DEPTH)
        await e.cycle(rst=1)
        for i in range(n):
            await e.cycle(wr=1, data=i + 1)
        for k in range(DEPTH + 2):
            await e.cycle(wr=1, rd=1, data=0x80 + k)
            assert int(dut.count.value) == n


# req: REQ-07, REQ-12
@cocotb.test()
async def test_simul_full(dut):
    e = Env(dut)
    await e.start()
    for i in range(DEPTH):
        await e.cycle(wr=1, data=i + 1)
    await e.cycle(wr=1, rd=1, data=0xEE)
    assert int(dut.count.value) == DEPTH - 1
    assert int(dut.full.value) == 0
    assert int(dut.rd_data.value) == 2
    for i in range(DEPTH - 1):
        assert int(dut.rd_data.value) == i + 2
        await e.cycle(rd=1)
    assert int(dut.empty.value) == 1


# req: REQ-10, REQ-08, REQ-09
@cocotb.test()
async def test_flags_each_level(dut):
    e = Env(dut)
    await e.start()
    for i in range(DEPTH):
        await e.cycle(wr=1, data=i)
        assert int(dut.almost_full.value) == int(i + 1 >= AF)
        assert int(dut.full.value) == int(i + 1 == DEPTH)
    for i in range(DEPTH):
        await e.cycle(rd=1)
        n = DEPTH - 1 - i
        assert int(dut.almost_full.value) == int(n >= AF)
        assert int(dut.empty.value) == int(n == 0)
    # crossing threshold with simultaneous ops staying at AF-1 / AF
    for i in range(AF - 1):
        await e.cycle(wr=1, data=i)
    for _ in range(4):
        await e.cycle(wr=1, rd=1, data=1)
        assert int(dut.almost_full.value) == 0
    await e.cycle(wr=1, data=2)
    assert int(dut.almost_full.value) == 1
    for _ in range(4):
        await e.cycle(wr=1, rd=1, data=1)
        assert int(dut.almost_full.value) == 1


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13
@cocotb.test()
async def test_random_traffic(dut):
    e = Env(dut)
    await e.start()
    rng = random.Random(0xF1F0)
    for phase in range(8):
        pw = rng.choice([0.2, 0.5, 0.8, 0.95])
        pr = rng.choice([0.2, 0.5, 0.8, 0.95])
        for _ in range(600):
            rst = int(rng.random() < 0.004)
            await e.cycle(wr=int(rng.random() < pw), rd=int(rng.random() < pr),
                          data=rng.randrange(256), rst=rst)
