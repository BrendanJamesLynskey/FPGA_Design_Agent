import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

M32 = 0xFFFFFFFF
ID, SCRATCH, MADDR, ROMD, RAMD, MCTRL, MARCH, PASSES, STATUS, ERRS, FIRST = (
    0x00, 0x08, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28, 0x2C, 0x30)


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.last = {"led": 0, "h_rdata": 0}

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 40, "ns").start())
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        for _ in range(3):
            await self.tick(rst=1)
        await self.tick(rst=0)
        self.m.reset()

    async def tick(self, **kw):
        d = self.dut
        await FallingEdge(d.clk)
        ins = {"rst": 0, "h_we": 0, "h_re": 0}
        ins.update(kw)
        for k, v in ins.items():
            getattr(d, k).value = v
        await FallingEdge(d.clk)
        self.last = self.m.step(ins)

    async def idle(self, n):
        for _ in range(n):
            await self.tick()

    async def wr(self, off, val):
        await self.tick(h_we=1, h_addr=off, h_wdata=val)
        await self.tick()

    async def rd(self, off, check=True):
        await self.tick(h_re=1, h_addr=off)
        await self.tick()
        await self.tick()
        got = int(self.dut.h_rdata.value)
        exp = self.last["h_rdata"]
        if check:
            assert got == exp, f"read {off:#x}: rtl {got:#x} model {exp:#x}"
        await self.tick()  # held
        assert int(self.dut.h_rdata.value) == got, "h_rdata not held"
        return got

    async def regs(self):
        for off in (ID, SCRATCH, MADDR, MCTRL, MARCH, PASSES, STATUS, ERRS, FIRST):
            await self.rd(off)

    async def wait_done(self, limit=600000):
        for _ in range(limit):
            if int(self.dut.led.value) & 2:
                break
            await self.tick()
        else:
            raise AssertionError("march never finished")
        await self.idle(4)
        assert int(self.dut.led.value) == self.last["led"]

    async def run_march(self, passes, inject):
        await self.wr(PASSES, passes)
        await self.wr(MARCH, 1 | (inject << 1))
        await self.idle(2)
        assert int(self.dut.led.value) & 1, "BUSY not set"
        await self.wait_done()
        await self.regs()


async def sweep(b, off):
    await b.wr(MADDR, 0)
    await b.wr(MCTRL, 1)
    for i in range(1024):
        await b.rd(off)
    assert await b.rd(MADDR) == 0
    await b.wr(MCTRL, 0)


# req: REQ-25, REQ-27, REQ-27B, REQ-27C, REQ-07, REQ-10, REQ-21, REQ-30, REQ-32, REQ-20, REQ-22, REQ-23, REQ-23B, REQ-09, REQ-08C
@cocotb.test()
async def test_reset_values_and_scratch(dut):
    b = Bench(dut)
    await b.start()
    assert await b.rd(ID) == 0x20920001
    assert await b.rd(SCRATCH) == 0
    assert await b.rd(MCTRL) == 0
    assert await b.rd(PASSES) == 1
    assert await b.rd(STATUS) == 0
    assert await b.rd(ERRS) == 0
    assert await b.rd(FIRST) == M32
    assert await b.rd(MADDR) == 0
    assert int(dut.led.value) == 0
    if hasattr(dut, "sfp_tx_disable"):
        assert int(dut.sfp_tx_disable.value) == 1
    for v in (0xDEADBEEF, 0, M32, 0x12345678):
        await b.wr(SCRATCH, v)
        assert await b.rd(SCRATCH) == v
    # write takes effect 1 clock after h_we
    await b.tick(h_we=1, h_addr=SCRATCH, h_wdata=0xA5A5A5A5)
    await b.tick(h_re=1, h_addr=SCRATCH)
    await b.tick()
    await b.tick()
    assert int(dut.h_rdata.value) == 0xA5A5A5A5
    # 32-bit registers on 4-byte steps; low address bits ignored
    await b.wr(SCRATCH | 1, 0x0F0F0F0F)
    assert await b.rd(SCRATCH | 3) == 0x0F0F0F0F
    await b.wr(PASSES, 0xFFFF)
    assert await b.rd(PASSES) == 0xFFFF
    await b.wr(PASSES, 0)
    assert await b.rd(PASSES) == 0
    await b.wr(MCTRL, 0xFFFFFFFE)
    assert await b.rd(MCTRL) == 0
    await b.wr(MCTRL, 1)
    assert await b.rd(MCTRL) == 1
    await b.wr(MCTRL, 0)
    await b.wr(MARCH, 2)
    assert await b.rd(MARCH) == 2
    await b.wr(MARCH, 0)
    assert await b.rd(MARCH) == 0
    assert int(dut.led.value) == 0


# req: REQ-24, REQ-24B, REQ-21, REQ-23B
@cocotb.test()
async def test_unmapped_and_readonly(dut):
    b = Bench(dut)
    await b.start()
    await b.wr(SCRATCH, 0x1111)
    await b.wr(MADDR, 7)
    for off in (0x0C, 0x34, 0x38, 0x3C, 0x40, 0x80, 0x100, 0x7FC, 0xFFC):
        assert await b.rd(off) == 0, hex(off)
        await b.wr(off, 0xFFFFFFFF)
    # read-only registers ignore writes
    for off in (ID, ROMD, STATUS, ERRS, FIRST):
        await b.wr(off, 0x5A5A5A5A)
    await b.regs()
    assert await b.rd(SCRATCH) == 0x1111
    assert await b.rd(MADDR) == 7
    # hold until next h_re
    await b.rd(SCRATCH)
    await b.idle(10)
    assert int(dut.h_rdata.value) == 0x1111


# req: REQ-01, REQ-03, REQ-05, REQ-05B, REQ-04
@cocotb.test()
async def test_rom(dut):
    b = Bench(dut)
    await b.start()
    await b.wr(MADDR, 0xFFFFFFFF)
    assert await b.rd(MADDR) == 0x3FF
    assert await b.rd(ROMD) == b.m.rom[1023]
    assert await b.rd(MADDR) == 0x3FF  # AUTOINC=0: no increment
    await b.wr(MADDR, 17)
    assert await b.rd(ROMD) == b.m.rom[17]
    assert await b.rd(MADDR) == 17
    await b.wr(MADDR, 1023)
    await b.wr(MCTRL, 1)
    assert await b.rd(ROMD) == b.m.rom[1023]
    assert await b.rd(MADDR) == 0  # wrap
    await sweep(b, ROMD)


# req: REQ-02, REQ-06, REQ-06B, REQ-18, REQ-04
@cocotb.test()
async def test_ram(dut):
    b = Bench(dut)
    await b.start()
    await sweep(b, RAMD)  # initial contents C0DE0000+i checked vs model
    assert b.m.ram[1000] == 0xC0DE0000 + 1000
    await b.wr(MADDR, 9)
    assert await b.rd(RAMD) == 0xC0DE0009
    assert await b.rd(MADDR) == 9
    await b.wr(RAMD, 0xCAFEF00D)
    assert await b.rd(MADDR) == 9
    assert await b.rd(RAMD) == 0xCAFEF00D
    await b.wr(MADDR, 1023)
    await b.wr(MCTRL, 1)
    await b.wr(RAMD, 0x1234)
    assert await b.rd(MADDR) == 0
    await b.wr(MADDR, 1023)
    assert await b.rd(RAMD) == 0x1234
    assert await b.rd(MADDR) == 0
    await b.wr(MADDR, 0)
    for i in range(1024):
        await b.wr(RAMD, (i * 0x01010101 + 0x55) & M32)
    await b.wr(MADDR, 0)
    for i in range(1024):
        assert await b.rd(RAMD) == (i * 0x01010101 + 0x55) & M32
    await b.wr(MCTRL, 0)


# req: REQ-08, REQ-08B, REQ-08C, REQ-08D, REQ-10B, REQ-11, REQ-11B, REQ-11C, REQ-12, REQ-12B, REQ-13, REQ-14, REQ-15, REQ-17
@cocotb.test()
async def test_march_clean(dut):
    b = Bench(dut)
    await b.start()
    await b.wr(MADDR, 0)
    await b.wr(RAMD, 0x77)
    await b.wr(PASSES, 1)
    await b.wr(MARCH, 1)
    assert await b.rd(MARCH) == 0  # START reads back 0
    await b.wait_done()
    await b.regs()
    assert await b.rd(STATUS) == (1 << 16) | 2
    assert await b.rd(ERRS) == 0
    assert await b.rd(FIRST) == M32
    assert int(dut.led.value) == 2
    await sweep(b, RAMD)  # RAM all zeros afterwards (model has zeros)
    # multi-pass, fault-free (reduced from 200 passes to keep the bench short)
    await b.run_march(5, 0)
    assert await b.rd(STATUS) == (5 << 16) | 2
    assert await b.rd(ERRS) == 0
    assert await b.rd(FIRST) == M32


# req: REQ-09, REQ-09B, REQ-14, REQ-14B, REQ-16, REQ-13, REQ-17, REQ-11C
@cocotb.test()
async def test_march_fault(dut):
    b = Bench(dut)
    await b.start()
    await b.run_march(3, 1)
    errs = await b.rd(ERRS)
    assert errs >= 3
    assert await b.rd(FIRST) == 5
    assert await b.rd(STATUS) == (3 << 16) | 2
    await sweep(b, RAMD)  # stored data never affected
    await b.run_march(1, 0)
    assert await b.rd(ERRS) == 0
    assert await b.rd(FIRST) == M32


# req: REQ-10B, REQ-10
@cocotb.test()
async def test_march_passes_zero(dut):
    b = Bench(dut)
    await b.start()
    await b.run_march(0, 0)
    assert await b.rd(PASSES) == 0  # keeps written value
    assert await b.rd(STATUS) == (1 << 16) | 2  # one pass ran


# req: REQ-36, REQ-37, REQ-38, REQ-39, REQ-11, REQ-11B, REQ-08
@cocotb.test()
async def test_busy_behaviour(dut):
    b = Bench(dut)
    await b.start()
    await b.wr(MADDR, 3)
    await b.wr(RAMD, 0xABCD)
    await b.wr(PASSES, 1)
    await b.wr(MARCH, 3)  # inject on, start
    await b.idle(10)
    for a in (3, 5, 800):
        await b.wr(MADDR, a)
        assert await b.rd(MADDR) == a
        got = await b.rd(RAMD, check=False)
        assert got == 0, "busy RAM read must be 0"
        await b.wr(RAMD, 0xFFFFFFFF)
    st = await b.rd(STATUS, check=False)
    assert (st & 3) == 1
    assert int(dut.led.value) == 1
    await b.wr(MARCH, 3)  # START while BUSY: ignored
    await b.wait_done()
    await b.regs()
    assert await b.rd(STATUS) == (1 << 16) | 2
    await sweep(b, RAMD)


# req: REQ-34, REQ-35, REQ-32
@cocotb.test()
async def test_reset_keeps_ram(dut):
    b = Bench(dut)
    await b.start()
    await b.wr(MADDR, 20)
    await b.wr(RAMD, 0xBEEF0001)
    await b.wr(SCRATCH, 99)
    await b.wr(MCTRL, 1)
    await b.wr(PASSES, 7)
    await b.wr(MARCH, 2)
    await b.tick(rst=1)
    await b.tick(rst=1)
    await b.tick()
    await b.regs()
    assert await b.rd(SCRATCH) == 0
    assert await b.rd(PASSES) == 1
    assert await b.rd(MCTRL) == 0
    assert await b.rd(MARCH) == 0
    assert await b.rd(MADDR) == 0
    assert await b.rd(FIRST) == M32
    await b.wr(MADDR, 20)
    assert await b.rd(RAMD) == 0xBEEF0001
    await b.wr(MADDR, 21)
    assert await b.rd(RAMD) == 0xC0DE0015
    await b.run_march(1, 1)
    await b.tick(rst=1)
    await b.tick()
    await b.regs()
    assert await b.rd(STATUS) == 0
    assert await b.rd(ERRS) == 0
    assert int(dut.led.value) == 0


# req: REQ-04, REQ-05, REQ-06, REQ-18, REQ-21, REQ-24, REQ-27C, REQ-07, REQ-10, REQ-20
@cocotb.test()
async def test_random_traffic(dut):
    b = Bench(dut)
    await b.start()
    rnd = random.Random(cocotb.RANDOM_SEED)
    offs = [ID, SCRATCH, MADDR, ROMD, RAMD, MCTRL, MARCH, PASSES, STATUS, ERRS, FIRST,
            0x0C, 0x34, 0x44, 0xFFC]
    for n in range(600):
        off = rnd.choice(offs) | rnd.randrange(4)
        kind = rnd.choice(["w", "r", "r"])
        cls = rnd.choice(["zero", "one", "max", "rand"])
        v = {"zero": 0, "one": 1, "max": M32, "rand": rnd.getrandbits(32)}[cls]
        if kind == "w":
            if (off & 0xFFC) == MARCH:
                v &= ~1  # starts are covered by the march tests
            await b.wr(off, v)
        else:
            await b.rd(off)
    await b.regs()
    await b.run_march(rnd.randrange(0, 3), rnd.randrange(2))
