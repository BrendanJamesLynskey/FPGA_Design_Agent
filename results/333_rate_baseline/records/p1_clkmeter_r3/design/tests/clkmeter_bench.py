"""cocotb bench for p1_clkmeter_core, checked against model.py.

Clocks: clk 8 ns and clk_c3 50 ns keep the true 25:4 ratio
(6.25 clk cycles per clk_c3 cycle) of 156.25 MHz / 25 MHz.
LED half periods are overridden by the pytest entry: C3 = 20 cycles, REF = 100 cycles.
"""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

H3 = 20
HR = 100
ID = 546373633
GATE_DEFAULT = 156250000

R_ID, R_BUILD, R_SCR, R_GL, R_CTRL, R_ST, R_CNT, R_GA, R_MD = 0, 4, 8, 16, 20, 24, 28, 32, 36
MAPPED = [R_ID, R_BUILD, R_SCR, R_GL, R_CTRL, R_ST, R_CNT, R_GA, R_MD]
UNMAPPED = [0x00C, 0x028, 0x02C, 0x030, 0x040, 0x07C, 0x100, 0x400, 0x800, 0xFFC]


def val(rng):
    c = rng.choice(["zero", "one", "max", "rand", "rand"])
    if c == "rand":
        return rng.getrandbits(32)
    return {"zero": 0, "one": 1, "max": 0xFFFFFFFF}[c]


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.m = Model(LED_C3_HALF_PERIOD_CYCLES=H3, LED_REF_HALF_PERIOD_CYCLES=HR)
        self.zero_run = 0
        self.n = 0

    async def start(self):
        dut = self.dut
        for s in ("h_we", "h_re", "h_addr", "h_wdata"):
            getattr(dut, s).value = 0
        cocotb.start_soon(Clock(dut.clk, 8, "ns").start())
        if hasattr(dut, "clk_c3"):
            cocotb.start_soon(Clock(dut.clk_c3, 50, "ns").start())
        if hasattr(dut, "rst"):
            dut.rst.value = 1
            for _ in range(4):
                await RisingEdge(dut.clk)
            dut.rst.value = 0
        for _ in range(4):
            await RisingEdge(dut.clk)
        await Timer(1, "ns")
        self.m.reset()

    async def tick(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        await RisingEdge(d.clk)
        await Timer(1, "ns")
        self.m.step({"h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata})
        self.n += 1
        if hasattr(d, "sfp_tx_disable"):
            assert int(d.sfp_tx_disable.value) == 1, "sfp_tx_disable must be 1"
        if hasattr(d, "led"):
            if self.m.led_en == 0:
                self.zero_run += 1
                if self.zero_run > 8:
                    assert int(d.led.value) == 0, "LEDs must be 0 while LED_EN=0"
            else:
                self.zero_run = 0

    async def wr(self, addr, value):
        await self.tick(we=1, addr=addr, wdata=value)

    async def idle(self, n=1):
        for _ in range(n):
            await self.tick()

    async def rd(self, addr, check=True):
        """h_re then sample 2 clocks later; also check h_rdata holds."""
        await self.tick(re=1, addr=addr)
        await self.tick()
        await self.tick()
        got = int(self.dut.h_rdata.value)
        await self.tick()
        assert int(self.dut.h_rdata.value) == got, "h_rdata must hold after it is shown"
        if check:
            self.check(addr, got)
        return got

    def check(self, addr, got):
        exp = self.m.read_reg(addr)
        if addr == R_BUILD:
            return
        if addr == R_CNT:
            assert abs(got - exp) <= 2, f"COUNT {got} vs model {exp}"
        else:
            assert got == exp, f"read 0x{addr:03x}: got 0x{got:08x} exp 0x{exp:08x}"

    async def measure(self, n, extra=0):
        """Set GATE_LEN=n, START, poll STATUS each clock. Returns elapsed clocks."""
        await self.wr(R_GL, n)
        await self.idle(1)
        await self.wr(R_CTRL, 1 | extra)
        elapsed = None
        for e in range(1, max(n, 1000) + 300):
            await self.tick(re=1, addr=R_ST)
            s = int(self.dut.h_rdata.value)
            if e >= 4:
                if s & 2:
                    elapsed = e
                    break
                assert s & 1 and not (s & 2), f"STATUS {s:#x} while measuring at {e}"
        assert elapsed is not None, "measurement never completed"
        g = max(n, 1000)
        assert g - 2 <= elapsed <= g + 100, f"gate took {elapsed} clocks for {g}"
        await self.idle(4)
        return elapsed


async def setup(dut):
    env = Env(dut)
    await env.start()
    return env


# req: REQ-02, REQ-18, REQ-19, REQ-22, REQ-27, REQ-30, REQ-36, REQ-31, REQ-17, REQ-40, REQ-39, REQ-20, REQ-38
@cocotb.test()
async def test_reset_and_id(dut):
    env = await setup(dut)
    assert await env.rd(R_ID) == 0x20910001 == ID
    assert await env.rd(R_GL) == GATE_DEFAULT == 0x09502F90
    assert await env.rd(R_SCR) == 0
    assert await env.rd(R_CTRL) == 0
    assert await env.rd(R_ST) == 0
    assert await env.rd(R_CNT) == 0
    assert await env.rd(R_GA) == 0
    assert await env.rd(R_MD) == 0
    b1 = await env.rd(R_BUILD, check=False)
    b2 = await env.rd(R_BUILD, check=False)
    assert b1 == b2
    await env.idle(300)
    assert int(env.dut.led.value) == 0
    if hasattr(env.dut, "sfp_tx_disable"):
        assert int(env.dut.sfp_tx_disable.value) == 1


# req: REQ-29, REQ-23, REQ-26, REQ-25, REQ-22, REQ-19, REQ-21, REQ-30
@cocotb.test()
async def test_scratch_ro_unmapped(dut):
    env = await setup(dut)
    for v in (0xFFFFFFFF, 0, 0xA5A5A5A5, 0x5A5A5A5A, 0x80000001, 0x12345678):
        await env.wr(R_SCR, v)
        # read issued the clock after the write: the write has taken effect
        got = await env.rd(R_SCR, check=False)
        assert got == v, f"scratch {got:#x} != {v:#x}"
    for b in range(32):
        await env.wr(R_SCR, 1 << b)
        assert await env.rd(R_SCR, check=False) == 1 << b
    await env.wr(R_SCR, 0xCAFEF00D)
    await env.idle(2)
    for a in (R_ID, R_BUILD, R_ST, R_CNT, R_GA, R_MD):
        before = await env.rd(a, check=False)
        await env.wr(a, 0xFFFFFFFF)
        await env.idle(2)
        assert await env.rd(a, check=False) == before, f"RO reg {a:#x} changed"
    for a in UNMAPPED:
        assert await env.rd(a, check=False) == 0, f"unmapped {a:#x} not 0"
    for a in UNMAPPED:
        await env.wr(a, 0xFFFFFFFF)
        await env.idle(2)
    assert await env.rd(R_SCR, check=False) == 0xCAFEF00D
    assert await env.rd(R_GL) == GATE_DEFAULT
    assert await env.rd(R_CTRL) == 0
    assert await env.rd(R_ST) == 0
    assert await env.rd(R_MD) == 0
    for a in UNMAPPED:
        assert await env.rd(a, check=False) == 0
    assert await env.rd(R_ID) == ID


# req: REQ-03, REQ-41, REQ-42, REQ-19, REQ-23
@cocotb.test()
async def test_gate_len_clamp(dut):
    env = await setup(dut)
    for v, exp in ((0, 1000), (1, 1000), (999, 1000), (1000, 1000), (1001, 1001),
                   (5000, 5000), (0xFFFFFFFF, 0xFFFFFFFF), (500, 1000), (156250000, 156250000)):
        await env.wr(R_GL, v)
        got = await env.rd(R_GL, check=False)
        assert got == exp, f"GATE_LEN write {v} read {got} expected {exp}"
        assert env.m.read_reg(R_GL) == exp
    # clamp is applied at write time: a later START uses 1000
    await env.wr(R_GL, 10)
    await env.idle(2)
    assert await env.rd(R_GL, check=False) == 1000
    await env.wr(R_CTRL, 1)
    await env.idle(1300)
    assert await env.rd(R_ST, check=False) == 2
    assert await env.rd(R_GA, check=False) == 1000
    assert await env.rd(R_GL, check=False) == 1000


# req: REQ-01, REQ-04, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-14, REQ-35, REQ-43, REQ-12, REQ-13, REQ-06, REQ-19
@cocotb.test()
async def test_measurement(dut):
    env = await setup(dut)
    done_count = 0
    for n in (1000, 1500, 2000, 2501, 3000, 1000):
        st0 = await env.rd(R_ST)
        assert st0 & 1 == 0
        await env.measure(n)
        done_count += 1
        st = await env.rd(R_ST)
        assert st == 2, f"STATUS {st:#x}"
        ga = await env.rd(R_GA)
        assert ga == n
        cnt = await env.rd(R_CNT)
        assert abs(cnt - n * 4 / 25) <= 2, f"COUNT {cnt} for gate {n}"
        assert await env.rd(R_MD) == done_count
        assert await env.rd(R_CTRL) & 1 == 0  # START self-clears
        # DONE stays set until the next accepted START
        await env.wr(R_CTRL, 2)
        await env.idle(3)
        assert await env.rd(R_ST, check=False) == 2
        await env.wr(R_CTRL, 0)
        await env.idle(3)
        assert await env.rd(R_ST, check=False) == 2
        await env.wr(R_SCR, 77)
        await env.idle(20)
        assert await env.rd(R_ST, check=False) == 2
    # START with LED_EN in the same write; DONE cleared by START, BUSY within 2 clk
    await env.wr(R_GL, 1200)
    await env.idle(1)
    await env.wr(R_CTRL, 3)
    await env.idle(2)
    s = await env.rd(R_ST, check=False)
    assert s == 1, f"BUSY expected, DONE cleared: {s:#x}"
    await env.idle(1300)
    assert await env.rd(R_ST, check=False) == 2
    assert await env.rd(R_GA, check=False) == 1200
    assert await env.rd(R_MD, check=False) == done_count + 1
    assert await env.rd(R_CTRL, check=False) == 2


# req: REQ-05, REQ-04, REQ-09, REQ-10, REQ-11, REQ-43, REQ-07
@cocotb.test()
async def test_start_while_busy(dut):
    env = await setup(dut)
    await env.measure(1000)
    assert await env.rd(R_ST) == 2
    await env.wr(R_GL, 2000)
    await env.idle(1)
    await env.wr(R_CTRL, 1)
    n_ticks = 0
    # START written in every clock of the window after the accepted START, GATE_LEN written while busy
    for k in range(40):
        if k == 5:
            await env.wr(R_GL, 1000)
        else:
            await env.wr(R_CTRL, 1 | (2 if k % 2 else 0))
        n_ticks += 1
    s = await env.rd(R_ST, check=False)
    n_ticks += 4
    assert s == 1, f"still busy and DONE clear expected, got {s:#x}"
    while n_ticks < 1900:
        await env.tick(we=1, addr=R_CTRL, wdata=1)
        n_ticks += 1
    s = 0
    for _ in range(300):
        await env.idle(1)
        s = await env.rd(R_ST, check=False)
        if s & 2:
            break
    assert s == 2
    assert await env.rd(R_GA, check=False) == 2000, "gate changed by GATE_LEN write while busy"
    assert await env.rd(R_MD, check=False) == 2, "exactly one measurement must have run"
    assert await env.rd(R_GL, check=False) == 1000
    cnt = await env.rd(R_CNT, check=False)
    assert abs(cnt - 2000 * 4 / 25) <= 3, cnt
    await env.idle(2500)
    assert await env.rd(R_MD, check=False) == 2
    assert await env.rd(R_ST, check=False) == 2


# req: REQ-06, REQ-18, REQ-19
@cocotb.test()
async def test_ctrl_readback(dut):
    env = await setup(dut)
    await env.wr(R_CTRL, 2)
    assert await env.rd(R_CTRL) == 2
    await env.wr(R_CTRL, 0)
    assert await env.rd(R_CTRL) == 0
    await env.wr(R_CTRL, 0xFFFFFFFE)
    await env.idle(2)
    assert await env.rd(R_CTRL) == 2
    await env.wr(R_CTRL, 0)
    await env.idle(2)
    await env.wr(R_GL, 1000)
    await env.wr(R_CTRL, 3)
    assert await env.rd(R_CTRL, check=False) == 2
    await env.idle(1200)
    assert await env.rd(R_CTRL, check=False) == 2
    assert await env.rd(R_ST, check=False) == 2
    await env.wr(R_CTRL, 0)
    await env.idle(10)


# req: REQ-15, REQ-16, REQ-17, REQ-18
@cocotb.test()
async def test_leds(dut):
    env = await setup(dut)
    await env.idle(200)
    assert int(dut.led.value) == 0
    await env.wr(R_CTRL, 2)
    prev = int(dut.led.value)
    t0, t1 = [], []
    for i in range(1000):
        await env.tick()
        v = int(dut.led.value)
        if (v ^ prev) & 1:
            t0.append(i)
        if (v ^ prev) & 2:
            t1.append(i)
        prev = v
    assert len(t1) >= 8 and len(t0) >= 6, (t0, t1)
    for a, b in zip(t1, t1[1:]):
        assert b - a == HR, f"led[1] interval {b - a}"
    for a, b in zip(t0, t0[1:]):
        assert abs((b - a) - H3 * 6.25) <= 2, f"led[0] interval {b - a}"
    await env.wr(R_CTRL, 0)
    await env.idle(8)
    for _ in range(400):
        await env.tick()
        assert int(dut.led.value) == 0
    await env.wr(R_CTRL, 2)
    seen = 0
    for _ in range(400):
        await env.tick()
        seen |= int(dut.led.value)
    assert seen == 3
    await env.wr(R_CTRL, 0)
    await env.idle(8)
    for _ in range(100):
        await env.tick()
        assert int(dut.led.value) == 0


# req: REQ-24, REQ-37, REQ-21, REQ-23, REQ-31
@cocotb.test()
async def test_read_latency_hold(dut):
    env = await setup(dut)
    await env.wr(R_SCR, 0x11112222)
    await env.tick(re=1, addr=R_SCR)  # read in the clock right after the write
    await env.tick()
    await env.tick()
    assert int(dut.h_rdata.value) == 0x11112222
    # holds while another write happens (no h_re), until the next h_re
    await env.wr(R_SCR, 0x33334444)
    for _ in range(6):
        await env.tick()
        assert int(dut.h_rdata.value) == 0x11112222
    seq = [R_SCR, R_ID, R_GL, R_SCR, R_ID]
    outs = []
    for a in seq:
        await env.tick(re=1, addr=a)
        outs.append(int(dut.h_rdata.value))
    await env.tick()
    outs.append(int(dut.h_rdata.value))
    await env.tick()
    outs.append(int(dut.h_rdata.value))
    exp = [0x33334444, ID, GATE_DEFAULT, 0x33334444, ID]
    for k, e in enumerate(exp):
        assert outs[k + 2] == e, f"read {k}: {outs[k + 2]:#x} vs {e:#x}"
    # held over a measurement's completion
    await env.wr(R_GL, 1000)
    await env.idle(1)
    await env.wr(R_CTRL, 1)
    await env.idle(3)
    await env.tick(re=1, addr=R_ST)
    await env.tick()
    await env.tick()
    assert int(dut.h_rdata.value) == 1
    for _ in range(1200):
        await env.tick()
    assert int(dut.h_rdata.value) == 1, "h_rdata must hold the value until the next h_re"
    assert await env.rd(R_ST, check=False) == 2


# req: REQ-31
@cocotb.test()
async def test_sfp_tx_disable(dut):
    env = await setup(dut)
    if hasattr(dut, "sfp_tx_disable"):
        assert int(dut.sfp_tx_disable.value) == 1
    await env.measure(1000)
    await env.wr(R_CTRL, 2)
    await env.idle(300)  # tick() asserts sfp_tx_disable == 1 every clock
    await env.wr(R_SCR, 0xFFFFFFFF)
    await env.idle(10)


# req: REQ-01, REQ-03, REQ-04, REQ-05, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-17, REQ-23, REQ-25, REQ-26, REQ-29, REQ-41, REQ-42
@cocotb.test()
async def test_random_traffic(dut):
    env = await setup(dut)
    rng = random.Random(cocotb.RANDOM_SEED)
    for it in range(120):
        op = rng.choice(["scratch", "gate", "ctrl", "rd", "rd", "wro", "measure", "measure_busy"])
        if op == "scratch":
            await env.wr(R_SCR, val(rng))
        elif op == "gate":
            await env.wr(R_GL, rng.choice([0, 1, 999, 1000, 1001, rng.randint(0, 4000), 0xFFFFFFFF, rng.getrandbits(32)]))
        elif op == "ctrl":
            await env.wr(R_CTRL, rng.choice([0, 2]))
        elif op == "rd":
            await env.idle(rng.randint(0, 2))
            await env.rd(rng.choice(MAPPED + UNMAPPED))
        elif op == "wro":
            await env.wr(rng.choice([R_ID, R_BUILD, R_ST, R_CNT, R_GA, R_MD] + UNMAPPED), val(rng))
        elif op == "measure":
            n = rng.choice([1000, 1001, 1500, 2000, 3000, rng.randint(0, 3000)])
            await env.measure(n, extra=rng.choice([0, 2]))
            assert await env.rd(R_GA) == max(n, 1000)
            assert await env.rd(R_MD) == env.m.meas_done
            assert await env.rd(R_ST) == 2
            await env.rd(R_CNT)
        elif op == "measure_busy":
            n = rng.choice([1000, 1200, 1700])
            await env.wr(R_GL, n)
            await env.idle(1)
            await env.wr(R_CTRL, 1)
            for _ in range(rng.randint(3, 40)):
                await env.tick(we=1, addr=R_CTRL, wdata=rng.choice([1, 3]))
            done = False
            # poll long enough for the whole gate (n clocks) plus margin
            for e in range(n + 300):
                await env.tick(re=1, addr=R_ST)
                if e >= 4 and int(dut.h_rdata.value) & 2:
                    done = True
                    break
            assert done, "measurement never completed"
            await env.idle(4)
            assert await env.rd(R_GA) == n
            assert await env.rd(R_MD) == env.m.meas_done
            await env.wr(R_CTRL, 0)
            await env.idle(2)
        await env.idle(rng.randint(0, 2))
    await env.idle(5)
    for a in MAPPED + UNMAPPED:
        await env.rd(a)
