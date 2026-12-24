"""cocotb bench for p2_bram_rom_core: register port driven directly, checked against model.py.

Reading choices (spec leaves them open):
 * h_re is a one-clock pulse sampled at edge E1; h_rdata is sampled just after E3
   (2 clocks after the sampling edge, the most lenient reading of "within 2 clocks")
   and must still hold the same value 2 clocks later (reading: h_rdata is a snapshot).
 * The march is not compared cycle by cycle (the model runs one op per clock, the RTL
   pipeline timing is free); the end state is compared after both finished.
 * Whether a host RAM_DATA access while BUSY advances MEM_ADDR is not specified:
   those accesses are made with AUTOINC = 0.
 * MARCH_PASSES is never written while BUSY (unspecified).
"""
import os
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer, ClockCycles

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
from model import Model  # noqa: E402


def _load_hex():
    words = []
    for line in (DESIGN / "data" / "rom_init.hex").read_text().splitlines():
        line = line.split("//")[0].strip()
        if not line or line.startswith("@"):
            continue
        words.append(int(line, 16))
    words += [0] * (1024 - len(words))
    return words[:1024]


HEX = _load_hex()
M = None

ID_VAL = 0x20920001
FFFF = 0xFFFFFFFF


async def tick(dut, n=1):
    for _ in range(n):
        await RisingEdge(dut.clk)


async def init(dut):
    """Start the clock, reset the DUT, reset the shared model (RAM is not reset)."""
    global M
    cocotb.start_soon(Clock(dut.clk, 40, "ns").start())
    dut.rst.value = 1
    dut.h_we.value = 0
    dut.h_re.value = 0
    dut.h_addr.value = 0
    dut.h_wdata.value = 0
    await tick(dut, 4)
    dut.rst.value = 0
    await tick(dut, 2)
    if M is None:
        M = Model()
        M.rom = list(HEX)
    else:
        M.reset()


async def pulse_reset(dut, n=3):
    dut.rst.value = 1
    await tick(dut, n)
    dut.rst.value = 0
    await tick(dut, 2)
    M.reset()


async def bus_w_raw(dut, off, val):
    dut.h_addr.value = off
    dut.h_wdata.value = val & FFFF
    dut.h_we.value = 1
    dut.h_re.value = 0
    await RisingEdge(dut.clk)
    dut.h_we.value = 0
    await RisingEdge(dut.clk)


async def bus_w(dut, off, val):
    await bus_w_raw(dut, off, val)
    M.write_reg(off, val)


async def bus_r_raw(dut, off, hold=True):
    dut.h_addr.value = off
    dut.h_re.value = 1
    dut.h_we.value = 0
    await RisingEdge(dut.clk)
    dut.h_re.value = 0
    await tick(dut, 2)
    await Timer(1, "ns")
    v = int(dut.h_rdata.value)
    if hold:
        await tick(dut, 2)
        await Timer(1, "ns")
        v2 = int(dut.h_rdata.value)
        assert v == v2, f"h_rdata did not hold at 0x{off:03x}: {v:#x} then {v2:#x}"
    return v


async def bus_r(dut, off, cmp=True):
    """Read through the port; compare with the model unless cmp is False."""
    if off == 0x14:
        a = M.read_reg(0x10)
        exp = HEX[a]
        M.read_reg(0x14)
    else:
        exp = M.read_reg(off)
    got = await bus_r_raw(dut, off)
    if cmp and off != 0x004:
        assert got == exp, f"read 0x{off:03x}: got {got:#x} expected {exp:#x}"
    return got


async def check_state(dut):
    for off in (0x000, 0x008, 0x010, 0x01C, 0x020, 0x024, 0x028, 0x02C, 0x030, 0x034, 0x0FC, 0x00C):
        await bus_r(dut, off)


async def fill_ram(dut, words):
    await bus_w(dut, 0x1C, 1)
    await bus_w(dut, 0x10, 0)
    for w in words:
        await bus_w(dut, 0x18, w)
    await bus_w(dut, 0x1C, 0)
    await bus_w(dut, 0x10, 0)


async def scan_ram(dut, expect=None):
    """Read all 1024 RAM words with AUTOINC; compare with model (and with expect(i) if given)."""
    await bus_w(dut, 0x1C, 1)
    await bus_w(dut, 0x10, 0)
    for i in range(1024):
        v = await bus_r(dut, 0x18)
        if expect is not None:
            assert v == expect(i), f"RAM[{i}] = {v:#x}, expected {expect(i):#x}"
    a = await bus_r(dut, 0x10)
    assert a == 0
    await bus_w(dut, 0x1C, 0)


async def wait_done(dut, passes, chunk=100):
    cap = max(1, passes) * 150000
    n = 0
    while n < cap:
        await ClockCycles(dut.clk, chunk)
        n += chunk
        if int(dut.led.value) & 2:
            await tick(dut, 3)
            return n
    raise AssertionError("march did not finish")


def model_finish():
    n = 0
    while M.busy:
        M.step()
        n += 1
        assert n < 6_000_000


RESET_VALUES = {0x000: ID_VAL, 0x008: 0, 0x010: 0, 0x01C: 0, 0x020: 0, 0x024: 1,
                0x028: 0, 0x02C: 0, 0x030: FFFF}


# ---------------------------------------------------------------------------
# req: REQ-02, REQ-06b, REQ-19d
@cocotb.test()
async def test_ram_init_values(dut):
    await init(dut)
    await scan_ram(dut, lambda i: 0xC0DE0000 + i)


# req: REQ-23, REQ-24, REQ-25, REQ-25b, REQ-19c, REQ-03, REQ-08, REQ-10, REQ-11, REQ-11c, REQ-09
@cocotb.test()
async def test_common_and_control_regs(dut):
    await init(dut)
    for off, v in RESET_VALUES.items():
        got = await bus_r(dut, off)
        assert got == v, f"reset value of 0x{off:03x}: {got:#x} != {v:#x}"
    b1 = await bus_r_raw(dut, 0x004)
    pats = [FFFF, 0, 0xAAAAAAAA, 0x55555555, 0x80000001, 0x12345678]
    pats += [1 << k for k in range(32)]
    for p in pats:
        await bus_w(dut, 0x008, p)
        got = await bus_r(dut, 0x008)
        assert got == p
        assert await bus_r(dut, 0x000) == ID_VAL
    b2 = await bus_r_raw(dut, 0x004)
    assert b1 == b2, "BUILD must be constant"
    for p in (0x3FF, 0, 0x155, 0x2AA, 0x400, 0xFFFFFFFF, 0x12345678, 1, 0x200):
        await bus_w(dut, 0x010, p)
        got = await bus_r(dut, 0x010)
        assert got == (p & 0x3FF), f"MEM_ADDR write {p:#x} read {got:#x}"
    await bus_w(dut, 0x010, 0)
    for p, e in ((1, 1), (0, 0), (FFFF, 1), (0xFFFFFFFE, 0), (1, 1), (0, 0)):
        await bus_w(dut, 0x01C, p)
        got = await bus_r(dut, 0x01C)
        assert got == e, f"MEM_CTRL write {p:#x} read {got:#x}"
    for p, e in ((2, 2), (0, 0), (2, 2), (0, 0)):
        await bus_w(dut, 0x020, p)
        got = await bus_r(dut, 0x020)
        assert got == e
    for p, e in ((0, 0), (1, 1), (0xFFFF, 0xFFFF), (0x1234, 0x1234), (2, 2), (0xFFFFFFFF, 0xFFFF),
                 (0x12345, 0x2345), (0x8000, 0x8000), (1, 1)):
        await bus_w(dut, 0x024, p)
        got = await bus_r(dut, 0x024)
        assert got == e, f"MARCH_PASSES write {p:#x} read {got:#x}"
    await check_state(dut)


# req: REQ-01, REQ-04, REQ-05, REQ-05b, REQ-05c
@cocotb.test()
async def test_rom_reads(dut):
    await init(dut)
    for a in (0, 1, 0x155, 0x3FF, 0x2AA):
        await bus_w(dut, 0x010, a)
        for _ in range(2):
            v = await bus_r(dut, 0x014)
            assert v == HEX[a], f"ROM[{a}] = {v:#x} expected {HEX[a]:#x}"
        assert await bus_r(dut, 0x010) == a
    await bus_w(dut, 0x01C, 1)
    await bus_w(dut, 0x010, 0)
    for i in range(1024):
        v = await bus_r(dut, 0x014)
        assert v == HEX[i], f"ROM[{i}] = {v:#x} expected {HEX[i]:#x}"
        if i in (0, 1, 500, 1022):
            assert await bus_r(dut, 0x010) == i + 1
    assert await bus_r(dut, 0x010) == 0, "wrap 1023 -> 0"
    await bus_w(dut, 0x010, 1023)
    v = await bus_r(dut, 0x014)
    assert v == HEX[1023]
    assert await bus_r(dut, 0x010) == 0
    # back-to-back reads (h_re held for two consecutive clocks) advance by 2
    for start in (100, 0x2A5, 1023, 1022):
        await bus_w(dut, 0x010, start)
        dut.h_addr.value = 0x014
        dut.h_re.value = 1
        await RisingEdge(dut.clk)
        await RisingEdge(dut.clk)
        dut.h_re.value = 0
        M.read_reg(0x14)
        M.read_reg(0x14)
        await tick(dut, 3)
        await Timer(1, "ns")
        last = HEX[(start + 1) % 1024]
        assert int(dut.h_rdata.value) == last, "second back-to-back ROM read data"
        await tick(dut, 2)
        a = await bus_r(dut, 0x010)
        assert a == (start + 2) % 1024, f"two reads from {start} gave MEM_ADDR {a}"
    await bus_w(dut, 0x010, 7)
    dut.h_addr.value = 0x014
    dut.h_re.value = 1
    for _ in range(3):
        await RisingEdge(dut.clk)
        M.read_reg(0x14)
    dut.h_re.value = 0
    await tick(dut, 4)
    assert await bus_r(dut, 0x010) == 10
    await check_state(dut)


# req: REQ-06, REQ-06b, REQ-07, REQ-07b
@cocotb.test()
async def test_ram_access(dut):
    await init(dut)
    await bus_w(dut, 0x010, 10)
    for d in (0x11111111, 0, FFFF, 0x80000000, 1):
        await bus_w(dut, 0x018, d)
        assert await bus_r(dut, 0x018) == d
        assert await bus_r(dut, 0x010) == 10
    await bus_w(dut, 0x010, 11)
    await bus_w(dut, 0x018, 0x22222222)
    await bus_w(dut, 0x010, 10)
    assert await bus_r(dut, 0x018) == 1
    await bus_w(dut, 0x010, 11)
    assert await bus_r(dut, 0x018) == 0x22222222
    await bus_w(dut, 0x01C, 1)
    await bus_w(dut, 0x010, 20)
    data = [0xDEADBEEF, 0x01234567, 0xFEDCBA98, 0xA5A5A5A5]
    for k, d in enumerate(data):
        await bus_w(dut, 0x018, d)
        assert await bus_r(dut, 0x010) == 21 + k
    await bus_w(dut, 0x01C, 0)
    await bus_w(dut, 0x010, 20)
    for k, d in enumerate(data):
        assert await bus_r(dut, 0x018) == d
        await bus_w(dut, 0x010, 21 + k)
    await bus_w(dut, 0x01C, 1)
    await bus_w(dut, 0x010, 20)
    for k, d in enumerate(data):
        assert await bus_r(dut, 0x018) == d
        assert await bus_r(dut, 0x010) == 21 + k
    await bus_w(dut, 0x010, 1023)
    await bus_w(dut, 0x018, 0xCAFE0001)
    assert await bus_r(dut, 0x010) == 0, "RAM write wrap"
    await bus_w(dut, 0x010, 1023)
    assert await bus_r(dut, 0x018) == 0xCAFE0001
    assert await bus_r(dut, 0x010) == 0, "RAM read wrap"
    await bus_w(dut, 0x01C, 0)
    await bus_w(dut, 0x010, 0)
    await bus_r(dut, 0x018)
    await check_state(dut)


# req: REQ-22, REQ-22b, REQ-23, REQ-24
@cocotb.test()
async def test_unmapped_and_readonly(dut):
    await init(dut)
    await bus_w(dut, 0x008, 0x5A5A1234)
    await bus_w(dut, 0x010, 0x30)
    await bus_w(dut, 0x01C, 1)
    await bus_w(dut, 0x024, 7)
    build0 = await bus_r_raw(dut, 0x004)
    unm = [0x00C, 0x034, 0x038, 0x03C, 0x040, 0x044, 0x080, 0x100, 0x200, 0x400, 0x7FC, 0x800, 0xFFC, 0xFF0]
    for a in unm:
        got = await bus_r(dut, a)
        assert got == 0, f"unmapped 0x{a:03x} reads {got:#x}"
    for a in unm:
        await bus_w(dut, a, FFFF)
    for a in unm:
        assert await bus_r(dut, a) == 0
    await check_state(dut)
    assert await bus_r(dut, 0x008) == 0x5A5A1234
    assert await bus_r(dut, 0x024) == 7
    for a in (0x000, 0x004, 0x014, 0x028, 0x02C, 0x030):
        await bus_w(dut, a, FFFF)
        await bus_w(dut, a, 0)
    assert await bus_r(dut, 0x010) == 0x30
    assert await bus_r(dut, 0x000) == ID_VAL
    assert await bus_r_raw(dut, 0x004) == build0
    assert await bus_r(dut, 0x028) == 0
    assert await bus_r(dut, 0x030) == FFFF
    assert await bus_r(dut, 0x02C) == 0
    assert await bus_r(dut, 0x014) == HEX[0x30]
    assert await bus_r(dut, 0x010) == 0x31
    await check_state(dut)


# req: REQ-19, REQ-20, REQ-21, REQ-21b
@cocotb.test()
async def test_bus_timing(dut):
    await init(dut)
    # write in clock N, read in clock N+1 (back-to-back): the read sees the new value
    for val in (0xA1B2C3D4, 0x0, 0xFFFFFFFF, 0x13572468):
        dut.h_addr.value = 0x008
        dut.h_wdata.value = val
        dut.h_we.value = 1
        dut.h_re.value = 0
        await RisingEdge(dut.clk)
        dut.h_we.value = 0
        dut.h_re.value = 1
        await RisingEdge(dut.clk)
        dut.h_re.value = 0
        await tick(dut, 2)
        await Timer(1, "ns")
        assert int(dut.h_rdata.value) == val, "write must take effect 1 clock after h_we"
        M.write_reg(0x008, val)
    dut.h_addr.value = 0x010
    dut.h_wdata.value = 0x2A5
    dut.h_we.value = 1
    await RisingEdge(dut.clk)
    dut.h_we.value = 0
    dut.h_re.value = 1
    await RisingEdge(dut.clk)
    dut.h_re.value = 0
    await tick(dut, 2)
    await Timer(1, "ns")
    assert int(dut.h_rdata.value) == 0x2A5
    M.write_reg(0x010, 0x2A5)
    # hold: after a read, h_rdata stays while the address bus changes
    got = await bus_r(dut, 0x000)
    assert got == ID_VAL
    for i, a in enumerate((0x008, 0x018, 0x10, 0x34)):
        dut.h_addr.value = a
        dut.h_wdata.value = 0x1000 + i
        await tick(dut, 1)
    await Timer(1, "ns")
    assert int(dut.h_rdata.value) == ID_VAL, "h_rdata must hold"
    await bus_w(dut, 0x008, 0x77)
    await Timer(1, "ns")
    assert int(dut.h_rdata.value) == ID_VAL
    assert await bus_r(dut, 0x00C) == 0
    assert await bus_r(dut, 0x008) == 0x77
    assert await bus_r(dut, 0x00C) == 0
    for off in (0x000, 0x008, 0x010, 0x024, 0x034, 0x01C):
        await bus_r(dut, off)
    await check_state(dut)


# req: REQ-09, REQ-09b, REQ-09c, REQ-11b, REQ-12, REQ-13, REQ-14, REQ-14b, REQ-15b, REQ-17, REQ-26
@cocotb.test()
async def test_march_clean_one_pass(dut):
    await init(dut)
    await bus_w(dut, 0x010, 3)
    await bus_w(dut, 0x018, 0x12345678)
    await bus_w(dut, 0x010, 0)
    await bus_w(dut, 0x024, 0)                   # 0 passes -> runs 1 pass
    assert await bus_r(dut, 0x024) == 0
    await bus_w(dut, 0x020, 1)                   # START
    assert await bus_r(dut, 0x020) == 0          # START reads back 0
    st = await bus_r(dut, 0x028, cmp=False)
    assert st & 3 == 1 and (st >> 16) == 0, f"status after START {st:#x}"
    assert int(dut.led.value) == 1
    assert await bus_r(dut, 0x02C) == 0
    assert await bus_r(dut, 0x030) == FFFF
    cycles = await wait_done(dut, 1)
    assert 10000 < cycles < 100000, f"one pass took {cycles} clocks"
    model_finish()
    assert M.read_reg(0x028) == 0x00010002
    st = await bus_r(dut, 0x028)
    assert st == 0x00010002, f"final status {st:#x}"
    assert int(dut.led.value) == 2
    assert await bus_r(dut, 0x02C) == 0
    assert await bus_r(dut, 0x030) == FFFF
    assert await bus_r(dut, 0x024) == 0
    await scan_ram(dut, lambda i: 0)
    await check_state(dut)


# req: REQ-10, REQ-10a, REQ-10b, REQ-10c, REQ-10d, REQ-16, REQ-09d, REQ-11, REQ-12, REQ-14, REQ-15, REQ-22b, REQ-17
@cocotb.test()
async def test_march_inject_three_passes(dut):
    await init(dut)
    await bus_w(dut, 0x024, 3)
    await bus_w(dut, 0x020, 3)                   # START + INJECT_FAULT
    assert await bus_r(dut, 0x020) == 2
    last_pc = 0
    ignored_done = False
    polls = 0
    while True:
        await ClockCycles(dut.clk, 1500)
        polls += 1
        st = await bus_r(dut, 0x028, cmp=False)
        busy, done, pc = st & 1, (st >> 1) & 1, st >> 16
        assert not (busy and done), f"BUSY and DONE together {st:#x}"
        assert pc >= last_pc and pc <= 3
        last_pc = pc
        if not busy:
            break
        fe = await bus_r(dut, 0x030, cmp=False)
        er = await bus_r(dut, 0x02C, cmp=False)
        assert fe in (FFFF, 5), f"first err {fe:#x}"
        assert er <= pc + 1
        if pc >= 1:
            assert fe == 5, "MARCH_FIRST_ERR is 5 after the first pass"
            assert er >= pc
        if pc >= 1 and not ignored_done:
            # START while BUSY is ignored: nothing is cleared, no restart
            await bus_w(dut, 0x020, 3)
            st2 = await bus_r(dut, 0x028, cmp=False)
            er2 = await bus_r(dut, 0x02C, cmp=False)
            fe2 = await bus_r(dut, 0x030, cmp=False)
            if st2 & 1:
                assert (st2 >> 16) >= pc, "START while BUSY cleared passes completed"
                assert er2 >= er and fe2 == 5, "START while BUSY cleared the error state"
            ignored_done = True
        assert polls < 200
    assert ignored_done
    await tick(dut, 3)
    model_finish()
    assert await bus_r(dut, 0x028) == 0x00030002
    assert await bus_r(dut, 0x02C) == 3, "one wrong word per pass"
    assert await bus_r(dut, 0x030) == 5
    assert await bus_r(dut, 0x020) == 2
    assert int(dut.led.value) == 2
    await scan_ram(dut, lambda i: 0)            # stored data not corrupted by the fault
    for a in (0x028, 0x02C, 0x030):
        await bus_w(dut, a, 0)
    assert await bus_r(dut, 0x028) == 0x00030002
    assert await bus_r(dut, 0x02C) == 3
    assert await bus_r(dut, 0x030) == 5
    await check_state(dut)


# req: REQ-12b, REQ-12c, REQ-12d, REQ-13, REQ-17, REQ-09d, REQ-03
@cocotb.test()
async def test_march_busy_host_access(dut):
    await init(dut)
    await bus_w(dut, 0x01C, 0)
    await bus_w(dut, 0x024, 2)
    await bus_w(dut, 0x020, 1)
    rng = random.Random(77)
    n = 0
    last_addr = 0
    for k in range(60):
        if not (int(dut.led.value) & 1):
            break
        a = rng.randrange(1024)
        await bus_w(dut, 0x010, a)               # MEM_ADDR accepts a write while BUSY
        last_addr = a
        assert await bus_r(dut, 0x010) == a
        await bus_w(dut, 0x018, 0xDEAD0000 + k)  # ignored
        v = await bus_r(dut, 0x018)              # reads 0 while BUSY
        assert v == 0, f"RAM_DATA read while BUSY = {v:#x}"
        await bus_w(dut, 0x020, 1)               # START while BUSY ignored
        n += 1
        await ClockCycles(dut.clk, 300)
    assert n >= 10, f"only {n} busy-time accesses"
    await wait_done(dut, 2)
    model_finish()
    assert await bus_r(dut, 0x028) == 0x00020002
    assert await bus_r(dut, 0x02C) == 0, "ignored host writes must not corrupt the test"
    assert await bus_r(dut, 0x030) == FFFF
    assert await bus_r(dut, 0x010) == last_addr
    await scan_ram(dut, lambda i: 0)
    await check_state(dut)


# req: REQ-09, REQ-09b, REQ-09c, REQ-10, REQ-10b, REQ-12
@cocotb.test()
async def test_march_restart_clears(dut):
    await init(dut)
    await bus_w(dut, 0x020, 2)
    await bus_w(dut, 0x024, 1)
    await bus_w(dut, 0x020, 3)
    await wait_done(dut, 1)
    model_finish()
    assert await bus_r(dut, 0x02C) == 1
    assert await bus_r(dut, 0x030) == 5
    assert await bus_r(dut, 0x028) == 0x00010002
    # second START with INJECT off: errors, first error, passes and DONE are cleared
    await bus_w(dut, 0x020, 1)
    assert await bus_r(dut, 0x02C) == 0
    assert await bus_r(dut, 0x030) == FFFF
    st = await bus_r(dut, 0x028, cmp=False)
    assert st & 3 == 1 and (st >> 16) == 0, f"status after restart {st:#x}"
    assert int(dut.led.value) == 1
    assert await bus_r(dut, 0x020) == 0
    await wait_done(dut, 1)
    model_finish()
    assert await bus_r(dut, 0x028) == 0x00010002
    assert await bus_r(dut, 0x02C) == 0
    assert await bus_r(dut, 0x030) == FFFF
    await bus_w(dut, 0x024, 2)
    await bus_w(dut, 0x020, 3)
    await wait_done(dut, 2)
    model_finish()
    assert await bus_r(dut, 0x028) == 0x00020002
    assert await bus_r(dut, 0x02C) == 2
    assert await bus_r(dut, 0x030) == 5
    await check_state(dut)


# req: REQ-19b, REQ-19c, REQ-19d, REQ-25b, REQ-12
@cocotb.test()
async def test_reset_behaviour(dut):
    await init(dut)
    await bus_w(dut, 0x010, 0x155)
    await bus_w(dut, 0x018, 0xCAFEF00D)
    await bus_w(dut, 0x010, 0x10)
    await bus_w(dut, 0x018, 0x0BADF00D)
    await bus_w(dut, 0x008, 0xA5A5A5A5)
    await bus_w(dut, 0x010, 0x155)
    await bus_w(dut, 0x01C, 1)
    await bus_w(dut, 0x024, 0x77)
    await bus_w(dut, 0x020, 2)
    await pulse_reset(dut, 3)
    for off, v in RESET_VALUES.items():
        got = await bus_r(dut, off)
        assert got == v, f"after rst 0x{off:03x} = {got:#x}, expected {v:#x}"
    # RAM unchanged by rst
    await bus_w(dut, 0x010, 0x155)
    assert await bus_r(dut, 0x018) == 0xCAFEF00D
    await bus_w(dut, 0x010, 0x10)
    assert await bus_r(dut, 0x018) == 0x0BADF00D
    await bus_w(dut, 0x010, 0x11)
    await bus_r(dut, 0x018)                       # compared with the model
    # reset after a finished run with errors: status, errors, first error cleared
    await bus_w(dut, 0x020, 3)
    await wait_done(dut, 1)
    model_finish()
    assert await bus_r(dut, 0x02C) == 1
    await pulse_reset(dut, 2)
    for off, v in RESET_VALUES.items():
        got = await bus_r(dut, off)
        assert got == v, f"after 2nd rst 0x{off:03x} = {got:#x}, expected {v:#x}"
    assert int(dut.led.value) == 0
    # reset in the middle of a run
    await bus_w(dut, 0x020, 1)
    await ClockCycles(dut.clk, 3000)
    assert int(dut.led.value) == 1
    dut.rst.value = 1
    await tick(dut, 3)
    dut.rst.value = 0
    await tick(dut, 2)
    M.reset()
    for _ in range(3):
        await ClockCycles(dut.clk, 100)
        assert int(dut.led.value) == 0, "march must stop on rst"
    for off, v in RESET_VALUES.items():
        got = await bus_r(dut, off)
        assert got == v, f"after mid-run rst 0x{off:03x} = {got:#x}, expected {v:#x}"
    # RAM content is unspecified now: rewrite it so the model stays in step
    await fill_ram(dut, [0] * 1024)


# req: REQ-14b, REQ-15b, REQ-17, REQ-12, REQ-13
@cocotb.test()
async def test_march_long_run(dut):
    # 200 passes in the first seed; fewer in the other seeds (P2_LONG=0) to keep the run time down
    passes = 200 if os.environ.get("P2_LONG", "1") == "1" else 5
    await init(dut)
    await bus_w_raw(dut, 0x024, passes)
    await bus_w_raw(dut, 0x020, 1)
    await wait_done(dut, passes, chunk=2000)
    st = await bus_r_raw(dut, 0x028)
    assert st == (passes << 16) | 2, f"status {st:#x}"
    assert await bus_r_raw(dut, 0x02C) == 0, "no errors expected without fault"
    assert await bus_r_raw(dut, 0x030) == FFFF
    assert int(dut.led.value) == 2
    await bus_w_raw(dut, 0x01C, 1)
    await bus_w_raw(dut, 0x010, 0)
    for i in range(1024):
        assert await bus_r_raw(dut, 0x018, hold=False) == 0, f"RAM[{i}] not 0 after run"
    await pulse_reset(dut, 3)
    await fill_ram(dut, [0] * 1024)              # keep the model in step (RTL RAM is zero already)


# req: REQ-28
@cocotb.test()
async def test_sfp_tx_disable(dut):
    await init(dut)
    if not hasattr(dut, "sfp_tx_disable"):
        dut._log.warning("core has no sfp_tx_disable port: driven by the top (analysis)")
        return
    for _ in range(20):
        await RisingEdge(dut.clk)
        await Timer(1, "ns")
        assert int(dut.sfp_tx_disable.value) == 1
    dut.rst.value = 1
    await tick(dut, 3)
    await Timer(1, "ns")
    assert int(dut.sfp_tx_disable.value) == 1
    dut.rst.value = 0
    await tick(dut, 3)
    M.reset()


# req: REQ-03, REQ-04, REQ-05, REQ-06, REQ-06b, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-12b, REQ-12c, REQ-12d, REQ-14, REQ-15, REQ-19c, REQ-19d, REQ-22, REQ-22b, REQ-25, REQ-09d
@cocotb.test()
async def test_random_traffic(dut):
    await init(dut)
    seed = int(getattr(cocotb, "RANDOM_SEED", 1))
    rng = random.Random(seed)

    def rdata():
        r = rng.random()
        if r < 0.15:
            return 0
        if r < 0.3:
            return FFFF
        if r < 0.4:
            return 1 << rng.randrange(32)
        return rng.getrandbits(32)

    def raddr():
        r = rng.random()
        if r < 0.15:
            return 1023
        if r < 0.25:
            return 0
        if r < 0.3:
            return 1022
        return rng.randrange(1024)

    unm = [0x00C, 0x034, 0x038, 0x040, 0x100, 0x7FC, 0xFFC, 0x3C, 0x800]
    for _ in range(1500):
        op = rng.randrange(16)
        if op == 0:
            await bus_w(dut, 0x008, rdata())
        elif op == 1:
            await bus_w(dut, 0x010, raddr() | (rng.getrandbits(22) << 10))
        elif op == 2:
            await bus_w(dut, 0x01C, rng.getrandbits(32))
        elif op == 3:
            await bus_w(dut, 0x020, rng.choice([0, 2]))
        elif op == 4:
            await bus_w(dut, 0x024, rng.choice([0, 1, 2, 0xFFFF, rng.getrandbits(32)]))
        elif op == 5:
            await bus_w(dut, 0x018, rdata())
        elif op in (6, 7):
            await bus_r(dut, 0x018)
        elif op == 8:
            await bus_r(dut, 0x014)
        elif op == 9:
            await bus_r(dut, rng.choice([0x000, 0x008, 0x010, 0x01C, 0x020, 0x024, 0x028, 0x02C, 0x030]))
        elif op == 10:
            await bus_w(dut, rng.choice(unm + [0x000, 0x004, 0x014, 0x028, 0x02C, 0x030]), rdata())
        elif op == 11:
            await bus_r(dut, rng.choice(unm))
        elif op == 12:
            await bus_r_raw(dut, 0x004)
        elif op == 13:
            if rng.random() < 0.3:
                await pulse_reset(dut, rng.choice([1, 2, 5]))
        else:
            await bus_w(dut, 0x018, rdata())
            await bus_r(dut, 0x018)
    await check_state(dut)
    # one march with random host traffic during BUSY
    await bus_w(dut, 0x01C, 0)
    await bus_w(dut, 0x024, rng.choice([0, 1]))
    inject = rng.choice([0, 1])
    await bus_w(dut, 0x020, 1 | (inject << 1))
    n = 0
    for _ in range(40):
        if not (int(dut.led.value) & 1):
            break
        op = rng.randrange(8)
        if op == 0:
            await bus_w(dut, 0x010, raddr())
        elif op == 1:
            await bus_r(dut, 0x010)
        elif op == 2:
            await bus_r(dut, 0x014)
        elif op == 3:
            await bus_w(dut, 0x018, rdata())
        elif op == 4:
            await bus_r(dut, 0x018)
        elif op == 5:
            await bus_w(dut, 0x008, rdata())
            await bus_r(dut, 0x008)
        elif op == 6:
            await bus_r(dut, rng.choice(unm))
        else:
            await bus_r(dut, 0x000)
        n += 1
        await ClockCycles(dut.clk, rng.randrange(50, 400))
    assert n >= 5
    await wait_done(dut, 1)
    model_finish()
    await check_state(dut)
    await bus_w(dut, 0x01C, 0)
    for _ in range(64):
        await bus_w(dut, 0x010, rng.randrange(1024))
        assert await bus_r(dut, 0x018) == 0
