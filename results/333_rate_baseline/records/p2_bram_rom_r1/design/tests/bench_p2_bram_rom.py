"""cocotb bench for p2_bram_rom_core against model.py (register port only)."""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, ReadOnly

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

ID, SCR, MADDR, ROMD, RAMD, MCTRL = 0x000, 0x008, 0x010, 0x014, 0x018, 0x01C
MARCH, PASSES, STATUS, ERRS, FIRST = 0x020, 0x024, 0x028, 0x02C, 0x030
DEPTH = 1024
M32 = 0xFFFFFFFF


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.cycles = 0

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 40, units="ns").start())
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        if hasattr(d, "rst"):
            d.rst.value = 1
            for _ in range(4):
                await RisingEdge(d.clk)
            d.rst.value = 0
        for _ in range(3):
            await RisingEdge(d.clk)

    async def idle(self, n):
        for _ in range(n):
            await RisingEdge(self.dut.clk)

    async def write(self, addr, val, model_too=True):
        d = self.dut
        d.h_we.value = 1
        d.h_addr.value = addr
        d.h_wdata.value = val
        await RisingEdge(d.clk)
        d.h_we.value = 0
        await RisingEdge(d.clk)   # one idle clock: write has taken effect
        if model_too:
            self.m.write_reg(addr, val)

    async def read_raw(self, addr):
        """h_re pulse; value sampled 2 clocks after the pulse edge, held 1 more."""
        d = self.dut
        d.h_re.value = 1
        d.h_addr.value = addr
        await RisingEdge(d.clk)
        d.h_re.value = 0
        await RisingEdge(d.clk)
        await RisingEdge(d.clk)
        await ReadOnly()
        v = int(d.h_rdata.value)
        await RisingEdge(d.clk)
        await ReadOnly()
        v2 = int(d.h_rdata.value)
        assert v == v2, f"h_rdata not held at {addr:#x}: {v:#x} then {v2:#x}"
        await RisingEdge(d.clk)  # leave ReadOnly phase
        return v

    async def read(self, addr, check=True):
        v = await self.read_raw(addr)
        if check:
            exp = self.m.read_reg(addr)
            assert v == exp, f"read {addr:#x}: rtl {v:#x} model {exp:#x}"
        return v

    async def wait_idle(self, limit=400000):
        d = self.dut
        for _ in range(8):
            if (await self.read_raw(STATUS)) & 1:
                break
        for i in range(limit):
            await RisingEdge(d.clk)
            if i % 64 == 0:
                await ReadOnly()
                b = int(d.led.value) & 1
                await RisingEdge(d.clk)
                if not b:
                    break
        else:
            raise AssertionError("march did not finish")
        for _ in range(4):
            await RisingEdge(d.clk)
        # model to completion
        m = self.m
        n = 0
        while m.read_reg(STATUS) & 1:
            m.step()
            n += 1
            assert n < 3_000_000

    async def march(self, passes, inject=0):
        await self.write(PASSES, passes)
        await self.write(MARCH, 1 | (inject << 1))
        await self.wait_idle()

    async def check_march_end(self):
        for a in (STATUS, ERRS, FIRST, MARCH, PASSES):
            await self.read(a)
        d = self.dut
        await ReadOnly()
        led = int(d.led.value)
        await RisingEdge(d.clk)
        exp = (self.m.step())["led"]
        assert led == exp, f"led {led} model {exp}"

    async def check_ram(self, expect_fn=None):
        await self.write(MCTRL, 1)
        await self.write(MADDR, 0)
        for i in range(DEPTH):
            v = await self.read_raw(RAMD)
            exp = self.m.read_reg(RAMD)
            assert v == exp, f"ram[{i}] rtl {v:#x} model {exp:#x}"
            if expect_fn is not None:
                assert v == expect_fn(i), f"ram[{i}]={v:#x}"
        await self.read(MADDR)  # wrapped to 0
        await self.write(MCTRL, 0)


async def setup(dut):
    b = Bench(dut)
    await b.start()
    return b


# req: REQ-24, REQ-26b, REQ-14b, REQ-12, REQ-12b, REQ-12c, REQ-19, REQ-20, REQ-29, REQ-03, REQ-08, REQ-11, REQ-13, REQ-09b
@cocotb.test()
async def test_reset_values(dut):
    b = await setup(dut)
    assert await b.read(ID) == 0x20920001
    for a in (SCR, MADDR, MCTRL, MARCH, STATUS, ERRS):
        assert await b.read(a) == 0, hex(a)
    assert await b.read(PASSES) == 1
    assert await b.read(FIRST) == M32
    assert int(dut.led.value) == 0
    if hasattr(dut, "sfp_tx_disable"):
        assert int(dut.sfp_tx_disable.value) == 1


# req: REQ-26, REQ-21, REQ-22, REQ-22b, REQ-19, REQ-20
@cocotb.test()
async def test_scratch_and_bus_timing(dut):
    # reading: a write is checked after one idle clock (write visible the
    # clock after h_we); read value required 2 clocks after h_re and held.
    b = await setup(dut)
    for v in (0xFFFFFFFF, 0x12345678, 0xA5A5A5A5, 0x5A5A5A5A, 0x80000000, 1, 0):
        await b.write(SCR, v)
        assert await b.read(SCR) == v
    # holding while other addresses are not read: h_rdata unchanged without h_re
    await b.write(SCR, 0xCAFEF00D)
    v = await b.read(SCR)
    for _ in range(5):
        await RisingEdge(dut.clk)
        await ReadOnly()
        assert int(dut.h_rdata.value) == v
    await RisingEdge(dut.clk)
    # all registers on 4-byte steps are 32 bit: SCRATCH full width checked above
    # two reads back to back with pulse spacing of 3 clocks
    await b.write(SCR, 0x0BADCAFE)
    assert await b.read(ID) == 0x20920001
    assert await b.read(SCR) == 0x0BADCAFE


# req: REQ-01, REQ-04, REQ-04b, REQ-05, REQ-05b, REQ-03, REQ-03b
@cocotb.test()
async def test_rom(dut):
    b = await setup(dut)
    await b.write(MCTRL, 1)
    await b.write(MADDR, 0)
    for i in range(DEPTH):
        v = await b.read_raw(ROMD)
        exp = b.m.read_reg(ROMD)
        assert v == exp, f"rom[{i}] rtl {v:#x} model {exp:#x}"
    assert await b.read(MADDR) == 0   # wrapped 1023 -> 0
    await b.write(MCTRL, 0)
    for a in (0, 1, 5, 511, 1023):
        await b.write(MADDR, a)
        assert await b.read(ROMD) == b.m.read_reg(ROMD)
        assert await b.read(MADDR) == a   # AUTOINC=0: unchanged
    # RO: writes ignored
    await b.write(MADDR, 7)
    before = await b.read(ROMD)
    await b.write(ROMD, 0xFFFFFFFF)
    assert await b.read(ROMD) == before
    # MEM_ADDR is 10 bits
    await b.write(MADDR, 0xFFFFFFFF)
    assert await b.read(MADDR) == 0x3FF
    await b.write(MADDR, 0x400)
    assert await b.read(MADDR) == 0
    await b.write(MADDR, 0x2AA)
    assert await b.read(MADDR) == 0x2AA


# req: REQ-02, REQ-06, REQ-06b, REQ-07, REQ-08, REQ-03, REQ-05b
@cocotb.test()
async def test_ram(dut):
    b = await setup(dut)
    assert await b.read(MCTRL) == 0
    await b.check_ram(lambda i: 0xC0DE0000 + i)
    # AUTOINC=0: no change on RAM access
    await b.write(MADDR, 10)
    await b.write(RAMD, 0x11111111)
    assert await b.read(MADDR) == 10
    assert await b.read(RAMD) == 0x11111111
    assert await b.read(MADDR) == 10
    # AUTOINC=1 on write and read, wrap
    await b.write(MCTRL, 1)
    assert await b.read(MCTRL) == 1
    await b.write(MADDR, 1022)
    for v in (0xA0000001, 0xA0000002, 0xA0000003):
        await b.write(RAMD, v)
    assert await b.read(MADDR) == 1
    await b.write(MADDR, 1022)
    for _ in range(3):
        await b.read(RAMD)
    assert await b.read(MADDR) == 1
    await b.write(MCTRL, 0xFE)
    assert await b.read(MCTRL) == 0
    await b.check_ram()


# req: REQ-23, REQ-23b, REQ-04, REQ-20
@cocotb.test()
async def test_unmapped_and_ro(dut):
    b = await setup(dut)
    await b.write(SCR, 0x55AA55AA)
    await b.write(MADDR, 9)
    for a in (0x00C, 0x02C + 8, 0x038, 0x03C, 0x040, 0x0FC, 0x100, 0x400, 0x800, 0xFFC):
        assert await b.read_raw(a) == 0, hex(a)
        await b.write(a, 0xFFFFFFFF, model_too=False)
    for a in (ID, STATUS, ERRS, FIRST, ROMD):
        await b.write(a, 0x12345678, model_too=False)
    for a in (ID, SCR, MADDR, ROMD, RAMD, MCTRL, MARCH, PASSES, STATUS, ERRS, FIRST):
        await b.read(a)
    await b.check_ram(lambda i: 0xC0DE0000 + i)


async def run_and_check(b, passes, inject):
    await b.march(passes, inject)
    await b.check_march_end()


# req: REQ-09, REQ-09b, REQ-12, REQ-12b, REQ-12c, REQ-13, REQ-14b, REQ-15, REQ-15b, REQ-17, REQ-11
# note: the spec's 200-pass run is scaled down to 4 passes here (200 passes = 4M cycles); the
# pass counter and error count behaviour per pass is identical.
@cocotb.test()
async def test_march_clean(dut):
    b = await setup(dut)
    await b.write(PASSES, 4)
    assert await b.read(PASSES) == 4
    await b.write(MARCH, 1)
    assert await b.read(MARCH) == 0           # START reads back 0
    st = await b.read_raw(STATUS)
    assert st & 1 == 1 and (st >> 1) & 1 == 0
    await b.wait_idle()
    await b.check_march_end()
    st = await b.read_raw(STATUS)
    assert st == 0x00040002, hex(st)
    assert await b.read_raw(ERRS) == 0
    assert await b.read_raw(FIRST) == M32
    assert int(dut.led.value) == 2
    await b.check_ram(lambda i: 0)
    await b.write(PASSES, 0xFFFF)
    assert await b.read(PASSES) == 0xFFFF


# req: REQ-10, REQ-10b, REQ-16, REQ-33, REQ-33b, REQ-33c, REQ-33d, REQ-33e, REQ-09c, REQ-13, REQ-14, REQ-17
# reading: one wrong word per pass (first read of address 5 in each pass is seen
# inverted) so MARCH_ERRS == passes; asserted as in model.py.
@cocotb.test()
async def test_march_inject_fault(dut):
    b = await setup(dut)
    await b.write(MARCH, 2)
    assert await b.read(MARCH) == 2
    await b.write(MARCH, 0)
    assert await b.read(MARCH) == 0
    await run_and_check(b, 3, 1)
    assert await b.read_raw(ERRS) == 3
    assert await b.read_raw(FIRST) == 5
    st = await b.read_raw(STATUS)
    assert st == 0x00030002, hex(st)
    assert int(dut.led.value) == 0   # DONE but errors
    await b.check_ram(lambda i: 0)   # fault never stored
    # new START clears errors, first err and passes completed
    await run_and_check(b, 1, 0)
    assert await b.read_raw(ERRS) == 0
    assert await b.read_raw(FIRST) == M32
    assert await b.read_raw(STATUS) == 0x00010002
    assert int(dut.led.value) == 2


# req: REQ-11b, REQ-11
@cocotb.test()
async def test_passes_zero(dut):
    b = await setup(dut)
    await b.write(PASSES, 0)
    assert await b.read(PASSES) == 0
    await run_and_check(b, 0, 0)
    assert await b.read_raw(PASSES) == 0
    assert (await b.read_raw(STATUS)) == 0x00010002


# req: REQ-11c, REQ-09c
@cocotb.test()
async def test_start_while_busy(dut):
    b = await setup(dut)
    await b.write(PASSES, 2)
    await b.write(MARCH, 3)         # INJECT + START
    for _ in range(200):
        if (await b.read_raw(STATUS)) >> 16 >= 1:
            break
        await b.idle(100)
    st = await b.read_raw(STATUS)
    assert st & 1 and (st >> 16) == 1, hex(st)
    errs = await b.read_raw(ERRS)
    assert errs == 1
    # START with the same INJECT bit while busy: ignored (no restart)
    await dut_write_raw(b, MARCH, 3)
    st2 = await b.read_raw(STATUS)
    assert (st2 >> 16) == 1 and (st2 & 1), hex(st2)
    assert await b.read_raw(ERRS) == 1
    await b.wait_idle()
    await b.check_march_end()
    assert await b.read_raw(STATUS) == 0x00020002
    assert await b.read_raw(ERRS) == 2


async def dut_write_raw(b, addr, val):
    await b.write(addr, val, model_too=False)


# req: REQ-34, REQ-34b
@cocotb.test()
async def test_ram_access_while_busy(dut):
    b = await setup(dut)
    await b.write(PASSES, 1)
    await b.write(MARCH, 1)
    await b.write(MADDR, 700, model_too=False)
    await b.idle(500)
    seen = 0
    for k in range(10):
        s1 = await b.read_raw(STATUS)
        await b.write(RAMD, 0xDEADBEEF + k, model_too=False)
        v = await b.read_raw(RAMD)
        s2 = await b.read_raw(STATUS)
        if (s1 & 1) and (s2 & 1):
            assert v == 0, f"RAM read while busy returned {v:#x}"
            seen += 1
        await b.idle(300)
    assert seen >= 5
    await b.wait_idle()
    b.m.write_reg(MADDR, 700)
    await b.check_march_end()
    assert await b.read_raw(ERRS) == 0   # ignored writes did not disturb the test
    await b.check_ram(lambda i: 0)


# req: REQ-01, REQ-02, REQ-03, REQ-03b, REQ-05, REQ-05b, REQ-06, REQ-06b, REQ-07, REQ-08, REQ-09, REQ-11, REQ-11b, REQ-13, REQ-14, REQ-17, REQ-21, REQ-22, REQ-23, REQ-26
@cocotb.test()
async def test_random_traffic(dut):
    b = await setup(dut)
    rnd = random.Random(cocotb.RANDOM_SEED)
    regs = [SCR, MADDR, ROMD, RAMD, MCTRL, MARCH & 0, PASSES, STATUS, ERRS, FIRST, ID]
    classes = [lambda: 0, lambda: 1, lambda: M32, lambda: rnd.getrandbits(32)]
    for _ in range(600):
        r = rnd.random()
        a = rnd.choice(regs + [0x034, 0x0F0, 0x7FC])
        if a == MARCH:
            continue
        if r < 0.5:
            await b.read(a) if a < 0x034 else await b.read_raw(a)
        else:
            v = rnd.choice(classes)()
            if a == MADDR and rnd.random() < 0.3:
                v = rnd.choice([1022, 1023, 0, 1024, 5])
            if a == PASSES:
                v = rnd.choice([0, 1, 2])
            await b.write(a, v, model_too=a < 0x034)
    # random march
    passes = rnd.choice([0, 1, 2])
    inject = rnd.getrandbits(1)
    await b.write(MCTRL, rnd.getrandbits(1))
    await b.march(passes, inject)
    await b.check_march_end()
    await b.check_ram(lambda i: 0)
