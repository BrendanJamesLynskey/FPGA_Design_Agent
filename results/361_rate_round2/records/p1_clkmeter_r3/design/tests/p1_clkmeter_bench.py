"""cocotb bench for p1_clkmeter_core (register-port core), checked against model.py.

Bench timing: clk (clk_ref) period 6400 ps, clk_25m period 40000 ps (ratio 6.25 exactly, as the real clocks),
clk_25m starts at a seed-dependent random phase. Long timing parameters are shortened:
GATE_LEN_DEFAULT=3000, LED halves 500 clk cycles / 50 clk_25m cycles. GATE_LEN_MIN stays 1000.

Readings chosen where the spec is open (named here, no gap report requested):
 * "a write takes effect the clock after h_we": a read issued with a gap of one idle clock after the write must
   show the new value; a read issued in the very next clock may show old or new (not asserted).
 * "h_rdata shows the addressed register within 2 clocks": sampled after the 2nd clock edge after the h_re edge.
 * COUNT is compared with +-1 edge of the ideal G*4/25 (the spec's accepted gate-crossing error).
 * BUSY lasts at least GATE_LEN-3 and at most GATE_LEN+80 clocks from the START write (synchroniser latency).
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cocotb
from cocotb.triggers import FallingEdge, Timer

import model as model_mod  # noqa: E402

GATE_DEF = 3000
LED_REF = 500
LED_25 = 50
PARAMS = dict(GATE_LEN_DEFAULT=GATE_DEF,
              LED_REF_HALF_PERIOD_CYCLES=LED_REF,
              LED_25M_HALF_PERIOD_CYCLES=LED_25)

A_ID, A_BUILD, A_SCR, A_GATE, A_CTRL, A_STAT, A_CNT, A_ACT, A_MEAS = (
    0x000, 0x004, 0x008, 0x010, 0x014, 0x018, 0x01C, 0x020, 0x024)
RO_ADDRS = [A_ID, A_BUILD, A_STAT, A_CNT, A_ACT, A_MEAS]
UNMAPPED = [0x00C, 0x028, 0x02C, 0x030, 0x03C, 0x040, 0x0FC, 0x100, 0x400, 0x7FC, 0x800, 0xFFC]
MASK = 0xFFFFFFFF


async def _clk(sig, half, offset):
    sig.value = 0
    if offset:
        await Timer(offset, "ps")
    while True:
        sig.value = 1
        await Timer(half, "ps")
        sig.value = 0
        await Timer(half, "ps")


class Bench:
    def __init__(self, dut):
        self.dut = dut
        seed = getattr(cocotb, "RANDOM_SEED", 1)
        self.rng = random.Random(seed)
        self.m = model_mod.Model(**PARAMS)
        self.cyc = 0
        self.in_reset = False
        self.led_off = 0
        self.last = (0, 0, 0)
        self.sfp = getattr(dut, "sfp_tx_disable", None)

    async def start(self):
        d = self.dut
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        d.rst.value = 1
        phase = self.rng.randrange(0, 40000)
        cocotb.start_soon(_clk(d.clk, 3200, 1000))
        cocotb.start_soon(_clk(d.clk_25m, 20000, phase))
        await FallingEdge(d.clk)
        await self.reset()

    # ---- cycle level -------------------------------------------------
    async def cycle(self, we=0, re=0, addr=None, wdata=None):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        inp = {"h_we": we, "h_re": re}
        if addr is not None:
            d.h_addr.value = addr
            inp["h_addr"] = addr
        if wdata is not None:
            d.h_wdata.value = wdata
            inp["h_wdata"] = wdata
        await FallingEdge(d.clk)
        self.m.step(inp)
        self.cyc += 1
        self._monitor()

    def _monitor(self):
        if self.sfp is not None:
            assert int(self.sfp.value) == 1, "sfp_tx_disable must be constant 1"
        if self.in_reset:
            self.led_off = 0
            return
        if self.m.led_en == 0:
            self.led_off += 1
        else:
            self.led_off = 0
        if self.led_off >= 80:
            assert int(self.dut.led.value) == 0, "LEDs must be 0 while LED_EN = 0"

    async def idle(self, n):
        for _ in range(n):
            await self.cycle()

    async def reset(self, n=24):
        d = self.dut
        self.in_reset = True
        d.rst.value = 1
        await self.idle(n)
        d.rst.value = 0
        self.m.reset()
        self.led_off = 0
        self.last = (0, 0, 0)
        self.in_reset = False
        await self.cycle()

    # ---- bus ---------------------------------------------------------
    async def write(self, addr, val, settle=2):
        await self.cycle(we=1, addr=addr, wdata=val & MASK)
        await self.idle(settle)

    async def read(self, addr, hold=False):
        d = self.dut
        await self.cycle(re=1, addr=addr)
        await self.cycle()
        v = int(d.h_rdata.value)
        if hold:
            for k in (1, 2):
                await self.cycle(addr=(addr + 4 * k) & 0xFFC)
                assert int(d.h_rdata.value) == v, "h_rdata must hold its value"
        return v

    async def rd_chk(self, addr, hold=False):
        v = await self.read(addr, hold)
        exp = self.m.read_reg(addr)
        assert v == exp, "read 0x%03x = 0x%x, model 0x%x" % (addr, v, exp)
        return v

    async def chk_static(self):
        for a in (A_ID, A_BUILD, A_SCR, A_GATE, A_CTRL):
            await self.rd_chk(a)

    # ---- measurement ---------------------------------------------------
    async def begin_measure(self, early=None):
        prev = self.last
        led = self.m.led_en << 1
        await self.cycle(we=1, addr=A_CTRL, wdata=1 | led)
        t0 = self.cyc
        if early is not None:
            await early(t0)   # bus writes in the clocks right after START
        st = await self.read(A_STAT)
        assert st == 1, "right after START: BUSY=1, DONE=0 expected, got %d" % st
        ctrl = await self.read(A_CTRL)
        assert ctrl == led, "START must read 0 (CTRL=0x%x)" % ctrl
        return t0, prev

    async def finish_measure(self, G, t0, prev):
        wait = G - 40 - (self.cyc - t0)
        if wait > 0:
            await self.idle(wait)
        td = None
        while True:
            st = await self.read(A_STAT)
            t = self.cyc - t0
            assert st in (1, 2), "STATUS must be BUSY xor DONE during/after a measurement, got %d" % st
            if st == 2:
                td = t
                break
            assert t <= G + 80, "measurement did not complete in %d clocks (gate %d)" % (t, G)
        assert td >= G - 3, "DONE seen after %d clocks, gate is %d" % (td, G)
        assert td <= G + 80
        await self.check_results(G, prev)
        return td

    async def check_results(self, G, prev):
        await self.idle(10)
        assert self.m.busy == 0 and self.m.done == 1
        cnt = await self.read(A_CNT, hold=True)
        act = await self.read(A_ACT)
        meas = await self.read(A_MEAS)
        assert act == G, "GATE_ACTUAL %d != gate %d" % (act, G)
        assert abs(cnt - G * 4 / 25) <= 1.0 + 1e-6, "COUNT %d, ideal %.2f" % (cnt, G * 4 / 25)
        assert abs(cnt - self.m.count) <= 2
        assert meas == prev[2] + 1 and meas == self.m.meas, "MEAS_DONE %d" % meas
        st = await self.read(A_STAT)
        assert st == 2, "DONE must stay set, BUSY clear"
        # results are stable
        assert await self.read(A_CNT) == cnt
        assert await self.read(A_ACT) == act
        assert await self.read(A_MEAS) == meas
        self.last = (cnt, act, meas)
        return cnt

    async def run_measure(self, G, mid=True, early=None, late=None):
        t0, prev = await self.begin_measure(early)
        if late is not None:
            await late(t0)
        if mid and (self.cyc - t0) < G // 2 - 10:
            await self.idle(G // 2 - (self.cyc - t0))
            st = await self.read(A_STAT)
            assert st == 1, "mid-gate STATUS must be BUSY"
            assert await self.read(A_CNT) == prev[0]
            assert await self.read(A_ACT) == prev[1]
            assert await self.read(A_MEAS) == prev[2]
        return await self.finish_measure(G, t0, prev)

    async def set_gate(self, v):
        await self.write(A_GATE, v)
        await self.rd_chk(A_GATE)


# req: REQ-03, REQ-19, REQ-19b, REQ-28b, REQ-26, REQ-27, REQ-20, REQ-22, REQ-29, REQ-30, REQ-18, REQ-25, REQ-12
@cocotb.test()
async def test_reset_values(dut):
    b = Bench(dut)
    await b.start()
    assert len(dut.led) == 2
    assert int(dut.led.value) == 0
    for a in (A_ID, A_BUILD, A_SCR, A_GATE, A_CTRL, A_STAT, A_CNT, A_ACT, A_MEAS):
        await b.rd_chk(a, hold=True)
    assert await b.read(A_ID) == 0x20910001
    assert await b.read(A_SCR) == 0
    assert await b.read(A_GATE) == GATE_DEF  # spec default 156250000 is the parameter, shortened here
    assert await b.read(A_CTRL) == 0
    assert await b.read(A_STAT) == 0
    assert await b.read(A_MEAS) == 0
    await b.idle(200)
    assert int(dut.led.value) == 0


# req: REQ-28, REQ-28b, REQ-23, REQ-22, REQ-37, REQ-26
@cocotb.test()
async def test_scratch_rw(dut):
    b = Bench(dut)
    await b.start()
    pats = [0, MASK, 0xA5A5A5A5, 0x5A5A5A5A, 1, 0x80000000, 0x12345678]
    pats += [1 << i for i in range(0, 32, 3)] + [b.rng.getrandbits(32) for _ in range(6)]
    for p in pats:
        await b.write(A_SCR, p)
        v = await b.rd_chk(A_SCR, hold=True)
        assert v == p
        # RO ID unaffected by writes
        await b.write(A_ID, ~p & MASK)
        assert await b.read(A_ID) == 0x20910001
    await b.chk_static()


# req: REQ-23, REQ-24, REQ-24b, REQ-22
@cocotb.test()
async def test_bus_timing(dut):
    b = Bench(dut)
    await b.start()
    await b.write(A_SCR, 0x11111111)
    # write effect one clock after h_we: read with one idle clock gap must see the new value
    await b.cycle(we=1, addr=A_SCR, wdata=0x22222222)
    await b.cycle()
    v = await b.read(A_SCR)
    assert v == 0x22222222
    # read issued in the very next clock: old or new value, never anything else
    await b.cycle(we=1, addr=A_SCR, wdata=0x33333333)
    v = await b.read(A_SCR)
    assert v in (0x22222222, 0x33333333)
    await b.idle(3)
    assert await b.read(A_SCR) == 0x33333333
    # value shown within 2 clocks of h_re and held while address and bus change, no further h_re
    for a in (A_ID, A_SCR, A_GATE, A_CTRL, A_STAT):
        await b.cycle(re=1, addr=a)
        await b.cycle(addr=A_ID)
        v = int(dut.h_rdata.value)
        assert v == b.m.read_reg(a), "h_rdata not valid 2 clocks after h_re (0x%x)" % a
        for k in range(6):
            await b.cycle(addr=(a + 4 * (k + 1)) & 0xFFC, wdata=b.rng.getrandbits(32))
            assert int(dut.h_rdata.value) == v, "h_rdata must hold"
    # a mapped read followed by an unmapped read shows 0 (not stale data)
    await b.read(A_ID)
    assert await b.read(0x02C) == 0


# req: REQ-25, REQ-25b, REQ-37, REQ-20, REQ-06, REQ-09c
@cocotb.test()
async def test_unmapped_and_readonly(dut):
    b = Bench(dut)
    await b.start()
    await b.write(A_SCR, 0xCAFEF00D)
    await b.set_gate(2222)
    await b.write(A_CTRL, 2)
    # a finished measurement gives non-zero RO registers to protect
    await b.set_gate(1000)
    await b.run_measure(1000)
    snap = b.last
    for a in UNMAPPED:
        await b.read(A_ID)
        assert await b.read(a) == 0, "unmapped 0x%x must read 0" % a
        await b.write(a, 0xDEADBEEF)
        await b.read(A_ID)
        assert await b.read(a) == 0
    await b.chk_static()
    for a in RO_ADDRS:
        await b.write(a, 0xFFFFFFFF)
        await b.write(a, 0)
    await b.chk_static()
    assert await b.read(A_STAT) == 2, "write to STATUS must not clear DONE"
    assert (await b.read(A_CNT), await b.read(A_ACT), await b.read(A_MEAS)) == snap
    assert await b.read(A_SCR) == 0xCAFEF00D
    assert await b.read(A_GATE) == 1000
    assert await b.read(A_CTRL) == 2


# req: REQ-04, REQ-04b, REQ-33, REQ-34, REQ-35, REQ-20, REQ-11, REQ-36
@cocotb.test()
async def test_gate_len_clamp(dut):
    b = Bench(dut)
    await b.start()
    for v, exp in [(0, 1000), (1, 1000), (999, 1000), (1000, 1000), (1001, 1001), (1500, 1500),
                   (0x7FFFFFFF, 0x7FFFFFFF), (0xFFFFFFFF, 0xFFFFFFFF), (2, 1000), (500, 1000), (0, 1000)]:
        await b.write(A_GATE, v)
        got = await b.read(A_GATE, hold=True)
        assert got == exp, "GATE_LEN write %d reads %d, expect %d" % (v, got, exp)
        assert got == b.m.read_reg(A_GATE)
    # the clamped value is the one used by the measurement
    for v in (0, 999, 1000):
        await b.write(A_GATE, v)
        await b.run_measure(1000, mid=False)
    # GATE_LEN written then START in the very next clock uses the new value
    await b.cycle(we=1, addr=A_GATE, wdata=1300)
    t0, prev = await b.begin_measure()
    await b.finish_measure(1300, t0, prev)
    assert await b.read(A_GATE) == 1300


# req: REQ-01, REQ-05, REQ-06, REQ-08, REQ-09, REQ-09b, REQ-09c, REQ-10, REQ-11, REQ-12, REQ-14, REQ-04, REQ-04b, REQ-24
@cocotb.test()
async def test_measure_counts(dut):
    b = Bench(dut)
    await b.start()
    # default gate
    await b.run_measure(GATE_DEF)
    # DONE persists, also across register traffic and a LED_EN change
    await b.write(A_SCR, 5)
    await b.write(A_GATE, 1234)
    await b.write(A_CTRL, 2)
    await b.idle(30)
    assert await b.read(A_STAT) == 2
    await b.write(A_CTRL, 0)
    await b.set_gate(1000)
    assert await b.read(A_STAT) == 2
    for G in (1000, 1001, 1024, 1777, 2500):
        await b.set_gate(G)
        await b.run_measure(G)
        assert await b.read(A_STAT) == 2
        assert await b.read(A_GATE) == G
    assert b.last[2] == 6
    # a START with LED_EN = 1: LED_EN stays set, START reads 0
    await b.write(A_CTRL, 2)
    await b.set_gate(1000)
    await b.run_measure(1000)
    assert await b.read(A_CTRL) == 2
    # formula: COUNT * 156.25 MHz / GATE_ACTUAL near 25 MHz (+-1 edge of the shortened gate)
    cnt, act, _ = b.last
    f = cnt * 156.25e6 / act
    assert abs(f - 25e6) / 25e6 <= 1.0 / (1000 * 0.16) + 1e-6


# req: REQ-07, REQ-36, REQ-05, REQ-08, REQ-11, REQ-12, REQ-09, REQ-09c, REQ-23
@cocotb.test()
async def test_start_while_busy(dut):
    b = Bench(dut)
    await b.start()
    G = 2000
    await b.set_gate(G)

    async def early(t0):
        # START and GATE_LEN writes in each of the first clocks of the busy window
        await b.cycle(we=1, addr=A_CTRL, wdata=1)
        await b.cycle(we=1, addr=A_GATE, wdata=5000)
        await b.cycle(we=1, addr=A_CTRL, wdata=1)
        await b.cycle()
        await b.cycle(we=1, addr=A_CTRL, wdata=1)
        await b.cycle(we=1, addr=A_GATE, wdata=0)
        await b.cycle(we=1, addr=A_CTRL, wdata=1)
        await b.idle(3)

    async def late(t0):
        assert await b.read(A_GATE) == G, "GATE_LEN write while BUSY must be ignored"
        await b.idle(600)
        await b.write(A_CTRL, 1)       # mid-gate START
        await b.write(A_GATE, 7777)    # mid-gate GATE_LEN
        assert await b.read(A_GATE) == G
        await b.idle(400)
        await b.write(A_CTRL, 1)
        await b.write(A_GATE, 1000)
        assert await b.read(A_GATE) == G
        assert await b.read(A_STAT) == 1

    await b.run_measure(G, early=early, late=late)
    # exactly one measurement ran; no restart
    await b.idle(G + 300)
    assert await b.read(A_MEAS) == 1
    assert await b.read(A_STAT) == 2
    assert await b.read(A_ACT) == G
    assert await b.read(A_GATE) == G
    # once idle, GATE_LEN writes are taken again and START is accepted
    await b.set_gate(1500)
    await b.run_measure(1500)
    assert b.last[2] == 2
    # a START from the DONE state is accepted again, DONE cleared
    t0, prev = await b.begin_measure()
    await b.finish_measure(1500, t0, prev)


# req: REQ-16, REQ-17, REQ-18, REQ-19, REQ-19b
@cocotb.test()
async def test_led_blink(dut):
    b = Bench(dut)
    await b.start()
    assert int(dut.led.value) == 0
    await b.idle(300)
    assert int(dut.led.value) == 0

    async def watch(n):
        ev = {0: [], 1: []}
        prev = int(dut.led.value)
        for i in range(n):
            await b.cycle()
            v = int(dut.led.value)
            for bit in (0, 1):
                if ((v >> bit) & 1) != ((prev >> bit) & 1):
                    ev[bit].append((i + 1, (v >> bit) & 1))
            prev = v
        return ev

    def intervals(lst):
        return [lst[i + 1][0] - lst[i][0] for i in range(len(lst) - 1)]

    def alternates(lst):
        return all(lst[i][1] == (i + 1) % 2 for i in range(len(lst)))

    await b.cycle(we=1, addr=A_CTRL, wdata=2)
    ev = await watch(2300)
    e1, e0 = ev[1], ev[0]
    assert len(e1) >= 4 and len(e0) >= 6, (e1, e0)
    assert alternates(e1) and alternates(e0)
    assert LED_REF - 20 <= e1[0][0] <= LED_REF + 10, e1
    assert all(i == LED_REF for i in intervals(e1)), e1
    f0 = LED_25 * 6.25
    assert f0 - 40 <= e0[0][0] <= f0 + 25, e0
    assert all(f0 - 2 <= i <= f0 + 2 for i in intervals(e0)), e0
    # disable: both LEDs 0 and stay 0
    await b.cycle(we=1, addr=A_CTRL, wdata=0)
    await b.idle(70)
    assert int(dut.led.value) == 0
    ev = await watch(1500)
    assert ev[0] == [] and ev[1] == [], "LEDs must stay 0 while LED_EN = 0"
    # enable again
    await b.cycle(we=1, addr=A_CTRL, wdata=2)
    ev = await watch(1300)
    assert len(ev[1]) >= 2 and len(ev[0]) >= 3
    assert 1 <= ev[1][0][0] <= LED_REF + 10
    assert all(i == LED_REF for i in intervals(ev[1]))
    assert all(f0 - 2 <= i <= f0 + 2 for i in intervals(ev[0]))
    # disable while an LED is high
    for _ in range(3000):
        if int(dut.led.value) & 2:
            break
        await b.cycle()
    assert int(dut.led.value) & 2
    await b.cycle(we=1, addr=A_CTRL, wdata=0)
    await b.idle(70)
    assert int(dut.led.value) == 0


# req: REQ-19, REQ-19b, REQ-28b, REQ-03, REQ-08, REQ-12, REQ-09, REQ-18
@cocotb.test()
async def test_reset_midway(dut):
    b = Bench(dut)
    await b.start()
    await b.write(A_SCR, 0x1234)
    await b.set_gate(1500)
    await b.run_measure(1500)
    await b.write(A_CTRL, 2)
    await b.set_gate(2000)
    t0, prev = await b.begin_measure()
    await b.idle(700)
    assert int(dut.led.value) & 2
    await b.reset()
    assert int(dut.led.value) == 0, "LEDs must be 0 after reset"
    for a in (A_ID, A_SCR, A_GATE, A_CTRL, A_STAT, A_CNT, A_ACT, A_MEAS):
        await b.rd_chk(a)
    assert await b.read(A_GATE) == GATE_DEF
    assert await b.read(A_MEAS) == 0
    await b.idle(2500)
    assert await b.read(A_STAT) == 0, "no result may appear after reset"
    assert await b.read(A_MEAS) == 0
    assert int(dut.led.value) == 0
    # a fresh measurement runs normally after reset
    await b.set_gate(1000)
    await b.run_measure(1000)


# req: REQ-01, REQ-10, REQ-13, REQ-14
@cocotb.test()
async def test_frequency_formula(dut):
    b = Bench(dut)
    await b.start()
    G = 100000
    await b.set_gate(G)
    await b.run_measure(G, mid=False)
    cnt, act, _ = b.last
    f = cnt * 156.25e6 / act
    assert abs(f - 25e6) / 25e6 <= 100e-6, "frequency %f" % f


# req: REQ-30
@cocotb.test()
async def test_sfp_constant(dut):
    b = Bench(dut)
    await b.start()
    if b.sfp is not None:
        for _ in range(300):
            await b.cycle()
        await b.write(A_CTRL, 3)
        await b.idle(100)
        await b.reset(8)
        await b.idle(50)
        assert int(b.sfp.value) == 1


# req: REQ-01, REQ-03, REQ-04, REQ-04b, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-09b, REQ-09c, REQ-10, REQ-11, REQ-12, REQ-14, REQ-18, REQ-19, REQ-20, REQ-22, REQ-23, REQ-24, REQ-24b, REQ-25, REQ-25b, REQ-26, REQ-28, REQ-28b, REQ-33, REQ-34, REQ-35, REQ-36, REQ-37, REQ-30
@cocotb.test()
async def test_random_traffic(dut):
    b = Bench(dut)
    await b.start()
    rng = b.rng
    inflight = None  # (t0, G, prev)

    def gate_val():
        c = rng.choice(["zero", "one", "low", "min", "min1", "mid", "mid", "max"])
        return {"zero": 0, "one": 1, "low": rng.randrange(2, 1000), "min": 1000, "min1": 1001,
                "mid": rng.randrange(1002, 2000), "max": 0xFFFFFFFF}[c]

    def data_val():
        c = rng.choice(["zero", "one", "max", "rand", "rand"])
        return {"zero": 0, "one": 1, "max": MASK, "rand": rng.getrandbits(32)}[c]

    async def finish():
        nonlocal inflight
        if inflight is not None:
            t0, G, prev = inflight
            await b.finish_measure(G, t0, prev)
            inflight = None

    for _ in range(70):
        if inflight is not None and (b.cyc - inflight[0]) > inflight[1] - 160:
            await finish()
        op = rng.choice(["scratch", "gate", "gate", "rowrite", "unmapped", "read", "read", "start",
                         "start", "start_busy", "led", "wait", "finish", "dyn"])
        busy = inflight is not None
        if op == "scratch":
            v = data_val()
            await b.write(A_SCR, v)
            await b.rd_chk(A_SCR)
        elif op == "gate":
            await b.write(A_GATE, gate_val())
            await b.rd_chk(A_GATE, hold=rng.random() < 0.3)
        elif op == "rowrite":
            await b.write(rng.choice(RO_ADDRS), data_val())
            await b.chk_static()
        elif op == "unmapped":
            a = rng.choice(UNMAPPED)
            await b.write(a, data_val())
            await b.read(A_ID)
            assert await b.read(a) == 0
        elif op == "read":
            await b.rd_chk(rng.choice([A_ID, A_BUILD, A_SCR, A_GATE, A_CTRL]), hold=rng.random() < 0.3)
        elif op == "dyn":
            if busy:
                assert await b.read(A_STAT) == 1
            else:
                assert await b.read(A_STAT) == b.m.read_reg(A_STAT)
            assert (await b.read(A_CNT), await b.read(A_ACT), await b.read(A_MEAS)) == b.last
        elif op == "start":
            if not busy:
                if b.m.gate_len > 4000:
                    await b.write(A_GATE, rng.randrange(1000, 1600))
                G = b.m.gate_len
                t0, prev = await b.begin_measure()
                inflight = (t0, G, prev)
        elif op == "start_busy":
            if busy:
                await b.write(A_CTRL, 1 | (b.m.led_en << 1), settle=rng.randrange(0, 3))
        elif op == "led":
            en = rng.randrange(2)
            await b.write(A_CTRL, en << 1)
            await b.rd_chk(A_CTRL)
        elif op == "wait":
            await b.idle(rng.randrange(1, 50))
        elif op == "finish":
            await finish()
    await finish()
    await b.chk_static()
