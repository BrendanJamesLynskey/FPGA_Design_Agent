"""cocotb tests for uart_rx (see verif/testplan.yaml for the traceability)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cocotb  # noqa: E402
import model  # noqa: E402,F401  (the reference model; Bench steps it in lock-step with the DUT)

from uart_rx_bench import Bench  # noqa: E402


async def new_bench(dut):
    b = Bench(dut)
    assert isinstance(b.m, model.Model)
    await b.start()
    return b


# req: REQ-12, REQ-14, REQ-15, REQ-16, REQ-17
@cocotb.test()
async def test_reset_values(dut):
    b = await new_bench(dut)
    assert b.d[-1] == (0, 0, 0)
    await b.hold(5 * b.cpb)
    assert all(x == (0, 0, 0) for x in b.d)
    await b.send_frame(0xA5)
    await b.settle()
    assert b.d[-1][2] == 0xA5
    # one-clock reset clears data and keeps the pulses low
    await b.cycle(1, 1)
    assert b.d[-1] == (0, 0, 0)
    await b.hold(2 * b.cpb)
    assert all(x == (0, 0, 0) for x in b.d[-2 * b.cpb:])
    b.check()


# req: REQ-01, REQ-02, REQ-10, REQ-13, REQ-23
@cocotb.test()
async def test_all_bytes_back_to_back(dut):
    b = await new_bench(dut)
    await b.hold(4)
    for v in range(256):
        # stop bit is followed at once by the next start bit
        await b.send_frame(v)
    await b.settle()
    nv = sum(x[0] for x in b.d)
    assert nv == 256, nv
    b.check()


# req: REQ-02, REQ-23
@cocotb.test()
async def test_lsb_first_patterns(dut):
    b = await new_bench(dut)
    await b.hold(4)
    pats = (0x01, 0x80, 0x02, 0x40, 0x0F, 0xF0, 0x55, 0xAA)
    for v in pats:
        await b.send_frame(v)
        await b.hold(3)
    await b.settle()
    got = [x[2] for x in b.d if x[0]]
    assert got == list(pats), got
    b.check()


# req: REQ-11, REQ-01
@cocotb.test()
async def test_idle_gaps(dut):
    b = await new_bench(dut)
    c = b.cpb
    for i, gap in enumerate([1, 2, 3, c // 2, c - 1, c, c + 1, 3 * c + 5, 7 * c, 1, 0, 2]):
        await b.hold(gap)
        await b.send_frame((0x37 * i + 5) & 0xFF)
    await b.settle()
    b.check()


# req: REQ-03, REQ-04, REQ-22, REQ-13, REQ-05
@cocotb.test()
async def test_frame_error(dut):
    b = await new_bench(dut)
    await b.hold(3)
    await b.send_frame(0x3C)
    await b.hold(2)
    for v in (0x00, 0xFF, 0x81):
        await b.send_frame(v, stop=0)
        await b.hold(2)
        await b.send_frame(0xC3 ^ v)
        await b.hold(1)
    # frame errors one after another, with one clock of high between
    await b.send_frame(0x12, stop=0)
    await b.hold(1)
    await b.send_frame(0x34, stop=0)
    await b.hold(1)
    await b.send_frame(0x56)
    await b.settle()
    errs = sum(x[1] for x in b.d)
    assert errs == 5, errs
    assert all(not (x[0] and x[1]) for x in b.d)
    b.check()


# req: REQ-09, REQ-01, REQ-03
@cocotb.test()
async def test_pulse_window(dut):
    b = await new_bench(dut)
    c = b.cpb
    await b.hold(4)
    for v, stop in ((0x5A, 1), (0xA5, 0), (0xFF, 1), (0x00, 0), (0x00, 1)):
        await b.send_frame(v, stop)
        await b.hold(c)
    await b.settle()
    b.check()  # each pulse must lie in [centre-1, end of stop] (+- tolerance)


# req: REQ-06, REQ-07
@cocotb.test()
async def test_false_start(dut):
    b = await new_bench(dut)
    c = b.cpb
    await b.hold(4)
    for w in range(1, c // 2 - 4):
        # low for w clocks, well before the check at CLKS_PER_BIT/2: abandoned, no pulse
        n0 = sum(x[0] or x[1] for x in b.d)
        await b.hold(w, rx=0)
        await b.hold(c // 2 + 6)
        assert sum(x[0] or x[1] for x in b.d) == n0
        # the receiver is idle again: the next falling edge is accepted
        await b.send_frame(0x40 + w)
        await b.hold(2)
    await b.settle()
    b.check()


# req: REQ-06, REQ-07
@cocotb.test()
async def test_short_low_then_frame(dut):
    b = await new_bench(dut)
    c = b.cpb
    await b.hold(4)
    if c >= 8:
        # a low pulse that ends after the check is a start bit; the rest reads as all ones
        await b.hold(c // 2 + 4, rx=0)
        await b.hold(10 * c + 4)
        await b.send_frame(0x99)
    await b.settle()
    b.check()


# req: REQ-08, REQ-09, REQ-20
@cocotb.test()
async def test_sample_timing(dut):
    b = await new_bench(dut)
    c = b.cpb
    await b.hold(4)
    if c >= 12:
        for v in (0xA5, 0x5A, 0x00, 0xFF, 0x96):
            await b.send_narrow(v, 1)
            await b.hold(2)
        await b.send_narrow(0x3E, 0)
        await b.hold(2)
        # drift: start bit and bit 0 stretched or shrunk, total within +-2 clocks
        for a, d0 in ((1, 1), (-1, -1), (1, -1), (-2, 0), (2, 0)):
            byte = 0xC5
            lv = [0] * (c + a)
            for i in range(8):
                ln = c + (d0 if i == 0 else 0)
                lv += [(byte >> i) & 1] * ln
            lv += [1] * c
            await b.levels(lv)
            await b.hold(2)
    else:
        await b.send_frame(0xA5)
    await b.settle()
    b.check()


# req: REQ-20, REQ-08
@cocotb.test()
async def test_synchroniser(dut):
    b = await new_bench(dut)
    c = b.cpb
    await b.hold(4)
    if c >= 12:
        # one-clock glitches well away from the sample points are not seen
        for pos in (1, 2, c // 2 - 4, c // 2 + 4, c - 2):
            b.register("v")
            lv = b.frame_levels(0x6B)
            for i in range(8):
                k = c + i * c + pos
                lv[k] = 1 - lv[k]
            await b.levels(lv)
            await b.hold(2)
    else:
        await b.send_frame(0x6B)
    await b.send_frame(0x81)
    await b.settle()
    b.check()


# req: REQ-10, REQ-11
@cocotb.test()
async def test_short_stop_next_start(dut):
    b = await new_bench(dut)
    c = b.cpb
    await b.hold(4)
    if c >= 8:
        # stop bit high only to its centre + 3 clocks; the next start bit follows at once
        for v in (0x11, 0xEE, 0x7F):
            await b.send_frame(v, stoplen=c // 2 + 4)
    await b.send_frame(0x42)
    await b.settle()
    b.check()


# req: REQ-18, REQ-19, REQ-14, REQ-15
@cocotb.test()
async def test_reset_midframe(dut):
    b = await new_bench(dut)
    c = b.cpb
    p = 9 * c + c // 2 + 1  # model pulse offset from the first low clock
    await b.hold(4)
    n = 0
    # (a) reset held 3 clocks with rx high; byte 0xFF would otherwise give valid
    for off in range(1, 10 * c + 3):
        if abs(off - p) <= 5:
            continue
        lv = [0] * off if off <= c else [0] * c + [1] * (off - c)
        await b.levels(lv)
        for _ in range(3):
            await b.cycle(1, 1)
        await b.hold(2 * c + 4 if n % 8 == 0 else c // 2 + 6)
        n += 1
        if n % 8 == 1:
            await b.send_frame(0x5C)
            await b.hold(2)
    # (b) a single clock of reset while rx has been high for at least 3 clocks
    for off in range(c + 3, 10 * c + 3):
        if abs(off - p) <= 5:
            continue
        await b.levels([0] * c + [1] * (off - c))
        await b.cycle(1, 1)
        assert b.d[-1] == (0, 0, 0)
        await b.hold(c // 2 + 6)
        n += 1
        if n % 8 == 0:
            await b.send_frame(0xA6)
            await b.hold(2)
    await b.send_frame(0x77)
    await b.settle()
    b.check()


# req: REQ-21, REQ-01, REQ-10, REQ-11
@cocotb.test()
async def test_cpb_generic(dut):
    b = await new_bench(dut)
    await b.hold(3)
    for v in (0x00, 0xFF, 0xA5, 0x5A, 0x01, 0x80):
        await b.send_frame(v)
    await b.hold(5)
    await b.send_frame(0x3C, stop=0)
    await b.hold(2)
    await b.send_frame(0xE1)
    await b.settle()
    b.check()


# req: REQ-01, REQ-03, REQ-06, REQ-07, REQ-10, REQ-11, REQ-13, REQ-18, REQ-19, REQ-21
@cocotb.test()
async def test_random_traffic(dut):
    b = await new_bench(dut)
    c = b.cpb
    r = b.rng
    await b.hold(4)
    for _ in range(60):
        a = r.random()
        if a < 0.55:
            stop = 1 if r.random() < 0.85 else 0
            await b.send_frame(r.randrange(256), stop)
            gap = r.choice([0, 1, 2, 3, c // 2, c, 2 * c + r.randrange(c)])
            if stop == 0:
                gap = max(gap, 2)
            await b.hold(gap)
        elif a < 0.7:
            if c >= 12:
                await b.hold(r.randrange(1, c // 2 - 4), rx=0)
                await b.hold(c // 2 + 6)
        elif a < 0.85:
            # reset while idle
            await b.hold(r.randrange(3, c))
            for _ in range(r.randrange(1, 4)):
                await b.cycle(1, 1)
            await b.hold(c // 2 + 6)
        else:
            # reset in the middle of an all-ones frame (rx already high)
            off = r.randrange(c + 3, 9 * c)
            if abs(off - (9 * c + c // 2 + 1)) > 5:
                await b.levels([0] * c + [1] * (off - c))
                await b.cycle(1, 1)
                await b.hold(c // 2 + 6)
    await b.settle()
    b.check()
