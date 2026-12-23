"""cocotb bench for p4_fir_dsp_core, checked against model.py (blind model)."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

from model import Model

ID_VAL = 546570241
R_ID, R_BUILD, R_SCR = 0x00, 0x04, 0x08
R_CTRL, R_PUSH, R_POP, R_STAT, R_SAT, R_DONE = 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24
DEPTH = 1024
UNMAPPED = [0x00C, 0x028, 0x02C, 0x030, 0x040, 0x0FC, 0x100, 0x400, 0x800, 0xFFC]

_HEX = Path(__file__).resolve().parents[1] / "data" / "coeffs.hex"


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def load_coeffs():
    return [s16(int(t, 16)) for t in _HEX.read_text().split()][:32]


def ref_fir(xs, h):
    """Independent reference: exact sum, +0x4000, >>>15, sat16. Returns (ys, sat)."""
    ys, sat = [], 0
    for n in range(len(xs)):
        acc = 0
        for k in range(32):
            if n - k >= 0:
                acc += h[k] * s16(xs[n - k])
        y = (acc + 0x4000) >> 15
        if y > 32767:
            y, sat = 32767, sat + 1
        elif y < -32768:
            y, sat = -32768, sat + 1
        ys.append(y & 0xFFFF)
    return ys, sat


class Bus:
    def __init__(self, dut):
        self.dut = dut

    async def tick(self):
        await RisingEdge(self.dut.clk)
        await Timer(1, "ns")

    async def idle(self, n):
        for _ in range(n):
            await self.tick()

    async def write(self, addr, val):
        d = self.dut
        d.h_addr.value = addr
        d.h_wdata.value = val & 0xFFFFFFFF
        d.h_we.value = 1
        await self.tick()
        d.h_we.value = 0

    async def push_many(self, vals):
        d = self.dut
        d.h_addr.value = R_PUSH
        d.h_we.value = 1
        for v in vals:
            d.h_wdata.value = v & 0xFFFF
            await self.tick()
        d.h_we.value = 0

    async def read(self, addr):
        d = self.dut
        d.h_addr.value = addr
        d.h_re.value = 1
        await self.tick()
        d.h_re.value = 0
        await self.tick()
        await self.tick()
        return int(d.h_rdata.value)


async def power_up(dut):
    cocotb.start_soon(Clock(dut.clk, 40, "ns").start())
    if hasattr(dut, "clk_dp"):
        cocotb.start_soon(Clock(dut.clk_dp, 4, "ns").start())
    for n in ("h_we", "h_re", "h_addr", "h_wdata"):
        getattr(dut, n).value = 0
    bus = Bus(dut)
    if hasattr(dut, "rst"):
        dut.rst.value = 1
        await bus.idle(6)
        dut.rst.value = 0
        await bus.idle(3)
    else:
        await bus.idle(6)
    return bus


async def start(dut):
    """Clocks, reset (if the core has a rst port), clean model."""
    bus = await power_up(dut)
    m = Model()
    m.reset()
    await bus.write(R_CTRL, 1)
    await bus.write(R_SCR, 0)
    await bus.idle(4)
    return bus, m


async def settle(bus, m, limit=3000):
    """Wait until DUT idle and bring the model to completion."""
    await bus.idle(2)
    idle_reads = 0
    for _ in range(limit):
        s = await bus.read(R_STAT)
        if s & 1:
            idle_reads = 0
        else:
            idle_reads += 1
            if idle_reads >= 2:
                break
    else:
        assert False, "DUT stayed BUSY"
    for _ in range(100000):
        if not m.busy:
            break
        m.step()


async def run_and_wait(bus, m):
    await bus.write(R_CTRL, 2)
    m.write_reg(R_CTRL, 2)
    await settle(bus, m)


async def cmp_regs(bus, m, tag=""):
    for a, nm in ((R_STAT, "STATUS"), (R_SAT, "SAT_COUNT"), (R_DONE, "SAMPLES_DONE")):
        got = await bus.read(a)
        exp = m.read_reg(a)
        assert got == exp, f"{tag} {nm}: dut {got:#x} model {exp:#x}"


async def pop_n(bus, m, n):
    out = []
    for i in range(n):
        got = await bus.read(R_POP)
        exp = m.read_reg(R_POP)
        assert got == exp, f"OUT_POP #{i}: dut {got:#x} model {exp:#x}"
        out.append(got)
    return out


async def push_both(bus, m, vals):
    await bus.push_many(vals)
    for v in vals:
        m.write_reg(R_PUSH, v)


def lo16(vals):
    return [g & 0xFFFF for g in vals]


# req: REQ-21, REQ-25, REQ-27b, REQ-32, REQ-11, REQ-12b, REQ-13, REQ-16, REQ-17, REQ-17b, REQ-17c
@cocotb.test()
async def test_smoke_reset_values(dut):
    # first test: state is the power-up/reset state (rst pulsed if the core has the port)
    bus = await power_up(dut)
    m = Model()
    assert await bus.read(R_ID) == ID_VAL == 0x20940001
    assert await bus.read(R_SCR) == 0
    for a in (R_CTRL, R_PUSH, R_POP, R_STAT, R_SAT, R_DONE):
        assert await bus.read(a) == 0, f"reset value of {a:#x}"
    assert m.read_reg(R_STAT) == 0
    if hasattr(dut, "sfp_tx_disable"):
        assert int(dut.sfp_tx_disable.value) == 1
    if hasattr(dut, "led"):
        assert int(dut.led.value) & 1 == 0


# req: REQ-27, REQ-27b, REQ-25, REQ-21
@cocotb.test()
async def test_scratch_id(dut):
    bus, m = await start(dut)
    for v in (0, 0xFFFFFFFF, 0xA5A5A5A5, 0x5A5A5A5A, 0x80000000, 1, 0x12345678):
        await bus.write(R_SCR, v)
        m.write_reg(R_SCR, v)
        assert await bus.read(R_SCR) == v == m.read_reg(R_SCR)
    await bus.write(R_ID, 0xFFFFFFFF)
    assert await bus.read(R_ID) == ID_VAL
    for a in (R_STAT, R_SAT, R_DONE):
        await bus.write(a, 0xFFFFFFFF)
        assert await bus.read(a) == 0
    assert await bus.read(R_SCR) == 0x12345678
    # CLEAR does not touch SCRATCH or ID
    await bus.write(R_CTRL, 1)
    assert await bus.read(R_SCR) == 0x12345678
    assert await bus.read(R_ID) == ID_VAL


# req: REQ-22
@cocotb.test()
async def test_write_latency(dut):
    bus, m = await start(dut)
    d = dut
    # write at edge E0, read strobe on the very next clock sees the new value
    for v in (0x11111111, 0xDEADBEEF, 0x0):
        d.h_addr.value = R_SCR
        d.h_wdata.value = v
        d.h_we.value = 1
        await bus.tick()
        d.h_we.value = 0
        d.h_addr.value = R_SCR
        d.h_re.value = 1
        await bus.tick()
        d.h_re.value = 0
        await bus.tick()
        await bus.tick()
        assert int(d.h_rdata.value) == v
    d.h_addr.value = R_PUSH
    d.h_wdata.value = 0x1234
    d.h_we.value = 1
    await bus.tick()
    d.h_we.value = 0
    d.h_addr.value = R_STAT
    d.h_re.value = 1
    await bus.tick()
    d.h_re.value = 0
    await bus.tick()
    await bus.tick()
    assert (int(d.h_rdata.value) >> 4) & 0xFFF == 1


# req: REQ-23, REQ-23b
@cocotb.test()
async def test_read_latency_hold(dut):
    bus, m = await start(dut)
    d = dut
    await bus.write(R_SCR, 0xCAFEF00D)
    await bus.idle(2)
    for addr, exp in ((R_ID, ID_VAL), (R_SCR, 0xCAFEF00D)):
        d.h_addr.value = addr
        d.h_re.value = 1
        await bus.tick()          # edge sampling h_re
        d.h_re.value = 0
        await bus.tick()
        await bus.tick()          # 2 clocks after the h_re clock
        assert int(d.h_rdata.value) == exp, f"addr {addr:#x}"
        d.h_addr.value = R_ID
        for i in range(8):
            if i == 3:
                d.h_wdata.value = 0x55
                d.h_addr.value = R_SCR
                d.h_we.value = 1
            else:
                d.h_we.value = 0
            await bus.tick()
            assert int(d.h_rdata.value) == exp, "h_rdata must hold until next h_re"
        d.h_we.value = 0
        await bus.write(R_SCR, 0xCAFEF00D)
        await bus.idle(2)


# req: REQ-24, REQ-24b, REQ-11
@cocotb.test()
async def test_unmapped(dut):
    bus, m = await start(dut)
    await bus.write(R_SCR, 0x77)
    await push_both(bus, m, [5, 6])
    for a in UNMAPPED:
        assert await bus.read(a) == 0, f"unmapped read {a:#x}"
        await bus.write(a, 0xFFFFFFFF)
    assert await bus.read(R_SCR) == 0x77
    assert await bus.read(R_STAT) == m.read_reg(R_STAT) == (2 << 4)
    assert await bus.read(R_SAT) == 0 and await bus.read(R_DONE) == 0
    assert await bus.read(R_ID) == ID_VAL
    await bus.write(R_CTRL, 0)
    assert await bus.read(R_PUSH) == 0
    assert await bus.read(R_CTRL) == 0
    await bus.write(R_PUSH, 7)
    assert (await bus.read(R_STAT) >> 4) & 0xFFF == 3


# req: REQ-12b, REQ-13, REQ-08
@cocotb.test()
async def test_ctrl_selfclear(dut):
    bus, m = await start(dut)
    for v in (1, 2, 3, 0xFFFFFFFC, 0):
        await bus.write(R_CTRL, v)
        assert await bus.read(R_CTRL) == 0
        await bus.idle(3)
    await push_both(bus, m, [100, 200])
    await bus.write(R_CTRL, 2)
    m.write_reg(R_CTRL, 2)
    assert await bus.read(R_CTRL) == 0
    await settle(bus, m)
    assert await bus.read(R_CTRL) == 0
    await cmp_regs(bus, m, "after run")


# req: REQ-01, REQ-03, REQ-08, REQ-15, REQ-18, REQ-34, REQ-19, REQ-04
@cocotb.test()
async def test_impulse(dut):
    bus, m = await start(dut)
    h = load_coeffs()
    assert h == [h[31 - k] for k in range(32)]
    xs = [0x7FFF] + [0] * 63
    await push_both(bus, m, xs)
    assert (await bus.read(R_STAT) >> 4) & 0xFFF == 64
    await run_and_wait(bus, m)
    ys, _ = ref_fir(xs, h)
    got = await pop_n(bus, m, 64)
    assert lo16(got) == ys
    assert all(g & 0x80000000 for g in got)
    # first 32 outputs equal the coefficients (tap 0 first), samples before the impulse are 0
    for k in range(32):
        assert abs(s16(ys[k]) - h[k]) <= 1
    assert await bus.read(R_DONE) == 64


# req: REQ-03, REQ-04, REQ-19, REQ-10
@cocotb.test()
async def test_step(dut):
    bus, m = await start(dut)
    h = load_coeffs()
    xs = [0x2000] * 100 + [0xE000] * 60
    await push_both(bus, m, xs)
    await run_and_wait(bus, m)
    ys, sat = ref_fir(xs, h)
    got = await pop_n(bus, m, len(xs))
    assert lo16(got) == ys
    await cmp_regs(bus, m, "step")
    assert await bus.read(R_SAT) == sat


# req: REQ-10, REQ-03
@cocotb.test()
async def test_saturation(dut):
    bus, m = await start(dut)
    h = load_coeffs()
    sgn = [(32767 if v >= 0 else -32768) & 0xFFFF for v in h]
    xs = (sgn * 3) + [0x7FFF, 0x8000] * 20 + [0x8000] * 40
    xs += [(~v) & 0xFFFF for v in sgn] * 2
    await push_both(bus, m, xs)
    await run_and_wait(bus, m)
    ys, sat = ref_fir(xs, h)
    assert sat > 0
    got = await pop_n(bus, m, len(xs))
    assert lo16(got) == ys
    assert await bus.read(R_SAT) == sat == m.read_reg(R_SAT)
    assert 32767 in [s16(y) for y in ys] and -32768 in [s16(y) for y in ys]
    await bus.write(R_CTRL, 1)
    m.write_reg(R_CTRL, 1)
    assert await bus.read(R_SAT) == 0


# req: REQ-09, REQ-19, REQ-03, REQ-08, REQ-18, REQ-34, REQ-04
@cocotb.test()
async def test_chunked_random_history(dut):
    bus, m = await start(dut)
    h = load_coeffs()
    rnd = random.Random(cocotb.RANDOM_SEED)
    xs = [0x7FFF] + [0] * 31 + [0x4000] * 40 + [rnd.getrandbits(16) for _ in range(10000)]
    allout = []
    pos = 0
    sizes = [1000] * (len(xs) // 1000) + ([len(xs) % 1000] if len(xs) % 1000 else [])
    for sz in sizes:
        part = xs[pos:pos + sz]
        pos += sz
        await push_both(bus, m, part)
        await run_and_wait(bus, m)
        got = await pop_n(bus, m, sz)
        allout += lo16(got)
        assert await bus.read(R_DONE) == pos
    ys, sat = ref_fir(xs, h)
    assert allout == ys
    assert await bus.read(R_SAT) == sat == m.read_reg(R_SAT)
    assert await bus.read(R_DONE) == len(xs)


# req: REQ-12, REQ-04, REQ-32
@cocotb.test()
async def test_clear_history_and_fifos(dut):
    bus, m = await start(dut)
    h = load_coeffs()
    rnd = random.Random(cocotb.RANDOM_SEED + 1)
    xs = [rnd.getrandbits(16) for _ in range(200)]
    await push_both(bus, m, xs)
    await run_and_wait(bus, m)
    await push_both(bus, m, xs[:50])  # input FIFO and output FIFO both non-empty
    await cmp_regs(bus, m, "before clear")
    await bus.write(R_CTRL, 1)
    m.write_reg(R_CTRL, 1)
    assert await bus.read(R_STAT) == 0
    assert await bus.read(R_SAT) == 0
    assert await bus.read(R_DONE) == 0
    assert await bus.read(R_POP) == 0
    ys = [0x7FFF] + [0] * 40
    await push_both(bus, m, ys)
    await run_and_wait(bus, m)
    ref, _ = ref_fir(ys, h)
    got = await pop_n(bus, m, len(ys))
    assert lo16(got) == ref
    await cmp_regs(bus, m, "after clear run")


# req: REQ-07, REQ-14, REQ-14b, REQ-17b, REQ-08
@cocotb.test()
async def test_input_fifo_capacity(dut):
    bus, m = await start(dut)
    h = load_coeffs()
    rnd = random.Random(cocotb.RANDOM_SEED + 2)
    xs = [rnd.getrandbits(16) for _ in range(DEPTH)]
    await push_both(bus, m, xs[:DEPTH - 1])
    assert (await bus.read(R_STAT) >> 4) & 0xFFF == DEPTH - 1
    await push_both(bus, m, [xs[-1]])
    st = await bus.read(R_STAT)
    assert (st >> 4) & 0xFFF == DEPTH == 1024
    assert st == m.read_reg(R_STAT)
    await push_both(bus, m, [0x1111, 0x2222, 0x3333])  # ignored when full
    st = await bus.read(R_STAT)
    assert (st >> 4) & 0xFFF == DEPTH
    await run_and_wait(bus, m)
    ys, sat = ref_fir(xs, h)  # the extras must not appear
    got = await pop_n(bus, m, DEPTH)
    assert lo16(got) == ys
    assert await bus.read(R_DONE) == DEPTH
    assert await bus.read(R_STAT) == 0


# req: REQ-07b, REQ-17c, REQ-33, REQ-34, REQ-08
@cocotb.test()
async def test_output_fifo_full_room(dut):
    bus, m = await start(dut)
    h = load_coeffs()
    rnd = random.Random(cocotb.RANDOM_SEED + 3)
    xs = [rnd.getrandbits(16) for _ in range(DEPTH)]
    await push_both(bus, m, xs)
    await run_and_wait(bus, m)
    st = await bus.read(R_STAT)
    assert (st >> 20) & 0xFFF == DEPTH and st == m.read_reg(R_STAT)
    # second batch with the output FIFO full: RUN processes nothing
    xs2 = [rnd.getrandbits(16) for _ in range(DEPTH)]
    await push_both(bus, m, xs2)
    await run_and_wait(bus, m)
    await bus.idle(30)
    st = await bus.read(R_STAT)
    assert st == m.read_reg(R_STAT)
    assert (st >> 4) & 0xFFF == DEPTH and (st & 1) == 0
    assert await bus.read(R_DONE) == DEPTH
    # free 10 slots: RUN processes only 10, the rest stay
    ref_all, _ = ref_fir(xs + xs2, h)
    got = await pop_n(bus, m, 10)
    assert lo16(got) == ref_all[:10]
    await run_and_wait(bus, m)
    st = await bus.read(R_STAT)
    assert st == m.read_reg(R_STAT)
    assert (st >> 4) & 0xFFF == DEPTH - 10 and (st >> 20) & 0xFFF == DEPTH
    assert await bus.read(R_DONE) == DEPTH + 10
    # drain and run again: remaining samples processed in order, nothing lost
    for _ in range(3):
        await pop_n(bus, m, 500)
        await run_and_wait(bus, m)
    await cmp_regs(bus, m, "drain")
    assert await bus.read(R_DONE) == m.read_reg(R_DONE)
    while m.outq:
        await pop_n(bus, m, 1)
    assert await bus.read(R_POP) == 0


# req: REQ-15, REQ-16
@cocotb.test()
async def test_pop_empty_and_order(dut):
    bus, m = await start(dut)
    for _ in range(3):
        assert await bus.read(R_POP) == 0
    assert (await bus.read(R_STAT)) == 0
    await push_both(bus, m, [0x7FFF, 0x0000, 0x8000, 0x1234])
    await run_and_wait(bus, m)
    got = await pop_n(bus, m, 4)
    assert all(g & 0x80000000 for g in got)
    assert await bus.read(R_POP) == 0
    assert (await bus.read(R_STAT) >> 20) & 0xFFF == 0


# req: REQ-17, REQ-35, REQ-08, REQ-33, REQ-34, REQ-05
@cocotb.test()
async def test_run_while_busy(dut):
    bus, m = await start(dut)
    rnd = random.Random(cocotb.RANDOM_SEED + 4)
    xs = [rnd.getrandbits(16) for _ in range(DEPTH)]
    await push_both(bus, m, xs[:1000])
    await run_and_wait(bus, m)
    await pop_n(bus, m, 476)          # 524 outputs left, room 500
    await push_both(bus, m, xs)
    room = DEPTH - 524
    await bus.write(R_CTRL, 2)
    m.write_reg(R_CTRL, 2)
    st = await bus.read(R_STAT)
    assert st & 1 == 1, "BUSY set right after RUN"
    if hasattr(dut, "led"):
        assert int(dut.led.value) & 1 == 1, "led[0] shows BUSY"
    # RUN written while BUSY is ignored (at two different clocks)
    await bus.write(R_CTRL, 2)
    await bus.idle(7)
    await bus.write(R_CTRL, 2)
    clocks = 0
    while True:
        s = await bus.read(R_STAT)
        clocks += 3
        if not s & 1:
            break
        assert clocks < 400, "run never finished"
    # 500 samples at one per clk_dp (10 per clk_25) plus pipeline/crossing margin
    assert clocks <= 50 + 80, f"throughput: {clocks} clk_25 clocks for 500 samples"
    for _ in range(10000):
        if not m.busy:
            break
        m.step()
    await cmp_regs(bus, m, "after ignored RUN")
    assert await bus.read(R_DONE) == 1000 + room
    # nothing is latched: after freeing room no run starts by itself
    await pop_n(bus, m, 100)
    await bus.idle(60)
    st = await bus.read(R_STAT)
    assert st & 1 == 0 and st == m.read_reg(R_STAT)
    assert await bus.read(R_DONE) == 1000 + room
    if hasattr(dut, "led"):
        assert int(dut.led.value) & 1 == 0


# req: REQ-35b, REQ-12, REQ-04
@cocotb.test()
async def test_clear_while_busy(dut):
    bus, m = await start(dut)
    h = load_coeffs()
    rnd = random.Random(cocotb.RANDOM_SEED + 5)
    xs = [rnd.getrandbits(16) for _ in range(DEPTH)]
    await push_both(bus, m, xs)
    for delay in (0, 5, 30):
        await bus.write(R_CTRL, 2)
        m.write_reg(R_CTRL, 2)
        await bus.idle(delay)
        await bus.write(R_CTRL, 1)  # CLEAR while BUSY, at clock `delay` of the run
        m.write_reg(R_CTRL, 1)
        assert await bus.read(R_STAT) == 0, f"delay {delay}: stopped at once"
        assert await bus.read(R_DONE) == 0
        assert await bus.read(R_SAT) == 0
        await bus.idle(120)
        assert await bus.read(R_STAT) == 0, "run must not resume or push results"
        assert await bus.read(R_DONE) == 0
        assert await bus.read(R_POP) == 0
        await push_both(bus, m, xs)
    await bus.write(R_CTRL, 1)
    m.write_reg(R_CTRL, 1)
    ys = [0x7FFF] + [0] * 40
    await push_both(bus, m, ys)
    await run_and_wait(bus, m)
    ref, _ = ref_fir(ys, h)
    got = await pop_n(bus, m, len(ys))
    assert lo16(got) == ref


# req: REQ-17, REQ-17b, REQ-17c, REQ-03
@cocotb.test()
async def test_busy_led_and_status_bits(dut):
    bus, m = await start(dut)
    rnd = random.Random(cocotb.RANDOM_SEED + 6)
    xs = [rnd.getrandbits(16) for _ in range(300)]
    await push_both(bus, m, xs)
    st = await bus.read(R_STAT)
    assert st == (300 << 4) and st & 1 == 0
    await bus.write(R_CTRL, 2)
    m.write_reg(R_CTRL, 2)
    st = await bus.read(R_STAT)
    assert st & 1 == 1
    assert st & 0xE == 0
    await settle(bus, m)
    st = await bus.read(R_STAT)
    assert st == (300 << 20) and st == m.read_reg(R_STAT)


# req: REQ-03, REQ-08, REQ-09, REQ-10, REQ-12, REQ-14, REQ-14b, REQ-15, REQ-18, REQ-24, REQ-27, REQ-33, REQ-34, REQ-35
@cocotb.test()
async def test_random_traffic(dut):
    bus, m = await start(dut)
    rnd = random.Random(cocotb.RANDOM_SEED)
    for it in range(120):
        op = rnd.choice(["push", "push", "push", "run", "run", "pop", "pop", "status",
                         "scratch", "unmapped", "clear", "pushrun"])
        if op in ("push", "pushrun"):
            n = rnd.choice([1, 3, 20, 100, 400])
            cls = rnd.choice(["rand", "max", "min", "zero", "small"])
            if cls == "rand":
                vals = [rnd.getrandbits(16) for _ in range(n)]
            elif cls == "max":
                vals = [0x7FFF if rnd.random() < 0.8 else 0x8000 for _ in range(n)]
            elif cls == "min":
                vals = [0x8000] * n
            elif cls == "zero":
                vals = [0] * n
            else:
                vals = [rnd.randint(-50, 50) & 0xFFFF for _ in range(n)]
            await push_both(bus, m, vals)
            if op == "pushrun":
                await run_and_wait(bus, m)
        elif op == "run":
            await run_and_wait(bus, m)
        elif op == "pop":
            n = min(rnd.choice([1, 5, 50, 300]), len(m.outq) + 2)
            await pop_n(bus, m, n)
        elif op == "status":
            await cmp_regs(bus, m, f"it{it}")
        elif op == "scratch":
            v = rnd.getrandbits(32)
            await bus.write(R_SCR, v)
            m.write_reg(R_SCR, v)
            assert await bus.read(R_SCR) == v
        elif op == "unmapped":
            a = rnd.choice(UNMAPPED)
            await bus.write(a, rnd.getrandbits(32))
            assert await bus.read(a) == 0
        elif op == "clear":
            await bus.write(R_CTRL, 1)
            m.write_reg(R_CTRL, 1)
            await cmp_regs(bus, m, f"clear it{it}")
    await settle(bus, m)
    await cmp_regs(bus, m, "final")
    while m.outq:
        await pop_n(bus, m, 1)
    assert await bus.read(R_POP) == 0
