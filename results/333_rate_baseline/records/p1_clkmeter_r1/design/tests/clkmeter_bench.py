"""cocotb bench for p1_clkmeter_core, checked against model.py.

Timing notes: the RTL measures with real asynchronous clocks (clk_ref 156.25 MHz,
clk_c3 25 MHz, exact ratio 25 : 4), so COUNT is compared with a tolerance of +-3
edges and the end of a gate with a window (gate .. gate+40 clk_ref cycles).
Everything static (registers, reset values, GATE_ACTUAL, MEAS_DONE) is exact.
Read reading: h_rdata is sampled 2 clocks after the clock edge that sampled h_re.
Window reading for START in the gate: START is only written well inside the gate.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

LED0 = 40
LED1 = 300
PARAMS = dict(LED0_HALF_PERIOD_CYCLES=LED0, LED1_HALF_PERIOD_CYCLES=LED1)

ID, BUILD, SCRATCH, GATE_LEN, CTRL, STATUS, COUNT, GATE_ACT, MEAS = (
    0x00, 0x04, 0x08, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24)
DEF_GATE = 156250000
DESIGN_ID = 0x20910001
UNMAPPED = [0x00C, 0x028, 0x02C, 0x030, 0x040, 0x080, 0x100, 0x400, 0x800, 0xFFC]


async def _clk(sig, half):
    while True:
        sig.value = 0
        await Timer(half, "ps")
        sig.value = 1
        await Timer(half, "ps")


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = Model(**PARAMS)
        self.cycles = 0
        self.model_on = False
        self.check_sfp = False

    async def start(self):
        d = self.dut
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        d.rst.value = 1
        cocotb.start_soon(_clk(d.clk, 3200))
        cocotb.start_soon(_clk(d.clk_c3, 20000))
        await self.reset(6)

    async def reset(self, n=6):
        self.model_on = False
        self.dut.rst.value = 1
        for _ in range(n):
            await self.cycle()
        self.dut.rst.value = 0
        self.m.reset()
        self.m.inp.update({"h_we": 0, "h_re": 0, "h_addr": 0, "h_wdata": 0})
        self.model_on = True
        self.check_sfp = True
        for _ in range(4):
            await self.cycle()

    async def cycle(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        await RisingEdge(d.clk)
        await Timer(1, "ns")
        self.cycles += 1
        if self.model_on:
            self.m.step({"h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata})
        if self.check_sfp:
            assert int(d.sfp_tx_disable.value) == 1, "sfp_tx_disable must be 1"

    async def idle(self, n):
        for _ in range(n):
            await self.cycle()

    async def write(self, addr, val):
        await self.cycle(we=1, addr=addr, wdata=val & 0xFFFFFFFF)

    async def read(self, addr):
        await self.cycle(re=1, addr=addr)
        await self.cycle()
        await self.cycle()
        return int(self.dut.h_rdata.value)

    async def expect(self, addr, val, what=""):
        got = await self.read(addr)
        assert got == val, f"{what} addr 0x{addr:03x}: got 0x{got:08x} expected 0x{val:08x}"

    async def expect_model(self, addr, what=""):
        got = await self.read(addr)
        exp = self.m.read_reg(addr)
        assert got == exp, f"{what} addr 0x{addr:03x}: got 0x{got:08x} model 0x{exp:08x}"

    async def measure(self, gl, led_en=0, expect_len=None):
        """Write GATE_LEN, START, poll to DONE, check everything. Returns elapsed cycles."""
        exp_gl = max(gl, 1000) if expect_len is None else expect_len
        await self.write(GATE_LEN, gl)
        await self.idle(1)
        prev_md = await self.read(MEAS)
        t0 = self.cycles
        await self.write(CTRL, 1 | (led_en << 1))
        st = await self.read(STATUS)
        assert st == 1, f"after START STATUS must be BUSY only, got {st:#x}"
        while True:
            st = await self.read(STATUS)
            assert st in (1, 2), f"STATUS {st:#x}"
            if st & 2:
                break
            assert self.cycles - t0 < exp_gl + 300, "gate never ended"
        el = self.cycles - t0
        assert exp_gl - 1 <= el <= exp_gl + 45, f"elapsed {el} for gate {exp_gl}"
        await self.idle(20)
        assert await self.read(STATUS) == 2
        await self.expect(GATE_ACT, exp_gl, "GATE_ACTUAL")
        await self.expect(MEAS, prev_md + 1, "MEAS_DONE")
        cnt = await self.read(COUNT)
        ideal = exp_gl * 4 / 25.0
        assert ideal - 3 <= cnt <= ideal + 3, f"COUNT {cnt} ideal {ideal}"
        assert abs(cnt - self.m.read_reg(COUNT)) <= 3, f"COUNT {cnt} vs model {self.m.read_reg(COUNT)}"
        assert self.m.read_reg(GATE_ACT) == exp_gl
        assert self.m.read_reg(MEAS) == prev_md + 1
        return el


# req: REQ-02, REQ-18, REQ-33, REQ-36, REQ-26, REQ-27, REQ-19, REQ-20, REQ-29, REQ-30, REQ-38, REQ-39, REQ-40, REQ-44, REQ-45, REQ-06
@cocotb.test()
async def test_reset_values(dut):
    b = Bench(dut)
    await b.start()
    exp = {ID: DESIGN_ID, BUILD: 0, SCRATCH: 0, GATE_LEN: DEF_GATE, CTRL: 0,
           STATUS: 0, COUNT: 0, GATE_ACT: 0, MEAS: 0}
    for a, v in exp.items():
        await b.expect(a, v, "reset value")
        assert b.m.read_reg(a) == v
    assert model.Model().read_reg(ID) == DESIGN_ID
    # LEDs 0 with LED_EN=0 for a long stretch, sfp always 1 (checked in cycle())
    for _ in range(800):
        await b.cycle()
        assert int(dut.led.value) == 0
    assert int(dut.sfp_tx_disable.value) == 1


# req: REQ-21, REQ-22, REQ-23, REQ-24, REQ-34, REQ-28
@cocotb.test()
async def test_regport_timing(dut):
    b = Bench(dut)
    await b.start()
    for v in (0xFFFFFFFF, 0x55AA55AA, 0xAA55AA55, 0x80000000, 1, 0x12345678, 0):
        await b.write(SCRATCH, v)
        await b.expect(SCRATCH, v, "scratch")
    # write effective 1 clock after h_we: read requested in the very next cycle
    await b.write(SCRATCH, 0xCAFEF00D)
    await b.cycle(re=1, addr=SCRATCH)
    await b.cycle()
    await b.cycle()
    assert int(dut.h_rdata.value) == 0xCAFEF00D
    # h_rdata must change to the addressed register within 2 clocks (from a different value)
    await b.expect(ID, DESIGN_ID)
    await b.expect(SCRATCH, 0xCAFEF00D)
    await b.expect(ID, DESIGN_ID)
    # h_rdata holds until next h_re, even if the register changes
    await b.read(SCRATCH)
    await b.write(SCRATCH, 0x11112222)
    for _ in range(12):
        await b.cycle()
        assert int(dut.h_rdata.value) == 0xCAFEF00D, "h_rdata must hold"
    await b.write(SCRATCH, 0x33334444)
    await b.idle(5)
    assert int(dut.h_rdata.value) == 0xCAFEF00D
    await b.expect(SCRATCH, 0x33334444)
    # back-to-back reads of different registers (read every second clock)
    for a, v in ((ID, DESIGN_ID), (SCRATCH, 0x33334444), (BUILD, 0)):
        await b.cycle(re=1, addr=a)
        await b.cycle()
        await b.cycle()
        assert int(dut.h_rdata.value) == v
    # word addressing: 4-byte steps, 32-bit width, no aliasing of neighbours
    await b.write(SCRATCH, 0xFFFFFFFF)
    await b.expect(0x00C, 0)
    await b.expect(ID, DESIGN_ID)
    await b.write(SCRATCH, 0)


# req: REQ-25, REQ-35
@cocotb.test()
async def test_unmapped_access(dut):
    b = Bench(dut)
    await b.start()
    await b.write(SCRATCH, 0xA5A5A5A5)
    await b.write(GATE_LEN, 4000)
    for a in UNMAPPED:
        await b.write(a, 0xFFFFFFFF)
        await b.expect(a, 0, "unmapped read")
    await b.expect(SCRATCH, 0xA5A5A5A5, "scratch after unmapped writes")
    await b.expect(GATE_LEN, 4000)
    await b.expect(CTRL, 0)
    await b.expect(STATUS, 0)
    # writes to RO registers are ignored
    for a in (ID, BUILD, STATUS, COUNT, GATE_ACT, MEAS):
        await b.write(a, 0xFFFFFFFF)
    await b.expect(ID, DESIGN_ID)
    await b.expect(BUILD, 0)
    await b.expect(STATUS, 0)
    await b.expect(COUNT, 0)
    await b.expect(GATE_ACT, 0)
    await b.expect(MEAS, 0)
    await b.expect(SCRATCH, 0xA5A5A5A5)
    await b.idle(30)
    assert await b.read(STATUS) == 0, "no measurement may start from RO/unmapped writes"


# req: REQ-03, REQ-41, REQ-14, REQ-08
@cocotb.test()
async def test_gate_len_clamp(dut):
    b = Bench(dut)
    await b.start()
    await b.expect(GATE_LEN, DEF_GATE)
    for w, e in ((0, 1000), (1, 1000), (999, 1000), (1000, 1000), (1001, 1001),
                 (5000, 5000), (10, 1000), (123456, 123456), (0xFFFFFFFF, 0xFFFFFFFF)):
        await b.write(GATE_LEN, w)
        await b.expect(GATE_LEN, e, f"gate_len write {w}")
        assert b.m.read_reg(GATE_LEN) == e
    # clamped gates last exactly 1000 clk_ref cycles (GATE_ACTUAL) and ~1000 in elapsed time
    await b.measure(0, expect_len=1000)
    await b.expect(GATE_LEN, 1000)
    await b.measure(999, expect_len=1000)
    await b.measure(1000)
    await b.measure(1001)


# req: REQ-01, REQ-04, REQ-07, REQ-08, REQ-09, REQ-10, REQ-32, REQ-06, REQ-12, REQ-23, REQ-24
@cocotb.test()
async def test_measure_basic(dut):
    b = Bench(dut)
    await b.start()
    await b.measure(2000)
    # one START = exactly one measurement: stays done, no re-run
    await b.idle(2500)
    assert await b.read(STATUS) == 2
    await b.expect(MEAS, 1)
    # START reads back 0; LED_EN kept
    await b.expect(CTRL, 0)
    await b.write(CTRL, 3)       # START + LED_EN
    await b.expect(CTRL, 2, "START self-clears, LED_EN set")
    # DONE clears when START accepted: previous results kept until the gate ends
    st = await b.read(STATUS)
    assert st == 1
    await b.expect(GATE_ACT, 2000)
    while (await b.read(STATUS)) & 2 == 0:
        pass
    await b.expect(MEAS, 2)
    await b.write(CTRL, 0)
    await b.expect(CTRL, 0)
    for v in (0xFFFFFFFC, 0xFFFFFFFE, 0x2, 0x0):
        await b.write(CTRL, v)
        await b.expect(CTRL, v & 2, f"CTRL write {v:#x}")
        assert b.m.read_reg(CTRL) == v & 2
    assert await b.read(STATUS) == 2
    await b.expect(MEAS, 2, "CTRL writes without START do not measure")
    # a longer gate for the ratio 25:4
    await b.measure(12500)


# req: REQ-05, REQ-31, REQ-42, REQ-04
@cocotb.test()
async def test_busy_ignore(dut):
    b = Bench(dut)
    await b.start()
    await b.write(GATE_LEN, 3000)
    await b.idle(1)
    t0 = b.cycles
    await b.write(CTRL, 1)
    await b.idle(40)
    # inside the gate (cycles 40..~2000 after START): hammer START and GATE_LEN, each clock
    while b.cycles - t0 < 2000:
        n = b.cycles - t0
        if n % 3 == 0:
            await b.write(CTRL, 1)           # START while BUSY: ignored
        elif n % 3 == 1:
            await b.write(GATE_LEN, 1000 + (n % 7) * 500)   # ignored while BUSY
        else:
            await b.write(CTRL, 0x3)
    assert (await b.read(GATE_LEN)) == 3000, "GATE_LEN write while BUSY must be ignored"
    assert (await b.read(STATUS)) == 1
    while True:
        st = await b.read(STATUS)
        if st & 2:
            break
        assert b.cycles - t0 < 3400, "gate longer than latched 3000 (START re-armed?)"
    el = b.cycles - t0
    assert 2999 <= el <= 3045, el
    await b.idle(20)
    await b.expect(GATE_ACT, 3000, "latched gate kept")
    await b.expect(MEAS, 1)
    await b.expect(GATE_LEN, 3000)
    cnt = await b.read(COUNT)
    assert 480 - 3 <= cnt <= 480 + 3, cnt
    await b.idle(3500)
    await b.expect(MEAS, 1, "exactly one measurement")
    assert await b.read(STATUS) == 2
    # after done the write is taken again
    await b.write(GATE_LEN, 2222)
    await b.expect(GATE_LEN, 2222)
    # GATE_LEN written one clock before START is the one latched
    await b.write(GATE_LEN, 1500)
    await b.write(CTRL, 1)
    await b.idle(60)
    await b.write(GATE_LEN, 9999)      # ignored while busy
    while (await b.read(STATUS)) & 2 == 0:
        pass
    await b.idle(20)
    await b.expect(GATE_ACT, 1500)
    await b.expect(GATE_LEN, 1500)
    await b.expect(MEAS, 2)


# req: REQ-11, REQ-43, REQ-14, REQ-01, REQ-13, REQ-10, REQ-09, REQ-32
@cocotb.test()
async def test_meas_done_multi(dut):
    b = Bench(dut)
    await b.start()
    for gl in (1000, 1234, 2500, 1000, 1777, 1000):
        await b.measure(gl)
    await b.expect(MEAS, 6)
    # MEAS_DONE is not cleared by other writes
    await b.write(CTRL, 2)
    await b.write(SCRATCH, 0)
    await b.write(GATE_LEN, 0)
    await b.expect(MEAS, 6)
    # five equal gates: counts spread by at most 3 edges
    cs = []
    for _ in range(5):
        await b.measure(5000)
        cs.append(await b.read(COUNT))
    assert max(cs) - min(cs) <= 3, cs
    await b.expect(MEAS, 11)


# req: REQ-15, REQ-16, REQ-17, REQ-18, REQ-29
@cocotb.test()
async def test_led_blink(dut):
    b = Bench(dut)
    await b.start()
    await b.expect(CTRL, 0)
    for _ in range(700):
        await b.cycle()
        assert int(dut.led.value) == 0
    await b.write(CTRL, 2)
    t = {0: [], 1: []}
    prev = int(dut.led.value)
    N = 2400
    for i in range(N):
        await b.cycle()
        v = int(dut.led.value)
        for k in (0, 1):
            if ((v >> k) & 1) != ((prev >> k) & 1):
                t[k].append(i)
        prev = v
    exp0 = LED0 * 25 // 4          # 250 clk_ref cycles per half period
    exp1 = LED1
    assert len(t[0]) >= 6 and len(t[1]) >= 5, t
    for k, e in ((0, exp0), (1, exp1)):
        for x, y in zip(t[k][1:], t[k][2:]):
            assert abs((y - x) - e) <= 8, f"led{k} half period {y - x} expected {e}"
        # 50 percent duty: consecutive half periods equal
        iv = [y - x for x, y in zip(t[k][1:], t[k][2:])]
        assert max(iv) - min(iv) <= 8
    # LED_EN cleared: both 0 again
    await b.write(CTRL, 0)
    await b.idle(12)
    for _ in range(800):
        await b.cycle()
        assert int(dut.led.value) == 0
    # LED_EN set during a measurement: leds follow; START with LED_EN=0 keeps leds 0
    await b.measure(1500, led_en=0)
    assert int(dut.led.value) == 0


# req: REQ-37, REQ-33, REQ-36, REQ-18, REQ-02
@cocotb.test()
async def test_reset_mid_run(dut):
    b = Bench(dut)
    await b.start()
    await b.write(SCRATCH, 0xDEADBEEF)
    await b.measure(1000)
    await b.write(GATE_LEN, 2000)
    await b.write(CTRL, 3)
    await b.idle(300)
    await b.reset(5)
    for a in (ID, BUILD, SCRATCH, GATE_LEN, CTRL, STATUS, COUNT, GATE_ACT, MEAS):
        await b.expect_model(a, "after rst")
    assert b.m.read_reg(GATE_LEN) == DEF_GATE
    await b.idle(2500)
    await b.expect(STATUS, 0, "no gate after reset")
    await b.expect(MEAS, 0)
    assert int(dut.led.value) == 0
    # works again
    await b.measure(1000)
    await b.expect(MEAS, 1)


# req: REQ-19, REQ-23, REQ-24, REQ-25, REQ-35, REQ-28, REQ-31, REQ-05, REQ-03, REQ-08, REQ-14
@cocotb.test()
async def test_random_traffic(dut):
    seed = int(getattr(cocotb, "RANDOM_SEED", 1))
    rnd = random.Random(seed)
    b = Bench(dut)
    await b.start()
    regs = [ID, BUILD, SCRATCH, GATE_LEN, CTRL, STATUS, COUNT, GATE_ACT, MEAS]
    static = [ID, BUILD, SCRATCH, GATE_LEN, CTRL]
    for rep in range(8):
        # idle phase: all registers must equal the model
        for _ in range(40):
            op = rnd.randrange(6)
            if op == 0:
                await b.write(SCRATCH, rnd.choice([0, 1, 0xFFFFFFFF, rnd.getrandbits(32)]))
            elif op == 1:
                await b.write(GATE_LEN, rnd.choice([0, 999, 1000, 1001, 2000, 3000, rnd.randrange(0, 4000)]))
            elif op == 2:
                await b.write(CTRL, rnd.getrandbits(32) & 0xFFFFFFFE)
            elif op == 3:
                a = rnd.choice(UNMAPPED + [ID, BUILD, STATUS, COUNT, GATE_ACT, MEAS])
                await b.write(a, rnd.getrandbits(32))
            else:
                a = rnd.choice(regs + UNMAPPED)
                if a in regs or a in UNMAPPED:
                    await b.expect_model(a, f"seed {seed} idle")
            if rnd.random() < 0.3:
                await b.idle(rnd.randrange(1, 4))
        for a in regs:
            if a not in (COUNT,):
                await b.expect_model(a, "idle sweep")
        # measurement with random traffic in the middle of the gate
        gl = rnd.choice([1000, 1500, 3000])
        await b.write(GATE_LEN, gl)
        await b.idle(1)
        prev = await b.read(MEAS)
        t0 = b.cycles
        led = rnd.randrange(2)
        await b.write(CTRL, 1 | (led << 1))
        await b.idle(rnd.randrange(30, 60))
        while b.cycles - t0 < gl * 6 // 10:
            op = rnd.randrange(5)
            if op == 0:
                await b.write(GATE_LEN, rnd.getrandbits(16))
            elif op == 1:
                await b.write(CTRL, 1 | (rnd.randrange(2) << 1))
            elif op == 2:
                await b.write(SCRATCH, rnd.getrandbits(32))
            else:
                a = rnd.choice(static + UNMAPPED)
                await b.expect_model(a, f"seed {seed} busy")
        assert (await b.read(STATUS)) == 1
        while True:
            st = await b.read(STATUS)
            if st & 2:
                break
            assert b.cycles - t0 < gl + 300
        await b.idle(20)
        for a in regs:
            got = await b.read(a)
            exp = b.m.read_reg(a)
            if a == COUNT:
                assert abs(got - exp) <= 3, (got, exp)
            else:
                assert got == exp, f"seed {seed} reg {a:#x}: {got:#x} vs model {exp:#x}"
        assert (await b.read(MEAS)) == prev + 1
        assert (await b.read(GATE_ACT)) == gl
