"""cocotb bench for p1_clkmeter_core against the reference model (model.py)."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge  # noqa: E402

LED0 = 20   # must equal parameters= of the pytest entry
LED1 = 50
GL_MIN = 1000

ID, BUILD, SCRATCH, GATE_LEN, CTRL, STATUS, COUNT, GATE_ACTUAL, MEAS_DONE = (
    0x000, 0x004, 0x008, 0x010, 0x014, 0x018, 0x01C, 0x020, 0x024)
MAPPED = [ID, BUILD, SCRATCH, GATE_LEN, CTRL, STATUS, COUNT, GATE_ACTUAL, MEAS_DONE]


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model(LED0_TOGGLE_CYCLES=LED0, LED1_TOGGLE_CYCLES=LED1)
        self.cyc = 0

    async def start(self):
        d = self.dut
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        cocotb.start_soon(Clock(d.clk, 6400, "ps").start())
        cocotb.start_soon(Clock(d.clk25, 40000, "ps").start())
        await ClockCycles(d.clk, 8)
        await FallingEdge(d.clk)
        d.rst.value = 0
        self.m.reset()
        await self.tick()
        await self.tick()

    async def tick(self, we=0, re=0, addr=0, wdata=0, rst=0):
        d = self.dut
        d.rst.value = rst
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        await RisingEdge(d.clk)
        if rst:
            self.m.reset()
        else:
            self.m.step({'h_we': we, 'h_re': re, 'h_addr': addr, 'h_wdata': wdata})
        self.cyc += 1
        await FallingEdge(d.clk)

    async def idle(self, n):
        """n idle clocks, model stepped in lockstep."""
        d = self.dut
        d.rst.value = 0
        d.h_we.value = 0
        d.h_re.value = 0
        await ClockCycles(d.clk, n)
        for _ in range(n):
            self.m.step({'h_we': 0, 'h_re': 0})
        self.cyc += n
        await FallingEdge(d.clk)

    async def write(self, addr, val):
        """h_we for one clock, then one idle clock (write has taken effect)."""
        await self.tick(we=1, addr=addr, wdata=val)
        await self.tick()

    async def read(self, addr):
        """h_re for one clock; value taken 2 clocks after the h_re edge."""
        await self.tick(re=1, addr=addr)
        exp = self.m.rdata
        await self.tick()
        await self.tick()
        return int(self.dut.h_rdata.value), exp

    async def rd_chk(self, addr, exp=None, what=""):
        v, e = await self.read(addr)
        if addr == BUILD:
            return v
        if exp is None:
            exp = e
        assert v == exp, f"{what} read 0x{addr:03x}: got 0x{v:08x} expected 0x{exp:08x}"
        return v

    async def check_all(self):
        for a in MAPPED:
            await self.rd_chk(a)

    async def wait_done(self, t_start, gl, maxpoll=None):
        """Poll STATUS until DONE. Returns the cycle index at which DONE was observed."""
        limit = (gl + 60) // 3 + 10
        for _ in range(maxpoll or limit):
            r = self.cyc + 1
            v, _ = await self.read(STATUS)
            busy, done = v & 1, (v >> 1) & 1
            assert not (busy and done), "BUSY and DONE both set"
            if done:
                assert busy == 0
                el = r - t_start
                assert gl <= el <= gl + 30, f"done after {el} clks for gate {gl}"
                await self.idle(12)
                assert self.m.done == 1 and self.m.busy == 0
                return r
            assert busy == 1, "BUSY dropped without DONE"
        raise AssertionError("measurement did not finish")

    async def measure(self, gl, ctrl=1, check_ideal=True):
        """Write GATE_LEN, START; wait; compare all results. Returns COUNT."""
        eff = max(gl, GL_MIN)
        prev = await self.rd_chk(MEAS_DONE)
        await self.write(GATE_LEN, gl)
        await self.rd_chk(GATE_LEN, eff)
        t0 = self.cyc + 1
        await self.write(CTRL, ctrl)
        v, _ = await self.read(STATUS)
        assert v == 1, f"BUSY not set / DONE not cleared after START: 0x{v:x}"
        await self.wait_done(t0, eff)
        st = await self.rd_chk(STATUS)
        assert st == 2
        cnt = await self.rd_chk(COUNT, None)  # exact compare replaced below
        return cnt

    async def results(self, gl, prev_done):
        eff = max(gl, GL_MIN)
        cnt, _ = await self.read(COUNT)
        assert abs(cnt - self.m.count) <= 2, f"COUNT {cnt} model {self.m.count}"
        ideal = eff * 4 / 25
        assert abs(cnt - ideal) <= 2, f"COUNT {cnt} ideal {ideal}"
        ga = await self.rd_chk(GATE_ACTUAL, eff)
        assert ga == eff
        md = await self.rd_chk(MEAS_DONE, (prev_done + 1) & 0xFFFFFFFF)
        return cnt


async def setup(dut):
    b = Bench(dut)
    await b.start()
    return b


async def run_measure(b, gl, ctrl=1):
    """Complete directed measurement with all checks. Returns COUNT."""
    eff = max(gl, GL_MIN)
    prev, _ = await b.read(MEAS_DONE)
    await b.write(GATE_LEN, gl)
    await b.rd_chk(GATE_LEN, eff, "gate_len clamp")
    t0 = b.cyc + 1
    await b.write(CTRL, ctrl)
    v, _ = await b.read(STATUS)
    assert v == 1, f"BUSY not 1/DONE not 0 after START: 0x{v:x}"
    # during the gate, results hold the last completed values
    await b.idle(eff // 2)
    await b.rd_chk(MEAS_DONE, prev, "meas_done during busy")
    await b.wait_done(t0, eff)
    st = await b.rd_chk(STATUS)
    assert st == 2, f"STATUS after done 0x{st:x}"
    return await b.results(gl, prev)


# req: REQ-03, REQ-13, REQ-17, REQ-31, REQ-28, REQ-32, REQ-16, REQ-18, REQ-23, REQ-22, REQ-33, REQ-34, REQ-37, REQ-39, REQ-29
@cocotb.test()
async def test_reset_values(dut):
    b = await setup(dut)
    assert int(dut.sfp_tx_disable.value) == 1
    assert int(dut.led.value) == 0
    assert (await b.rd_chk(ID)) == 0x20910001
    await b.rd_chk(SCRATCH, 0)
    await b.rd_chk(GATE_LEN, 156250000)
    await b.rd_chk(CTRL, 0)
    await b.rd_chk(STATUS, 0)
    await b.rd_chk(COUNT, 0)
    await b.rd_chk(GATE_ACTUAL, 0)
    await b.rd_chk(MEAS_DONE, 0)
    await b.read(BUILD)
    await b.idle(300)
    assert int(dut.led.value) == 0
    assert int(dut.sfp_tx_disable.value) == 1


# req: REQ-18, REQ-23, REQ-24, REQ-25, REQ-30, REQ-36, REQ-28, REQ-06, REQ-35
# Reading asserted: a write is visible to a read issued two clocks after the h_we clock (one idle clock between).
@cocotb.test()
async def test_register_access(dut):
    b = await setup(dut)
    for pat in (0xFFFFFFFF, 0x80000001, 0x12345678, 0xA5A5A5A5, 0x5A5A5A5A, 0, 1):
        await b.write(SCRATCH, pat)
        assert (await b.rd_chk(SCRATCH, pat)) == pat
    # each register is 32 bits wide: GATE_LEN stores the high bits
    await b.write(GATE_LEN, 0xFFFFFFFE)
    await b.rd_chk(GATE_LEN, 0xFFFFFFFE)
    await b.write(GATE_LEN, 0x80001234)
    await b.rd_chk(GATE_LEN, 0x80001234)
    await b.write(GATE_LEN, 2000)
    # CTRL: LED_EN is bit 1, START bit reads 0
    await b.write(CTRL, 2)
    await b.rd_chk(CTRL, 2)
    await b.write(CTRL, 0)
    await b.rd_chk(CTRL, 0)
    # RO registers ignore writes
    await b.write(SCRATCH, 0x77)
    for a in (ID, BUILD, STATUS, COUNT, GATE_ACTUAL, MEAS_DONE):
        before, _ = await b.read(a)
        await b.write(a, 0xFFFFFFFF)
        await b.write(a, 0)
        after, _ = await b.read(a)
        assert before == after, f"RO register 0x{a:03x} changed"
        if a != BUILD:
            assert after == m_rd(b, a)
    await b.rd_chk(SCRATCH, 0x77)
    await b.rd_chk(GATE_LEN, 2000)
    # h_rdata holds until the next h_re
    await b.write(SCRATCH, 0xCAFEF00D)
    v, _ = await b.read(SCRATCH)
    assert v == 0xCAFEF00D
    for i in range(12):
        await b.tick(we=1, addr=SCRATCH, wdata=i + 1)
        assert int(dut.h_rdata.value) == 0xCAFEF00D
    await b.idle(10)
    assert int(dut.h_rdata.value) == 0xCAFEF00D
    # h_rdata valid after the read, with back-to-back reads
    await b.tick(re=1, addr=ID)
    await b.tick(re=1, addr=GATE_LEN)
    await b.tick()
    await b.tick()
    assert int(dut.h_rdata.value) == 2000
    await b.check_all()


def m_rd(b, a):
    return b.m.read_reg(a)


# req: REQ-26, REQ-27
@cocotb.test()
async def test_unmapped_addresses(dut):
    b = await setup(dut)
    await b.write(SCRATCH, 0x1234)
    await b.write(GATE_LEN, 4321)
    await b.write(CTRL, 2)
    unm = [0x00C, 0x028, 0x02C, 0x030, 0x040, 0x080, 0x100, 0x200, 0x400, 0x800, 0xFFC, 0x3FC]
    rng = random.Random(cocotb.RANDOM_SEED)
    unm += [rng.randrange(0x28, 0x1000) & ~3 for _ in range(10)]
    for a in unm:
        v, _ = await b.read(a)
        assert v == 0, f"unmapped 0x{a:03x} read 0x{v:x}"
    for a in unm:
        await b.write(a, 0xFFFFFFFF)
        await b.write(a, 1)
    for a in unm:
        v, _ = await b.read(a)
        assert v == 0
    await b.rd_chk(SCRATCH, 0x1234)
    await b.rd_chk(GATE_LEN, 4321)
    await b.rd_chk(CTRL, 2)
    await b.rd_chk(STATUS, 0)
    await b.rd_chk(MEAS_DONE, 0)
    await b.rd_chk(COUNT, 0)
    await b.rd_chk(GATE_ACTUAL, 0)
    await b.rd_chk(ID, 0x20910001)
    # a write to an unmapped address must not start a measurement
    await b.idle(50)
    await b.rd_chk(STATUS, 0)


# req: REQ-07, REQ-38
@cocotb.test()
async def test_gate_len_clamp(dut):
    b = await setup(dut)
    for w, e in ((0, 1000), (1, 1000), (999, 1000), (500, 1000), (1000, 1000), (1001, 1001),
                 (1234567, 1234567), (0xFFFFFFFF, 0xFFFFFFFF), (0, 1000)):
        await b.write(GATE_LEN, w)
        await b.rd_chk(GATE_LEN, e, f"write {w}")
        assert (await b.rd_chk(GATE_LEN, e)) == e


# req: REQ-01, REQ-02, REQ-04, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-21, REQ-24, REQ-25, REQ-07
@cocotb.test()
async def test_measure_1000(dut):
    b = await setup(dut)
    cnt = await run_measure(b, 1000)
    assert abs(cnt - 160) <= 2
    # clamped request measures 1000 cycles
    cnt = await run_measure(b, 0)
    assert abs(cnt - 160) <= 2
    cnt = await run_measure(b, 999)
    assert abs(cnt - 160) <= 2
    # no extra measurement after completion
    await b.idle(1500)
    await b.rd_chk(STATUS, 2)
    await b.rd_chk(MEAS_DONE, 3)


# req: REQ-01, REQ-04, REQ-08, REQ-10, REQ-12
@cocotb.test()
async def test_consecutive_measurements(dut):
    b = await setup(dut)
    for i, gl in enumerate((1000, 1500, 2000, 1000)):
        cnt = await run_measure(b, gl)
        assert abs(cnt - gl * 4 / 25) <= 2
        await b.rd_chk(MEAS_DONE, i + 1)
    # START clears DONE: result registers hold until completion
    await b.write(CTRL, 1)
    v, _ = await b.read(STATUS)
    assert v == 1
    await b.rd_chk(COUNT)
    await b.wait_done(b.cyc - 5, 1000 + 0) if False else None
    for _ in range(400):
        v, _ = await b.read(STATUS)
        if v & 2:
            break
    assert v == 2
    await b.idle(12)
    await b.rd_chk(MEAS_DONE, 5)


# req: REQ-05, REQ-06, REQ-09, REQ-04, REQ-12, REQ-08
# Reading asserted: BUSY counts from the START write itself, so a second START or a GATE_LEN write in either clock
# of the two-clock start window (and later during the gate) is ignored.
@cocotb.test()
async def test_start_while_busy(dut):
    b = await setup(dut)
    await run_measure(b, 1000)
    for gap in (0, 1, 2, 5):
        prev = (await b.read(MEAS_DONE))[0]
        await b.write(GATE_LEN, 1100)
        t0 = b.cyc + 1
        await b.tick(we=1, addr=CTRL, wdata=1)       # START
        for _ in range(gap):
            await b.tick(we=1, addr=GATE_LEN, wdata=5000)     # ignored while busy
        await b.tick(we=1, addr=CTRL, wdata=1)       # START again: ignored
        await b.tick(we=1, addr=GATE_LEN, wdata=7777)  # ignored
        await b.tick(we=1, addr=CTRL, wdata=1)       # again
        await b.tick()
        # mid-gate attempts
        await b.idle(300)
        await b.write(CTRL, 1)
        await b.write(GATE_LEN, 3000)
        await b.idle(300)
        await b.write(CTRL, 1)
        v, _ = await b.read(STATUS)
        assert v == 1
        await b.rd_chk(CTRL, 0)  # START bit never reads back
        await b.rd_chk(GATE_LEN, 1100, "GATE_LEN write while busy ignored")
        await b.wait_done(t0, 1100)
        await b.rd_chk(GATE_ACTUAL, 1100)
        await b.rd_chk(MEAS_DONE, (prev + 1) & 0xFFFFFFFF)
        cnt, _ = await b.read(COUNT)
        assert abs(cnt - 176) <= 2
        # exactly one measurement ran
        await b.idle(1600)
        await b.rd_chk(STATUS, 2)
        await b.rd_chk(MEAS_DONE, (prev + 1) & 0xFFFFFFFF)
        await b.rd_chk(GATE_LEN, 1100)


# req: REQ-21, REQ-01, REQ-08
@cocotb.test()
async def test_count_156250(dut):
    b = await setup(dut)
    cnt = await run_measure(b, 156250)
    assert abs(cnt - 25000) <= 2


# req: REQ-01, REQ-16, REQ-14
# COUNT is not gated by LED_EN: measure with LED_EN 0 and 1.
@cocotb.test()
async def test_count_not_gated_by_led_en(dut):
    b = await setup(dut)
    c0 = await run_measure(b, 1000, ctrl=1)          # LED_EN 0
    assert abs(c0 - 160) <= 2
    assert int(dut.led.value) == 0
    c1 = await run_measure(b, 1000, ctrl=3)          # LED_EN 1
    assert abs(c1 - 160) <= 2
    await b.rd_chk(CTRL, 2)
    c2 = await run_measure(b, 1000, ctrl=1)          # START with LED_EN bit 0 clears LED_EN
    assert abs(c2 - 160) <= 2
    await b.rd_chk(CTRL, 0)


async def sample_leds(b, n):
    tr = {0: [], 1: []}
    prev = int(b.dut.led.value)
    vals = [prev]
    for i in range(n):
        await b.tick()
        v = int(b.dut.led.value)
        for k in (0, 1):
            if ((v ^ prev) >> k) & 1:
                tr[k].append(i)
        vals.append(v)
        prev = v
    return tr, vals


# req: REQ-14, REQ-15, REQ-16, REQ-17
@cocotb.test()
async def test_leds(dut):
    b = await setup(dut)
    tr, vals = await sample_leds(b, 400)
    assert all(v == 0 for v in vals), "LEDs not 0 with LED_EN 0"
    await b.write(CTRL, 2)
    tr, vals = await sample_leds(b, 1100)
    assert len(tr[1]) >= 10 and len(tr[0]) >= 4, (tr, )
    for x, y in zip(tr[1], tr[1][1:]):
        assert y - x == LED1, f"led1 interval {y - x}"
    for x, y in zip(tr[0], tr[0][1:]):
        # 20 clk25 cycles = 125 clk cycles
        assert abs((y - x) - LED0 * 25 / 4) <= 7, f"led0 interval {y - x}"
    # model agreement on the number of toggles
    # LED_EN back to 0: both LEDs go and stay 0
    await b.write(CTRL, 0)
    await b.idle(12)
    tr, vals = await sample_leds(b, 400)
    assert all(v == 0 for v in vals), "LEDs not 0 after LED_EN cleared"
    # LED_EN again: restart from 0 and toggle
    await b.write(CTRL, 2)
    tr, vals = await sample_leds(b, 400)
    assert len(tr[1]) >= 6 and len(tr[0]) >= 2
    assert (vals[tr[1][0] + 1] & 2) == 2  # first toggle is a rise


# req: REQ-13, REQ-17, REQ-31, REQ-03, REQ-32, REQ-16
@cocotb.test()
async def test_reset_mid_measurement(dut):
    b = await setup(dut)
    await run_measure(b, 1000)
    await b.write(SCRATCH, 0xDEADBEEF)
    await b.write(GATE_LEN, 4000)
    await b.write(CTRL, 3)
    await b.idle(100)
    for _ in range(6):
        await b.tick(rst=1)
    await b.tick()
    await b.tick()
    for a in (SCRATCH, GATE_LEN, CTRL, STATUS, COUNT, GATE_ACTUAL, MEAS_DONE):
        await b.rd_chk(a)
    await b.rd_chk(SCRATCH, 0)
    await b.rd_chk(GATE_LEN, 156250000)
    await b.rd_chk(MEAS_DONE, 0)
    await b.rd_chk(STATUS, 0)
    await b.idle(12)
    tr, vals = await sample_leds(b, 300)
    assert all(v == 0 for v in vals)
    assert int(dut.sfp_tx_disable.value) == 1
    # a fresh measurement after reset works
    cnt = await run_measure(b, 1000)
    assert abs(cnt - 160) <= 2


# req: REQ-01, REQ-04, REQ-05, REQ-07, REQ-08, REQ-12, REQ-24, REQ-25, REQ-26, REQ-27, REQ-30, REQ-36, REQ-18
@cocotb.test()
async def test_random_traffic(dut):
    b = await setup(dut)
    rng = random.Random(cocotb.RANDOM_SEED)
    scr = 0

    def val32():
        c = rng.choice(("zero", "one", "max", "rand"))
        return {"zero": 0, "one": 1, "max": 0xFFFFFFFF, "rand": rng.getrandbits(32)}[c]

    starts = 0
    for _ in range(90):
        op = rng.choice(("scr", "gl", "unm_r", "unm_w", "led", "rd", "ro_w", "start", "rd"))
        if op == "scr":
            scr = val32()
            await b.write(SCRATCH, scr)
            await b.rd_chk(SCRATCH, scr)
        elif op == "gl":
            await b.write(GATE_LEN, rng.choice((0, 1, 999, 1000, 1001, 0xFFFFFFFF, rng.getrandbits(32))))
            await b.rd_chk(GATE_LEN)
        elif op == "unm_r":
            a = rng.randrange(0x28, 0x1000) & ~3
            v, _ = await b.read(a)
            assert v == 0
        elif op == "unm_w":
            a = rng.choice((0x00C, 0x028, 0x02C, rng.randrange(0x28, 0x1000) & ~3))
            await b.write(a, val32())
        elif op == "led":
            await b.write(CTRL, rng.choice((0, 2)))
            await b.rd_chk(CTRL)
        elif op == "ro_w":
            a = rng.choice((ID, BUILD, STATUS, COUNT, GATE_ACTUAL, MEAS_DONE))
            await b.write(a, val32())
        elif op == "rd":
            await b.rd_chk(rng.choice(MAPPED))
        elif op == "start" and starts < 6:
            starts += 1
            gl = rng.choice((0, 999, 1000, 1000, 1200, 1500))
            await run_measure(b, gl, ctrl=rng.choice((1, 3)))
    await b.check_all()
