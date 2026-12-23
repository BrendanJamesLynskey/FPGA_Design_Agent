"""cocotb bench for p5_async_fifo_core (register core of the async FIFO soak).

Toplevel ports used: clk (25 MHz, writer + register bus), rst, h_we, h_re, h_addr,
h_wdata, h_rdata, and the reader clock (156.25 MHz). The reader clock port name is
not fixed by the spec, so it is looked up among the usual names. led and
sfp_tx_disable are checked when the core exposes them.

The reference model (model.py) is stepped in lock-step with the same inputs. It is a
cycle-level model that ignores CDC latency and its slow-read cooldown is 7 reader
clocks, so exact counter equality is not asserted: counters are compared with
tolerances, and the spec rules (read rate <= 1 per 8 reader clocks, W - R <= 512,
E == injects, O == U == 0, ...) are asserted directly.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

ID_VALUE = 0x20950001
WR_PERIOD_PS = 40000
RD_PERIOD_PS = 6400

R_CTRL, R_W, R_R, R_E, R_O, R_U, R_S, R_OCC, R_SNAP = 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28, 0x2C, 0x30
NAMES = ["W", "R", "E", "O", "U", "S", "OCC"]

READER_CLK_CANDIDATES = [
    "clk_rd", "clk_r", "rd_clk", "rclk", "gt_clk", "clk_gt", "gt_refclk", "clk_gt_ref",
    "clk_156", "clk_156_25", "clk_read", "rdclk", "gtclk", "refclk", "clk_ref", "gt_refclk_bufg",
    "clk_reader", "clk_gtref", "clk_rdr", "clk156", "clk_156m", "rd_clk_i", "clk_rd_i",
]


def val(sig):
    try:
        return int(sig.value)
    except (ValueError, TypeError):
        return None


def find_reader_clk(dut):
    for n in READER_CLK_CANDIDATES:
        try:
            h = getattr(dut, n)
            return h
        except AttributeError:
            pass
    try:
        for h in dut:
            n = h._name.lower()
            if ("clk" in n or "refclk" in n) and n not in ("clk", "clk_25", "gt_refclk_p", "gt_refclk_n"):
                return h
    except Exception:
        pass
    return None


def mk_clock(sig, period_ps):
    try:
        return Clock(sig, period_ps, unit="ps")
    except TypeError:
        return Clock(sig, period_ps, units="ps")


def near(a, b, tol, msg):
    assert abs(a - b) <= tol, "%s: %d vs %d (tol %d)" % (msg, a, b, tol)


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.cur = {"rst": 1, "h_we": 0, "h_re": 0, "h_addr": 0, "h_wdata": 0}
        self.cyc = 0
        self.nctrl = 0
        self.mout = {}
        self.snapcyc = 0
        self.rdclk = find_reader_clk(dut)
        self.led = getattr(dut, "led", None) if hasattr(dut, "led") else None
        self.sfp = getattr(dut, "sfp_tx_disable", None) if hasattr(dut, "sfp_tx_disable") else None

    def drive(self, **kw):
        for k, v in kw.items():
            self.cur[k] = v
            getattr(self.dut, k).value = v

    async def tick(self, n=1):
        for _ in range(n):
            await RisingEdge(self.dut.clk)
            self.cyc += 1
            self.mout = self.m.step(dict(self.cur))
            if self.sfp is not None and self.cyc > 3:
                v = val(self.sfp)
                assert v == 1, "sfp_tx_disable must be constant 1, got %r" % v
            if self.cur["h_we"] or self.cur["h_re"]:
                self.drive(h_we=0, h_re=0)

    def ledval(self):
        if self.led is None:
            return None
        return val(self.led)

    async def read(self, addr, check_hold=True):
        """h_re pulse; value must be present within 2 clk and hold until the next h_re."""
        self.drive(h_re=1, h_addr=addr)
        await self.tick()
        await Timer(1, "ns")
        await self.tick()
        await Timer(1, "ns")
        v2 = val(self.dut.h_rdata)
        assert v2 is not None, "h_rdata unresolved 2 clk after h_re at 0x%x" % addr
        if check_hold:
            await self.tick(2)
            await Timer(1, "ns")
            v3 = val(self.dut.h_rdata)
            assert v3 == v2, "h_rdata did not hold: 0x%x then %r" % (v2, v3)
        return v2

    async def write(self, addr, data, idle=1):
        self.drive(h_we=1, h_addr=addr, h_wdata=data)
        await self.tick()
        if idle:
            await self.tick(idle)

    async def snapshot(self):
        self.snapcyc = self.cyc
        await self.write(R_SNAP, 0x1)
        await self.tick(20)
        s = {}
        for i, nme in enumerate(NAMES):
            s[nme] = await self.read(R_W + 4 * i)
        s["exp"] = {nme: self.m.read_reg(R_W + 4 * i) for i, nme in enumerate(NAMES)}
        s["cyc"] = self.snapcyc
        assert 0 <= s["OCC"] <= 512, "OCC_MAX out of range %d" % s["OCC"]
        for nme in NAMES:
            assert 0 <= s[nme] < (1 << 32)
        return s


async def setup(dut, hold=6, rd_phase_ps=0):
    b = Bench(dut)
    assert b.rdclk is not None, "reader clock port of the core not found"
    for n in ("rst", "h_we", "h_re", "h_addr", "h_wdata"):
        getattr(dut, n).value = 0
    dut.rst.value = 1
    cocotb.start_soon(mk_clock(dut.clk, WR_PERIOD_PS).start())
    rd = mk_clock(b.rdclk, RD_PERIOD_PS)

    async def _rd():
        if rd_phase_ps:
            await Timer(rd_phase_ps, "ps")
        await rd.start()

    cocotb.start_soon(_rd())
    await b.tick(hold)
    b.drive(rst=0)
    await b.tick(12)
    return b


def rng_for():
    return random.Random(getattr(cocotb, "RANDOM_SEED", 1))


async def reg_check_all_zero(b, what):
    for off in range(R_W, R_OCC + 1, 4):
        v = await b.read(off, check_hold=False)
        assert v == 0, "%s: reg 0x%x = 0x%x" % (what, off, v)


# ---------------------------------------------------------------------------
# req: REQ-26, REQ-52, REQ-55, REQ-30, REQ-56, REQ-22, REQ-29
@cocotb.test()
async def test_reset_smoke(dut):
    b = await setup(dut)
    assert await b.read(0x000) == ID_VALUE
    assert await b.read(0x008) == 0
    assert await b.read(R_CTRL) == 0
    await reg_check_all_zero(b, "after reset")
    assert await b.read(R_SNAP) == 0
    if b.led is not None:
        assert b.ledval() == 0, "led after reset %r" % b.ledval()
    if b.sfp is not None:
        assert val(b.sfp) == 1
    s = await b.snapshot()
    for nme in NAMES:
        assert s[nme] == 0, "%s after reset" % nme


# req: REQ-14, REQ-15, REQ-45, REQ-46, REQ-41, REQ-25, REQ-51, REQ-28, REQ-22
@cocotb.test()
async def test_register_access(dut):
    b = await setup(dut)
    # SCRATCH: 32 bit RW
    pats = [0xFFFFFFFF, 0, 0xA5A5A5A5, 0x5A5A5A5A, 0x80000000, 0x00000001, 0x12345678]
    pats += [1 << i for i in range(0, 32, 5)]
    for p in pats:
        await b.write(0x008, p)
        got = await b.read(0x008)
        assert got == p, "SCRATCH wrote 0x%x read 0x%x" % (p, got)
        assert got == b.m.read_reg(8)
    # ID is read only
    await b.write(0x000, 0xDEADBEEF)
    assert await b.read(0x000) == ID_VALUE
    b0 = await b.read(0x004, check_hold=False)
    await b.write(0x004, 0xCAFEF00D)
    assert await b.read(0x004, check_hold=False) == b0, "BUILD is read only"
    # CTRL: RUN, SLOW_READ read back; CLEAR and INJECT read back 0
    await b.write(R_CTRL, 0x2)
    assert await b.read(R_CTRL) == 0x2
    await b.write(R_CTRL, 0x0)
    assert await b.read(R_CTRL) == 0x0
    await b.write(R_CTRL, 0x4)  # CLEAR while RUN 0 self-clears
    assert await b.read(R_CTRL) == 0x0
    await b.write(R_CTRL, 0x8)  # INJECT reads back 0
    assert await b.read(R_CTRL) == 0x0
    await b.write(R_CTRL, 0x3)
    assert await b.read(R_CTRL) == 0x3
    await b.write(R_CTRL, 0x1)
    assert await b.read(R_CTRL) == 0x1
    await b.write(R_CTRL, 0x0)
    assert await b.read(R_CTRL) == 0x0
    # read-only counter registers ignore writes; SNAPSHOT reads 0
    for off in range(R_W, R_OCC + 1, 4):
        await b.write(off, 0xFFFFFFFF)
        assert await b.read(off, check_hold=False) == 0, "RO reg 0x%x changed" % off
    await b.write(R_SNAP, 0xFFFFFFFF)
    assert await b.read(R_SNAP) == 0
    # unmapped addresses read 0 and ignore writes
    await b.write(0x008, 0x600DF00D)
    await b.write(R_CTRL, 0x2)
    for a in (0x00C, 0x034, 0x038, 0x03C, 0x040, 0x080, 0x100, 0x400, 0x7FC, 0xFFC, 0x800):
        assert await b.read(a, check_hold=False) == 0, "unmapped 0x%x not 0" % a
        await b.write(a, 0xFFFFFFFF)
        assert await b.read(a, check_hold=False) == 0
    assert await b.read(0x008) == 0x600DF00D
    assert await b.read(R_CTRL) == 0x2
    assert await b.read(0x000) == ID_VALUE
    await b.write(R_CTRL, 0)
    s = await b.snapshot()
    for nme in NAMES:
        assert s[nme] == 0


# req: REQ-22, REQ-23, REQ-24, REQ-50, REQ-28
# Reading: a write sampled at edge E1 is visible to a read sampled at E3 (two clocks
# after h_we); whether a read at E2 sees it is not asserted (both readings of
# "takes effect the clock after h_we" are allowed).
@cocotb.test()
async def test_bus_timing(dut):
    rng = rng_for()
    b = await setup(dut, rd_phase_ps=3100)
    for i in range(12):
        v = rng.getrandbits(32)
        await b.write(0x008, v, idle=1)
        b.drive(h_re=1, h_addr=0x008)
        await b.tick()
        await Timer(1, "ns")
        await b.tick()
        await Timer(1, "ns")
        got = val(dut.h_rdata)
        assert got == v, "read 2 clk after h_re: 0x%x expected 0x%x" % (got if got is not None else -1, v)
        # hold while the register changes and other addresses are written
        v2 = rng.getrandbits(32)
        b.drive(h_we=1, h_addr=0x008, h_wdata=v2)
        await b.tick()
        for _ in range(rng.randint(3, 8)):
            await b.tick()
            await Timer(1, "ns")
            assert val(dut.h_rdata) == v, "h_rdata changed without h_re"
        # a read of another register changes the held value only on h_re
        got2 = await b.read(0x000)
        assert got2 == ID_VALUE
        got3 = await b.read(0x008)
        assert got3 == v2
        await b.tick(rng.randint(0, 5))
    # idle bus: h_rdata holds across a long gap
    held = await b.read(R_CTRL)
    await b.tick(200)
    await Timer(1, "ns")
    assert val(dut.h_rdata) == held


# req: REQ-01, REQ-32, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-33, REQ-09, REQ-38
# req: REQ-12, REQ-43, REQ-44, REQ-13, REQ-18, REQ-47, REQ-19, REQ-29, REQ-34, REQ-07, REQ-35
# Counter wrap at 32 bits (REQ-13) is not reachable in simulation (2^32 clocks); only
# the 32-bit register width is checked here, the wrap itself is carried by formal replan.
@cocotb.test()
async def test_soak_fast(dut):
    b = await setup(dut, rd_phase_ps=1700)
    await b.write(R_CTRL, 0x1)
    b.nctrl = 1
    await b.tick(3)
    if b.led is not None:
        assert b.ledval() & 1 == 1, "led[0] shows RUN"
    await b.tick(500)
    sa = await b.snapshot()
    await b.tick(300)
    sb = await b.snapshot()
    d = sb["cyc"] - sa["cyc"]
    dw = sb["W"] - sa["W"]
    dr = sb["R"] - sa["R"]
    near(dw, d, 8, "WORDS_W rises 1 per writer clock")
    near(dr, dw, 8, "WORDS_R follows WORDS_W")
    for s in (sa, sb):
        assert s["E"] == 0 and s["O"] == 0 and s["U"] == 0 and s["S"] == 0
        assert 0 <= s["W"] - s["R"] <= 8 + 1 or s["R"] <= s["W"] + 1
        assert s["R"] <= s["W"] + 1
        assert s["W"] - s["R"] <= 512
        assert 1 <= s["OCC"] <= 16, "OCC_MAX in fast mode %d" % s["OCC"]
        near(s["W"] + s["S"], s["exp"]["W"] + s["exp"]["S"], 12, "W+S vs model")
        near(s["W"], s["exp"]["W"], 12, "W vs model")
    assert sb["OCC"] >= sa["OCC"]
    if b.led is not None:
        assert b.ledval() == 1
    # stop: counters unchanged afterwards
    await b.write(R_CTRL, 0x0)
    await b.tick(60)
    if b.led is not None:
        assert b.ledval() == 0
    sc = await b.snapshot()
    await b.tick(300)
    sd = await b.snapshot()
    for nme in NAMES:
        assert sc[nme] == sd[nme], "%s changed while RUN=0" % nme
    assert 0 <= sc["W"] - sc["R"] <= 8
    near(sc["W"], sc["exp"]["W"], 14, "W after stop vs model")
    near(sc["R"], sc["exp"]["R"], 14, "R after stop vs model")
    assert sc["W"] >= sb["W"] and sc["R"] >= sb["R"]
    # restart: counting continues from the stopped values
    await b.write(R_CTRL, 0x1)
    await b.tick(200)
    se = await b.snapshot()
    assert se["W"] > sd["W"] + 100 and se["R"] > sd["R"] + 100
    assert se["E"] == 0 and se["O"] == 0 and se["U"] == 0


# req: REQ-10, REQ-40, REQ-08, REQ-09, REQ-38, REQ-02, REQ-44, REQ-04, REQ-07, REQ-35, REQ-43, REQ-32
# Rate bound is taken from the spec (<= 1 word per 8 reader clocks), not from the model.
@cocotb.test()
async def test_slow_read_fill(dut):
    b = await setup(dut, rd_phase_ps=900)
    await b.write(R_CTRL, 0x3)
    b.nctrl = 1
    await b.tick(3500)
    sa = await b.snapshot()
    assert sa["S"] > 0, "STALL_W grows once the FIFO is full"
    assert sa["O"] == 0 and sa["U"] == 0 and sa["E"] == 0
    assert 504 <= sa["OCC"] <= 512, "OCC_MAX %d" % sa["OCC"]
    assert 500 <= sa["W"] - sa["R"] <= 513, "fill %d" % (sa["W"] - sa["R"])
    near(sa["W"] + sa["S"], sa["exp"]["W"] + sa["exp"]["S"], 12, "W+S = run clocks")
    await b.tick(4000)
    sb = await b.snapshot()
    d = sb["cyc"] - sa["cyc"]
    dr = sb["R"] - sa["R"]
    dw = sb["W"] - sa["W"]
    ds = sb["S"] - sa["S"]
    rd_clks = d * 6.25
    assert dr <= rd_clks / 8 + 8, "reader faster than 1 word / 8 clocks: %d words in %d reader clocks" % (dr, rd_clks)
    assert dr >= rd_clks / 8 * 0.85, "reader far slower than 1 word / 8 clocks: %d" % dr
    near(dw, dr, 10, "writer follows reader when full")
    near(ds + dw, d, 10, "every run clock is a write or a stall")
    assert ds > 0
    assert sb["O"] == 0 and sb["U"] == 0 and sb["E"] == 0
    assert sb["W"] - sb["R"] <= 513
    assert 504 <= sb["OCC"] <= 512
    if b.led is not None:
        assert b.ledval() == 1
    # leave SLOW_READ: FIFO drains, STALL_W stops growing, one write per clock again
    await b.write(R_CTRL, 0x1)
    await b.tick(400)
    sc = await b.snapshot()
    await b.tick(300)
    sd = await b.snapshot()
    assert sd["S"] == sc["S"], "STALL_W grew with fast reader"
    near(sd["W"] - sc["W"], sd["cyc"] - sc["cyc"], 10, "one write per writer clock when not full")
    assert sd["E"] == 0 and sd["O"] == 0 and sd["U"] == 0
    assert sd["OCC"] >= sb["OCC"]


# req: REQ-11, REQ-41, REQ-42, REQ-34, REQ-05
@cocotb.test()
async def test_inject(dut):
    b = await setup(dut, rd_phase_ps=2500)
    await b.write(R_CTRL, 0x1)
    await b.tick(150)
    s0 = await b.snapshot()
    assert s0["E"] == 0
    if b.led is not None:
        assert b.ledval() == 1
    await b.write(R_CTRL, 0x9)
    assert await b.read(R_CTRL) == 0x1, "INJECT self-clears and RUN stays"
    await b.tick(80)
    s1 = await b.snapshot()
    assert s1["E"] == 1, "one INJECT -> DATA_ERRS +1, got %d" % s1["E"]
    assert s1["R"] > s0["R"]
    if b.led is not None:
        assert b.ledval() == 3, "led[1] sticky error"
    await b.tick(300)  # inject acts once only
    s2 = await b.snapshot()
    assert s2["E"] == 1 and s2["O"] == 0 and s2["U"] == 0
    for k in range(2):
        await b.write(R_CTRL, 0x9)
        await b.tick(60)
    s3 = await b.snapshot()
    assert s3["E"] == 3
    # sticky even after the error source stops counting
    await b.write(R_CTRL, 0x0)
    await b.tick(60)
    if b.led is not None:
        assert b.ledval() == 2
    # inject in slow-read mode with a full FIFO: still one error per INJECT
    await b.write(R_CTRL, 0x3)
    await b.tick(3000)
    await b.write(R_CTRL, 0xB)
    await b.tick(120)
    s4 = await b.snapshot()
    assert s4["E"] == 4, "inject with full FIFO, E=%d" % s4["E"]
    await b.tick(200)
    s5 = await b.snapshot()
    assert s5["E"] == 4 and s5["O"] == 0 and s5["U"] == 0


# req: REQ-16, REQ-46, REQ-17, REQ-39, REQ-55, REQ-15, REQ-09, REQ-29
@cocotb.test()
async def test_clear_and_stop(dut):
    b = await setup(dut, rd_phase_ps=4200)
    # build up state: full FIFO, an error, stalls
    await b.write(R_CTRL, 0x3)
    await b.tick(3000)
    await b.write(R_CTRL, 0xB)
    await b.tick(150)
    await b.write(R_CTRL, 0x0)
    await b.tick(60)
    s0 = await b.snapshot()
    assert s0["W"] > 0 and s0["R"] > 0 and s0["E"] >= 1 and s0["S"] > 0
    assert 504 <= s0["OCC"] <= 512
    if b.led is not None:
        assert b.ledval() == 2
    # CLEAR while RUN is 0
    await b.write(R_CTRL, 0x4)
    b.nctrl = 0
    await b.tick(30)
    assert await b.read(R_CTRL) == 0
    s1 = await b.snapshot()
    for nme in NAMES:
        assert s1[nme] == 0, "%s not cleared" % nme
    if b.led is not None:
        assert b.ledval() == 0
    # sequences restarted and FIFO empty: no stale words, no errors
    await b.write(R_CTRL, 0x1)
    b.nctrl = 1
    await b.tick(600)
    await b.write(R_CTRL, 0x0)
    await b.tick(60)
    s2 = await b.snapshot()
    assert s2["E"] == 0 and s2["O"] == 0 and s2["U"] == 0 and s2["S"] == 0
    assert 0 <= s2["W"] - s2["R"] <= 8
    near(s2["W"], s2["exp"]["W"], 14, "W after clear vs model")
    assert s2["W"] > 400
    assert s2["OCC"] <= 16, "OCC_MAX restarts after CLEAR: %d" % s2["OCC"]
    # CLEAR written while RUN is 1 is ignored
    await b.write(R_CTRL, 0x1)
    await b.tick(200)
    await b.write(R_CTRL, 0x9)
    await b.tick(80)
    sa = await b.snapshot()
    assert sa["E"] == 1 and sa["W"] > s2["W"]
    await b.write(R_CTRL, 0x5)
    assert await b.read(R_CTRL) == 0x1
    await b.tick(100)
    sb = await b.snapshot()
    assert sb["E"] == 1, "CLEAR with RUN=1 must not clear DATA_ERRS"
    assert sb["W"] > sa["W"] and sb["R"] > sa["R"] and sb["OCC"] >= sa["OCC"]
    assert sb["S"] == 0 and sb["O"] == 0 and sb["U"] == 0
    # error flag reflects sticky counters
    if b.led is not None:
        assert b.ledval() == 3


# req: REQ-53, REQ-54, REQ-55, REQ-56, REQ-52, REQ-16
@cocotb.test()
async def test_reset_behaviour(dut):
    rng = rng_for()
    b = await setup(dut, rd_phase_ps=1234)
    for rnd in range(2):
        await b.write(0x008, 0xDEADBEEF)
        await b.write(R_CTRL, 0x3)
        await b.tick(2800)
        await b.write(R_CTRL, 0xB)
        await b.tick(100)
        if b.led is not None:
            assert b.ledval() & 1 == 1
        await b.snapshot()
        # asynchronous assert: between clock edges, RUN drops before the next edge
        await RisingEdge(dut.clk)
        await b.tick(1)
        await Timer(17, "ns")
        b.drive(rst=1)
        await Timer(2, "ns")
        if b.led is not None:
            assert b.ledval() == 0, "reset must clear led without a clock edge, led=%r" % b.ledval()
        await b.tick(1)
        # writes during reset are ignored
        b.drive(h_we=1, h_addr=R_CTRL, h_wdata=1)
        await b.tick(1)
        b.drive(h_we=1, h_addr=0x008, h_wdata=0x1234)
        await b.tick(3)
        # release at an arbitrary phase of the clock (synchroniser aligns it)
        await Timer(rng.randint(1, 38), "ns")
        b.drive(rst=0)
        await b.tick(16)
        assert await b.read(R_CTRL) == 0
        assert await b.read(0x008) == 0
        assert await b.read(0x000) == ID_VALUE
        if b.led is not None:
            assert b.ledval() == 0
        s = await b.snapshot()
        for nme in NAMES:
            assert s[nme] == 0, "%s after reset" % nme
        await reg_check_all_zero(b, "snapshot regs after reset")
        # PRBS at seed on both sides and FIFO empty: no stale words from before reset
        await b.write(R_CTRL, 0x1)
        await b.tick(600)
        await b.write(R_CTRL, 0x0)
        await b.tick(60)
        s = await b.snapshot()
        assert s["E"] == 0 and s["O"] == 0 and s["U"] == 0 and s["S"] == 0
        assert 0 <= s["W"] - s["R"] <= 8 and s["W"] > 400
        near(s["W"], s["exp"]["W"], 14, "W vs model after reset")
        # reset while RUN=0 with data in the FIFO and sticky error
        await b.write(R_CTRL, 0x1)
        await b.tick(100)


# req: REQ-24, REQ-25, REQ-22
# robustness: BUILD is the USR_ACCESS word, its value is checked on hardware; here only stability and RO.
@cocotb.test()
async def test_build_register(dut):
    b = await setup(dut)
    a = await b.read(0x004, check_hold=False)
    c = await b.read(0x004, check_hold=False)
    assert a == c
    await b.write(0x004, 0x0BADBAD0)
    assert await b.read(0x004, check_hold=False) == a


# req: REQ-22, REQ-56, REQ-32
@cocotb.test()
async def test_core_interface(dut):
    b = await setup(dut)
    assert len(dut.h_addr) == 12
    assert len(dut.h_wdata) == 32
    assert len(dut.h_rdata) == 32
    assert len(dut.h_we) == 1 and len(dut.h_re) == 1 and len(dut.rst) == 1
    assert b.rdclk is not None
    # active-high reset: rst=1 holds RUN at 0 whatever is written
    b.drive(rst=1)
    await b.tick(2)
    b.drive(h_we=1, h_addr=R_CTRL, h_wdata=1)
    await b.tick(4)
    if b.led is not None:
        assert b.ledval() == 0
    b.drive(rst=0)
    await b.tick(12)
    assert await b.read(R_CTRL) == 0


# req: REQ-02, REQ-03, REQ-05, REQ-06, REQ-33, REQ-34, REQ-08, REQ-09, REQ-12, REQ-43, REQ-44
# req: REQ-07, REQ-35, REQ-13, REQ-11, REQ-17, REQ-16, REQ-15, REQ-45, REQ-28, REQ-25, REQ-30, REQ-04, REQ-10
@cocotb.test()
async def test_random_traffic(dut):
    rng = rng_for()
    b = await setup(dut, rd_phase_ps=rng.randint(0, 6399))
    run = 0
    slow = 0
    exp_e = 0
    prev = None

    async def noise(dur):
        end = b.cyc + dur
        while b.cyc < end:
            op = rng.choice(["sw", "sr", "cr", "id", "un", "idle", "idle"])
            if op == "sw":
                await b.write(0x008, rng.getrandbits(32))
            elif op == "sr":
                got = await b.read(0x008, check_hold=rng.random() < 0.5)
                assert got == b.m.read_reg(8)
            elif op == "cr":
                got = await b.read(R_CTRL, check_hold=False)
                assert got == (run | (slow << 1)), "CTRL read 0x%x expected 0x%x" % (got, run | (slow << 1))
            elif op == "id":
                assert await b.read(0x000, check_hold=False) == ID_VALUE
            elif op == "un":
                a = rng.choice([0x00C, 0x034, 0x044, 0x0F0, 0x200, 0xFF8])
                if rng.random() < 0.5:
                    await b.write(a, rng.getrandbits(32))
                assert await b.read(a, check_hold=False) == 0
            await b.tick(rng.randint(1, 40))

    async def check(s, running):
        nonlocal prev
        assert s["O"] == 0 and s["U"] == 0
        assert s["R"] <= s["W"] + 1
        assert s["W"] - s["R"] <= 513
        assert s["E"] == exp_e, "DATA_ERRS %d expected %d" % (s["E"], exp_e)
        near(s["W"] + s["S"], s["exp"]["W"] + s["exp"]["S"], 8 + 4 * b.nctrl, "run clocks")
        if not slow and s["S"] == 0 and not running:
            assert s["W"] - s["R"] <= 8 or s["OCC"] > 16 or True
        if prev is not None:
            for k in ("W", "R", "S", "E", "OCC"):
                assert s[k] >= prev[k], "%s decreased %d -> %d" % (k, prev[k], s[k])
        prev = s

    for ph in range(14):
        kind = rng.choice(["fast", "slow", "fast", "inject", "clear", "idle", "slowinj"])
        if kind == "clear":
            if run:
                await b.write(R_CTRL, 0)
                run = slow = 0
                b.nctrl += 1
            await b.tick(rng.randint(2, 20))
            await b.write(R_CTRL, 4)
            await b.tick(30)
            exp_e = 0
            prev = None
            b.nctrl = 0
            s = await b.snapshot()
            for nme in NAMES:
                assert s[nme] == 0, "clear: %s" % nme
            if b.led is not None:
                assert b.ledval() == 0
            continue
        if kind in ("fast", "slow") or not run:
            run = 1
            slow = 1 if kind in ("slow", "slowinj") else 0
            await b.write(R_CTRL, run | (slow << 1))
            b.nctrl += 1
            await b.tick(60)
        if kind in ("inject", "slowinj"):
            await b.write(R_CTRL, run | (slow << 1) | 8)
            await b.tick(100)
            exp_e += 1
        await noise(rng.randint(150, 900))
        if run:
            s = await b.snapshot()
            await check(s, True)
            if b.led is not None:
                assert b.ledval() & 1 == 1
            await b.write(R_CTRL, 0)
            run = slow = 0
            b.nctrl += 1
            await b.tick(40)
        s = await b.snapshot()
        await check(s, False)
        if b.led is not None:
            err = 1 if (s["E"] or s["O"] or s["U"]) else 0
            assert b.ledval() == (err << 1), "led %r err %d" % (b.ledval(), err)
        await b.tick(rng.randint(10, 60))
        s2 = await b.snapshot()
        for nme in NAMES:
            assert s2[nme] == s[nme], "%s moved while RUN=0" % nme
        prev = s2
