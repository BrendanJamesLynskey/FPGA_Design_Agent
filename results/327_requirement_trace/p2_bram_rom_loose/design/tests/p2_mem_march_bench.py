"""cocotb bench for the p2_mem_march register core (ROM, RAM, March C- engine).

The core's register port (h_we/h_re/h_addr/h_wdata/h_rdata) is driven directly; every value read back is
compared with model.Model.  The model is untimed on the bus (read_reg/write_reg) and is stepped to the end of
a March run with step(); the bench compares RTL and model at run boundaries, not cycle by cycle.

Readings NOT asserted because the spec text allows more than one (see comments at the tests):
 - a host RAM_DATA access that is blocked while BUSY: whether AUTOINC still increments MEM_ADDR;
 - h_we and h_re of the same register in the same clock: old or new value is accepted;
 - unaligned byte addresses (h_addr[1:0] != 0);
 - START written while BUSY; MARCH_PASSES readback of 0.
"""
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import ClockCycles, RisingEdge, Timer  # noqa: E402

M32 = 0xFFFFFFFF
PASS_CLKS = 20480

ID, BUILD, SCRATCH = 0x00, 0x04, 0x08
MEM_ADDR, ROM_DATA, RAM_DATA, MEM_CTRL = 0x10, 0x14, 0x18, 0x1C
MARCH_CTRL, MARCH_PASSES, MARCH_STATUS = 0x20, 0x24, 0x28
MARCH_ERRS, MARCH_FIRST = 0x2C, 0x30
ALL_REGS = [ID, BUILD, SCRATCH, MEM_ADDR, MEM_CTRL, MARCH_CTRL, MARCH_PASSES, MARCH_STATUS,
            MARCH_ERRS, MARCH_FIRST]

# RAM contents carried from test to test (the RAM is initialised at configuration, rst does not reload it)
SHARED = {"ram": [(0xC0DE0000 + i) & M32 for i in range(1024)]}


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.cyc = 0
        self.t0 = 0
        self.bad = []
        self.m = None
        try:
            self.sfp = dut.sfp_tx_disable
        except AttributeError:
            self.sfp = None


async def monitor(env):
    while True:
        await RisingEdge(env.dut.clk)
        env.cyc += 1
        if env.sfp is not None and env.cyc > 1:
            try:
                v = int(env.sfp.value)
            except ValueError:
                v = -1
            if v != 1:
                env.bad.append("sfp_tx_disable=%s at cycle %d" % (v, env.cyc))


async def setup(dut):
    env = Env(dut)
    dut.h_we.value = 0
    dut.h_re.value = 0
    dut.h_addr.value = 0
    dut.h_wdata.value = 0
    dut.rst.value = 1
    cocotb.start_soon(Clock(dut.clk, 40, "ns").start())
    cocotb.start_soon(monitor(env))
    await ClockCycles(dut.clk, 8)
    dut.rst.value = 0
    await ClockCycles(dut.clk, 2)
    env.m = model.Model()
    env.m.ram = list(SHARED["ram"])
    return env


async def pulse_reset(env):
    env.dut.rst.value = 1
    await ClockCycles(env.dut.clk, 8)
    env.dut.rst.value = 0
    await ClockCycles(env.dut.clk, 2)
    ram = env.m.ram
    env.m = model.Model()
    env.m.ram = ram


def finish(env):
    assert not env.bad, env.bad[:3]
    SHARED["ram"] = list(env.m.ram)


async def wr(dut, off, val, gap=1):
    dut.h_addr.value = off
    dut.h_wdata.value = val
    dut.h_we.value = 1
    await RisingEdge(dut.clk)
    dut.h_we.value = 0
    if gap:
        await ClockCycles(dut.clk, gap)


async def rd(dut, off, gap=1):
    dut.h_addr.value = off
    dut.h_re.value = 1
    await RisingEdge(dut.clk)      # E0: strobe captured
    dut.h_re.value = 0
    await ClockCycles(dut.clk, 2)  # E1, E2
    await Timer(1, "ns")
    v = int(dut.h_rdata.value)
    if gap:
        await ClockCycles(dut.clk, gap)
    return v


async def W(env, off, val, gap=1):
    await wr(env.dut, off, val, gap)
    env.m.write_reg(off, val)


async def R(env, off, gap=1, what=""):
    v = await rd(env.dut, off, gap)
    exp = env.m.read_reg(off)
    assert v == exp, "read 0x%03x %s: rtl 0x%08x model 0x%08x" % (off, what, v, exp)
    return v


async def read_all(env):
    for off in ALL_REGS:
        await R(env, off)


async def wait_idle(env, limit):
    n = 0
    while int(env.dut.led.value) & 1:
        await ClockCycles(env.dut.clk, 32)
        n += 32
        assert n <= limit, "March did not finish in %d clocks" % limit
    return n


def run_model(m):
    n = 0
    while m.busy:
        m.step()
        n += 1
        assert n < 50 * PASS_CLKS * 70000
    return n


async def start_march(env, passes, inject):
    await W(env, MARCH_PASSES, passes)
    await W(env, MARCH_CTRL, 1 | (inject << 1), gap=0)
    env.t0 = env.cyc


async def ram_sweep(env, expect_zero=False):
    await W(env, MEM_CTRL, 1)
    await W(env, MEM_ADDR, 0)
    for i in range(0, 1024):
        v = await R(env, RAM_DATA, gap=0, what="ram[%d]" % i)
        if expect_zero:
            assert v == 0, "RAM[%d]=0x%08x after March, expected 0" % (i, v)
    await W(env, MEM_CTRL, 0)


def rnd32(rng):
    c = rng.choice(["zero", "one", "max", "rand", "rand", "msb", "walk"])
    if c == "zero":
        return 0
    if c == "one":
        return 1
    if c == "max":
        return M32
    if c == "msb":
        return 0x80000000
    if c == "walk":
        return 1 << rng.randrange(32)
    return rng.getrandbits(32)


def rom_file():
    vals = []
    for ln in open(ROOT / "data" / "rom_init.hex"):
        ln = ln.split("//")[0].strip()
        if ln and not ln.startswith("@"):
            vals.append(int(ln, 16) & M32)
    return vals


# req: REQ-01, REQ-02, REQ-03, REQ-11, REQ-37, REQ-41, REQ-42
@cocotb.test()
async def test_ram_init_and_reset_values(dut):
    """First test: power-on RAM pattern, reset values of every register, constant outputs."""
    env = await setup(dut)
    assert int(dut.led.value) == 0, "LEDs idle after reset"
    if env.sfp is not None:
        assert int(env.sfp.value) == 1
    assert await rd(dut, ID) == 0x20920001
    assert await rd(dut, BUILD) == 0
    assert await rd(dut, SCRATCH) == 0
    assert await rd(dut, MEM_ADDR) == 0
    assert await rd(dut, MEM_CTRL) == 0
    assert await rd(dut, MARCH_CTRL) == 0
    assert await rd(dut, MARCH_PASSES) == 1
    assert await rd(dut, MARCH_STATUS) == 0
    assert await rd(dut, MARCH_ERRS) == 0
    assert await rd(dut, MARCH_FIRST) == M32
    await read_all(env)
    await W(env, MEM_CTRL, 1)
    for i in range(1024):
        v = await rd(dut, RAM_DATA, gap=0)
        env.m.read_reg(RAM_DATA)
        assert v == (0xC0DE0000 + i) & M32, "RAM[%d]=0x%08x" % (i, v)
    assert await rd(dut, MEM_ADDR) == 0   # wrapped 1023 -> 0
    env.m.read_reg(MEM_ADDR)
    await W(env, MEM_CTRL, 0)
    finish(env)


# req: REQ-10, REQ-14, REQ-15
@cocotb.test()
async def test_rom_contents(dut):
    env = await setup(dut)
    exp = rom_file()
    assert len(exp) >= 1024
    await W(env, MEM_CTRL, 1)
    await W(env, MEM_ADDR, 0)
    for i in range(1024):
        v = await rd(dut, ROM_DATA, gap=0)
        env.m.read_reg(ROM_DATA)
        assert v == exp[i], "ROM[%d]=0x%08x expected 0x%08x" % (i, v, exp[i])
    await R(env, MEM_ADDR)          # wrapped to 0
    assert env.m.mem_addr == 0
    await W(env, MEM_CTRL, 0)
    for a in (0, 1, 5, 511, 512, 1022, 1023):
        await W(env, MEM_ADDR, a)
        v = await R(env, ROM_DATA)
        assert v == exp[a]
        assert await R(env, MEM_ADDR) == a
    # ROM_DATA write is ignored
    await W(env, MEM_CTRL, 1)
    await W(env, MEM_ADDR, 7)
    await W(env, ROM_DATA, 0xDEADBEEF)
    assert await R(env, MEM_ADDR) == 7
    assert await R(env, ROM_DATA) == exp[7]
    await W(env, MEM_CTRL, 0)
    finish(env)


# req: REQ-03, REQ-04, REQ-07
@cocotb.test()
async def test_scratch_rw_and_reset(dut):
    env = await setup(dut)
    for v in (0, M32, 0xAAAAAAAA, 0x55555555, 0x80000000, 1, 0x12345678):
        await W(env, SCRATCH, v)
        assert await R(env, SCRATCH) == v
    for b in range(32):
        await W(env, SCRATCH, 1 << b)
        assert await R(env, SCRATCH) == 1 << b
    # write at clock k, read strobe at clock k+1 (back to back): the write has taken effect
    for v in (0xCAFEBABE, 0x0BADF00D):
        await W(env, SCRATCH, v, gap=0)
        assert await R(env, SCRATCH) == v
    await W(env, MEM_ADDR, 0x155, gap=0)
    assert await R(env, MEM_ADDR) == 0x155
    # reset returns SCRATCH (and the other registers) to the reset values
    await W(env, SCRATCH, 0xFFFFFFFF)
    await W(env, MEM_ADDR, 9)
    await W(env, MEM_CTRL, 1)
    await W(env, MARCH_PASSES, 77)
    await pulse_reset(env)
    assert await R(env, SCRATCH) == 0
    await read_all(env)
    assert await rd(dut, MARCH_PASSES) == 1
    finish(env)


# req: REQ-12, REQ-13, REQ-18
@cocotb.test()
async def test_mem_addr_width(dut):
    env = await setup(dut)
    for v in (0x3FF, 0x400, 0x401, M32, 0x12345678, 0x7FF, 0x2AA, 0xFFFFFC00, 0x1, 0):
        await W(env, MEM_ADDR, v)
        r = await R(env, MEM_ADDR)
        assert r == v & 0x3FF and (r >> 10) == 0
    # the 10-bit value is the one used for addressing: 0x405 selects word 5
    await W(env, MEM_ADDR, 0x405)
    assert await R(env, RAM_DATA) == env.m.ram[5]
    assert await R(env, ROM_DATA) == env.m.rom[5]
    # AUTOINC clear: ROM_DATA / RAM_DATA accesses leave MEM_ADDR alone
    await W(env, MEM_CTRL, 0)
    await W(env, MEM_ADDR, 100)
    for _ in range(3):
        await R(env, ROM_DATA)
        await R(env, RAM_DATA)
        await W(env, RAM_DATA, 0x1234)
        assert await R(env, MEM_ADDR) == 100
    assert await R(env, MEM_CTRL) == 0
    finish(env)


# req: REQ-14, REQ-15, REQ-16, REQ-17, REQ-18
@cocotb.test()
async def test_autoinc(dut):
    env = await setup(dut)
    assert await R(env, MEM_CTRL) == 0
    await W(env, MEM_CTRL, 1)
    assert await R(env, MEM_CTRL) == 1
    # ROM reads
    await W(env, MEM_ADDR, 1020)
    for k in range(8):
        await R(env, ROM_DATA)
        assert await R(env, MEM_ADDR) == (1021 + k) % 1024
    # RAM writes, wrap
    await W(env, MEM_ADDR, 1022)
    for k, v in enumerate((0x11111111, 0x22222222, 0x33333333)):
        await W(env, RAM_DATA, v)
        assert await R(env, MEM_ADDR) == (1023 + k) % 1024
    # RAM reads, wrap
    await W(env, MEM_ADDR, 1022)
    for k in range(3):
        await R(env, RAM_DATA)
        assert await R(env, MEM_ADDR) == (1023 + k) % 1024
    # mixed accesses each add 1
    await W(env, MEM_ADDR, 10)
    await R(env, ROM_DATA)
    await R(env, RAM_DATA)
    await W(env, RAM_DATA, 0xA5A5A5A5)
    assert await R(env, MEM_ADDR) == 13
    # exactly 1023 -> 0 for each of the three access kinds
    for kind in ("rom", "ramr", "ramw"):
        await W(env, MEM_ADDR, 1023)
        if kind == "rom":
            await R(env, ROM_DATA)
        elif kind == "ramr":
            await R(env, RAM_DATA)
        else:
            await W(env, RAM_DATA, 0x600DF00D)
        assert await R(env, MEM_ADDR) == 0
    # other registers do not move MEM_ADDR
    await W(env, MEM_ADDR, 20)
    await R(env, SCRATCH)
    await R(env, ID)
    await W(env, SCRATCH, 5)
    assert await R(env, MEM_ADDR) == 20
    # AUTOINC cleared again
    await W(env, MEM_CTRL, 0)
    await R(env, ROM_DATA)
    await W(env, RAM_DATA, 0xFEED)
    assert await R(env, MEM_ADDR) == 20
    await W(env, MEM_CTRL, 0xFFFFFFFF)
    assert await R(env, MEM_CTRL) == 1
    await W(env, MEM_CTRL, 0)
    finish(env)


# req: REQ-19
@cocotb.test()
async def test_ram_rw(dut):
    env = await setup(dut)
    rng = random.Random(0x1234 + getattr(cocotb, "RANDOM_SEED", 1))
    addrs = [0, 1, 5, 1023, 1022, 512] + [rng.randrange(1024) for _ in range(40)]
    await W(env, MEM_CTRL, 0)
    vals = {}
    for a in addrs:
        v = rnd32(rng)
        vals[a] = v
        await W(env, MEM_ADDR, a)
        await W(env, RAM_DATA, v)
    for a, v in vals.items():
        await W(env, MEM_ADDR, a)
        r = await R(env, RAM_DATA)
        assert r == v
    # autoinc block write then read
    await W(env, MEM_CTRL, 1)
    await W(env, MEM_ADDR, 200)
    blk = [rnd32(rng) for _ in range(32)]
    for v in blk:
        await W(env, RAM_DATA, v, gap=0)
    await W(env, MEM_ADDR, 200)
    for v in blk:
        r = await R(env, RAM_DATA, gap=0)
        assert r == v
    await W(env, MEM_CTRL, 0)
    finish(env)


# req: REQ-05, REQ-06
@cocotb.test()
async def test_unmapped_and_ro(dut):
    env = await setup(dut)
    unm = [0x34, 0x38, 0x3C, 0x40, 0x44, 0x80, 0x100, 0x1FC, 0x400, 0x7FC, 0x800, 0xC00, 0xFFC]
    # give the registers non-reset values first
    await W(env, SCRATCH, 0x600D600D)
    await W(env, MEM_ADDR, 33)
    await W(env, MARCH_PASSES, 9)
    await W(env, MARCH_CTRL, 2)
    for a in unm:
        assert await R(env, a, what="unmapped") == 0
    for a in unm:
        await W(env, a, M32)
        await W(env, a, 0)
        await W(env, a, 0x5A5A5A5A)
    for a in unm:
        assert await R(env, a, what="unmapped after write") == 0
    await read_all(env)
    assert await rd(dut, SCRATCH) == 0x600D600D
    assert await rd(dut, MEM_ADDR) == 33
    assert await rd(dut, MARCH_PASSES) == 9
    assert await rd(dut, MARCH_CTRL) == 2
    # RAM untouched by unmapped writes
    await W(env, MEM_ADDR, 0)
    await W(env, MEM_CTRL, 1)
    for i in range(64):
        await R(env, RAM_DATA)
    # RO registers ignore writes
    for a in (ID, BUILD, MARCH_STATUS, MARCH_ERRS, MARCH_FIRST, ROM_DATA):
        await W(env, a, 0xFFFFFFFF)
        await W(env, a, 0)
    await W(env, MEM_CTRL, 0)
    assert await R(env, ID) == 0x20920001
    await read_all(env)
    finish(env)


# req: REQ-07, REQ-08, REQ-09
@cocotb.test()
async def test_bus_timing_hold(dut):
    """h_rdata valid 2 clocks after the h_re clock and held until the next h_re.
    Reading chosen for h_we in the same clock window as h_re (same register): the value shown may be the old or the
    new one (both are 'the addressed register'); only 'one of the two, then held' is asserted."""
    env = await setup(dut)
    rng = random.Random(77 + getattr(cocotb, "RANDOM_SEED", 1))
    await W(env, SCRATCH, 0xCAFEF00D)
    await W(env, MEM_CTRL, 1)
    await W(env, MEM_ADDR, 3)
    for off in (ID, ROM_DATA, RAM_DATA, MEM_ADDR, MARCH_STATUS, SCRATCH, MARCH_FIRST, ROM_DATA):
        await W(env, SCRATCH, 0xCAFEF00D)
        await R(env, SCRATCH)           # make h_rdata differ from the next value
        dut.h_addr.value = off
        dut.h_re.value = 1
        await RisingEdge(dut.clk)       # E0
        dut.h_re.value = 0
        await RisingEdge(dut.clk)       # E1
        await RisingEdge(dut.clk)       # E2
        await Timer(1, "ns")
        v = int(dut.h_rdata.value)
        exp = env.m.read_reg(off)
        assert v == exp, "off 0x%x: shown within 2 clocks 0x%08x expected 0x%08x" % (off, v, exp)
        for c in range(6):              # hold: other address, other writes, no h_re
            if c % 2 == 0:
                a = rng.choice([SCRATCH, 0x3FC, ROM_DATA, ID])
                wd = rng.getrandbits(32)
                dut.h_addr.value = a
                dut.h_wdata.value = wd
                if a == SCRATCH:
                    dut.h_we.value = 1
                    env.m.write_reg(SCRATCH, wd)
                else:
                    dut.h_we.value = 0
            else:
                dut.h_we.value = 0
            await RisingEdge(dut.clk)
            await Timer(1, "ns")
            assert int(dut.h_rdata.value) == v, "h_rdata did not hold"
        dut.h_we.value = 0
        await ClockCycles(dut.clk, 1)
    await R(env, SCRATCH)
    await W(env, MEM_CTRL, 0)
    # h_we in the clock of h_re / inside the 2-clock window, same register
    for d in (0, 1, 2):
        old = rng.getrandbits(32)
        await W(env, SCRATCH, old)
        new = old ^ M32
        dut.h_addr.value = SCRATCH
        for c in range(3):
            dut.h_re.value = 1 if c == 0 else 0
            dut.h_we.value = 1 if c == d else 0
            dut.h_wdata.value = new
            await RisingEdge(dut.clk)
        dut.h_re.value = 0
        dut.h_we.value = 0
        await Timer(1, "ns")
        v = int(dut.h_rdata.value)
        assert v in (old, new), "window write d=%d: 0x%08x not old/new" % (d, v)
        env.m.write_reg(SCRATCH, new)
        for _ in range(3):
            await RisingEdge(dut.clk)
            await Timer(1, "ns")
            assert int(dut.h_rdata.value) == v
        await R(env, SCRATCH)
    finish(env)


async def march_run_phase(env, passes, inject):
    """Probe the host side while a March run is in progress, then wait for BUSY to fall."""
    dut = env.dut
    total = passes * PASS_CLKS
    maxpd = 0
    k = 0
    while True:
        await ClockCycles(dut.clk, 700)
        el = env.cyc - env.t0
        if el > total - 1800:
            break
        st = await rd(dut, MARCH_STATUS)
        errs = await rd(dut, MARCH_ERRS)
        first = await rd(dut, MARCH_FIRST)
        st2 = await rd(dut, MARCH_STATUS)
        assert st & 1 == 1 and st & 2 == 0, "status 0x%08x mid-run" % st
        assert int(dut.led.value) & 3 == 1, "led mid-run"
        pdv, pd2 = st >> 16, st2 >> 16
        assert pdv >= maxpd and pd2 >= pdv
        maxpd = pd2
        assert abs(pdv - el // PASS_CLKS) <= 1, "passes done %d at %d clocks" % (pdv, el)
        if inject:
            assert pdv <= errs <= pd2 + 1, "errs %d passes %d" % (errs, pdv)
            assert first == (5 if errs else M32), "first_err 0x%x errs %d" % (first, errs)
        else:
            assert errs == 0 and first == M32
        # host RAM access while BUSY: write ignored, read returns 0, MEM_ADDR still writable
        a = 0x100 + k
        k += 1
        await W(env, MEM_ADDR, a)
        assert await rd(dut, MEM_ADDR) == a
        await wr(dut, RAM_DATA, 0xDEADBEEF)
        assert await rd(dut, RAM_DATA) == 0
        await wr(dut, RAM_DATA, 0)
        assert await rd(dut, RAM_DATA) == 0
        assert await rd(dut, MEM_ADDR) == a
    await wait_idle(env, total + 4000 - (env.cyc - env.t0) + 200)


# req: REQ-20, REQ-21, REQ-24, REQ-25, REQ-26, REQ-27, REQ-28, REQ-29, REQ-30, REQ-31, REQ-32, REQ-33, REQ-34, REQ-35, REQ-41, REQ-42
@cocotb.test()
async def test_march_fault_then_clean_restart(dut):
    """3 passes with INJECT_FAULT (errs 3, first 5, RAM zero), then a restart with the fault off.
    Reading for a blocked host RAM_DATA access with AUTOINC set (does MEM_ADDR move?) is not asserted: AUTOINC is
    kept clear while BUSY.  REQ-31/32 (200 clean passes) are run on the board; here 2 clean passes."""
    env = await setup(dut)
    await W(env, MEM_CTRL, 0)
    await W(env, MEM_ADDR, 4)
    await W(env, RAM_DATA, 0x0F0F0F0F)
    await start_march(env, 3, 1)
    await ClockCycles(dut.clk, 2)
    # MARCH_CTRL: START reads 0, INJECT_FAULT reads back
    assert await rd(dut, MARCH_CTRL) == 2
    env.m.read_reg(MARCH_CTRL)
    st = await rd(dut, MARCH_STATUS)
    assert st & 3 == 1 and st >> 16 == 0, "status right after START 0x%x" % st
    assert int(dut.led.value) & 3 == 1
    await march_run_phase(env, 3, 1)
    run_model(env.m)
    assert int(dut.led.value) == 2, "DONE led, BUSY off"
    st = await R(env, MARCH_STATUS)
    assert st == (3 << 16) | 2
    assert await R(env, MARCH_ERRS) == 3
    assert await R(env, MARCH_FIRST) == 5
    assert await R(env, MARCH_CTRL) == 2
    await ram_sweep(env, expect_zero=True)
    await read_all(env)

    # restart with the fault off: START clears errs, passes, DONE and sets first_err to all ones, sets BUSY
    await W(env, MARCH_PASSES, 2)
    await W(env, MARCH_CTRL, 1, gap=0)
    env.t0 = env.cyc
    await ClockCycles(dut.clk, 2)
    st = await rd(dut, MARCH_STATUS)
    assert st == 1, "status after restart 0x%08x" % st
    assert await rd(dut, MARCH_ERRS) == 0
    assert await rd(dut, MARCH_FIRST) == M32
    assert await rd(dut, MARCH_CTRL) == 0      # START self-clears, INJECT_FAULT now 0
    assert int(dut.led.value) == 1
    await march_run_phase(env, 2, 0)
    run_model(env.m)
    assert await R(env, MARCH_STATUS) == (2 << 16) | 2
    assert await R(env, MARCH_ERRS) == 0
    assert await R(env, MARCH_FIRST) == M32
    assert int(dut.led.value) == 2
    for a in (0, 1, 5, 1023, 512):
        await W(env, MEM_ADDR, a)
        assert await R(env, RAM_DATA) == 0
    finish(env)


# req: REQ-22, REQ-23, REQ-24, REQ-25, REQ-29, REQ-30, REQ-35, REQ-36, REQ-41, REQ-42
@cocotb.test()
async def test_march_one_pass_timing(dut):
    """One clean pass takes 2 x 10 x 1024 = 20480 clocks (one RAM operation per clock)."""
    env = await setup(dut)
    await W(env, MEM_CTRL, 0)
    await W(env, MARCH_PASSES, 1)
    dut.h_addr.value = MARCH_CTRL
    dut.h_wdata.value = 1
    dut.h_we.value = 1
    await RisingEdge(dut.clk)           # E0
    dut.h_we.value = 0
    env.m.write_reg(MARCH_CTRL, 1)
    n = 0
    first_busy = None
    end = None
    while n < 40000:
        await RisingEdge(dut.clk)
        n += 1
        led = int(dut.led.value)
        if led & 1:
            if first_busy is None:
                first_busy = n
            assert led & 2 == 0
        elif first_busy is not None:
            end = n
            break
    assert first_busy is not None and first_busy <= 4, "BUSY did not rise promptly: %s" % first_busy
    assert end is not None, "BUSY never fell"
    dur = end - first_busy
    assert PASS_CLKS - 4 <= dur <= PASS_CLKS + 24, "BUSY lasted %d clocks, expected about %d" % (dur, PASS_CLKS)
    await ClockCycles(dut.clk, 3)
    assert int(dut.led.value) == 2
    run_model(env.m)
    assert await R(env, MARCH_STATUS) == (1 << 16) | 2
    assert await R(env, MARCH_ERRS) == 0
    assert await R(env, MARCH_FIRST) == M32
    await ram_sweep(env, expect_zero=True)
    finish(env)


# robustness: spec assumption (MARCH_PASSES = 0 treated as 1 at START); readback of 0 itself not asserted
@cocotb.test()
async def test_march_passes_zero_runs_one(dut):
    env = await setup(dut)
    await W(env, MARCH_PASSES, 0)
    await W(env, MARCH_CTRL, 1, gap=0)
    env.t0 = env.cyc
    await ClockCycles(dut.clk, 20)
    await wait_idle(env, PASS_CLKS + 4000)
    st = await rd(dut, MARCH_STATUS)
    assert st == (1 << 16) | 2, "status 0x%08x" % st
    assert await rd(dut, MARCH_ERRS) == 0
    env.m.write_reg(MARCH_PASSES, 1)
    env.m.write_reg(MARCH_CTRL, 1)
    run_model(env.m)
    finish(env)


# req: REQ-04, REQ-05, REQ-06, REQ-14, REQ-15, REQ-16, REQ-17, REQ-18, REQ-19
@cocotb.test()
async def test_random_traffic(dut):
    """Constrained-random register traffic (no START) against the model."""
    env = await setup(dut)
    rng = random.Random(0xC0FFEE + getattr(cocotb, "RANDOM_SEED", 1))
    mapped = [ID, BUILD, SCRATCH, MEM_ADDR, ROM_DATA, RAM_DATA, MEM_CTRL, MARCH_CTRL, MARCH_PASSES,
              MARCH_STATUS, MARCH_ERRS, MARCH_FIRST]
    wmix = [SCRATCH, MEM_ADDR, RAM_DATA, RAM_DATA, MEM_CTRL, MARCH_CTRL, MARCH_PASSES] + mapped
    unm = [0x34, 0x38, 0x3C, 0x40, 0x7C, 0x80, 0x100, 0x200, 0x400, 0x7FC, 0x800, 0xFFC]
    await W(env, MEM_CTRL, 1)
    for _ in range(600):
        gap = rng.choice([0, 1, 1, 2])
        if rng.random() < 0.12:
            off = rng.choice(unm)
        elif rng.random() < 0.5:
            off = rng.choice(mapped)
        else:
            off = rng.choice(wmix)
        if rng.random() < 0.5:
            await R(env, off, gap=gap)
        else:
            if off == MEM_ADDR and rng.random() < 0.5:
                val = rng.choice([0x3FF, 0x400, 0, 1022])
                if rng.random() < 0.3:
                    val |= rng.getrandbits(22) << 10
            else:
                val = rnd32(rng)
            if off == MARCH_CTRL:
                val &= ~1 & M32       # no START in this test
            if off == MEM_CTRL and rng.random() < 0.7:
                val |= 1
            await W(env, off, val, gap=gap)
    await ClockCycles(dut.clk, 3)
    await read_all(env)
    finish(env)


# req: REQ-20, REQ-21, REQ-24, REQ-25, REQ-27, REQ-28, REQ-33, REQ-34, REQ-35
@cocotb.test()
async def test_random_march_host_traffic(dut):
    """Random pass count and fault setting with random host traffic while BUSY, final state against the model."""
    env = await setup(dut)
    rng = random.Random(0xBEEF + getattr(cocotb, "RANDOM_SEED", 1))
    passes = rng.choice([1, 2])
    inject = rng.choice([0, 1])
    await W(env, MEM_CTRL, 0)
    await W(env, SCRATCH, rnd32(rng))
    await start_march(env, passes, inject)
    total = passes * PASS_CLKS
    await ClockCycles(dut.clk, 8)
    while env.cyc - env.t0 < total - 2500:
        op = rng.choice(["ramw", "ramr", "addr", "scr", "stat"])
        if op == "ramw":
            await W(env, MEM_ADDR, rng.randrange(1024))
            await wr(dut, RAM_DATA, rnd32(rng))
            env.m.write_reg(RAM_DATA, 0xABCD)       # model is BUSY: ignored
        elif op == "ramr":
            await W(env, MEM_ADDR, rng.randrange(1024))
            assert await R(env, RAM_DATA) == 0
        elif op == "addr":
            await W(env, MEM_ADDR, rng.getrandbits(32))
            await R(env, MEM_ADDR)
        elif op == "scr":
            await W(env, SCRATCH, rnd32(rng))
            await R(env, SCRATCH)
        else:
            st = await rd(dut, MARCH_STATUS)
            assert st & 3 == 1, "status 0x%x" % st
        await ClockCycles(dut.clk, rng.randint(1, 250))
    await wait_idle(env, total + 4000 - (env.cyc - env.t0) + 300)
    run_model(env.m)
    assert await R(env, MARCH_STATUS) == (passes << 16) | 2
    assert await R(env, MARCH_ERRS) == passes * inject
    assert await R(env, MARCH_FIRST) == (5 if inject else M32)
    await W(env, MEM_CTRL, 1)
    await W(env, MEM_ADDR, 0)
    for _ in range(1024):
        assert await R(env, RAM_DATA, gap=0) == 0
    await read_all(env)
    finish(env)


# req: REQ-38, REQ-39
@cocotb.test()
async def test_static_structure(dut):
    """Source-level checks: no GT primitive, jtag_bus instantiated (and not redefined) in rtl/."""
    env = await setup(dut)
    files = sorted((ROOT / "rtl").glob("*.sv"))
    assert files
    text = {p.name: p.read_text() for p in files}
    assert (ROOT / "data" / "jtag_bus.sv").is_file()
    for n, t in text.items():
        assert not re.search(r"\bmodule\s+jtag_bus\b", t), "%s redefines jtag_bus" % n
        assert not re.search(r"\b(GT[HYPX]E\d_(CHANNEL|COMMON)|GTHE\d|GTYE\d|GTPE\d|GTXE\d|IBUFDS_GTE\d)\b", t), \
            "%s instantiates a GT primitive" % n
    assert any(re.search(r"^\s*jtag_bus\b\s*(#\s*\(.*?\)\s*)?\w+\s*\(", t, re.S | re.M) for t in text.values()), \
        "no jtag_bus instance in rtl/"
    finish(env)
