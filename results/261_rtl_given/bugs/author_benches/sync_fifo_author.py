"""Author's bench for sync_fifo (held out of every run). REQ ids = clause numbers of spec.md."""
import random
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

DEPTH, AF = 8, 6


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.wr_en.value = 0
    dut.rd_en.value = 0
    dut.wr_data.value = 0
    dut.rst.value = 1
    for _ in range(3):
        await RisingEdge(dut.clk)
    await Timer(1, unit="ns")
    check_reset(dut)
    dut.rst.value = 0


def check_reset(dut):
    assert int(dut.count.value) == 0 and int(dut.empty.value) == 1 and int(dut.full.value) == 0 and int(dut.almost_full.value) == 0


async def cyc(dut, wr=None, rd=False):
    dut.wr_en.value = 1 if wr is not None else 0
    dut.wr_data.value = wr if wr is not None else 0
    dut.rd_en.value = 1 if rd else 0
    await RisingEdge(dut.clk)
    await Timer(1, unit="ns")
    dut.wr_en.value = 0
    dut.rd_en.value = 0


class Ref:
    def __init__(self, af=AF):
        self.q, self.af = [], af

    def step(self, wr, rd):
        full, empty = len(self.q) == DEPTH, not self.q
        dw, dr = wr is not None and not full, rd and not empty
        if dr:
            self.q.pop(0)
        if dw:
            self.q.append(wr)   # the popped head is gone, the write goes behind the rest (ordering is unaffected by the order of these two steps)

    def check(self, dut):
        n = len(self.q)
        assert int(dut.count.value) == n, ("count", int(dut.count.value), n)
        assert int(dut.empty.value) == (n == 0) and int(dut.full.value) == (n == DEPTH)
        assert int(dut.almost_full.value) == (n >= self.af), ("af", n)
        if n:
            assert int(dut.rd_data.value) == self.q[0], ("head", int(dut.rd_data.value), self.q[0])


@cocotb.test()
async def t_reset(dut):
    await setup(dut)
    for i in range(3):
        await cyc(dut, i + 1)
    dut.rst.value = 1
    await cyc(dut)
    check_reset(dut)
    dut.rst.value = 0
    await cyc(dut)
    check_reset(dut)


@cocotb.test()
async def t_fill_drain_af(dut):
    await setup(dut)
    r = Ref()
    for i in range(DEPTH + 2):
        await cyc(dut, 0x10 + i)
        r.step(0x10 + i, False)
        r.check(dut)
    for _ in range(DEPTH + 2):
        await cyc(dut, None, True)
        r.step(None, True)
        r.check(dut)


@cocotb.test()
async def t_simul_mid(dut):
    await setup(dut)
    r = Ref()
    for i in range(3):
        await cyc(dut, i)
        r.step(i, False)
    for i in range(6):
        await cyc(dut, 0x40 + i, True)
        r.step(0x40 + i, True)
        r.check(dut)


@cocotb.test()
async def t_simul_full(dut):
    await setup(dut)
    r = Ref()
    for i in range(DEPTH):
        await cyc(dut, 0x20 + i)
        r.step(0x20 + i, False)
    r.check(dut)
    await cyc(dut, 0xEE, True)
    r.step(0xEE, True)
    r.check(dut)
    assert int(dut.count.value) == DEPTH - 1
    while r.q:
        await cyc(dut, None, True)
        r.step(None, True)
        r.check(dut)


@cocotb.test()
async def t_simul_empty(dut):
    await setup(dut)
    r = Ref()
    await cyc(dut, 0x99, True)
    r.step(0x99, True)
    r.check(dut)
    assert int(dut.count.value) == 1
    await cyc(dut, 0x98)
    r.step(0x98, False)
    r.check(dut)


@cocotb.test()
async def t_write_when_full_and_read_when_empty(dut):
    await setup(dut)
    r = Ref()
    await cyc(dut, None, True)
    r.check(dut)
    for i in range(DEPTH):
        await cyc(dut, i)
        r.step(i, False)
    await cyc(dut, 0xAB)
    r.step(0xAB, False)
    r.check(dut)


@cocotb.test()
async def t_random(dut):
    await setup(dut)
    r = Ref()
    rnd = random.Random(7)
    for _ in range(600):
        wr = rnd.randrange(256) if rnd.random() < 0.55 else None
        rd = rnd.random() < 0.5
        await cyc(dut, wr, rd)
        r.step(wr, rd)
        r.check(dut)
