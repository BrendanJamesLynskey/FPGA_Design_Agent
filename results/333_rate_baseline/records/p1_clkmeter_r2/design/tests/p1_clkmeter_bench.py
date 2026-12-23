"""cocotb bench for p1_clkmeter_core (register-port core of the clock frequency meter).

Checks the RTL against model.py. The model is stepped in lock-step with the clock, one step per
bus cycle (Env.cycle). The model has an ideal 4:25 c3clk:refclk ratio; the RTL c3clk is driven
by a real 25 MHz clock (40 ns) against a 156.25 MHz refclk (6.4 ns) with a random phase.

Readings fixed by this bench (no gap-report note, so named here):
 * a read request is captured at edge E0; h_rdata is sampled after E2 ("within 2 clocks") and
   must hold for two more clocks without h_re.
 * the clock after a START write (E1) is "inside the busy window": a GATE_LEN / START written at
   offset 1 is either ignored or not (both readings pass); the bench asserts the strict reading
   (ignored, no effect) for offsets >= 2, and for offset 1 only that exactly one gate of the
   latched length ran.
 * a CTRL write while BUSY keeps LED_EN unchanged (the bench never changes LED_EN in that write).
 * BUILD (USR_ACCESS) is a hardware item: the bench only checks that it reads without X and is
   stable and read-only.
"""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer, Edge  # noqa: E402
from cocotb.utils import get_sim_time  # noqa: E402

H0 = 40       # LED0_HALF_PERIOD_CYCLES (c3clk cycles), overridden for speed
H1 = 200      # LED1_HALF_PERIOD_CYCLES (refclk cycles), overridden for speed
PARAMS = dict(LED0_HALF_PERIOD_CYCLES=H0, LED1_HALF_PERIOD_CYCLES=H1)
CLK_PS = 6400     # 156.25 MHz
C3_PS = 40000     # 25 MHz
MASK = 0xFFFFFFFF
GL_DEF = 156250000
M = model.Model(**PARAMS)

A_ID, A_BUILD, A_SCR, A_GL, A_CTRL, A_ST, A_CNT, A_GA, A_MD = 0, 4, 8, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24
MAPPED = [A_ID, A_SCR, A_GL, A_CTRL, A_ST, A_CNT, A_GA, A_MD]
UNMAPPED = [0x00C, 0x028, 0x02C, 0x030, 0x0FC, 0x100, 0x400, 0x7FC, 0x800, 0xFFC]
RO_REGS = [A_ID, A_BUILD, A_ST, A_CNT, A_GA, A_MD]


def pick(dut, names):
    for n in names:
        try:
            return getattr(dut, n)
        except AttributeError:
            continue
    return None


def safe_int(sig):
    try:
        return int(sig.value)
    except ValueError:
        return None


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.m = M
        self.errors = []
        self.led_ev = {0: [], 1: []}
        self.off_cnt = 0

    @classmethod
    async def create(cls, dut):
        s = cls(dut)
        c3 = pick(dut, ["clk25_c3", "c3clk", "clk_c3", "c3_clk", "clk25", "clk_25", "c3"])
        assert c3 is not None, "no c3clk input found on the core (tried clk25_c3, c3clk, ...)"
        s.c3 = c3
        for sig in (dut.h_we, dut.h_re, dut.h_addr, dut.h_wdata):
            sig.value = 0
        rst = pick(dut, ["rst"])
        if rst is not None:
            rst.value = 1
        rnd = random.Random(getattr(cocotb, "RANDOM_SEED", 1))
        cocotb.start_soon(Clock(dut.clk, CLK_PS, "ps").start())

        async def start_c3():
            await Timer(rnd.randrange(1, C3_PS), "ps")
            await Clock(c3, C3_PS, "ps").start()
        cocotb.start_soon(start_c3())
        for _ in range(6):
            await RisingEdge(dut.clk)
        if rst is not None:
            await Timer(1, "ps")
            rst.value = 0
            M.reset()
        await RisingEdge(dut.clk)
        await Timer(1, "ps")
        cocotb.start_soon(s._monitor())
        cocotb.start_soon(s._led_events())
        return s

    async def _monitor(self):
        # sfp_tx_disable high at all times; led = 0 whenever LED_EN = 0 (30 clocks allowance for
        # a synchroniser on the enable into the c3clk domain)
        d = self.dut
        sfp = pick(d, ["sfp_tx_disable"])
        n = 0
        while True:
            await RisingEdge(d.clk)
            await Timer(1, "ps")
            n += 1
            if sfp is not None and n > 1:
                v = safe_int(sfp)
                if v != 1:
                    self.errors.append("sfp_tx_disable=%r at %d" % (v, n))
            if self.m.led_en == 0:
                self.off_cnt += 1
            else:
                self.off_cnt = 0
            if self.off_cnt > 30:
                v = safe_int(d.led)
                if v != 0:
                    self.errors.append("led=%r while LED_EN=0" % (v,))

    async def _led_events(self):
        d = self.dut
        prev = safe_int(d.led) or 0
        while True:
            await Edge(d.led)
            v = safe_int(d.led)
            if v is None:
                continue
            t = get_sim_time("ps")
            for b in (0, 1):
                if ((v ^ prev) >> b) & 1:
                    self.led_ev[b].append((t, (v >> b) & 1))
            prev = v

    # ---------------------------------------------------------------- bus
    async def cycle(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        await RisingEdge(d.clk)
        self.m.step({"h_we": we, "h_re": 0, "h_addr": addr, "h_wdata": wdata})
        await Timer(1, "ps")
        return safe_int(d.h_rdata)

    async def idle(self, n):
        for _ in range(n):
            await self.cycle()

    async def write(self, addr, val):
        await self.cycle(we=1, addr=addr, wdata=val)

    async def read(self, addr, hold=0):
        await self.cycle(re=1, addr=addr)
        await self.cycle()
        v = await self.cycle()
        assert v is not None, "h_rdata is X/Z 2 clocks after h_re of %#x" % addr
        for _ in range(hold):
            w = await self.cycle()
            assert w == v, "h_rdata did not hold: %#x then %r (addr %#x)" % (v, w, addr)
        return v

    async def rd_cmp(self, addr, tol=0):
        exp = self.m.read_reg(addr)
        got = await self.read(addr)
        if (addr & 0xFFC) == A_BUILD:
            return got
        assert abs(got - exp) <= tol, "read %#x: got %#x expected %#x" % (addr, got, exp)
        return got

    async def cmp_all(self):
        for a in MAPPED:
            await self.rd_cmp(a, tol=2 if a == A_CNT else 0)

    # ------------------------------------------------------------ helpers
    async def gate_set(self, g):
        await self.write(A_GL, g)
        r = await self.read(A_GL)
        assert r == max(g, 1000), "GATE_LEN written %#x read %#x" % (g, r)
        assert r == self.m.read_reg(A_GL)

    def start_val(self):
        return 1 | (self.m.led_en << 1)

    async def start(self):
        await self.write(A_CTRL, self.start_val())
        await self.idle(2)     # BUSY is set within 2 clocks of the START write

    async def wait_done(self, limit):
        n = 0
        while True:
            v = await self.read(A_ST)
            n += 3
            if v == 2:
                assert self.m.busy == 0 and self.m.done == 1
                return n
            assert v == 1, "STATUS %#x while waiting for done" % v
            assert n < limit, "gate did not finish in %d clocks" % limit

    async def check_result(self, g, prev_md):
        cnt = await self.read(A_CNT)
        ga = await self.read(A_GA)
        md = await self.read(A_MD)
        st = await self.read(A_ST)
        assert ga == g, "GATE_ACTUAL %d != GATE_LEN at START %d" % (ga, g)
        assert st == 2, "STATUS %#x" % st
        assert md == (prev_md + 1) & MASK, "MEAS_DONE %d after %d" % (md, prev_md)
        assert md == self.m.meas_done
        assert cnt >> 16 == 0
        ideal = g * 4 / 25.0
        assert abs(cnt - ideal) < 2, "COUNT %d vs ideal %.2f for gate %d" % (cnt, ideal, g)
        assert abs(cnt - self.m.count) <= 2, "COUNT %d vs model %d" % (cnt, self.m.count)
        return cnt

    async def run_pipelined(self, g, extra=None):
        """START at offset 0, then STATUS is read every clock; extra = {offset: (addr, data)}
        replaces the read in that clock by a write. Returns the gate length seen on STATUS."""
        extra = extra or {}
        await self.cycle(we=1, addr=A_CTRL, wdata=self.start_val())
        st = []
        k = 0
        seen = False
        while True:
            k += 1
            if k in extra:
                a, dv = extra[k]
                v = await self.cycle(we=1, addr=a, wdata=dv)
            else:
                v = await self.cycle(re=1, addr=A_ST)
            st.append(v)
            assert v is not None
            if v & 1:
                seen = True
            if seen and not (v & 1):
                break
            assert k < g + 500, "gate did not end (last status %r)" % (st[-5:],)
        bf = next(i for i, x in enumerate(st) if x & 1)
        end = len(st) - 1
        assert bf <= 6, "BUSY first seen %d clocks after START" % bf
        for i in range(bf, end):
            assert st[i] == 1, "STATUS %#x inside the gate at %d" % (st[i], i)
        assert st[end] == 2, "STATUS %#x at the end of the gate" % st[end]
        d = end - bf
        assert g - 2 <= d <= g + 45, "gate seen as %d clocks for GATE_LEN %d" % (d, g)
        await self.idle(60)
        return d

    async def done(self):
        v = await self.read(A_ST)
        if v & 1:
            await self.wait_done(30000)
        if self.m.led_en:
            await self.write(A_CTRL, 0)
        await self.idle(40)
        assert not self.errors, self.errors[:5]


# =========================================================================== tests
# req: REQ-03, REQ-08, REQ-19, REQ-26, REQ-27, REQ-35, REQ-36, REQ-31, REQ-18
@cocotb.test()
async def test_reset_values(dut):
    env = await Env.create(dut)
    assert await env.read(A_ID) == 0x20910001
    assert await env.read(A_SCR) == 0
    assert await env.read(A_GL) == GL_DEF
    assert await env.read(A_CTRL) == 0          # LED_EN resets to 0
    assert await env.read(A_ST) == 0
    assert await env.read(A_CNT) == 0
    assert await env.read(A_GA) == 0
    assert await env.read(A_MD) == 0
    b1 = await env.read(A_BUILD)
    b2 = await env.read(A_BUILD)
    assert b1 == b2
    for _ in range(300):                        # LEDs 0 after reset until LED_EN is written 1
        await env.cycle()
        assert safe_int(dut.led) == 0
    await env.cmp_all()
    await env.done()


# req: REQ-20, REQ-22, REQ-23, REQ-24, REQ-25, REQ-34, REQ-28, REQ-07, REQ-26, REQ-27
@cocotb.test()
async def test_register_access(dut):
    env = await Env.create(dut)
    rnd = random.Random(getattr(cocotb, "RANDOM_SEED", 1) + 11)
    pats = [0, MASK, 0xA5A5A5A5, 0x5A5A5A5A, 0x80000000, 1] + [rnd.getrandbits(32) for _ in range(6)]
    for p in pats:
        await env.write(A_SCR, p)               # write at E0, read request at E1: new value
        assert await env.read(A_SCR, hold=2) == p
        assert await env.read(A_SCR | 1) == p   # h_addr[1:0] ignored
        assert await env.read(A_SCR | 3) == p
    await env.write(A_SCR | 3, 0x13572468)
    assert await env.read(A_SCR) == 0x13572468
    await env.write(A_SCR, 0xCAFEF00D)
    # mapped registers hold their values while others are accessed
    assert await env.read(A_ID, hold=2) == 0x20910001
    assert await env.read(A_GL) == GL_DEF
    # RO registers ignore writes, BUILD is stable
    for a in RO_REGS:
        before = await env.read(a)
        await env.write(a, MASK)
        after = await env.read(a)
        assert before == after, "RO %#x changed by a write" % a
    # unmapped: read 0, write ignored
    for a in UNMAPPED + [rnd.randrange(0x40, 0xFFF) & 0xFFC for _ in range(6)]:
        await env.write(a, MASK)
        assert await env.read(a) == 0, "unmapped %#x" % a
        assert await env.read(a | 2) == 0
    assert await env.read(A_SCR) == 0xCAFEF00D
    assert await env.read(A_GL) == GL_DEF
    assert await env.read(A_CTRL) == 0
    await env.cmp_all()
    # CTRL: LED_EN stored, START bit never reads back
    await env.write(A_CTRL, 2)
    assert await env.read(A_CTRL) == 2
    await env.write(A_CTRL, 0)
    assert await env.read(A_CTRL) == 0
    await env.write(A_SCR, 0)
    await env.cmp_all()
    await env.done()


# req: REQ-04, REQ-45, REQ-39, REQ-03, REQ-12
@cocotb.test()
async def test_gate_len_clamp(dut):
    env = await Env.create(dut)
    for w, e in [(0, 1000), (1, 1000), (999, 1000), (1000, 1000), (1001, 1001), (MASK, MASK),
                 (0x80000000, 0x80000000), (2500, 2500), (5, 1000), (998, 1000)]:
        await env.write(A_GL, w)
        assert await env.read(A_GL) == e, "write %#x" % w   # clamp at the write, not at START
    # a clamped value is what the gate uses
    await env.gate_set(999)
    prev = await env.read(A_MD)
    await env.start()
    await env.wait_done(5000)
    await env.check_result(1000, prev)
    await env.gate_set(1001)
    prev = await env.read(A_MD)
    await env.start()
    await env.wait_done(5000)
    await env.check_result(1001, prev)
    await env.done()


# req: REQ-01, REQ-02, REQ-05, REQ-07, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-36, REQ-37, REQ-41, REQ-20
@cocotb.test()
async def test_measurement_gates(dut):
    env = await Env.create(dut)
    for g in (1000, 1001, 1234, 2000, 2501):
        await env.gate_set(g)
        md0 = await env.read(A_MD)
        pc = await env.read(A_CNT)
        pg = await env.read(A_GA)
        # run A: polled, with COUNT/GATE_ACTUAL/MEAS_DONE held mid-gate
        await env.start()
        assert await env.read(A_ST) == 1                 # BUSY, DONE cleared by START
        ctrl = await env.read(A_CTRL)
        assert ctrl & 1 == 0 and ctrl == (env.m.led_en << 1)
        await env.idle(50)
        assert await env.read(A_CNT) == pc
        assert await env.read(A_GA) == pg
        assert await env.read(A_MD) == md0
        await env.wait_done(2 * g + 200)
        cnt = await env.check_result(g, md0)
        freq = cnt * 156.25e6 / g
        assert abs(freq - 25e6) / 25e6 < 0.02, "frequency %f" % freq
        # run B: STATUS every clock, gate length measured on BUSY
        await env.run_pipelined(g)
        cnt = await env.check_result(g, md0 + 1)
        # exactly one measurement per START: nothing more runs afterwards
        await env.idle(200)
        assert await env.read(A_ST) == 2
        assert await env.read(A_MD) == md0 + 2
        await env.cmp_all()
    await env.done()


# req: REQ-05, REQ-06, REQ-09, REQ-12, REQ-13
@cocotb.test()
async def test_start_while_busy(dut):
    env = await Env.create(dut)
    g = 1000
    await env.gate_set(g)
    for off in (1, 2, 3, 4, 5, 50, 500, 900):
        md0 = await env.read(A_MD)
        # a second START in each early clock of the gate and later ones: no restart, no 2nd gate
        d = await env.run_pipelined(g, extra={off: (A_CTRL, env.start_val())})
        assert await env.read(A_ST) == 2
        assert await env.read(A_MD) == md0 + 1, "START at offset %d" % off
        assert await env.read(A_GA) == g
        await env.check_result(g, md0)
    # two STARTs in consecutive clocks
    md0 = await env.read(A_MD)
    await env.cycle(we=1, addr=A_CTRL, wdata=1)
    await env.cycle(we=1, addr=A_CTRL, wdata=1)
    await env.idle(2)
    await env.wait_done(3 * g)
    await env.idle(100)
    await env.check_result(g, md0)
    await env.done()


# req: REQ-40, REQ-46, REQ-04
@cocotb.test()
async def test_gate_len_write_while_busy(dut):
    env = await Env.create(dut)
    g1 = 1100
    await env.gate_set(g1)
    for off, newv in [(1, 2000), (2, 2000), (3, 3), (5, 2000), (100, 1500), (500, 5), (900, 2500)]:
        md0 = await env.read(A_MD)
        await env.cycle(we=1, addr=A_CTRL, wdata=env.start_val())
        await env.idle(off - 1)
        await env.write(A_GL, newv)
        r = await env.read(A_GL)
        if off >= 2:
            assert r == g1, "GATE_LEN write at offset %d stored: %d" % (off, r)
        else:
            assert r in (g1, max(newv, 1000))        # offset 1: either reading, see header
        await env.wait_done(4 * g1)
        assert await env.read(A_GA) == g1
        md1 = await env.read(A_MD)
        assert md1 == md0 + 1
        gl = await env.read(A_GL)
        if off >= 2:
            assert gl == g1
            # does not apply at the next START
            await env.start()
            await env.wait_done(4 * g1)
            assert await env.read(A_GA) == g1
            assert await env.read(A_MD) == md0 + 2
        else:
            assert gl in (g1, max(newv, 1000))
            await env.gate_set(g1)
    await env.done()


# req: REQ-16, REQ-17, REQ-18, REQ-19, REQ-08
@cocotb.test()
async def test_leds(dut):
    env = await Env.create(dut)
    await env.write(A_SCR, 0)
    for _ in range(300):
        await env.cycle()
        assert safe_int(dut.led) == 0
    n0 = (len(env.led_ev[0]), len(env.led_ev[1]))
    await env.write(A_CTRL, 2)
    await env.idle(3200)
    t_dis = get_sim_time("ps")
    assert await env.read(A_CTRL) == 2
    for b, half_ps in ((0, H0 * C3_PS), (1, H1 * CLK_PS)):
        ev = [e for e in env.led_ev[b][n0[b]:] if e[0] < t_dis]
        assert len(ev) >= 7, "led[%d] toggled only %d times" % (b, len(ev))
        ts = [e[0] for e in ev][1:]
        for a, c in zip(ts, ts[1:]):
            assert abs((c - a) - half_ps) <= CLK_PS, \
                "led[%d] interval %d ps, expected %d" % (b, c - a, half_ps)
    # LED_EN = 0: both LEDs 0 (and stay 0)
    await env.write(A_CTRL, 0)
    await env.idle(40)
    for _ in range(600):
        await env.cycle()
        assert safe_int(dut.led) == 0
    # re-enable: toggling resumes
    n1 = (len(env.led_ev[0]), len(env.led_ev[1]))
    await env.write(A_CTRL, 2)
    await env.idle(900)
    assert len(env.led_ev[0]) > n1[0] and len(env.led_ev[1]) > n1[1]
    await env.done()


# req: REQ-31
@cocotb.test()
async def test_sfp_tx_disable_always(dut):
    env = await Env.create(dut)
    sfp = pick(dut, ["sfp_tx_disable"])
    assert sfp is not None
    for _ in range(300):
        await env.cycle()
        assert safe_int(sfp) == 1
    await env.gate_set(1000)
    await env.start()
    for _ in range(100):
        await env.cycle()
        assert safe_int(sfp) == 1
    await env.done()


# req: REQ-13, REQ-38
@cocotb.test()
async def test_meas_done_wrap(dut):
    env = await Env.create(dut)
    h = pick(dut, ["meas_done", "meas_done_q", "meas_done_r", "meas_cnt", "meas_count", "measdone",
                   "r_meas_done", "meas_done_reg"])
    await env.gate_set(1000)
    if h is not None:
        # RTL counter forced to 0xFFFFFFFF (a 2**32-measurement run is not possible)
        h.value = MASK
        env.m.meas_done = MASK
        await env.idle(2)
        assert await env.read(A_MD) == MASK
        await env.start()
        await env.wait_done(4000)
        assert await env.read(A_MD) == 0
        assert env.m.meas_done == 0
        await env.start()
        await env.wait_done(4000)
        assert await env.read(A_MD) == 1
    else:
        # internal counter not reachable from the bench: wrap checked on the model only,
        # RTL increments checked by test_measurement_gates
        env.m.meas_done = MASK
        await env.cycle(we=1, addr=A_CTRL, wdata=1)
        await env.idle(1100)
        assert env.m.meas_done == 0
        dut._log.warning("meas_done not visible: wrap not driven in the RTL")
        for _ in range(3):
            await env.idle(1)
        env.m.meas_done = 0
        # bring the model back in line with the RTL counter
        env.m.meas_done = await env.read(A_MD)
    await env.done()


# req: REQ-22, REQ-29, REQ-30, REQ-42, REQ-21, REQ-32, REQ-33, REQ-43, REQ-44
# structural: analysis items (REQ-21/32/33/43/44 are proven by the flow's analysis gates); this
# test only checks that the toplevel core has the register port, the 2-bit led and the c3 clock.
@cocotb.test()
async def test_structural_ports(dut):
    env = await Env.create(dut)
    name = getattr(dut, "_name", "p1_clkmeter_core")
    assert "p1_clkmeter_core" in str(name)
    assert len(dut.led) == 2
    assert len(dut.h_addr) == 12 and len(dut.h_wdata) == 32 and len(dut.h_rdata) == 32
    assert env.c3 is not None
    assert pick(dut, ["sfp_tx_disable"]) is not None
    await env.done()


# req: REQ-01, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-18, REQ-23, REQ-24, REQ-25, REQ-28, REQ-34, REQ-40, REQ-41, REQ-46
@cocotb.test()
async def test_random_traffic(dut):
    env = await Env.create(dut)
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    rnd = random.Random(seed)
    alladdr = [0, 8, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x0C, 0x28, 0x100, 0xFFC]

    def rgl():
        c = rnd.choice(("below", "min", "near", "rand", "huge"))
        return {"below": lambda: rnd.randrange(0, 1000), "min": lambda: 1000,
                "near": lambda: rnd.randrange(1001, 2200),
                "rand": lambda: rnd.randrange(1000, 2200),
                "huge": lambda: rnd.getrandbits(32)}[c]()

    async def busy_ops():
        for _ in range(rnd.randrange(3, 7)):
            c = rnd.randrange(5)
            if c == 0:
                await env.rd_cmp(rnd.choice(alladdr + [rnd.randrange(0x1000)]), tol=2)
            elif c == 1:
                await env.write(A_GL, rgl())               # ignored while BUSY
            elif c == 2:
                await env.write(A_CTRL, env.start_val())   # START ignored while BUSY
            elif c == 3:
                await env.write(A_SCR, rnd.getrandbits(32))
            else:
                await env.write(rnd.choice([0x00C, 0x028, 0x100, 0xFFC, A_ST, A_CNT]), rnd.getrandbits(32))
            await env.rd_cmp(A_GL)
            await env.rd_cmp(A_ST)

    for _ in range(70):
        op = rnd.randrange(8)
        if op == 0:
            v = rnd.choice([0, MASK, rnd.getrandbits(32)])
            await env.write(A_SCR, v)
            await env.rd_cmp(A_SCR)
        elif op == 1:
            await env.write(A_GL, rgl())
            await env.rd_cmp(A_GL)
        elif op == 2:
            await env.write(A_CTRL, rnd.choice([0, 2]))
            await env.rd_cmp(A_CTRL)
        elif op == 3:
            a = rnd.randrange(0x1000)
            if rnd.random() < 0.5:
                a = rnd.choice(UNMAPPED + RO_REGS)
            if a & 0xFFC not in (A_SCR, A_GL, A_CTRL):
                await env.write(a, rnd.getrandbits(32))
            await env.rd_cmp(a)
        elif op == 4:
            await env.idle(rnd.randrange(1, 20))
        elif op == 5:
            await env.rd_cmp(rnd.choice(alladdr), tol=2)
        else:
            g = rnd.randrange(1000, 2200)
            await env.gate_set(g)
            md0 = await env.read(A_MD)
            await env.start()
            await busy_ops()
            await env.wait_done(3 * g + 300)
            assert await env.read(A_GA) == g
            await env.check_result(g, md0)
            await env.cmp_all()
    await env.write(A_GL, 2000)
    await env.cmp_all()
    await env.done()
