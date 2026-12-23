"""cocotb bench for the p1 clock-frequency-meter register core, checked against model.py.

Toplevel is the register core (ref_clk domain `clk`, measured `c3_clk`, host port h_*).
Small parameters keep the bench fast; the model takes the same values.
Timing is checked against the spec latencies, not cycle-exactly: the c3_clk phase is
asynchronous, so COUNT is compared to the model with a +-2 edge tolerance.
"""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

PARAMS = dict(DEFAULT_GATE_LEN=2000, LED0_HALF_PERIOD_CYCLES=20, LED1_HALF_PERIOD_CYCLES=200)
REF_PS = 6400      # 156.25 MHz
C3_PS = 40000      # 25 MHz
GATE_DEFAULT = PARAMS["DEFAULT_GATE_LEN"]
H0, H1 = PARAMS["LED0_HALF_PERIOD_CYCLES"], PARAMS["LED1_HALF_PERIOD_CYCLES"]
ID = 0x20910001

A_ID, A_BUILD, A_SCR, A_GL, A_CTRL, A_ST, A_CNT, A_GA, A_MD = 0x00, 0x04, 0x08, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24


def mk_model():
    return model.Model(**PARAMS)


def _clock(sig, ps):
    try:
        return Clock(sig, ps, unit="ps")
    except TypeError:
        return Clock(sig, ps, units="ps")


class Bus:
    def __init__(self, dut):
        self.dut = dut
        self.n = 0
        self.errors = []
        self.mon = True

    async def tick(self, k=1):
        for _ in range(k):
            await RisingEdge(self.dut.clk)
            self.n += 1

    async def settle(self):
        await Timer(1, "ps")

    async def start(self):
        d = self.dut
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        d.rst.value = 1
        cocotb.start_soon(_clock(d.clk, REF_PS).start())
        cocotb.start_soon(_clock(d.c3_clk, C3_PS).start())
        await self.tick(20)
        d.rst.value = 0
        await self.tick(3)
        await self.settle()
        cocotb.start_soon(self.monitor())

    async def monitor(self):
        d = self.dut
        while True:
            await RisingEdge(d.clk)
            if self.mon and int(d.sfp_tx_disable.value) != 1:
                self.errors.append("sfp_tx_disable != 1 at tick %d" % self.n)

    def finish(self):
        assert not self.errors, self.errors[:3]

    async def wr(self, addr, val):
        d = self.dut
        d.h_addr.value = addr
        d.h_wdata.value = val & 0xFFFFFFFF
        d.h_we.value = 1
        await self.tick()
        d.h_we.value = 0
        await self.tick()

    async def rd(self, addr, hold=True):
        d = self.dut
        d.h_addr.value = addr
        d.h_re.value = 1
        await self.tick()
        d.h_re.value = 0
        d.h_addr.value = (addr ^ 0x7C) & 0xFFF   # address change must not disturb held data
        await self.tick(2)
        await self.settle()
        v = int(d.h_rdata.value)
        if hold:
            await self.tick(3)
            await self.settle()
            assert int(d.h_rdata.value) == v, "h_rdata not held after h_re"
        return v

    async def chk(self, addr, exp, msg=""):
        v = await self.rd(addr)
        assert v == exp, "%s read 0x%X = 0x%X, expected 0x%X" % (msg, addr, v, exp)


def close(a, b, tol=2):
    return abs(a - b) <= tol


async def measure(b, m, ctrl, interfere=False):
    """START via CTRL write (ctrl bit 0 must be 1); poll STATUS; compare all results with the model."""
    assert ctrl & 1, "measure() needs a START in ctrl"
    d = b.dut
    G = m.gate_len
    prev_count, prev_ga, prev_meas = m.count, m.gate_actual, m.meas
    t0 = b.n
    await b.wr(A_CTRL, ctrl)
    m.write_reg(A_CTRL, ctrl)
    assert m.busy
    d.h_addr.value = A_ST
    d.h_re.value = 1
    skip, polls, done_n = 4, 0, None
    interfered = False
    while True:
        await b.tick()
        await b.settle()
        if skip:
            skip -= 1
            continue
        st = int(d.h_rdata.value) & 3
        polls += 1
        if st == 2:
            done_n = b.n
            break
        assert st == 1, "STATUS %d during gate (BUSY expected, DONE clear)" % st
        assert b.n - t0 <= G + 120, "gate never finished"
        if interfere and not interfered and polls == 10:
            interfered = True
            d.h_re.value = 0
            await b.wr(A_GL, 7777)
            m.write_reg(A_GL, 7777)
            await b.wr(A_CTRL, ctrl | 1)
            m.write_reg(A_CTRL, ctrl | 1)
            await b.chk(A_GL, G, "GATE_LEN during busy")
            await b.chk(A_CTRL, ctrl & 2, "CTRL during busy")
            await b.chk(A_CNT, prev_count, "COUNT during busy")
            await b.chk(A_GA, prev_ga, "GATE_ACTUAL during busy")
            await b.chk(A_MD, prev_meas, "MEAS_DONE during busy")
            await b.chk(A_ST, 1, "STATUS during busy")
            d.h_addr.value = A_ST
            d.h_re.value = 1
            skip = 4
    d.h_re.value = 0
    elapsed = done_n - t0
    slack = 100 if interfere else 30
    assert G <= elapsed <= G + slack, "gate time %d for GATE_LEN %d" % (elapsed, G)
    n = 0
    while m.busy:
        m.step({"h_we": 0, "h_re": 0})
        n += 1
        assert n < G + 10
    await b.tick(2)
    await b.chk(A_ST, 2, "STATUS after done")
    cnt = await b.rd(A_CNT)
    assert close(cnt, m.count), "COUNT %d model %d" % (cnt, m.count)
    await b.chk(A_GA, m.gate_actual, "GATE_ACTUAL")
    assert m.gate_actual == G
    await b.chk(A_MD, m.meas, "MEAS_DONE")
    await b.chk(A_CTRL, ctrl & 2, "CTRL")
    await b.chk(A_GL, m.gate_len, "GATE_LEN")
    return cnt


# req: REQ-02, REQ-18, REQ-34, REQ-38, REQ-24, REQ-25, REQ-28, REQ-17, REQ-19
@cocotb.test()
async def test_reset_and_id(dut):
    b = Bus(dut)
    await b.start()
    m = mk_model()
    await b.chk(A_ID, ID, "ID")
    assert m.read_reg(A_ID) == ID
    bld = await b.rd(A_BUILD)       # BUILD is the bitstream stamp (0 in simulation); read must be defined
    assert bld == m.read_reg(A_BUILD)
    await b.chk(A_SCR, 0, "SCRATCH reset")
    # simulation value of DEFAULT_GATE_LEN is the small bench override of 156250000
    await b.chk(A_GL, m.read_reg(A_GL), "GATE_LEN reset")
    assert m.read_reg(A_GL) == GATE_DEFAULT
    for a in (A_CTRL, A_ST, A_CNT, A_GA, A_MD):
        await b.chk(a, 0, "reset value 0x%X" % a)
    assert len(dut.led) == 2
    for _ in range(3 * H1 + 50):       # LED_EN = 0 after reset: both LEDs 0
        await b.tick()
        assert int(dut.led.value) == 0
    b.finish()


# req: REQ-19, REQ-35, REQ-23, REQ-37, REQ-26, REQ-22, REQ-36, REQ-05, REQ-18
@cocotb.test()
async def test_register_map(dut):
    b = Bus(dut)
    await b.start()
    m = mk_model()
    for v in (0xFFFFFFFF, 0, 0xA5A5A5A5, 0x5A5A5A5A, 0x80000000, 1, 0x12345678):
        await b.wr(A_SCR, v)
        m.write_reg(A_SCR, v)
        await b.chk(A_SCR, v, "SCRATCH")
        assert m.read_reg(A_SCR) == v
    for i in range(32):
        await b.wr(A_SCR, 1 << i)
        await b.chk(A_SCR, 1 << i, "SCRATCH walking")
    await b.wr(A_SCR, 0xCAFEF00D)
    m.write_reg(A_SCR, 0xCAFEF00D)
    # byte-address low bits are ignored: decode on h_addr[11:2]
    for lo in (1, 2, 3):
        await b.chk(A_SCR + lo, 0xCAFEF00D, "alias SCRATCH")
        await b.chk(A_ID + lo, ID, "alias ID")
    # RO registers ignore writes
    for a in (A_ID, A_BUILD, A_ST, A_CNT, A_GA, A_MD):
        before = await b.rd(a)
        await b.wr(a, 0xFFFFFFFF)
        await b.chk(a, before, "RO write ignored 0x%X" % a)
    # unmapped addresses read 0 and ignore writes
    unm = [0x00C, 0x028, 0x02C, 0x030, 0x040, 0x080, 0x100, 0x400, 0x800, 0xFF0, 0xFFC]
    for a in unm:
        await b.wr(a, 0xFFFFFFFF)
    for a in unm:
        await b.chk(a, 0, "unmapped 0x%X" % a)
    await b.chk(A_SCR, 0xCAFEF00D, "SCRATCH after unmapped writes")
    await b.chk(A_GL, GATE_DEFAULT, "GATE_LEN after unmapped writes")
    await b.chk(A_CTRL, 0, "CTRL after unmapped writes")
    await b.chk(A_ST, 0, "STATUS after unmapped writes")
    # CTRL: bit 1 LED_EN stored, bit 0 never reads back as 1
    await b.wr(A_CTRL, 2)
    await b.chk(A_CTRL, 2, "CTRL LED_EN")
    await b.wr(A_CTRL, 0)
    await b.chk(A_CTRL, 0, "CTRL clear")
    # reads of every register 0x00-0x24 match the model
    for a in (A_ID, A_SCR, A_GL, A_CTRL, A_ST, A_CNT, A_GA, A_MD):
        await b.chk(a, m.read_reg(a), "model compare 0x%X" % a)
    b.finish()


# req: REQ-21, REQ-22, REQ-36
@cocotb.test()
async def test_write_read_latency(dut):
    b = Bus(dut)
    await b.start()
    d = dut
    for addr, val, rb in ((A_SCR, 0x600DF00D, 0x600DF00D), (A_GL, 4321, 4321), (A_CTRL, 2, 2)):
        # write at edge N, read request at edge N+1 must already see the new value
        d.h_addr.value = addr
        d.h_wdata.value = val
        d.h_we.value = 1
        await b.tick()
        d.h_we.value = 0
        d.h_re.value = 1
        await b.tick()
        d.h_re.value = 0
        await b.tick(2)
        await b.settle()
        assert int(d.h_rdata.value) == rb, "write not visible 1 clock after h_we (0x%X)" % addr
    # back-to-back reads of different registers: value follows each request within 2 clocks
    await b.wr(A_SCR, 0x11112222)
    for a, e in ((A_ID, ID), (A_SCR, 0x11112222), (A_ID, ID), (A_GL, 4321)):
        d.h_addr.value = a
        d.h_re.value = 1
        await b.tick()
        d.h_re.value = 0
        await b.tick(2)
        await b.settle()
        assert int(d.h_rdata.value) == e
    b.finish()


# req: REQ-03, REQ-30, REQ-19
@cocotb.test()
async def test_gate_len_clamp(dut):
    b = Bus(dut)
    await b.start()
    m = mk_model()
    for v in (0, 1, 5, 999, 1000, 1001, 1500, 5000, 0x7FFFFFFF):
        await b.wr(A_GL, v)
        m.write_reg(A_GL, v)
        exp = max(v, 1000)
        assert m.read_reg(A_GL) == exp
        await b.chk(A_GL, exp, "GATE_LEN write %d" % v)
    await b.wr(A_GL, 0)
    await b.chk(A_GL, 1000, "GATE_LEN clamp")
    b.finish()


# req: REQ-01, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-31, REQ-32, REQ-33, REQ-42
@cocotb.test()
async def test_measurement(dut):
    b = Bus(dut)
    await b.start()
    m = mk_model()
    # 1: default gate, with writes to GATE_LEN and START inside the gate (both must be ignored)
    c = await measure(b, m, 1, interfere=True)
    assert close(c, round(GATE_DEFAULT * 25e6 / 156.25e6), 3)
    # DONE stays set until next accepted START
    await b.tick(200)
    await b.chk(A_ST, 2, "DONE holds")
    # 2: other gate lengths, LED_EN set together with START, in each case MEAS_DONE increments
    for gl in (1000, 1001, 1500, 3333):
        await b.wr(A_GL, gl)
        m.write_reg(A_GL, gl)
        await measure(b, m, 3 if gl & 1 else 1, interfere=(gl == 1500))
        assert m.meas >= 2
    # a write below minimum gives a gate of 1000
    await b.wr(A_GL, 17)
    m.write_reg(A_GL, 17)
    await measure(b, m, 1)
    # START clears DONE: sample STATUS right after the START
    await b.wr(A_CTRL, 1)
    m.write_reg(A_CTRL, 1)
    await b.tick(3)
    await b.chk(A_ST, 1, "BUSY set, DONE cleared by START")
    while m.busy:
        m.step({"h_we": 0, "h_re": 0})
    await b.tick(1200)
    await b.chk(A_ST, 2, "done")
    await b.chk(A_MD, m.meas, "MEAS_DONE")
    # 3: repeatability: five measurements of the same gate differ by at most 3 edges
    await b.wr(A_GL, 2000)
    m.write_reg(A_GL, 2000)
    cs = [await measure(b, m, 1) for _ in range(5)]
    assert max(cs) - min(cs) <= 3, cs
    # ratio check: COUNT * 156.25 MHz / GATE_ACTUAL within 1/2000 + 1 edge of 25 MHz
    assert abs(cs[0] * 156.25e6 / 2000 - 25e6) <= 25e6 * 1.5 / 320
    b.finish()


# req: REQ-15, REQ-16, REQ-17, REQ-18, REQ-27
@cocotb.test()
async def test_leds(dut):
    b = Bus(dut)
    await b.start()
    assert len(dut.led) == 2
    for _ in range(2 * H1 + 10):
        await b.tick()
        assert int(dut.led.value) == 0
    await b.wr(A_CTRL, 2)
    await b.tick(3)
    t = {0: [], 1: []}
    prev = int(dut.led.value)
    for i in range(1800):
        await b.tick()
        cur = int(dut.led.value)
        for k in (0, 1):
            if ((cur ^ prev) >> k) & 1:
                t[k].append(i)
        prev = cur
    assert len(t[1]) >= 5 and len(t[0]) >= 10, t
    iv1 = [y - x for x, y in zip(t[1][1:], t[1][2:])]
    iv0 = [y - x for x, y in zip(t[0][1:], t[0][2:])]
    assert all(x == H1 for x in iv1), iv1                       # led[1]: every H1 ref_clk cycles
    ref0 = H0 * C3_PS / REF_PS                                  # led[0]: every H0 c3_clk cycles
    assert all(abs(x - ref0) <= 3 for x in iv0), (iv0, ref0)
    # LED_EN = 0 forces both LEDs to 0 whenever it is clear
    await b.wr(A_CTRL, 0)
    await b.tick(3)
    for _ in range(2 * H1 + 10):
        await b.tick()
        assert int(dut.led.value) == 0
    b.finish()


# req: REQ-01, REQ-03, REQ-04, REQ-06, REQ-12, REQ-19, REQ-21, REQ-22, REQ-23, REQ-26, REQ-31, REQ-37
@cocotb.test()
async def test_random_traffic(dut):
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    rng = random.Random(seed)
    b = Bus(dut)
    await b.start()
    m = mk_model()
    mapped = [A_ID, A_SCR, A_GL, A_CTRL, A_ST, A_CNT, A_GA, A_MD]

    def val32():
        return rng.choice([0, 1, 0xFFFFFFFF, rng.getrandbits(32), 0x80000000])

    for _ in range(120):
        op = rng.choice(["wscr", "wgl", "wro", "wunm", "rd", "rd", "rd", "ctrl", "meas"])
        lo = rng.randrange(4)
        if op == "wscr":
            v = val32()
            await b.wr(A_SCR | lo, v)
            m.write_reg(A_SCR, v)
        elif op == "wgl":
            v = rng.choice([0, 999, 1000, 1001, rng.randrange(0, 2600)])
            await b.wr(A_GL | lo, v)
            m.write_reg(A_GL, v)
        elif op == "wro":
            a = rng.choice([A_ID, A_BUILD, A_ST, A_CNT, A_GA, A_MD])
            await b.wr(a | lo, val32())
        elif op == "wunm":
            a = rng.choice([0xC, 0x28, 0x2C, 0x30, 0x7F0, rng.randrange(0x28, 0x1000) & ~3])
            await b.wr(a | lo, val32())
        elif op == "rd":
            a = rng.choice(mapped + [0xC, 0x28, rng.randrange(0x28, 0x1000)])
            v = await b.rd(a | lo)
            if (a >> 2) == 0xC >> 2 or a >= 0x28:
                assert v == 0, "unmapped read 0x%X" % a
            elif a == A_CNT:
                assert close(v, m.count), (v, m.count)
            else:
                assert v == m.read_reg(a), "read 0x%X: %X vs %X" % (a, v, m.read_reg(a))
        elif op == "ctrl":
            v = rng.choice([0, 2])
            await b.wr(A_CTRL | lo, v)
            m.write_reg(A_CTRL, v)
        else:
            await measure(b, m, rng.choice([1, 3]), interfere=rng.random() < 0.5)
    b.finish()
