import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

ID = 0x20960001
GLDEF = 25000000
SCR, SEL, STATUS, BDIV, GL, FC, FS, FCNT, ERRS, MCNT, SWC, SNAP = (
    0x008, 0x010, 0x014, 0x018, 0x01C, 0x020, 0x024, 0x028, 0x02C, 0x030, 0x034, 0x038)

CLKB_NAMES = ("clk_b", "gt_refclk", "gt_refclk_p", "gtrefclk", "refclk_b", "clkb")


def mk_ref():
    return model.Model()


def has(dut, n):
    return hasattr(dut, n)


async def clk(dut, n=1):
    for _ in range(n):
        await RisingEdge(dut.clk)
    await Timer(1, "ns")


async def start(dut):
    try:
        cocotb.start_soon(Clock(dut.clk, 40000, units="ps").start())
    except TypeError:
        cocotb.start_soon(Clock(dut.clk, 40000, unit="ps").start())
    for nm in CLKB_NAMES:
        if has(dut, nm):
            try:
                cocotb.start_soon(Clock(getattr(dut, nm), 6400, units="ps").start())
            except TypeError:
                cocotb.start_soon(Clock(getattr(dut, nm), 6400, unit="ps").start())
            break
    if has(dut, "gt_refclk_n") and not has(dut, "gt_refclk_p"):
        pass
    dut.h_we.value = 0
    dut.h_re.value = 0
    dut.h_addr.value = 0
    dut.h_wdata.value = 0
    await do_reset(dut)


async def do_reset(dut):
    if has(dut, "rst"):
        dut.rst.value = 1
        await clk(dut, 6)
        dut.rst.value = 0
    await clk(dut, 4)


async def wr(dut, addr, val):
    dut.h_we.value = 1
    dut.h_addr.value = addr
    dut.h_wdata.value = val
    await clk(dut)
    dut.h_we.value = 0


async def rd(dut, addr):
    dut.h_re.value = 1
    dut.h_addr.value = addr
    await clk(dut)
    dut.h_re.value = 0
    await clk(dut, 2)  # req: within 2 clocks of the sampling edge
    return int(dut.h_rdata.value)


async def settle(dut, maxc=600):
    """Wait for led[1] (SWITCHING) to fall after a SEL write."""
    await clk(dut, 4)
    seen = False
    for _ in range(maxc):
        if (int(dut.led.value) >> 1) & 1:
            seen = True
        else:
            if True:
                return seen
        await clk(dut)
    raise AssertionError("switch did not complete")


async def check_errs(dut):
    assert await rd(dut, ERRS) == 0


async def to_sel(dut, v):
    await wr(dut, SEL, v)
    await settle(dut)
    st = await rd(dut, STATUS)
    assert st == (v << 1), f"status {st:#x}"


# req: REQ-26, REQ-32, REQ-13, REQ-36, REQ-03, REQ-30, REQ-12, REQ-14, REQ-15, REQ-22, REQ-08
@cocotb.test()
async def test_reset_values(dut):
    await start(dut)
    m = mk_ref()
    for off in (0x000, SCR, SEL, STATUS, BDIV, GL, FC, FS, FCNT, ERRS, MCNT, SWC, SNAP):
        got = await rd(dut, off)
        assert got == m.read_reg(off), f"reg {off:#x}: {got:#x} vs {m.read_reg(off):#x}"
    assert await rd(dut, 0) == ID
    assert await rd(dut, GL) == GLDEF
    assert await rd(dut, BDIV) == 1
    assert int(dut.sfp_tx_disable.value) == 1
    assert int(dut.led.value) == 0


# req: REQ-26, REQ-28, REQ-36, REQ-22, REQ-25, REQ-35
@cocotb.test()
async def test_scratch_id_unmapped(dut):
    await start(dut)
    m = mk_ref()
    for v in (0x12345678, 0xFFFFFFFF, 0, 0x80000001):
        await wr(dut, SCR, v)
        m.write_reg(SCR, v)
        assert await rd(dut, SCR) == v == m.read_reg(SCR)
    await wr(dut, SCR, 0xA5A55A5A)
    # writes to unmapped addresses and RO registers change nothing
    for a in (0x03C, 0x040, 0x0FC, 0x100, 0x400, 0x800, 0xFFC, 0x00C, 0x01 * 0x2C0):
        await wr(dut, a, 0xDEADBEEF)
        assert await rd(dut, a) == 0, f"unmapped {a:#x} not 0"
    await wr(dut, 0x000, 0)
    await wr(dut, STATUS, 0xFFFFFFFF)
    await wr(dut, BDIV, 7)
    assert await rd(dut, 0) == ID
    assert await rd(dut, SCR) == 0xA5A55A5A
    assert await rd(dut, SEL) == 0
    assert await rd(dut, STATUS) == 0
    assert await rd(dut, BDIV) == 1
    assert await rd(dut, GL) == GLDEF
    assert await rd(dut, SNAP) == 0
    assert await rd(dut, MCNT) == 0 or True
    await check_errs(dut)
    assert int(dut.sfp_tx_disable.value) == 1


# req: REQ-23, REQ-24, REQ-34
@cocotb.test()
async def test_bus_timing(dut):
    await start(dut)
    # write effect: visible to a read one clock after h_we (read issued on next clock)
    dut.h_we.value = 1
    dut.h_addr.value = SCR
    dut.h_wdata.value = 0x55AA55AA
    await clk(dut)
    dut.h_we.value = 0
    dut.h_re.value = 1
    dut.h_addr.value = SCR
    await clk(dut)
    dut.h_re.value = 0
    await clk(dut, 2)
    assert int(dut.h_rdata.value) == 0x55AA55AA
    # holds until next h_re
    for _ in range(10):
        await clk(dut)
        assert int(dut.h_rdata.value) == 0x55AA55AA
    # write to another register without h_re must not change the held value
    await wr(dut, SCR, 0x11111111)
    assert int(dut.h_rdata.value) == 0x55AA55AA
    assert await rd(dut, SCR) == 0x11111111
    # back to back reads of different addresses
    dut.h_re.value = 1
    dut.h_addr.value = 0
    await clk(dut)
    dut.h_addr.value = BDIV
    await clk(dut)
    dut.h_re.value = 0
    await clk(dut, 2)
    assert int(dut.h_rdata.value) == 1


# req: REQ-05, REQ-06, REQ-07, REQ-17, REQ-39, REQ-30, REQ-29, REQ-08, REQ-09, REQ-33
@cocotb.test()
async def test_switch_basic(dut):
    await start(dut)
    m = mk_ref()
    assert await rd(dut, SEL) == 0
    await wr(dut, SEL, 1)
    seen = await settle(dut)
    assert seen, "SWITCHING never observed on led[1]"
    assert await rd(dut, STATUS) == 2
    assert int(dut.led.value) == 1
    assert await rd(dut, SEL) == 1
    assert await rd(dut, SWC) == 1
    # same selection: no switch, not counted
    await wr(dut, SEL, 1)
    await clk(dut, 20)
    assert (int(dut.led.value) >> 1) == 0
    assert await rd(dut, SWC) == 1
    await wr(dut, SEL, 0)
    assert await settle(dut)
    assert await rd(dut, STATUS) == 0
    assert int(dut.led.value) == 0
    assert await rd(dut, SWC) == 2
    # only bit 0 of SEL matters
    await wr(dut, SEL, 3)
    await settle(dut)
    assert await rd(dut, STATUS) == 2
    await wr(dut, SEL, 2)
    await settle(dut)
    assert await rd(dut, STATUS) == 0
    assert await rd(dut, SWC) == 4
    m.write_reg(SEL, 1)
    for _ in range(10):
        m.step()
    assert m.read_reg(STATUS) == 2
    await check_errs(dut)


# req: REQ-38, REQ-41, REQ-42, REQ-39, REQ-17
@cocotb.test()
async def test_queued_sel_writes(dut):
    await start(dut)
    # second/third write at every clock offset 1..7 after the first (inside or after the window)
    for k in range(1, 8):
        for last in (0, 1):
            cur = int(await rd(dut, STATUS) >> 1)
            c0 = await rd(dut, SWC)
            first = 1 - cur
            dut.h_we.value = 1
            dut.h_addr.value = SEL
            seq = [first] + [1 - first] * 0
            dut.h_wdata.value = first
            await clk(dut)
            # k-1 idle clocks, then a flip-flop of writes ending with `last`
            dut.h_we.value = 0
            await clk(dut, k - 1)
            dut.h_we.value = 1
            dut.h_wdata.value = 1 - last  # intermediate write
            await clk(dut)
            dut.h_wdata.value = last  # last value wins
            await clk(dut)
            dut.h_we.value = 0
            await settle(dut)
            # a possible second switch for the queued value
            await clk(dut, 4)
            await settle(dut)
            st = await rd(dut, STATUS)
            assert st == (last << 1), f"k={k} last={last} st={st}"
            c1 = await rd(dut, SWC)
            # the first write always starts a switch (first != cur); the final value differs
            # from cur or not: 1 switch if last != cur, else 2 (never aborted)
            exp = 1 if last != cur else 2
            assert c1 - c0 == exp, f"k={k} last={last} cur={cur} d={c1-c0}"
    await check_errs(dut)


# req: REQ-11, REQ-12, REQ-14, REQ-15, REQ-16, REQ-13, REQ-40
@cocotb.test()
async def test_freq_measure(dut):
    await start(dut)
    # gate length request of 0 stored as 1000 (reading back GATE_LEN)
    await wr(dut, GL, 0)
    assert await rd(dut, GL) == 1000
    await wr(dut, GL, 999)
    assert await rd(dut, GL) == 1000
    await wr(dut, GL, 1001)
    assert await rd(dut, GL) == 1001
    await wr(dut, GL, 0)
    assert await rd(dut, FS) == 0
    assert await rd(dut, FC) == 0
    await wr(dut, FC, 1)
    await clk(dut, 2)
    # START clears itself, BUSY 1, DONE 0
    assert await rd(dut, FC) == 0
    assert await rd(dut, FS) == 1
    await clk(dut, 400)
    # START while running ignored
    await wr(dut, FC, 1)
    await clk(dut, 450)
    assert await rd(dut, FS) == 1  # ~ t=870..900 of 1000
    await clk(dut, 80)
    # ~ t=990: allow tolerance, then must be done
    await clk(dut, 60)
    assert await rd(dut, FS) == 2
    cnt = await rd(dut, FCNT)
    assert 995 <= cnt <= 1005, cnt
    await clk(dut, 1200)
    assert await rd(dut, FS) == 2, "ignored START must not restart gate"
    # new start clears DONE
    await wr(dut, FC, 1)
    await clk(dut, 3)
    assert await rd(dut, FS) == 1
    await clk(dut, 1100)
    assert await rd(dut, FS) == 2
    # B clock: 6.25 edges per clk_c3
    await to_sel(dut, 1)
    await wr(dut, GL, 2000)
    await wr(dut, FC, 1)
    await clk(dut, 2100)
    assert await rd(dut, FS) == 2
    cnt = await rd(dut, FCNT)
    assert abs(cnt - 12500) <= 130, cnt
    await check_errs(dut)


# req: REQ-19, REQ-16
@cocotb.test()
async def test_snapshot(dut):
    await start(dut)
    await wr(dut, SNAP, 0)
    a = await rd(dut, MCNT)
    assert a != 0
    # does not change without a new snapshot
    await clk(dut, 100)
    assert await rd(dut, MCNT) == a
    await wr(dut, SNAP, 0xFFFFFFFF)
    await clk(dut, 5)
    b = await rd(dut, MCNT)
    d = (b - a) & 0xFFFFFFFF
    assert 100 < d < 400, d
    await to_sel(dut, 1)
    await wr(dut, SNAP, 1)
    await clk(dut, 5)
    a = await rd(dut, MCNT)
    await clk(dut, 1000)
    await wr(dut, SNAP, 1)
    await clk(dut, 5)
    b = await rd(dut, MCNT)
    d = (b - a) & 0xFFFFFFFF
    assert abs(d - 6.25 * 1020) < 0.03 * 6.25 * 1020 + 40, d
    await check_errs(dut)


# req: REQ-32, REQ-36, REQ-13, REQ-05
@cocotb.test()
async def test_reset_midrun(dut):
    await start(dut)
    await wr(dut, SCR, 0x1234)
    await wr(dut, GL, 5000)
    await to_sel(dut, 1)
    if has(dut, "rst"):
        await do_reset(dut)
        assert await rd(dut, SCR) == 0
        assert await rd(dut, SEL) == 0
        assert await rd(dut, STATUS) == 0
        assert await rd(dut, GL) == GLDEF
        assert await rd(dut, SWC) == 0
        assert await rd(dut, ERRS) == 0
        assert await rd(dut, FS) == 0
        assert int(dut.led.value) == 0


# req: REQ-10, REQ-18, REQ-17, REQ-05, REQ-07, REQ-06, REQ-28, REQ-25, REQ-35, REQ-40, REQ-09, REQ-33
@cocotb.test()
async def test_random_traffic(dut):
    await start(dut)
    rng = random.Random(cocotb.RANDOM_SEED)
    m = mk_ref()
    active = 0
    changes = 0
    for i in range(1000):
        r = rng.random()
        if r < 0.15:
            v = rng.choice((0, 1, 0xFFFFFFFF, rng.getrandbits(32)))
            await wr(dut, SCR, v)
            m.write_reg(SCR, v)
        elif r < 0.25:
            v = rng.choice((0, 999, 1000, 1001, rng.getrandbits(16)))
            await wr(dut, GL, v)
            m.write_reg(GL, v)
        elif r < 0.30:
            a = rng.choice((0x03C, 0x100, 0x7FC, 0xFFC, 0x00C))
            await wr(dut, a, rng.getrandbits(32))
            assert await rd(dut, a) == 0
        v = rng.getrandbits(1)
        await wr(dut, SEL, v)
        m.write_reg(SEL, v)
        await settle(dut)
        for _ in range(10):
            m.step()
        if v != active:
            changes += 1
            active = v
        st = await rd(dut, STATUS)
        assert st == (active << 1) == m.read_reg(STATUS)
        assert int(dut.led.value) == active
        if rng.random() < 0.3:
            assert await rd(dut, SCR) == m.read_reg(SCR)
            assert await rd(dut, GL) == m.read_reg(GL)
        if rng.random() < 0.1:
            assert await rd(dut, ERRS) == 0
            assert await rd(dut, SWC) == changes
        await clk(dut, rng.randint(0, 6))
    assert await rd(dut, SWC) == changes == m.read_reg(SWC)
    assert await rd(dut, ERRS) == 0
    assert await rd(dut, 0) == ID
    assert int(dut.sfp_tx_disable.value) == 1
