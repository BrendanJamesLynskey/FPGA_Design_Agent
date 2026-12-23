"""cocotb bench for p4_fir_dsp_core against model.py (register-port level)."""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

CLK_NS = 40
ID = 546570241
SAT_MAX, SAT_MIN = 0x7FFF, 0x8000


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, CLK_NS, units="ns").start())
    if hasattr(dut, "dp_clk"):
        cocotb.start_soon(Clock(dut.dp_clk, CLK_NS // 10, units="ns").start())
    dut.h_we.value = 0
    dut.h_re.value = 0
    dut.h_addr.value = 0
    dut.h_wdata.value = 0
    dut.rst.value = 1
    for _ in range(8):
        await RisingEdge(dut.clk)
    dut.rst.value = 0
    for _ in range(4):
        await RisingEdge(dut.clk)
    m = Model()
    m.reset()
    return m


async def wr(dut, addr, val):
    dut.h_we.value = 1
    dut.h_addr.value = addr
    dut.h_wdata.value = val & 0xFFFFFFFF
    await RisingEdge(dut.clk)
    dut.h_we.value = 0


async def rd(dut, addr):
    dut.h_re.value = 1
    dut.h_addr.value = addr
    await RisingEdge(dut.clk)
    dut.h_re.value = 0
    await RisingEdge(dut.clk)
    await RisingEdge(dut.clk)
    await Timer(1, units="ns")
    return int(dut.h_rdata.value)


def m_pop(m):
    return m.step({"h_re": 1, "h_addr": 24})["h_rdata"]


def m_run(m):
    m.write_reg(16, 2)
    guard = 0
    while m.busy and guard < 100000:
        m.step()
        guard += 1
    return m.done


async def dut_run(dut, m, timeout=6000):
    """RUN on both; wait until DUT matches model done count and is idle."""
    before = m.done
    await wr(dut, 16, 2)
    after = m_run(m)
    if after == before:
        for _ in range(40):
            await RisingEdge(dut.clk)
        return 0
    for i in range(timeout):
        st = await rd(dut, 28)
        if (st & 1) == 0 and await rd(dut, 36) == after:
            return i
    raise AssertionError("RUN did not finish")


async def push(dut, m, x):
    await wr(dut, 20, x & 0xFFFF)
    m.write_reg(20, x & 0xFFFF)


async def push_many(dut, m, xs):
    for x in xs:
        await push(dut, m, x)


async def pop_check(dut, m, n):
    for k in range(n):
        got = await rd(dut, 24)
        exp = m_pop(m)
        assert got == exp, f"pop {k}: got {got:#x} exp {exp:#x}"


async def check_regs(dut, m):
    for off in (0, 8, 28, 32, 36):
        got = await rd(dut, off)
        exp = m.read_reg(off)
        assert got == exp, f"reg {off:#x}: got {got:#x} exp {exp:#x}"


async def drain(dut, m):
    n = (m.read_reg(28) >> 20) & 0xFFF
    await pop_check(dut, m, n)


def rnd_samples(rng, n):
    out = []
    while len(out) < n:
        if rng.random() < 0.1:
            v = rng.choice([0x7FFF, 0x8000])
            out += [v] * rng.randint(3, 12)
        else:
            out.append(rng.getrandbits(16))
    return out[:n]


# req: REQ-39, REQ-41, REQ-42, REQ-33, REQ-32, REQ-45
@cocotb.test()
async def test_reset_and_common_regs(dut):
    m = await setup(dut)
    assert await rd(dut, 0) == ID
    assert await rd(dut, 8) == 0
    assert await rd(dut, 28) == 0
    assert await rd(dut, 32) == 0
    assert await rd(dut, 36) == 0
    assert await rd(dut, 24) == 0
    assert int(dut.sfp_tx_disable.value) == 1
    assert int(dut.led.value) == 0
    for v in (0xDEADBEEF, 0xFFFFFFFF, 0x80000001, 0, 0x12345678):
        await wr(dut, 8, v)
        assert await rd(dut, 8) == v
        assert int(dut.sfp_tx_disable.value) == 1
    # 4-byte steps: neighbouring words are distinct registers
    await wr(dut, 8, 0xA5A5A5A5)
    assert await rd(dut, 0) == ID
    assert await rd(dut, 12) == 0


# req: REQ-34, REQ-35, REQ-36
@cocotb.test()
async def test_bus_timing_and_hold(dut):
    m = await setup(dut)
    # write at edge N, read issued at edge N+1 sees the new value
    dut.h_we.value = 1
    dut.h_addr.value = 8
    dut.h_wdata.value = 0xCAFEF00D
    await RisingEdge(dut.clk)
    dut.h_we.value = 0
    dut.h_re.value = 1
    dut.h_addr.value = 8
    await RisingEdge(dut.clk)
    dut.h_re.value = 0
    await RisingEdge(dut.clk)
    await RisingEdge(dut.clk)
    await Timer(1, units="ns")
    assert int(dut.h_rdata.value) == 0xCAFEF00D
    # holds until next h_re, even while other registers are written
    await wr(dut, 8, 0x11111111)
    for _ in range(6):
        await RisingEdge(dut.clk)
        await Timer(1, units="ns")
        assert int(dut.h_rdata.value) == 0xCAFEF00D
    await wr(dut, 20, 5)
    await RisingEdge(dut.clk)
    await Timer(1, units="ns")
    assert int(dut.h_rdata.value) == 0xCAFEF00D
    assert await rd(dut, 0) == ID
    for _ in range(4):
        await RisingEdge(dut.clk)
    await Timer(1, units="ns")
    assert int(dut.h_rdata.value) == ID
    # back to back reads at different addresses
    assert await rd(dut, 8) == 0x11111111


# req: REQ-37, REQ-38
@cocotb.test()
async def test_unmapped(dut):
    m = await setup(dut)
    await wr(dut, 8, 0x55AA55AA)
    await push(dut, m, 123)
    for a in (0x028, 0x02C, 0x030, 0x00C, 0x01 * 0x40, 0x100, 0x400, 0x800, 0xFFC, 0x03C):
        assert await rd(dut, a) == 0, hex(a)
        await wr(dut, a, 0xFFFFFFFF)
    for a in (0x028, 0x02C, 0x00C, 0x100, 0xFFC):
        assert await rd(dut, a) == 0
    m.write_reg(8, 0x55AA55AA)
    await check_regs(dut, m)  # nothing changed, input FIFO still has 1 sample
    assert (await rd(dut, 28)) >> 4 & 0xFFF == 1
    # writes to RO registers change nothing
    await wr(dut, 0, 0)
    await wr(dut, 4, 0xFFFFFFFF)
    await wr(dut, 28, 0xFFFFFFFF)
    await wr(dut, 32, 0xFFFFFFFF)
    await wr(dut, 36, 0xFFFFFFFF)
    await check_regs(dut, m)


# req: REQ-01, REQ-03, REQ-09, REQ-19, REQ-20, REQ-23, REQ-24, REQ-48, REQ-25, REQ-04
@cocotb.test()
async def test_impulse_step(dut):
    m = await setup(dut)
    imp = [0x4000] + [0] * 63
    await push_many(dut, m, imp)
    st = await rd(dut, 28)
    assert (st >> 4) & 0xFFF == 64 and st >> 20 == 0
    cyc = await dut_run(dut, m)
    await check_regs(dut, m)
    st = await rd(dut, 28)
    assert st >> 20 == 64 and (st >> 4) & 0xFFF == 0
    # coefficient check through the impulse response (tap 0 first), Q1.15
    coeffs = model._COEFFS
    for k in range(32):
        got = await rd(dut, 24)
        exp = m_pop(m)
        assert got == exp
        h = coeffs[k]
        h = h - 65536 if h & 0x8000 else h
        want = ((h * 0x4000 + 0x4000) >> 15) & 0xFFFF
        assert got == (0x80000000 | want), f"tap {k}: {got:#x}"
    await pop_check(dut, m, 32)
    # step; history persisted (zeros), full-scale-ish step
    await push_many(dut, m, [0x2000] * 64)
    await dut_run(dut, m)
    await drain(dut, m)
    await check_regs(dut, m)


# req: REQ-04
@cocotb.test()
async def test_throughput_one_per_dp_clk(dut):
    m = await setup(dut)
    rng = random.Random(7)
    await push_many(dut, m, rng_list(rng, 1000))
    await wr(dut, 16, 2)
    after = m_run(m)
    n = 0
    while True:
        st = await rd(dut, 28)
        n += 3
        if n > 8 and (st & 1) == 0:
            break
        assert n < 4000
    # 1000 samples at 10 per clk = 100 clk + latency (generous margin)
    assert n <= 100 + 60, f"run took about {n} clk"
    assert await rd(dut, 36) == after
    await drain(dut, m)


def rng_list(rng, n):
    return [rng.getrandbits(16) for _ in range(n)]


# req: REQ-10, REQ-14
@cocotb.test()
async def test_chunks_history(dut):
    m = await setup(dut)
    rng = random.Random(11)
    xs = rnd_samples(rng, 600)
    ref = Model()
    for x in xs:
        ref.write_reg(20, x)
    m_run(ref)
    expect = [ref.out.popleft() for _ in range(600)]
    got = []
    for c in range(6):
        await push_many(dut, m, xs[c * 100:(c + 1) * 100])
        await dut_run(dut, m)
        for _ in range(100):
            v = await rd(dut, 24)
            m_pop(m)
            got.append(v & 0xFFFF)
            assert v >> 31 == 1
    assert got == expect


# req: REQ-30, REQ-10, REQ-03, REQ-09, REQ-11
@cocotb.test()
async def test_random_traffic(dut):
    m = await setup(dut)
    try:
        seed = int(cocotb.RANDOM_SEED)
    except Exception:
        seed = 1
    rng = random.Random(seed)
    xs = rnd_samples(rng, 10000)
    for c in range(10):
        await push_many(dut, m, xs[c * 1000:(c + 1) * 1000])
        await dut_run(dut, m)
        await pop_check(dut, m, 1000)
        await check_regs(dut, m)
    assert m.sat > 0
    assert (await rd(dut, 32)) == m.sat
    assert int(dut.led.value) & 2


# req: REQ-07, REQ-08, REQ-17, REQ-18, REQ-24, REQ-48, REQ-26, REQ-27, REQ-28, REQ-29
@cocotb.test()
async def test_fifo_capacity(dut):
    m = await setup(dut)
    rng = random.Random(3)
    xs = rng_list(rng, 1024)
    await push_many(dut, m, xs)
    st = await rd(dut, 28)
    assert (st >> 4) & 0xFFF == 1024
    await push(dut, m, 0xBEEF)  # ignored when full
    st = await rd(dut, 28)
    assert (st >> 4) & 0xFFF == 1024
    await dut_run(dut, m)
    st = await rd(dut, 28)
    assert st >> 20 == 1024 and (st >> 4) & 0xFFF == 0
    await check_regs(dut, m)
    # output full: RUN processes nothing, input stays
    await push_many(dut, m, [1, 2, 3, 4, 5])
    await dut_run(dut, m)
    st = await rd(dut, 28)
    assert st >> 20 == 1024 and (st >> 4) & 0xFFF == 5 and not st & 1
    assert await rd(dut, 36) == 1024
    # free room 3: only 3 processed, 2 stay
    await pop_check(dut, m, 3)
    await dut_run(dut, m)
    st = await rd(dut, 28)
    assert st >> 20 == 1024 and (st >> 4) & 0xFFF == 2
    assert await rd(dut, 36) == 1027
    assert m.done == 1027
    # oldest outputs first, nothing overwritten
    await drain(dut, m)
    await check_regs(dut, m)
    # remaining 2 samples process afterwards
    await dut_run(dut, m)
    await drain(dut, m)
    await check_regs(dut, m)


# req: REQ-19, REQ-20, REQ-21, REQ-22
@cocotb.test()
async def test_out_pop(dut):
    m = await setup(dut)
    assert await rd(dut, 24) == 0
    assert await rd(dut, 24) == 0
    st = await rd(dut, 28)
    assert st >> 20 == 0
    await push_many(dut, m, [0x1000, 0x2000, 0x3000, 0x4000])
    # STATUS/other reads have no side effect
    for _ in range(3):
        await rd(dut, 28)
        await rd(dut, 36)
    await dut_run(dut, m)
    st = await rd(dut, 28)
    assert st >> 20 == 4
    await rd(dut, 28)
    assert (await rd(dut, 28)) >> 20 == 4
    for k in range(4):
        got = await rd(dut, 24)
        exp = m_pop(m)
        assert got == exp and got >> 31 == 1
        assert (await rd(dut, 28)) >> 20 == 3 - k
    # empty again: 0, bit31 clear, nothing removed
    assert await rd(dut, 24) == 0
    assert (await rd(dut, 28)) >> 20 == 0
    await push_many(dut, m, [0x100])
    await dut_run(dut, m)
    assert (await rd(dut, 28)) >> 20 == 1
    assert await rd(dut, 24) == (0x80000000 | m_pop(m) & 0xFFFF)
    assert await rd(dut, 24) == 0


# req: REQ-12, REQ-13, REQ-14, REQ-15, REQ-16
@cocotb.test()
async def test_clear(dut):
    m = await setup(dut)
    rng = random.Random(5)
    await push_many(dut, m, [0x7FFF] * 40 + rng_list(rng, 20))
    await dut_run(dut, m)
    await push_many(dut, m, [9, 8, 7])
    assert m.sat > 0 and m.done == 60
    assert await rd(dut, 32) == m.sat
    assert int(dut.led.value) & 2
    # CTRL reads 0 after RUN (self-clear) and after CLEAR
    assert await rd(dut, 16) == 0
    await wr(dut, 16, 1)
    m.write_reg(16, 1)
    assert await rd(dut, 16) == 0
    await check_regs(dut, m)
    st = await rd(dut, 28)
    assert st == 0
    assert await rd(dut, 24) == 0
    assert await rd(dut, 32) == 0 and await rd(dut, 36) == 0
    assert int(dut.led.value) == 0
    # history zeroed: an impulse gives the pure impulse response
    await push_many(dut, m, [0x4000] + [0] * 31)
    await dut_run(dut, m)
    await drain(dut, m)
    await check_regs(dut, m)
    # RUN with empty input does nothing and bit self-cleared
    await wr(dut, 16, 2)
    for _ in range(30):
        await RisingEdge(dut.clk)
    assert await rd(dut, 16) == 0
    assert (await rd(dut, 28)) & 1 == 0
    await check_regs(dut, m)


# req: REQ-14, REQ-10
@cocotb.test()
async def test_history_persists_then_clear(dut):
    m = await setup(dut)
    await push_many(dut, m, [0x7000] * 40)
    await dut_run(dut, m)
    await drain(dut, m)
    await push_many(dut, m, [0x7000] * 8)
    await dut_run(dut, m)  # history from previous run affects this one
    await drain(dut, m)
    await wr(dut, 16, 1)
    m.write_reg(16, 1)
    await push_many(dut, m, [0x7000] * 8)
    await dut_run(dut, m)
    await drain(dut, m)
    await check_regs(dut, m)


# req: REQ-11, REQ-15, REQ-43
@cocotb.test()
async def test_saturation_count(dut):
    m = await setup(dut)
    seq = [0x7FFF] * 30 + [0x8000] * 30 + [0x0100] * 10
    await push_many(dut, m, seq)
    await dut_run(dut, m)
    assert m.sat > 0
    assert await rd(dut, 32) == m.sat
    assert int(dut.led.value) & 2
    await drain(dut, m)
    await check_regs(dut, m)
    # flush the 32-tap history with zeros (the tail of the earlier run may
    # still saturate), then a quiet run must not move the count
    await push_many(dut, m, [0] * 40)
    await dut_run(dut, m)
    await drain(dut, m)
    s0 = m.sat
    assert await rd(dut, 32) == s0
    await push_many(dut, m, [0] * 80)
    await dut_run(dut, m)
    assert m.sat == s0
    assert await rd(dut, 32) == s0
    await wr(dut, 16, 1)
    m.write_reg(16, 1)
    assert await rd(dut, 32) == 0
    await RisingEdge(dut.clk)
    assert int(dut.led.value) == 0


# req: REQ-09, REQ-16, REQ-23, REQ-26, REQ-27
@cocotb.test()
async def test_busy_rules(dut):
    m = await setup(dut)
    rng = random.Random(21)
    xs = rng_list(rng, 1000)
    await push_many(dut, m, xs)
    await wr(dut, 16, 2)
    m_run(m)
    # BUSY becomes visible, led[0] follows it
    seen = False
    for _ in range(6):
        st = await rd(dut, 28)
        if st & 1:
            seen = True
            break
    # a 1000 sample run lasts >100 clk, so it must still be busy early on
    assert seen, "BUSY never seen"
    assert int(dut.led.value) & 1
    # RUN while busy ignored; IN_PUSH while busy accepted
    await wr(dut, 16, 2)
    await push(dut, m, 0x1234)
    await push(dut, m, 0x4321)
    for i in range(3000):
        st = await rd(dut, 28)
        if not st & 1:
            break
    assert not st & 1
    assert (st >> 4) & 0xFFF == 2, "pushes while busy kept, ignored RUN did not take them"
    assert await rd(dut, 36) == 1000
    assert int(dut.led.value) & 1 == 0
    await drain(dut, m)
    await check_regs(dut, m)


# req: REQ-13, REQ-15, REQ-16
@cocotb.test()
async def test_clear_aborts_run(dut):
    m = await setup(dut)
    rng = random.Random(23)
    await push_many(dut, m, rng_list(rng, 1000))
    await wr(dut, 16, 2)
    for _ in range(3):
        await RisingEdge(dut.clk)
    await wr(dut, 16, 1)
    m.write_reg(16, 1)
    for _ in range(30):
        await RisingEdge(dut.clk)
    st = await rd(dut, 28)
    assert st == 0, hex(st)
    assert await rd(dut, 36) == 0 and await rd(dut, 32) == 0
    assert await rd(dut, 24) == 0
    assert int(dut.led.value) == 0
    # design usable afterwards, history zeroed
    await push_many(dut, m, [0x4000] + [0] * 15)
    await dut_run(dut, m)
    await drain(dut, m)
    await check_regs(dut, m)
