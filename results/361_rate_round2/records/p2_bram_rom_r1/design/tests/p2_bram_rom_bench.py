"""cocotb bench for p2_bram_rom_core: register port driven directly (h_* pins),
every result compared with model.py (the blind reference model).

One simulation, one persistent model: RTL and model run in lockstep through all
tests (the RTL is only reset by reprogramming, so the model is not reset between
tests either). Tests therefore run in definition order, the power-up test first.

Readings named here (not settled by the customer):
 * RAM_DATA access while BUSY: with AUTOINC 0 only (whether a blocked access
   increments MEM_ADDR is not specified; the bench does not assert it).
 * ROM_DATA access while BUSY is unaffected (spec assumption).
 * DONE stays 1 after the run until the next START (spec assumption).
 * The 200-pass run of REQ-30 is shortened to LONG_PASSES passes in simulation
   (200 passes = 4.1 M clocks, over the bench budget); the error count must stay 0.
"""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
import model as model_mod  # noqa: E402
from model import Model  # noqa: E402

M32 = 0xFFFFFFFF
PASS_CYC = 20480  # 2 backgrounds x 10 accesses x 1024 words
LONG_PASSES = 4

MODEL = Model()
ROM = []
with open(DESIGN / "data" / "rom_init.hex") as _f:
    for _l in _f:
        _s = _l.split("//")[0].strip()
        if _s:
            ROM.append(int(_s, 16) & M32)
ROM += [0] * (1024 - len(ROM))

ID_ = 0x00
BUILD = 0x04
SCRATCH = 0x08
MEM_ADDR = 0x10
ROM_DATA = 0x14
RAM_DATA = 0x18
MEM_CTRL = 0x1C
MARCH_CTRL = 0x20
MARCH_PASSES = 0x24
MARCH_STATUS = 0x28
MARCH_ERRS = 0x2C
MARCH_FIRST = 0x30

_state = {"dut": None, "rst_done": False}


def _d():
    return _state["dut"]


def _has(name):
    try:
        getattr(_d(), name)
        return True
    except AttributeError:
        return False


async def init(dut):
    _state["dut"] = dut
    cocotb.start_soon(Clock(dut.clk, 40, "ns").start())
    dut.h_we.value = 0
    dut.h_re.value = 0
    dut.h_addr.value = 0
    dut.h_wdata.value = 0
    if not _state["rst_done"]:
        if _has("rst"):
            dut.rst.value = 1
            await ClockCycles(dut.clk, 4)
            dut.rst.value = 0
        await ClockCycles(dut.clk, 3)
        _state["rst_done"] = True
    else:
        await ClockCycles(dut.clk, 2)


async def tick(we=0, re=0, addr=0, wdata=0):
    dut = _d()
    dut.h_we.value = we
    dut.h_re.value = re
    dut.h_addr.value = addr
    dut.h_wdata.value = wdata
    await RisingEdge(dut.clk)
    out = MODEL.step({"h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata})
    if _has("sfp_tx_disable"):
        assert int(dut.sfp_tx_disable.value) == 1, "sfp_tx_disable must be 1"
    return out


async def idle(n=1):
    for _ in range(n):
        await tick()


async def wr(off, val):
    await tick(we=1, addr=off, wdata=val & M32)
    await tick()


async def rd(off, check=True, explicit=None):
    """h_re pulse; value read 3 clocks later (shown within 2 clocks, held)."""
    out = await tick(re=1, addr=off)
    exp = out["h_rdata"]
    await idle(3)
    got = int(_d().h_rdata.value)
    if check:
        assert got == exp, f"read {off:#x}: rtl {got:#x} model {exp:#x}"
    if explicit is not None:
        assert got == explicit, f"read {off:#x}: rtl {got:#x} expected {explicit:#x}"
    return got


def led_check(status):
    if _has("led"):
        assert int(_d().led.value) & 3 == status & 3, \
            f"led {int(_d().led.value):#x} vs status {status:#x}"


async def check_regs():
    for off in (ID_, SCRATCH, 0x0C, MEM_ADDR, ROM_DATA, RAM_DATA, MEM_CTRL,
                MARCH_CTRL, MARCH_PASSES, MARCH_STATUS, MARCH_ERRS, MARCH_FIRST,
                0x3C, 0x40):
        if off == RAM_DATA and MODEL.busy:
            continue
        await rd(off)


def ff_model():
    n = 0
    while MODEL.busy:
        MODEL.step({})
        n += 1
        assert n < 300 * PASS_CYC * 70


async def wait_done(interval, limit):
    waited = 0
    last = 0
    while True:
        await ClockCycles(_d().clk, interval)
        waited += interval
        s = await rd(MARCH_STATUS, check=False)
        comp = s >> 16
        assert comp >= last, "passes completed went backwards"
        last = comp
        if s & 2:
            assert not s & 1, "BUSY and DONE together"
            break
        assert waited < limit, "march did not finish"
    ff_model()
    return s


async def start(passes, inject):
    await wr(MARCH_PASSES, passes)
    await wr(MARCH_CTRL, 2 if inject else 0)
    await wr(MARCH_CTRL, 1 | (2 if inject else 0))


async def read_all_ram_expect(fn):
    await wr(MEM_ADDR, 0)
    await wr(MEM_CTRL, 1)
    for i in range(1024):
        await rd(RAM_DATA, explicit=fn(i))
    await rd(MEM_ADDR, explicit=0)
    await wr(MEM_CTRL, 0)


# req: REQ-04, REQ-22, REQ-54, REQ-62, REQ-51, REQ-34, REQ-05, REQ-12, REQ-44, REQ-55, REQ-57, REQ-59, REQ-60, REQ-43, REQ-56, REQ-58, REQ-03
@cocotb.test()
async def test_01_reset_state(dut):
    # structural: simulation only elaborates the core (analysis proves the top/clock/GT claims)
    await init(dut)
    await rd(ID_, explicit=0x20920001)
    await rd(SCRATCH, explicit=0)
    await rd(MEM_ADDR, explicit=0)
    await rd(MEM_CTRL, explicit=0)
    await rd(MARCH_CTRL, explicit=0)
    await rd(MARCH_PASSES, explicit=1)
    await rd(MARCH_STATUS, explicit=0)
    await rd(MARCH_ERRS, explicit=0)
    await rd(MARCH_FIRST, explicit=M32)
    await rd(ROM_DATA, explicit=ROM[0])
    await rd(RAM_DATA, explicit=0xC0DE0000)
    led_check(0)
    # RAM initial contents straight after configuration, before any write
    await read_all_ram_expect(lambda i: (0xC0DE0000 + i) & M32)
    await rd(MEM_CTRL, explicit=0)
    await check_regs()


# req: REQ-01, REQ-02, REQ-06, REQ-07, REQ-08
@cocotb.test()
async def test_02_rom_access(dut):
    await init(dut)
    await wr(MEM_ADDR, 0)
    await wr(MEM_CTRL, 1)
    await rd(MEM_CTRL, explicit=1)
    for i in range(1024):
        await rd(ROM_DATA, explicit=ROM[i])
        if i in (0, 1, 511, 1022):
            await rd(MEM_ADDR, explicit=i + 1)
    # 1024 reads with AUTOINC: wrap 1023 -> 0
    await rd(MEM_ADDR, explicit=0)
    await wr(MEM_ADDR, 1023)
    await rd(ROM_DATA, explicit=ROM[1023])
    await rd(MEM_ADDR, explicit=0)
    await rd(ROM_DATA, explicit=ROM[0])
    await rd(MEM_ADDR, explicit=1)
    # AUTOINC 0: address unchanged
    await wr(MEM_CTRL, 0)
    for a in (0, 1, 5, 512, 1023):
        await wr(MEM_ADDR, a)
        await rd(ROM_DATA, explicit=ROM[a])
        await rd(ROM_DATA, explicit=ROM[a])
        await rd(MEM_ADDR, explicit=a)
    # ROM is never written
    await wr(MEM_ADDR, 3)
    await wr(ROM_DATA, 0xFFFFFFFF)
    await rd(ROM_DATA, explicit=ROM[3])
    await check_regs()


# req: REQ-03, REQ-05, REQ-09, REQ-10, REQ-11, REQ-12
@cocotb.test()
async def test_03_ram_access(dut):
    await init(dut)

    def pat(i):
        return ((i * 0x9E3779B1) ^ 0xA5A5A5A5) & M32

    await wr(MEM_ADDR, 0)
    await wr(MEM_CTRL, 1)
    for i in range(1024):
        await wr(RAM_DATA, pat(i))
    await rd(MEM_ADDR, explicit=0)  # wrapped 1023 -> 0 on write
    await wr(MEM_CTRL, 0)
    await read_all_ram_expect(pat)
    # AUTOINC 0 random access, no aliasing
    for a in (0, 1, 2, 511, 512, 513, 1022, 1023):
        await wr(MEM_ADDR, a)
        await rd(MEM_ADDR, explicit=a)
        await wr(RAM_DATA, 0x10000000 + a)
        await rd(MEM_ADDR, explicit=a)
    for a in (0, 1, 2, 511, 512, 513, 1022, 1023):
        await wr(MEM_ADDR, a)
        await rd(RAM_DATA, explicit=0x10000000 + a)
    # MEM_ADDR is 10 bits
    await wr(MEM_ADDR, 0xFFFFFFFF)
    await rd(MEM_ADDR, explicit=0x3FF)
    await wr(MEM_ADDR, 0x400)
    await rd(MEM_ADDR, explicit=0)
    await wr(MEM_ADDR, 0x2AA)
    await rd(MEM_ADDR, explicit=0x2AA)
    await check_regs()


# req: REQ-19, REQ-20, REQ-45, REQ-46, REQ-47, REQ-48, REQ-49, REQ-50, REQ-52, REQ-53, REQ-57, REQ-61, REQ-05, REQ-12
@cocotb.test()
async def test_04_bus_registers(dut):
    await init(dut)
    for v in (0xFFFFFFFF, 0x12345678, 0xA5A5A5A5, 0x80000000, 1, 0):
        await wr(SCRATCH, v)
        await rd(SCRATCH, explicit=v)
    # write takes effect on the next clock: read strobe one clock after the write strobe
    await tick(we=1, addr=SCRATCH, wdata=0xCAFEF00D)
    await tick(re=1, addr=SCRATCH)
    await idle(3)
    assert int(dut.h_rdata.value) == 0xCAFEF00D
    # h_rdata holds until the next h_re, also across writes
    await rd(ID_, explicit=0x20920001)
    await tick(we=1, addr=SCRATCH, wdata=0x1111)
    for _ in range(12):
        await tick()
        assert int(dut.h_rdata.value) == 0x20920001
    await rd(SCRATCH, explicit=0x1111)
    # BUILD is readable (value is the USR_ACCESS word: checked on hardware)
    await rd(BUILD, check=False)
    # byte address low bits ignored
    await wr(SCRATCH, 0x600DF00D)
    for low in (1, 2, 3):
        await rd(SCRATCH | low, explicit=0x600DF00D)
    await rd(0x00C | 1, explicit=0)
    # MARCH_PASSES 16 bits
    for v, e in ((1, 1), (0xFFFF, 0xFFFF), (0x12345, 0x2345), (0, 0), (7, 7), (1, 1)):
        await wr(MARCH_PASSES, v)
        await rd(MARCH_PASSES, explicit=e)
    # INJECT_FAULT bit readback, START reads back 0
    await wr(MARCH_CTRL, 2)
    await rd(MARCH_CTRL, explicit=2)
    await wr(MARCH_CTRL, 0)
    await rd(MARCH_CTRL, explicit=0)
    # MEM_CTRL
    await wr(MEM_CTRL, 1)
    await rd(MEM_CTRL, explicit=1)
    await wr(MEM_CTRL, 0)
    await rd(MEM_CTRL, explicit=0)
    # unmapped: read 0, writes change nothing
    await wr(SCRATCH, 0x5C5C5C5C)
    await wr(MEM_ADDR, 9)
    unm = [0x00C, 0x03C, 0x040, 0x044, 0x07C, 0x100, 0x2AC, 0x400, 0x800, 0xC00, 0xFFC, 0xFF0]
    for base in (0x000, 0x004, 0x008, 0x010, 0x014, 0x018, 0x01C, 0x020, 0x024,
                 0x028, 0x02C, 0x030):
        unm += [base + 0x400, base + 0x800, base + 0x040, base + 0x080]
    for a in unm:
        await rd(a, explicit=0)
        await wr(a, M32)
        await rd(a, explicit=0)
    await check_regs()
    await rd(SCRATCH, explicit=0x5C5C5C5C)
    await rd(MEM_ADDR, explicit=9)
    await rd(MARCH_STATUS, explicit=0)
    # writes to read-only registers change nothing
    for a in (ID_, BUILD, ROM_DATA, MARCH_STATUS, MARCH_ERRS, MARCH_FIRST):
        await wr(a, 0xFFFFFFFF)
    await rd(ID_, explicit=0x20920001)
    await rd(MARCH_FIRST, explicit=M32)
    await rd(MARCH_ERRS, explicit=0)
    await rd(MARCH_STATUS, explicit=0)
    await check_regs()
    await wr(SCRATCH, 0)
    await wr(MEM_ADDR, 0)


# req: REQ-13, REQ-14, REQ-17, REQ-18, REQ-25, REQ-26, REQ-27, REQ-28, REQ-29, REQ-39, REQ-40, REQ-41, REQ-42, REQ-21
@cocotb.test()
async def test_05_march_busy_rules(dut):
    await init(dut)
    await wr(MEM_CTRL, 0)
    await wr(MEM_ADDR, 7)
    await wr(RAM_DATA, 0xABCD0001)  # idle: stored at RAM[7]
    await rd(RAM_DATA, explicit=0xABCD0001)
    await start(1, False)
    t0 = 1  # one idle clock after the START write
    await idle(5)
    s = await rd(MARCH_STATUS, check=False)
    assert s & 1 == 1 and s & 2 == 0 and (s >> 16) == 0, f"status after START {s:#x}"
    led_check(s)
    await rd(MARCH_CTRL, explicit=0)  # START reads back 0
    # RAM_DATA write ignored / read 0 while BUSY (AUTOINC 0)
    await wr(RAM_DATA, 0x77777777)
    await rd(RAM_DATA, explicit=0)
    await rd(MARCH_ERRS, explicit=0)
    # MEM_ADDR still writable
    await wr(MEM_ADDR, 0x55)
    await rd(MEM_ADDR, explicit=0x55)
    await rd(ROM_DATA, explicit=ROM[0x55])  # ROM unaffected by BUSY (assumption)
    # START while BUSY ignored: if it restarted the run, DONE would come ~10000 clocks late
    await ClockCycles(dut.clk, 10000)
    await wr(MARCH_CTRL, 1)
    s = await rd(MARCH_STATUS, check=False)
    assert s & 1 == 1 and (s >> 16) == 0
    # the run is one pass of both backgrounds = 20480 accesses, one per clock
    await ClockCycles(dut.clk, PASS_CYC - 10000 - 150)
    s = await rd(MARCH_STATUS, check=False)
    assert s & 1 == 1 and s & 2 == 0, "run finished before 20480 accesses"
    await ClockCycles(dut.clk, 1500)
    s = await rd(MARCH_STATUS, check=False)
    assert s == 0x00010002, f"status after one pass {s:#x}"
    led_check(s)
    ff_model()
    await rd(MARCH_ERRS, explicit=0)
    await rd(MARCH_FIRST, explicit=M32)
    await rd(MARCH_PASSES, explicit=1)
    await rd(MEM_ADDR, explicit=0x55)
    await idle(100)
    await rd(MARCH_STATUS, explicit=0x00010002)  # DONE holds until the next START
    await check_regs()
    # RAM all zero after a completed run
    await read_all_ram_expect(lambda i: 0)


# req: REQ-15, REQ-16, REQ-17, REQ-18, REQ-14, REQ-61, REQ-23, REQ-24, REQ-31, REQ-32, REQ-33, REQ-34, REQ-35, REQ-36, REQ-37, REQ-38, REQ-39, REQ-21, REQ-29, REQ-13
@cocotb.test()
async def test_06_march_inject_and_clear(dut):
    await init(dut)
    # MARCH_PASSES 0 is one pass, register keeps 0; fault -> exactly 1 error at address 5
    await start(0, True)
    await idle(5)
    await rd(MARCH_CTRL, explicit=2)  # START self-clears, INJECT_FAULT held
    s = await rd(MARCH_STATUS, check=False)
    assert s & 1 == 1 and s & 2 == 0
    s = await wait_done(5000, 8 * PASS_CYC)
    assert s == 0x00010002, f"status {s:#x}"
    await rd(MARCH_ERRS, explicit=1)
    await rd(MARCH_FIRST, explicit=5)
    await rd(MARCH_PASSES, explicit=0)
    await check_regs()
    # new START clears the old results; 3 passes with fault
    await start(3, True)
    await idle(5)
    s = await rd(MARCH_STATUS, check=False)
    assert s == 0x00000001, f"START must clear DONE and passes completed: {s:#x}"
    await rd(MARCH_ERRS, explicit=0)
    await rd(MARCH_FIRST, explicit=M32)
    await rd(MARCH_PASSES, explicit=3)
    await ClockCycles(dut.clk, int(PASS_CYC * 1.5) - 60)
    s = await rd(MARCH_STATUS, check=False)
    assert s == 0x00010001, f"after 1.5 passes {s:#x}"
    await rd(MARCH_ERRS, explicit=1, check=False)
    await rd(MARCH_FIRST, explicit=5, check=False)
    s = await wait_done(5000, 8 * PASS_CYC)
    assert s == 0x00030002, f"status {s:#x}"
    await rd(MARCH_ERRS, explicit=3)
    await rd(MARCH_FIRST, explicit=5)
    await rd(MARCH_PASSES, explicit=3)
    await check_regs()
    await read_all_ram_expect(lambda i: 0)  # stored data never altered by the fault
    # clean run after the faulty one: errors and first-error cleared, stay 0 / FFFFFFFF
    await start(1, False)
    await idle(5)
    await rd(MARCH_STATUS, explicit=0x00000001, check=False)
    await rd(MARCH_ERRS, explicit=0)
    await rd(MARCH_FIRST, explicit=M32)
    s = await wait_done(5000, 8 * PASS_CYC)
    assert s == 0x00010002
    await rd(MARCH_ERRS, explicit=0)
    await rd(MARCH_FIRST, explicit=M32)
    await rd(MARCH_CTRL, explicit=0)
    await check_regs()
    await read_all_ram_expect(lambda i: 0)


# req: REQ-21, REQ-30, REQ-29, REQ-27, REQ-28, REQ-34, REQ-39
@cocotb.test()
async def test_07_march_200_passes(dut):
    # multi-pass clean run, shortened from 200 to LONG_PASSES passes (bench budget)
    await init(dut)
    # fill RAM with junk first: the march must not depend on the initial content
    await wr(MEM_ADDR, 0)
    await wr(MEM_CTRL, 1)
    for i in range(16):
        await wr(RAM_DATA, 0xDEAD0000 + i)
    await wr(MEM_CTRL, 0)
    await start(LONG_PASSES, False)
    await idle(5)
    await rd(MARCH_STATUS, explicit=1, check=False)
    s = await wait_done(PASS_CYC, LONG_PASSES * PASS_CYC * 2)
    assert s == (LONG_PASSES << 16) | 2, f"status {s:#x}"
    await rd(MARCH_ERRS, explicit=0)
    await rd(MARCH_FIRST, explicit=M32)
    await rd(MARCH_PASSES, explicit=LONG_PASSES)
    led_check(s)
    await check_regs()
    await read_all_ram_expect(lambda i: 0)


# req: REQ-05, REQ-09, REQ-10, REQ-11, REQ-06, REQ-07, REQ-08, REQ-12, REQ-19, REQ-20, REQ-45, REQ-46, REQ-47, REQ-48, REQ-49, REQ-50, REQ-53, REQ-02, REQ-04, REQ-13, REQ-32, REQ-37
@cocotb.test()
async def test_random_traffic(dut):
    await init(dut)
    try:
        seed = int(cocotb.RANDOM_SEED)
    except Exception:
        seed = 1
    rng = random.Random(seed)

    def val():
        c = rng.choice(("zero", "one", "max", "rand", "rand"))
        return {"zero": 0, "one": 1, "max": M32, "rand": rng.getrandbits(32)}[c]

    mapped = [0x00, 0x04, 0x08, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28, 0x2C, 0x30]
    other = [0x0C, 0x34, 0x38, 0x3C, 0x40, 0x100, 0x404, 0x7FC, 0xFFC]
    for _ in range(700):
        r = rng.random()
        off = rng.choice(mapped if r < 0.8 else other) | rng.choice((0, 0, 0, 1, 2, 3))
        word = off & ~3
        if rng.random() < 0.5:
            if word == BUILD:
                await rd(off, check=False)
            else:
                await rd(off)
        else:
            if word == MARCH_CTRL:
                v = rng.choice((0, 2))
            elif word == MEM_CTRL:
                v = rng.choice((0, 1))
            elif word == MEM_ADDR and rng.random() < 0.5:
                v = rng.choice((0x3FF, 0x3FE, 0, 1, 0x400, 0x7FF))
            else:
                v = val()
            await wr(off, v)
    await check_regs()
    await wr(MEM_CTRL, 0)
    # one short random march at the end
    inject = rng.random() < 0.5
    await start(rng.choice((0, 1)), inject)
    await idle(5)
    s = await wait_done(4000, 8 * PASS_CYC)
    assert s == 0x00010002
    await rd(MARCH_ERRS, explicit=1 if inject else 0)
    await rd(MARCH_FIRST, explicit=5 if inject else M32)
    await check_regs()
    await read_all_ram_expect(lambda i: 0)
