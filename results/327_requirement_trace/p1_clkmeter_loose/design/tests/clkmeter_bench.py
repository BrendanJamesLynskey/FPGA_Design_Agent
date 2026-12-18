"""cocotb bench for the clk_ref/clk_c3 frequency meter register core, checked against model.py.

Conventions: inputs are driven at the falling edge of clk (clk_ref), the DUT samples at the
following rising edge E1.  A bus read drives h_re at F0 (sampled E1) and samples h_rdata at F2,
i.e. 2 clocks after the edge that saw h_re.  A write drives h_we at F0 (sampled E1) and the
register is updated at E1 (spec: one clock after h_we).

Readings named where the spec is open:
 * START written again in the 1-3 clocks after a first START (BUSY may not be visible yet):
   we assert the model's reading (the second START is ignored, the gate is not restarted) only
   through the robust consequences GATE_ACTUAL == GATE_LEN and MEAS_DONE + 1.
 * COUNT is compared with the ideal edge count within +-1 (spec) and with the model within +-2.
 * LED phase after enabling is not asserted, only the toggle interval.
"""
import sys
import random
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge

import model  # noqa: E402
from clkmeter_params import MODEL_PARAMS, REF_PERIOD_PS, C3_PERIOD_PS  # noqa: E402

ID, BUILD, SCRATCH, GATE, CTRL, STATUS, COUNT, ACTUAL, MEAS = 0, 4, 8, 16, 20, 24, 28, 32, 36
M32 = 0xFFFFFFFF
UNMAPPED = [0x00C, 0x028, 0x02C, 0x030, 0x03C, 0x040, 0x080, 0x100, 0x400, 0x800, 0xFFC]
GATE_DEFAULT = 156250000
DESIGN_ID = 0x20910001
# a status read sampled this many clocks after the START write edge, glen later: gate end (+2 start
# latency) + 4 clocks gate_to_done + margin
DONE_SAMPLE = 16


def _clock(sig, period):
    try:
        return Clock(sig, period, unit="ps")
    except TypeError:
        return Clock(sig, period, units="ps")


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.cyc = 0
        self.m = model.Model(**MODEL_PARAMS)
        self.has_sfp = hasattr(dut, "sfp_tx_disable")

    async def start(self):
        d = self.dut
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        d.rst.value = 1
        cocotb.start_soon(_clock(d.clk, REF_PERIOD_PS).start())
        cocotb.start_soon(_clock(d.clk_c3, C3_PERIOD_PS).start())
        await self.tick(5)
        d.rst.value = 0
        self.m = model.Model(**MODEL_PARAMS)
        self.m.reset()
        await self.tick(3)

    async def tick(self, n=1):
        d = self.dut
        for _ in range(n):
            await FallingEdge(d.clk)
            self.cyc += 1
            self.m.step()
            if self.has_sfp:
                assert int(d.sfp_tx_disable.value) == 1, "sfp_tx_disable must be 1 at all times"

    async def tick_to(self, c):
        while self.cyc < c:
            await self.tick(1)

    async def reset_pulse(self, n=3):
        d = self.dut
        d.rst.value = 1
        await self.tick(n)
        d.rst.value = 0
        self.m.reset()
        await self.tick(2)

    async def wr(self, addr, val, gap=1):
        d = self.dut
        d.h_addr.value = addr & 0xFFF
        d.h_wdata.value = val & M32
        d.h_we.value = 1
        self.m.write_reg(addr, val)
        await self.tick(1)
        d.h_we.value = 0
        if gap:
            await self.tick(gap)

    async def rd(self, addr):
        d = self.dut
        d.h_addr.value = addr & 0xFFF
        d.h_re.value = 1
        await self.tick(1)
        d.h_re.value = 0
        await self.tick(1)
        return int(d.h_rdata.value)

    async def rd_chk(self, addr, tol=0, label=""):
        v = await self.rd(addr)
        if addr == BUILD:
            v2 = await self.rd(BUILD)
            assert v == v2, "BUILD must be stable"
            return v
        exp = self.m.read_reg(addr)
        assert abs(v - exp) <= tol, f"{label} reg 0x{addr:03x}: rtl 0x{v:08x} model 0x{exp:08x}"
        return v

    async def poll_done(self, limit=700):
        # each poll costs 2 clocks; the gate may be up to ~1300 clocks away from its end
        for _ in range(limit):
            s = await self.rd(STATUS)
            if s & 2:
                return s
        raise AssertionError("DONE never set")

    async def check_all(self, label=""):
        for a in (ID, SCRATCH, GATE, CTRL, STATUS, ACTUAL, MEAS):
            await self.rd_chk(a, 0, label)
        await self.rd_chk(COUNT, 2, label)

    async def wait_done_sample(self, c_w, glen):
        """Idle until a status read issued now is sampled DONE_SAMPLE clocks after c_w + glen."""
        await self.tick_to(c_w + glen + DONE_SAMPLE - 2)

    async def measure(self, glen, strict=True):
        """One full measurement; returns (count, actual)."""
        exp_len = max(glen, 1000)
        await self.wr(GATE, glen)
        g = await self.rd(GATE)
        assert g == exp_len, f"GATE_LEN readback {g} != {exp_len}"
        md0 = await self.rd(MEAS)
        await self.wr(CTRL, 1 | (self.m.led_en << 1), gap=0)
        c_w = self.cyc
        if strict:
            await self.tick(2)
            s = await self.rd(STATUS)           # sampled at c_w+4: BUSY visible, DONE clear
            assert s == 1, f"BUSY not set (and DONE clear) 4 clocks after START: status {s}"
            await self.tick_to(c_w + exp_len - 12)
            s = await self.rd(STATUS)
            assert s == 1, f"gate must still be open 10 clocks before its end: {s}"
            await self.wait_done_sample(c_w, exp_len)
            s = await self.rd(STATUS)
            assert s == 2, f"BUSY clear, DONE set within {DONE_SAMPLE} clocks after gate end: {s}"
        else:
            await self.tick_to(c_w + exp_len - 12)
            await self.poll_done()
        actual = await self.rd(ACTUAL)
        count = await self.rd(COUNT)
        md1 = await self.rd(MEAS)
        assert actual == exp_len, f"GATE_ACTUAL {actual} != GATE_LEN {exp_len}"
        ideal = exp_len * 4 / 25.0
        assert abs(count - ideal) <= 1.0, f"COUNT {count} vs ideal {ideal}"
        assert (md1 - md0) & M32 == 1, f"MEAS_DONE {md0}->{md1}"
        assert not self.m.busy and self.m.done, "model not finished"
        assert self.m.actual == exp_len
        assert abs(count - self.m.count) <= 2, f"COUNT {count} model {self.m.count}"
        assert md1 == self.m.meas_done
        assert await self.rd(STATUS) == 2
        return count, actual


async def setup(dut):
    b = Bench(dut)
    await b.start()
    return b


# req: REQ-01, REQ-02, REQ-04, REQ-05, REQ-14, REQ-15, REQ-18
@cocotb.test()
async def test_reset_defaults(dut):
    b = await setup(dut)
    assert await b.rd(ID) == DESIGN_ID
    b1 = await b.rd(BUILD)
    assert b1 == await b.rd(BUILD)
    assert await b.rd(SCRATCH) == 0
    assert await b.rd(GATE) == GATE_DEFAULT
    assert await b.rd(CTRL) == 0              # LED_EN resets to 0, START reads 0
    assert await b.rd(STATUS) == 0
    assert await b.rd(COUNT) == 0
    assert await b.rd(ACTUAL) == 0
    assert await b.rd(MEAS) == 0
    await b.check_all("reset")
    for _ in range(400):                      # both LEDs 0 after reset until LED_EN written 1
        await b.tick(1)
        assert int(dut.led.value) == 0


# req: REQ-03, REQ-01, REQ-02
@cocotb.test()
async def test_scratch_and_ro(dut):
    b = await setup(dut)
    pats = [0, M32, 0x55555555, 0xAAAAAAAA, 0x12345678, 0x80000000, 1] + [1 << i for i in range(32)]
    for p in pats:
        await b.wr(SCRATCH, p)
        assert await b.rd(SCRATCH) == p
        assert await b.rd(ID) == DESIGN_ID
    # writes to read-only registers are ignored (assumption in spec.yaml)
    b0 = await b.rd(BUILD)
    for a in (ID, BUILD, STATUS, COUNT, ACTUAL, MEAS):
        await b.wr(a, M32)
    assert await b.rd(ID) == DESIGN_ID
    assert await b.rd(BUILD) == b0
    assert await b.rd(STATUS) == 0
    assert await b.rd(COUNT) == 0
    assert await b.rd(ACTUAL) == 0
    assert await b.rd(MEAS) == 0
    assert await b.rd(SCRATCH) == 1 << 31


# req: REQ-03, REQ-21
@cocotb.test()
async def test_bus_latency(dut):
    b = await setup(dut)
    d = dut
    # write at F0 (E1 samples), read issued right at F1: sees the new value (write lands at E1)
    await b.wr(SCRATCH, 0xCAFEF00D, gap=0)
    d.h_addr.value = SCRATCH
    d.h_re.value = 1
    await b.tick(1)
    d.h_re.value = 0
    await b.tick(1)
    assert int(d.h_rdata.value) == 0xCAFEF00D
    # h_rdata holds its value while h_re is low
    for _ in range(6):
        await b.tick(1)
        assert int(d.h_rdata.value) == 0xCAFEF00D
    # read of a different register: valid 2 clocks after h_re, then held
    assert await b.rd(ID) == DESIGN_ID
    for _ in range(4):
        await b.tick(1)
        assert int(d.h_rdata.value) == DESIGN_ID
    # back-to-back reads with different addresses: the second (sampled E2) valid by F3
    d.h_addr.value = ID
    d.h_re.value = 1
    await b.tick(1)
    d.h_addr.value = SCRATCH
    await b.tick(1)
    d.h_re.value = 0
    await b.tick(1)
    assert int(d.h_rdata.value) == 0xCAFEF00D


# req: REQ-27, REQ-29, REQ-05
@cocotb.test()
async def test_gate_len_clamp(dut):
    b = await setup(dut)
    assert await b.rd(GATE) == GATE_DEFAULT
    for v in (0, 1, 2, 500, 998, 999, 1000, 1001, 1002, 4096, 156250000, 0x7FFFFFFF, 0xFFFFFFFF, 0, 999):
        await b.wr(GATE, v)
        got = await b.rd(GATE)
        assert got == max(v, 1000), f"write {v} read {got}"
        await b.rd_chk(GATE)


# req: REQ-06, REQ-07, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-27, REQ-29
@cocotb.test()
async def test_measure(dut):
    b = await setup(dut)
    for glen in (1000, 1001, 1234, 2000, 2501, 5, 999):   # last two are clamped to 1000
        await b.measure(glen)
    # repeat: edge counter is cleared at START (no accumulation), DONE cleared by START
    c1, _ = await b.measure(1500)
    c2, _ = await b.measure(1500)
    assert abs(c1 - c2) <= 1
    assert await b.rd(MEAS) == 9
    await b.check_all("after measures")


# req: REQ-08, REQ-09, REQ-06, REQ-12
@cocotb.test()
async def test_start_while_busy(dut):
    b = await setup(dut)
    glen = 2000
    await b.wr(GATE, glen)
    md0 = await b.rd(MEAS)
    await b.wr(CTRL, 1, gap=0)
    c_w = b.cyc
    # START again (LED_EN bit unchanged = 0) at several points of the gate: ignored, no restart
    for off in (100, 600, 1200, 1700):
        await b.tick_to(c_w + off)
        await b.wr(CTRL, 1, gap=0)
        await b.tick(1)
        assert await b.rd(STATUS) == 1
    await b.wait_done_sample(c_w, glen)
    s = await b.rd(STATUS)           # a restarted gate would still be busy here
    assert s == 2, f"START while BUSY must be ignored; status {s}"
    assert await b.rd(ACTUAL) == glen
    assert await b.rd(MEAS) == md0 + 1
    assert abs(await b.rd(COUNT) - glen * 0.16) <= 1
    await b.check_all("start_busy")
    # START in each clock of the 1..3 clock window right after a START (reading: ignored)
    for k in range(4):
        md = await b.rd(MEAS)
        await b.wr(GATE, 1000)
        await b.wr(CTRL, 1, gap=0)
        c_w = b.cyc
        await b.tick(k)
        await b.wr(CTRL, 1, gap=0)
        await b.tick_to(c_w + 1000 - 12)
        await b.poll_done()
        assert await b.rd(ACTUAL) == 1000
        assert await b.rd(MEAS) == md + 1
        assert abs(await b.rd(COUNT) - 160) <= 1
    # START with LED_EN set while busy: START ignored, LED_EN stays 1
    await b.wr(CTRL, 2)
    await b.wr(GATE, 1200)
    md = await b.rd(MEAS)
    await b.wr(CTRL, 3, gap=0)
    c_w = b.cyc
    await b.tick_to(c_w + 300)
    await b.wr(CTRL, 3)
    await b.wait_done_sample(c_w, 1200)
    assert await b.rd(STATUS) == 2
    assert await b.rd(MEAS) == md + 1
    assert await b.rd(CTRL) == 2


# req: REQ-28, REQ-06
@cocotb.test()
async def test_gate_len_write_busy(dut):
    b = await setup(dut)
    await b.wr(GATE, 1500)
    await b.wr(CTRL, 1, gap=0)
    c_w = b.cyc
    for off, v in ((100, 5000), (250, 0), (400, M32), (550, 1000), (700, 1501)):
        await b.tick_to(c_w + off)
        await b.wr(GATE, v)
        assert await b.rd(GATE) == 1500
    await b.wr(SCRATCH, 0x1357)           # other registers stay writable while busy
    assert await b.rd(SCRATCH) == 0x1357
    await b.wait_done_sample(c_w, 1500)
    assert await b.rd(STATUS) == 2
    assert await b.rd(ACTUAL) == 1500
    assert await b.rd(GATE) == 1500
    await b.wr(GATE, 1100)                # applies once idle
    assert await b.rd(GATE) == 1100
    await b.check_all("gate_len_busy")


# req: REQ-13, REQ-14, REQ-09
@cocotb.test()
async def test_ctrl_start_selfclear(dut):
    b = await setup(dut)
    await b.wr(CTRL, 0xFFFFFFFC)          # no START, LED_EN 0, reserved bits ignored
    assert await b.rd(CTRL) == 0
    assert await b.rd(STATUS) == 0
    await b.wr(CTRL, 0xFFFFFFFE)
    assert await b.rd(CTRL) == 2
    assert await b.rd(STATUS) == 0
    await b.wr(GATE, 1000)
    await b.wr(CTRL, 3)                   # START + LED_EN
    assert await b.rd(CTRL) == 2          # START bit self-clears
    await b.tick(5)
    assert await b.rd(CTRL) == 2
    await b.poll_done()
    assert await b.rd(CTRL) == 2
    await b.wr(CTRL, 0)
    assert await b.rd(CTRL) == 0
    # START clears DONE
    await b.wr(CTRL, 1)
    await b.tick(2)
    assert await b.rd(STATUS) == 1
    await b.poll_done()


# req: REQ-19, REQ-20
@cocotb.test()
async def test_unmapped(dut):
    b = await setup(dut)
    await b.wr(SCRATCH, 0xA5A5A5A5)
    await b.wr(GATE, 1234)
    for a in UNMAPPED:
        assert await b.rd(a) == 0, f"unmapped 0x{a:03x} must read 0"
    for a in UNMAPPED:
        await b.wr(a, M32)
        assert await b.rd(a) == 0
    # no mapped register changed (also no aliasing of 0x00C/0x028 onto SCRATCH/STATUS/...)
    assert await b.rd(ID) == DESIGN_ID
    assert await b.rd(SCRATCH) == 0xA5A5A5A5
    assert await b.rd(GATE) == 1234
    assert await b.rd(CTRL) == 0
    assert await b.rd(STATUS) == 0
    assert await b.rd(COUNT) == 0
    assert await b.rd(ACTUAL) == 0
    assert await b.rd(MEAS) == 0
    for _ in range(50):                    # a write to an unmapped address never starts a measurement
        await b.tick(1)
    assert await b.rd(STATUS) == 0
    # unmapped read while busy also 0
    await b.wr(CTRL, 1)
    for a in (0x00C, 0x028, 0x100):
        assert await b.rd(a) == 0
    await b.wr(0x00C, 1, gap=1)
    await b.wr(0x028, M32, gap=1)
    await b.poll_done(limit=800)
    await b.check_all("unmapped")


# req: REQ-14, REQ-15, REQ-16, REQ-17, REQ-18
@cocotb.test()
async def test_leds(dut):
    b = await setup(dut)
    assert await b.rd(CTRL) == 0
    for _ in range(300):
        await b.tick(1)
        assert int(dut.led.value) == 0
    await b.wr(CTRL, 2)
    assert await b.rd(CTRL) == 2
    t = {0: [], 1: []}
    prev = int(dut.led.value)
    for _ in range(900):
        await b.tick(1)
        v = int(dut.led.value)
        for bit in (0, 1):
            if ((v ^ prev) >> bit) & 1:
                t[bit].append(b.cyc)
        prev = v
    ref_half = MODEL_PARAMS["LED_REF_HALF_PERIOD_CYCLES"]
    c3_half = MODEL_PARAMS["LED_C3_HALF_PERIOD_CYCLES"]
    c3_in_ref = c3_half * C3_PERIOD_PS / REF_PERIOD_PS      # 125 ref clocks
    for bit, exp, tol in ((1, ref_half, 0), (0, c3_in_ref, 1.01)):
        ts = t[bit]
        assert len(ts) >= 4, f"LED{bit} toggles seen: {len(ts)}"
        for x, y in zip(ts[1:], ts[2:]):
            assert abs((y - x) - exp) <= tol, f"LED{bit} interval {y - x} expected {exp}"
    # LED_EN = 0 forces both off, within 2 clocks, for a full period
    await b.wr(CTRL, 0)
    await b.tick(2)
    for _ in range(400):
        await b.tick(1)
        assert int(dut.led.value) == 0
    # LED_EN back to 1: both LEDs run again
    await b.wr(CTRL, 2)
    seen = 0
    for _ in range(700):
        await b.tick(1)
        seen |= int(dut.led.value)
    assert seen == 3


# req: REQ-22
@cocotb.test()
async def test_sfp_tx_disable(dut):
    # sfp_tx_disable == 1 is asserted at every clock of every test inside Bench.tick (if the core
    # has the port); here we additionally run through a reset and a measurement.
    b = await setup(dut)
    await b.reset_pulse(4)
    await b.measure(1000, strict=False)
    await b.reset_pulse(2)
    await b.tick(20)


# req: REQ-04, REQ-14, REQ-12, REQ-10, REQ-11
@cocotb.test()
async def test_reset_midrun(dut):
    b = await setup(dut)
    await b.measure(1000, strict=False)
    await b.wr(SCRATCH, 0x77)
    await b.wr(CTRL, 3)
    await b.wr(GATE, 1500)
    assert await b.rd(MEAS) == 1
    await b.reset_pulse(3)
    assert await b.rd(SCRATCH) == 0
    assert await b.rd(GATE) == GATE_DEFAULT
    assert await b.rd(CTRL) == 0
    assert await b.rd(STATUS) == 0
    assert await b.rd(MEAS) == 0
    assert await b.rd(COUNT) == 0
    assert await b.rd(ACTUAL) == 0
    for _ in range(100):
        await b.tick(1)
        assert int(dut.led.value) == 0
    await b.check_all("after reset")
    await b.measure(1000, strict=False)         # works again after reset


def _val32(rng):
    return rng.choice([0, 1, M32, 0x80000000, rng.getrandbits(32), rng.getrandbits(32)])


def _gclass(rng):
    return rng.choice([0, 1, 999, 1000, 1001, rng.randrange(1000, 3000), M32, rng.getrandbits(32)])


async def _rand_op(b, rng, busy):
    k = rng.randrange(9)
    if k == 0:
        await b.wr(SCRATCH, _val32(rng), gap=rng.randrange(0, 3))
    elif k == 1:
        await b.wr(GATE, _gclass(rng), gap=rng.randrange(0, 3))
    elif k == 2:
        v = (_val32(rng) & ~3 & M32) | (rng.randrange(2) << 1) | (1 if busy and rng.randrange(2) else 0)
        await b.wr(CTRL, v, gap=rng.randrange(0, 3))
    elif k == 3:
        await b.wr(rng.choice(UNMAPPED), _val32(rng), gap=rng.randrange(0, 3))
    elif k == 4:
        await b.rd_chk(rng.choice([ID, SCRATCH, GATE, CTRL]), 0, "rand")
    elif k == 5:
        await b.wr(rng.choice([ID, BUILD, STATUS, COUNT, ACTUAL, MEAS]), _val32(rng))
    elif k == 6:
        v = await b.rd(STATUS)
        assert v == b.m.read_reg(STATUS), f"status {v}"
    elif k == 7:
        v = await b.rd(rng.choice(UNMAPPED))
        assert v == 0
    else:
        await b.tick(rng.randrange(1, 4))


# req: REQ-03, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-19, REQ-20, REQ-21, REQ-27, REQ-28, REQ-29
@cocotb.test()
async def test_random_traffic(dut):
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    rng = random.Random(seed)
    dut._log.info(f"random seed {seed}")
    b = await setup(dut)
    for rnd in range(5):
        for _ in range(rng.randrange(8, 20)):
            await _rand_op(b, rng, False)
        await b.rd_chk(STATUS)
        glen = rng.choice([1000, 1001, rng.randrange(1000, 2300), rng.randrange(0, 1000)])
        await b.wr(GATE, glen)
        exp = max(glen, 1000)
        assert await b.rd(GATE) == exp
        md0 = await b.rd(MEAS)
        await b.wr(CTRL, 1 | (b.m.led_en << 1), gap=0)
        c_w = b.cyc
        await b.tick(8)
        while b.cyc < c_w + 350:
            await _rand_op(b, rng, True)
        assert b.m.busy
        await b.tick_to(c_w + exp - 12)
        await b.poll_done()
        assert not b.m.busy
        assert await b.rd(ACTUAL) == exp
        assert await b.rd(MEAS) == (md0 + 1) & M32
        assert abs(await b.rd(COUNT) - exp * 0.16) <= 1
        await b.check_all(f"random round {rnd}")
