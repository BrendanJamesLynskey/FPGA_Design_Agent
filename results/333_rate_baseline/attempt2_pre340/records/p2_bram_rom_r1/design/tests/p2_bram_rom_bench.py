"""cocotb bench for p2_bram_rom_core against model.py (register port driven directly)."""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))
import model  # noqa: E402
from model import Model  # noqa: E402

ID, BUILD, SCRATCH = 0x00, 0x04, 0x08
MEM_ADDR, ROM_DATA, RAM_DATA, MEM_CTRL = 0x10, 0x14, 0x18, 0x1C
MARCH_CTRL, PASSES, STATUS, ERRS, FIRST = 0x20, 0x24, 0x28, 0x2C, 0x30
ALL1 = 0xFFFFFFFF
STATE = {"m": None}


def rom_words():
    out = []
    for l in (DESIGN_DIR / "data" / "rom_init.hex").read_text().split():
        out.append(int(l, 16))
    return out


async def tick(dut):
    await RisingEdge(dut.clk)
    await Timer(1, "ns")


def start_clock(dut):
    try:
        clk = Clock(dut.clk, 40, unit="ns")
    except TypeError:
        clk = Clock(dut.clk, 40, units="ns")
    cocotb.start_soon(clk.start())


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = STATE["m"]
        self.last = {}
        self.n = 0

    async def cycle(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        await tick(d)
        self.n += 1
        self.last = self.m.step({"h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata})
        return self.last

    async def idle(self, n=1):
        for _ in range(n):
            await self.cycle()

    async def write(self, addr, val, gap=2):
        await self.cycle(we=1, addr=addr, wdata=val)
        await self.idle(gap)

    async def read(self, addr, check=True, gap=1):
        await self.cycle(re=1, addr=addr)
        await self.idle(2)
        got = int(self.dut.h_rdata.value)
        if check and addr != BUILD:
            exp = self.last["h_rdata"]
            assert got == exp, f"read 0x{addr:x}: rtl 0x{got:x} model 0x{exp:x}"
        await self.idle(gap)
        return got

    async def expect(self, addr, val):
        got = await self.read(addr)
        assert got == val, f"reg 0x{addr:x}: got 0x{got:x} expected 0x{val:x}"

    def check_led(self):
        got = int(self.dut.led.value)
        assert got == self.last["led"], f"led rtl {got} model {self.last['led']}"
        return got

    async def check_all(self):
        for a in (ID, SCRATCH, MEM_ADDR, MEM_CTRL, MARCH_CTRL, PASSES, STATUS, ERRS, FIRST):
            await self.read(a)


async def setup(dut, do_reset=False):
    dut.rst.value = 1 if do_reset else 0
    dut.h_we.value = 0
    dut.h_re.value = 0
    dut.h_addr.value = 0
    dut.h_wdata.value = 0
    start_clock(dut)
    if do_reset or STATE["m"] is None:
        STATE["m"] = Model()
        b = Bench(dut)
        dut.rst.value = 1
        for _ in range(4):
            await tick(dut)
        dut.rst.value = 0
        STATE["m"].reset()
        b.m = STATE["m"]
        await b.idle(3)
        return b
    b = Bench(dut)
    await tick(dut)
    return b


# ---------------------------------------------------------------- directed tests
# req: REQ-46, REQ-33, REQ-30, REQ-31, REQ-24, REQ-23, REQ-35, REQ-37, REQ-47, REQ-48
@cocotb.test()
async def test_reset_values(dut):
    b = await setup(dut, do_reset=True)
    await b.expect(ID, 0x20920001)
    await b.read(BUILD)  # value comes from USR_ACCESSE2: hardware-checked
    await b.expect(SCRATCH, 0)
    await b.expect(MEM_ADDR, 0)
    await b.expect(MEM_CTRL, 0)
    await b.expect(MARCH_CTRL, 0)
    await b.expect(PASSES, 1)
    await b.expect(STATUS, 0)
    await b.expect(ERRS, 0)
    await b.expect(FIRST, ALL1)
    assert int(dut.led.value) == 0


# req: REQ-01, REQ-04, REQ-54, REQ-06, REQ-09
@cocotb.test()
async def test_rom_contents(dut):
    b = await setup(dut)
    rom = rom_words()
    assert len(rom) >= 1024
    await b.write(MEM_CTRL, 1)
    await b.write(MEM_ADDR, 0)
    first = await b.read(ROM_DATA)
    assert first == rom[0]  # data before the increment
    await b.expect(MEM_ADDR, 1)
    await b.write(MEM_ADDR, 0)
    for i in range(1024):
        got = await b.read(ROM_DATA, gap=0)
        assert got == rom[i], f"ROM[{i}] 0x{got:x} != 0x{rom[i]:x}"
    await b.expect(MEM_ADDR, 0)  # wrapped modulo 1024
    # AUTOINC clear: address unchanged
    await b.write(MEM_CTRL, 0)
    await b.write(MEM_ADDR, 300)
    for _ in range(3):
        assert await b.read(ROM_DATA) == rom[300]
    await b.expect(MEM_ADDR, 300)


# req: REQ-02, REQ-05
@cocotb.test()
async def test_ram_init(dut):
    b = await setup(dut)
    await b.write(MEM_CTRL, 1)
    await b.write(MEM_ADDR, 0)
    for i in range(1024):
        got = await b.read(RAM_DATA, gap=0)
        assert got == 0xC0DE0000 + i, f"RAM[{i}] = 0x{got:x}"
    await b.expect(MEM_ADDR, 0)
    await b.write(MEM_CTRL, 0)


# req: REQ-03, REQ-38, REQ-05, REQ-06, REQ-07, REQ-08
@cocotb.test()
async def test_ram_rw_autoinc(dut):
    b = await setup(dut)
    rng = random.Random(7)
    vals = [rng.getrandbits(32) for _ in range(8)]
    await b.write(MEM_CTRL, 1)
    await b.write(MEM_ADDR, 100)
    for v in vals:
        await b.write(RAM_DATA, v)
    await b.expect(MEM_ADDR, 108)
    await b.write(MEM_ADDR, 100)
    for v in vals:
        assert await b.read(RAM_DATA) == v
    await b.expect(MEM_ADDR, 108)
    # AUTOINC clear
    await b.write(MEM_CTRL, 0)
    await b.write(MEM_ADDR, 50)
    await b.write(RAM_DATA, 0x11112222)
    await b.write(RAM_DATA, 0x33334444)
    await b.expect(MEM_ADDR, 50)
    assert await b.read(RAM_DATA) == 0x33334444
    await b.expect(MEM_ADDR, 50)
    await b.write(MEM_ADDR, 51)
    assert await b.read(RAM_DATA) == 0xC0DE0033  # neighbour untouched
    # wrap at 1023 with AUTOINC
    await b.write(MEM_CTRL, 1)
    await b.write(MEM_ADDR, 1023)
    await b.write(RAM_DATA, 0xCAFEF00D)
    await b.expect(MEM_ADDR, 0)
    await b.write(MEM_ADDR, 1023)
    assert await b.read(RAM_DATA) == 0xCAFEF00D
    await b.expect(MEM_ADDR, 0)
    await b.write(MEM_CTRL, 0)


# req: REQ-07, REQ-08, REQ-12, REQ-13, REQ-53, REQ-11, REQ-25, REQ-32
@cocotb.test()
async def test_register_fields(dut):
    b = await setup(dut)
    await b.write(MEM_ADDR, 0x3FF)
    await b.expect(MEM_ADDR, 0x3FF)
    await b.write(MEM_ADDR, ALL1)
    await b.expect(MEM_ADDR, 0x3FF)  # 10-bit register
    await b.write(MEM_ADDR, 0x400)
    await b.expect(MEM_ADDR, 0)
    await b.write(MEM_ADDR, 0x2A5)
    await b.expect(MEM_ADDR, 0x2A5)
    await b.write(MEM_ADDR, 0)
    await b.write(MEM_CTRL, 1)
    await b.expect(MEM_CTRL, 1)
    await b.write(MEM_CTRL, 0)
    await b.expect(MEM_CTRL, 0)
    for v in (0x12345678, ALL1, 0, 0x80000001):
        await b.write(SCRATCH, v)
        await b.expect(SCRATCH, v)
    await b.write(MARCH_CTRL, 2)
    await b.expect(MARCH_CTRL, 2)
    await b.write(MARCH_CTRL, 0)
    await b.expect(MARCH_CTRL, 0)
    for v in (0, 1, 2, 0x8000, 0xFFFF, 0x1234, 1):
        await b.write(PASSES, v)
        await b.expect(PASSES, v)
    await b.expect(STATUS, 0)
    await b.expect(ERRS, 0)
    await b.expect(FIRST, ALL1)
    await b.write(SCRATCH, 0)


# req: REQ-09, REQ-39, REQ-28, REQ-29, REQ-25, REQ-30
@cocotb.test()
async def test_ro_and_unmapped(dut):
    b = await setup(dut)
    await b.write(SCRATCH, 0x5A5A5A5A)
    await b.write(MEM_ADDR, 9)
    await b.write(MEM_CTRL, 0)
    rom9 = await b.read(ROM_DATA)
    ram9 = await b.read(RAM_DATA)
    # writes to ROM_DATA and ID change no register (RO status regs: assumption, not asserted)
    await b.write(ROM_DATA, 0xDEADBEEF)
    await b.write(ID, 0xDEADBEEF)
    assert await b.read(ROM_DATA) == rom9
    assert await b.read(RAM_DATA) == ram9
    await b.expect(ID, 0x20920001)
    await b.expect(SCRATCH, 0x5A5A5A5A)
    await b.expect(MEM_ADDR, 9)
    await b.expect(MEM_CTRL, 0)
    await b.expect(MARCH_CTRL, 0)
    # unmapped: read 0, writes ignored
    unm = [0x00C, 0x034, 0x038, 0x03C, 0x040, 0x0FC, 0x100, 0x400, 0x800, 0xFFC]
    for a in unm:
        await b.expect(a, 0)
    for a in unm:
        await b.write(a, 0xA5A5A5A5)
    for a in unm:
        await b.expect(a, 0)
    await b.expect(SCRATCH, 0x5A5A5A5A)
    await b.expect(MEM_ADDR, 9)
    await b.expect(MEM_CTRL, 0)
    await b.expect(MARCH_CTRL, 0)
    await b.expect(PASSES, 1)
    assert await b.read(RAM_DATA) == ram9
    await b.write(SCRATCH, 0)


# req: REQ-26, REQ-27, REQ-45, REQ-24
@cocotb.test()
async def test_bus_timing(dut):
    b = await setup(dut)
    # write takes effect one clock after h_we: a read issued after one idle clock sees it
    await b.cycle(we=1, addr=SCRATCH, wdata=0xA1B2C3D4)
    await b.cycle()
    await b.cycle(re=1, addr=SCRATCH)
    await b.cycle()
    await b.cycle()
    assert int(dut.h_rdata.value) == 0xA1B2C3D4  # shown within 2 clocks after h_re
    # held until the next h_re, also while registers change
    await b.cycle(we=1, addr=SCRATCH, wdata=0x01020304)
    for _ in range(8):
        await b.cycle()
        assert int(dut.h_rdata.value) == 0xA1B2C3D4, "h_rdata must hold until next h_re"
    await b.cycle(we=1, addr=MEM_ADDR, wdata=77)
    for _ in range(4):
        await b.cycle()
        assert int(dut.h_rdata.value) == 0xA1B2C3D4
    await b.cycle(re=1, addr=SCRATCH)
    await b.idle(2)
    assert int(dut.h_rdata.value) == 0x01020304
    await b.idle(5)
    assert int(dut.h_rdata.value) == 0x01020304
    # back to back reads of different registers, every one valid after 2 clocks
    for a, exp in ((ID, 0x20920001), (SCRATCH, 0x01020304), (MEM_ADDR, 77)):
        await b.cycle(re=1, addr=a)
        await b.idle(2)
        assert int(dut.h_rdata.value) == exp
    await b.write(MEM_ADDR, 0)
    await b.write(SCRATCH, 0)


async def run_march(b, passes_reg, inject, expect_passes, zero_check=16):
    await b.write(PASSES, passes_reg)
    await b.expect(PASSES, passes_reg)
    await b.write(MARCH_CTRL, (inject << 1) | 1, gap=3)
    st = await b.read(STATUS)
    assert st & 3 == 1 and (st >> 16) == 0, f"status after start 0x{st:x}"
    await b.expect(ERRS, 0)
    await b.expect(FIRST, ALL1)
    await b.expect(MARCH_CTRL, inject << 1)  # START reads 0
    assert b.check_led() == 1
    start = b.n
    limit = expect_passes * 16000 + 4000
    last_pd, last_errs = 0, 0
    while True:
        await b.idle(60)
        sa = await b.read(STATUS, check=False, gap=0)
        er = await b.read(ERRS, check=False, gap=0)
        fe = await b.read(FIRST, check=False, gap=0)
        sb = await b.read(STATUS, check=False, gap=0)
        pda, pdb = sa >> 16, sb >> 16
        assert pda <= pdb <= expect_passes and pda >= last_pd
        assert not ((sa & 1) and (sa & 2)) and not ((sb & 1) and (sb & 2))
        assert er >= last_errs
        if inject:
            assert pda <= er <= pdb + 1 and er <= expect_passes
            assert fe in (ALL1, 5)
            if pda >= 1:
                assert fe == 5
        else:
            assert er == 0 and fe == ALL1
        last_pd, last_errs = pdb, er
        if not (sb & 1):
            break
        assert b.n - start < limit, "march did not finish"
    # let the (approximate) model finish too
    k = 0
    while b.m.busy:
        await b.idle(50)
        k += 1
        assert k < 2000
    await b.idle(3)
    st = await b.read(STATUS)
    assert st == ((expect_passes << 16) | 2), f"final status 0x{st:x}"
    await b.expect(ERRS, expect_passes if inject else 0)
    await b.expect(FIRST, 5 if inject else ALL1)
    assert b.check_led() == 2
    await b.check_all()
    # RAM holds zeros
    await b.write(MEM_CTRL, 1)
    await b.write(MEM_ADDR, 0)
    n = 1024 if zero_check is None else zero_check
    for i in range(n):
        assert await b.read(RAM_DATA, gap=0) == 0, f"RAM[{i}] not 0"
    if zero_check is not None:
        await b.write(MEM_ADDR, 1023)
        assert await b.read(RAM_DATA) == 0
    await b.write(MEM_CTRL, 0)
    await b.write(MEM_ADDR, 0)


# req: REQ-10, REQ-14, REQ-42, REQ-15, REQ-16, REQ-17, REQ-18, REQ-19, REQ-20, REQ-22, REQ-40, REQ-41, REQ-11, REQ-12
@cocotb.test()
async def test_march_clean(dut):
    # the spec's 200-pass run is ~2M clocks: too long for the bench; 4 passes stand in for it
    b = await setup(dut)
    await run_march(b, 4, 0, 4, zero_check=None)


# req: REQ-21, REQ-43, REQ-44, REQ-18, REQ-19, REQ-17, REQ-22, REQ-12
@cocotb.test()
async def test_march_fault(dut):
    b = await setup(dut)
    await run_march(b, 3, 1, 3, zero_check=None)


# req: REQ-52, REQ-53, REQ-13
@cocotb.test()
async def test_march_passes_zero(dut):
    b = await setup(dut)
    await run_march(b, 0, 0, 1)  # 0 runs 1 pass; register keeps 0
    await b.expect(PASSES, 0)
    await b.write(PASSES, 1)


# req: REQ-40, REQ-41, REQ-16, REQ-10, REQ-15
@cocotb.test()
async def test_march_restart(dut):
    b = await setup(dut)
    await run_march(b, 1, 1, 1)
    st = await b.read(STATUS)
    assert st == (1 << 16) | 2
    await b.expect(ERRS, 1)
    await b.expect(FIRST, 5)
    # restart clean: run_march checks errs 0, first 0xFFFFFFFF, done 0, passes 0 right after START
    await run_march(b, 1, 0, 1)


# req: REQ-49, REQ-50, REQ-51, REQ-18, REQ-15
@cocotb.test()
async def test_march_busy_access(dut):
    b = await setup(dut)
    await b.write(MEM_CTRL, 0)
    await b.write(PASSES, 1)
    await b.write(MEM_ADDR, 7)
    await b.write(MARCH_CTRL, 1, gap=3)
    pats = [0xA5A5A5A5, 0x0F0F0F0F, 0x12345678, 0xFFFFFFFE]
    addrs = [0x2A5, 0x011, 0x3F0, 0x155]
    waits = [0, 2500, 2500, 2500]
    for w, pat, ad in zip(waits, pats, addrs):
        if w:
            await b.idle(w)
        st = await b.read(STATUS, check=False)
        if not (st & 1 and b.m.busy):
            break
        # MEM_ADDR can still be written while BUSY
        await b.write(MEM_ADDR, ad)
        got = await b.read(MEM_ADDR, check=False)
        assert got == ad, "MEM_ADDR write ignored while BUSY"
        # RAM write ignored, RAM read returns 0
        await b.write(RAM_DATA, pat)
        got = await b.read(RAM_DATA, check=False)
        assert got == 0, f"RAM_DATA read while BUSY returned 0x{got:x}"
        got = await b.read(RAM_DATA, check=False)
        assert got == 0
        got = await b.read(MEM_ADDR, check=False)
        assert got == ad  # AUTOINC clear: unchanged
        if w == 0:
            assert st & 1
    k = 0
    while True:
        await b.idle(100)
        st = await b.read(STATUS, check=False)
        if not st & 1:
            break
        k += 1
        assert k < 400
    while b.m.busy:
        await b.idle(50)
    await b.idle(3)
    await b.expect(STATUS, (1 << 16) | 2)
    await b.expect(ERRS, 0)  # ignored writes did not disturb the test
    await b.expect(FIRST, ALL1)
    await b.write(MEM_ADDR, 0x2A5)
    await b.expect(MEM_ADDR, 0x2A5)
    assert await b.read(RAM_DATA) == 0
    await b.write(MEM_ADDR, 0x011)
    assert await b.read(RAM_DATA) == 0
    await b.write(MEM_ADDR, 0)


# req: REQ-36, REQ-34
@cocotb.test()
async def test_sfp_led_pins(dut):
    b = await setup(dut)
    for _ in range(50):
        await b.idle(1)
        if hasattr(dut, "sfp_tx_disable"):
            assert int(dut.sfp_tx_disable.value) == 1
    assert int(dut.led.value) == b.last["led"]


# req: REQ-03, REQ-38, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-12, REQ-13, REQ-25, REQ-26, REQ-27, REQ-28, REQ-29, REQ-32, REQ-39, REQ-45, REQ-53, REQ-54
@cocotb.test()
async def test_random_traffic(dut):
    b = await setup(dut)
    try:
        seed = int(cocotb.RANDOM_SEED)
    except Exception:
        seed = 1
    rng = random.Random(seed)

    def val():
        c = rng.choice(["zero", "one", "max", "rand", "rand"])
        return {"zero": 0, "one": 1, "max": ALL1}.get(c) if c != "rand" else rng.getrandbits(32)

    unm = [0x00C, 0x034, 0x038, 0x03C, 0x040, 0x100, 0x7FC, 0xFFC]
    for _ in range(1500):
        op = rng.randrange(14)
        if op == 0:
            await b.write(SCRATCH, val())
        elif op == 1:
            await b.write(MEM_ADDR, rng.choice([rng.randrange(1024), 1023, 0, val()]))
        elif op == 2:
            await b.write(MEM_CTRL, rng.choice([0, 1]))
        elif op == 3:
            await b.write(RAM_DATA, val())
        elif op == 4:
            await b.write(PASSES, rng.getrandbits(16))
        elif op == 5:
            await b.write(MARCH_CTRL, rng.choice([0, 2]))
        elif op == 6:
            await b.write(rng.choice(unm + [ROM_DATA, ID]), val())
        elif op in (7, 8):
            await b.read(RAM_DATA)
        elif op == 9:
            await b.read(ROM_DATA)
        elif op == 10:
            await b.read(rng.choice(unm))
        else:
            await b.read(rng.choice([ID, SCRATCH, MEM_ADDR, MEM_CTRL, MARCH_CTRL, PASSES,
                                     STATUS, ERRS, FIRST]))
    await b.write(MEM_CTRL, 0)
    await b.write(MARCH_CTRL, 0)
    await b.check_all()
