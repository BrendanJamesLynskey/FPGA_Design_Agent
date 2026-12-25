"""cocotb bench for p5_async_fifo_core (writer clk 25 MHz, reader clock 156.25 MHz, register port).

The model advances one step per writer clock; the reader runs 6.25 clocks per step in the model,
so counters are compared with tolerances (the two domains are asynchronous), and exactly only where
the design is quiescent (writer stopped, FIFO drained).
Readings chosen where the spec is open:
 - CLEAR bit after a CLEAR written while RUN=1 is not checked (spec silent).
 - INJECT written while RUN=0 stays pending and reads back in CTRL bit 3 (resolved question).
 - led[1] is only checked before any CLEAR ("has been non-zero").
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

CW = 12                      # COUNTER_WIDTH override (same value passed to the RTL by the pytest entry)
M = 1 << CW
DESIGN_ID = 546635777
W_HALF_PS = 20000            # 25 MHz
R_HALF_PS = 3200             # 156.25 MHz

CTRL, SNAP = 0x10, 0x30


def iv(sig):
    try:
        return int(sig.value)
    except ValueError:
        return -1


def near(a, b, t):
    d = (a - b) % M
    return min(d, M - d) <= t


def sdiff(a, b):
    return ((a - b + M // 2) % M) - M // 2


async def _drive(sig, sig_n, half_ps):
    sig.value = 0
    if sig_n is not None:
        sig_n.value = 1
    while True:
        await Timer(half_ps, "ps")
        sig.value = 1
        if sig_n is not None:
            sig_n.value = 0
        await Timer(half_ps, "ps")
        sig.value = 0
        if sig_n is not None:
            sig_n.value = 1


def _find_reader_clock(dut):
    if hasattr(dut, "gt_refclk_p") and hasattr(dut, "gt_refclk_n"):
        return dut.gt_refclk_p, dut.gt_refclk_n
    for n in ("gt_refclk", "gt_clk", "clk_gt", "rd_clk", "clk_rd", "rclk", "clk_r", "clk_156",
              "clk_156_25", "clk_read", "rdclk", "gt_refclk_i", "refclk", "clk_ref", "gtclk"):
        if hasattr(dut, n):
            return getattr(dut, n), None
    try:
        for h in dut:
            nm = h._name
            if nm not in ("clk", "clk_25") and "clk" in nm.lower():
                return h, None
    except Exception:
        pass
    raise AssertionError("reader clock port of the core not found")


class Env:
    @classmethod
    async def create(cls, dut, seed=1):
        e = cls()
        e.dut = dut
        e.m = model.Model(COUNTER_WIDTH=CW)
        e.n = 0
        e.rng = random.Random(seed)
        e.sfp = dut.sfp_tx_disable if hasattr(dut, "sfp_tx_disable") else None
        e.led = dut.led if hasattr(dut, "led") else None
        for s in (dut.h_we, dut.h_re, dut.h_addr, dut.h_wdata):
            s.value = 0
        dut.rst.value = 1
        rp, rn = _find_reader_clock(dut)
        cocotb.start_soon(_drive(dut.clk, None, W_HALF_PS))
        await Timer(3, "ns")
        cocotb.start_soon(_drive(rp, rn, R_HALF_PS))
        for _ in range(8):
            await RisingEdge(dut.clk)
        await Timer(2, "ns")
        dut.rst.value = 0
        e.m.reset()
        for _ in range(8):
            await e.tick()
        return e

    async def tick(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        await RisingEdge(d.clk)
        await Timer(2, "ns")
        self.n += 1
        r = self.m.step({"h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata})
        if self.sfp is not None:
            assert iv(self.sfp) == 1, "sfp_tx_disable must be 1 at all times"
        return r

    async def idle(self, n):
        for _ in range(n):
            await self.tick()

    async def wr(self, addr, val):
        await self.tick(we=1, addr=addr, wdata=val)

    async def rd(self, addr):
        await self.tick(re=1, addr=addr)
        await self.tick()
        await self.tick()
        v = iv(self.dut.h_rdata)
        assert v >= 0, "h_rdata is X"
        return v

    def led_bits(self):
        return iv(self.led) if self.led is not None else None

    async def snap(self):
        """SNAPSHOT write, wait for the cross-domain handshake, read the seven latched counters."""
        await self.wr(SNAP, 0)
        t = self.n
        await self.idle(60)
        vals = []
        for i in range(7):
            vals.append(await self.rd(0x14 + 4 * i))
        self.snap_tick = t
        self.msnap = [self.m.read_reg(0x14 + 4 * i) for i in range(7)]
        return vals

    async def wait_drained(self, limit=40):
        s = None
        for _ in range(limit):
            s = await self.snap()
            if (s[0] - s[1]) % M == 0:
                return s
            await self.idle(200)
        raise AssertionError("FIFO did not drain: %r" % (s,))


def check_common(s, running=False):
    W, R, E, O, U, S, OC = s
    assert O == 0, "OVERFLOWS non-zero"
    assert U == 0, "UNDERFLOWS non-zero"
    assert OC <= 512, "OCC_MAX above 512"
    tol = 24 if running else 0
    d = sdiff(W, R)
    assert -tol <= d <= 512 + tol, "W-R=%d incoherent" % d
    if S:
        assert OC == 512, "STALL_W counted but OCC_MAX=%d" % OC
    for v in s:
        assert 0 <= v < M


# req: REQ-31, REQ-32, REQ-35, REQ-36, REQ-37, REQ-37b, REQ-38, REQ-39, REQ-40, REQ-27, REQ-55, REQ-17, REQ-20, REQ-21, REQ-22, REQ-23, REQ-24, REQ-25, REQ-26
@cocotb.test()
async def test_registers_reset_values(dut):
    e = await Env.create(dut)
    assert await e.rd(0) == DESIGN_ID == 0x20950001
    assert await e.rd(4) == 0, "BUILD reads 0 in simulation"
    assert await e.rd(8) == 0
    assert await e.rd(CTRL) == 0
    for off in range(0x14, 0x30, 4):
        assert await e.rd(off) == 0, hex(off)
    assert e.led_bits() in (0, None)
    for p in (0xFFFFFFFF, 0x12345678, 0x80000000, 1, 0xA5A5A5A5, 0):
        await e.wr(8, p)
        assert await e.rd(8) == p
    for b in range(32):
        await e.wr(8, 1 << b)
        assert await e.rd(8) == 1 << b
    # read-only registers ignore writes
    await e.wr(0, 0xFFFFFFFF)
    assert await e.rd(0) == DESIGN_ID
    await e.wr(4, 0xFFFFFFFF)
    assert await e.rd(4) == 0
    for off in range(0x14, 0x30, 4):
        await e.wr(off, 0xFFFFFFFF)
        assert await e.rd(off) == 0, hex(off)
    # SNAPSHOT is write-only
    await e.wr(SNAP, 0xDEADBEEF)
    assert await e.rd(SNAP) == 0
    # unmapped addresses read 0 and ignore writes
    await e.wr(8, 0x5A5A5A5A)
    for a in (0x00C, 0x034, 0x038, 0x03C, 0x040, 0x0FC, 0x100, 0x400, 0x800, 0xFFC, 0xC10, 0x214):
        await e.wr(a, 0xFFFFFFFF)
        assert await e.rd(a) == 0, hex(a)
    assert await e.rd(8) == 0x5A5A5A5A
    assert await e.rd(CTRL) == 0
    assert await e.rd(0) == DESIGN_ID
    for off in range(0x14, 0x30, 4):
        assert await e.rd(off) == 0
    await e.idle(100)
    assert e.led_bits() in (0, None)


# req: REQ-33, REQ-34, REQ-34b, REQ-31
@cocotb.test()
async def test_bus_timing(dut):
    e = await Env.create(dut)
    await e.wr(8, 0x11111111)
    await e.idle(3)
    # write then read in the very next clock: the write has taken effect
    await e.tick(we=1, addr=8, wdata=0xCAFEF00D)
    await e.tick(re=1, addr=8)
    await e.tick()
    await e.tick()
    assert iv(dut.h_rdata) == 0xCAFEF00D
    # holds until the next h_re, even when the register changes
    await e.tick(we=1, addr=8, wdata=0x01020304)
    for _ in range(6):
        await e.tick()
        assert iv(dut.h_rdata) == 0xCAFEF00D
    await e.tick(re=1, addr=8)
    await e.tick()
    await e.tick()
    assert iv(dut.h_rdata) == 0x01020304
    # back-to-back reads of different registers: the last one wins and holds
    await e.tick(re=1, addr=0)
    await e.tick(re=1, addr=8)
    await e.tick()
    await e.tick()
    for _ in range(4):
        assert iv(dut.h_rdata) == 0x01020304
        await e.tick()
    await e.tick(re=1, addr=0)
    await e.tick()
    await e.tick()
    for _ in range(4):
        assert iv(dut.h_rdata) == DESIGN_ID
        await e.tick()
    # consecutive writes to different registers
    await e.tick(we=1, addr=8, wdata=0x77)
    await e.tick(we=1, addr=0x34, wdata=0x88)
    await e.tick(re=1, addr=8)
    await e.tick()
    await e.tick()
    assert iv(dut.h_rdata) == 0x77


# req: REQ-17, REQ-42, REQ-41, REQ-05
@cocotb.test()
async def test_ctrl_leds_sfp(dut):
    e = await Env.create(dut)
    await e.wr(CTRL, 1)
    await e.idle(20)
    assert await e.rd(CTRL) == 1
    if e.led is not None:
        assert e.led_bits() & 1 == 1
    await e.wr(CTRL, 3)
    await e.idle(5)
    assert await e.rd(CTRL) == 3
    await e.wr(CTRL, 2)
    await e.idle(5)
    assert await e.rd(CTRL) == 2
    await e.wr(CTRL, 0)
    await e.idle(5)
    assert await e.rd(CTRL) == 0
    await e.wait_drained()
    if e.led is not None:
        assert e.led_bits() == 0
    await e.idle(10)


# req: REQ-29, REQ-30, REQ-41, REQ-43, REQ-44, REQ-55
@cocotb.test()
async def test_core_port_contract(dut):
    # structural port contract of the core: register port, rst, outputs
    for n in ("clk", "rst", "h_we", "h_re", "h_addr", "h_wdata", "h_rdata"):
        assert hasattr(dut, n), n
    e = await Env.create(dut)
    if e.led is not None:
        assert len(e.led) == 2
    if e.sfp is not None:
        assert iv(e.sfp) == 1
    assert len(dut.h_addr) == 12 and len(dut.h_wdata) == 32 and len(dut.h_rdata) == 32
    await e.idle(20)


# req: REQ-01, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-20, REQ-21, REQ-22, REQ-23, REQ-24, REQ-25, REQ-26, REQ-28, REQ-46, REQ-47, REQ-48, REQ-51, REQ-52, REQ-53
@cocotb.test()
async def test_fast_run_drain(dut):
    e = await Env.create(dut)
    await e.wr(CTRL, 1)
    n0 = e.n
    await e.idle(200)
    if e.led is not None:
        assert e.led_bits() == 1
    s = await e.snap()
    check_common(s, running=True)
    assert s[0] > 100 and s[1] > 100
    await e.idle(1600)
    await e.wr(CTRL, 0)
    n1 = e.n
    s = await e.wait_drained()
    check_common(s)
    W, R, E, O, U, S, OC = s
    assert E == 0 and S == 0
    assert 1 <= OC <= 512
    assert R > 0
    mW = e.msnap[0]
    assert near(W, mW, 8), (W, mW)
    assert near(W, n1 - n0, 8), (W, n1 - n0)   # one word per writer clock while RUN
    assert e.led_bits() in (0, None)
    # counters keep their values: repeat snapshots
    await e.idle(300)
    s2 = await e.snap()
    assert s2 == s, "counters changed with RUN=0"
    # reads of the counters without a new snapshot keep the latched value
    for i in range(7):
        assert await e.rd(0x14 + 4 * i) == s[i]


# req: REQ-03, REQ-05, REQ-08, REQ-09, REQ-11, REQ-12, REQ-25, REQ-46, REQ-47, REQ-52, REQ-53
@cocotb.test()
async def test_slow_read_fill(dut):
    e = await Env.create(dut)
    await e.wr(CTRL, 3)
    await e.idle(4000)
    sB = await e.snap()
    tB = e.snap_tick
    check_common(sB, running=True)
    W, R, E, O, U, S, OC = sB
    assert S > 0, "STALL_W did not increment"
    assert OC == 512, "FIFO fill 512 expected"
    assert E == 0
    assert sdiff(W, R) >= 480, "FIFO should be (nearly) full"
    await e.idle(1600)
    sC = await e.snap()
    tC = e.snap_tick
    check_common(sC, running=True)
    dT = tC - tB
    expR = dT * 6.25 / 8
    dR = (sC[1] - sB[1]) % M
    assert dR <= expR + 12, "reader took more than one word in eight clocks: %d > %.1f" % (dR, expR)
    assert dR >= 0.9 * expR, "reader slower than one in eight: %d < %.1f" % (dR, expR)
    assert sC[5] > sB[5]
    assert near(sC[5], e.msnap[5], 80), (sC[5], e.msnap[5])
    # RUN falls: writer stops first, reader keeps reading until empty
    await e.wr(CTRL, 2)
    await e.idle(5)
    s1 = await e.snap()
    await e.idle(100)
    s2 = await e.snap()
    assert s1[0] == s2[0], "writer kept writing after RUN fell"
    assert s1[5] == s2[5], "STALL_W moved with RUN=0"
    assert (s2[1] - s1[1]) % M > 0, "reader stopped reading"
    s3 = await e.wait_drained()
    check_common(s3)
    assert s3[2] == 0
    assert s3[0] == s2[0]
    assert s3[6] == 512
    assert near(s3[0], e.msnap[0], 60)


# req: REQ-13, REQ-14, REQ-22, REQ-06
@cocotb.test()
async def test_inject(dut):
    e = await Env.create(dut)
    await e.wr(CTRL, 1)
    await e.idle(100)
    s = await e.snap()
    assert s[2] == 0
    assert e.led_bits() in (1, None)
    await e.wr(CTRL, 1 | 8)
    await e.idle(60)
    c = await e.rd(CTRL)
    assert c & 8 == 0, "INJECT did not self-clear"
    assert c & 1 == 1
    await e.idle(100)
    await e.wr(CTRL, 0)
    s = await e.wait_drained()
    check_common(s)
    assert s[2] == 1, "exactly one word must be flipped, DATA_ERRS=%d" % s[2]
    assert e.led_bits() in (2, None), "led[1] must show the error"
    # pending INJECT with RUN=0 and nothing to read
    await e.wr(CTRL, 8)
    await e.idle(200)
    assert await e.rd(CTRL) & 8 == 8, "INJECT stays pending while no word arrives"
    s = await e.snap()
    assert s[2] == 1
    await e.wr(CTRL, 1)
    await e.idle(100)
    assert await e.rd(CTRL) & 8 == 0
    await e.wr(CTRL, 0)
    s = await e.wait_drained()
    check_common(s)
    assert s[2] == 2
    # a third INJECT in the middle of a long slow-read run flips exactly one more word
    await e.wr(CTRL, 3)
    await e.idle(1500)
    await e.wr(CTRL, 3 | 8)
    await e.idle(100)
    await e.wr(CTRL, 0)
    s = await e.wait_drained()
    check_common(s)
    assert s[2] == 3


# req: REQ-18, REQ-18b, REQ-19, REQ-45, REQ-48, REQ-49, REQ-50
@cocotb.test()
async def test_clear(dut):
    e = await Env.create(dut)
    # CLEAR written while RUN=1 is ignored
    await e.wr(CTRL, 1)
    await e.idle(300)
    await e.wr(CTRL, 1 | 4)
    await e.idle(100)
    s = await e.snap()
    assert s[0] >= 380, "CLEAR with RUN=1 must be ignored (W=%d)" % s[0]
    await e.wr(CTRL, 0)
    s = await e.wait_drained()
    check_common(s)
    assert s[2] == 0 and s[0] > 380
    # counters keep their values until CLEAR
    await e.idle(200)
    assert await e.snap() == s
    # CLEAR with RUN=0 while the FIFO is full of old words
    await e.wr(CTRL, 3)
    await e.idle(1200)
    await e.wr(CTRL, 2)
    await e.idle(5)
    await e.wr(CTRL, 2 | 4)
    await e.idle(40)
    assert await e.rd(CTRL) & 4 == 0, "CLEAR must self-clear"
    s = await e.snap()
    assert s == [0] * 7, "CLEAR must restart the counters: %r" % (s,)
    # FIFO empty and both sequences from the seed: a new run is error-free and balanced
    await e.wr(CTRL, 1)
    await e.idle(300)
    await e.wr(CTRL, 0)
    s = await e.wait_drained()
    check_common(s)
    assert s[2] == 0, "sequences not restarted/FIFO not emptied"
    assert near(s[0], 300, 30) and s[1] == s[0]
    # CLEAR at rest, then again after a run of odd length
    await e.wr(CTRL, 4)
    await e.idle(40)
    assert await e.snap() == [0] * 7
    await e.wr(CTRL, 1)
    await e.idle(137)
    await e.wr(CTRL, 0)
    await e.wait_drained()
    await e.wr(CTRL, 4)
    await e.idle(40)
    await e.wr(CTRL, 1)
    await e.idle(100)
    await e.wr(CTRL, 0)
    s = await e.wait_drained()
    assert s[2] == 0 and s[0] == s[1] and s[0] > 50


# req: REQ-15, REQ-27b, REQ-20, REQ-21, REQ-22, REQ-23, REQ-24, REQ-25, REQ-26, REQ-48
@cocotb.test()
async def test_snapshot_coherence(dut):
    e = await Env.create(dut)
    await e.wr(CTRL, 1)
    await e.idle(200)
    # no snapshot yet: counter registers still show their latched (reset) values
    for off in range(0x14, 0x30, 4):
        assert await e.rd(off) == 0
    s1 = await e.snap()
    assert s1[0] > 100
    await e.idle(200)
    # latched values are stable while the counters move
    for i in range(7):
        assert await e.rd(0x14 + 4 * i) == s1[i]
    await e.wr(SNAP, 0xFFFFFFFF)          # any value latches
    await e.idle(60)
    s2 = [await e.rd(0x14 + 4 * i) for i in range(7)]
    assert (s2[0] - s1[0]) % M > 100
    check_common(s2, running=True)
    for _ in range(6):
        await e.idle(e.rng.randint(1, 40))
        s = await e.snap()
        check_common(s, running=True)
    # slow-read: full FIFO, W-R coherent at one instant
    await e.wr(CTRL, 3)
    await e.idle(3000)
    for _ in range(4):
        s = await e.snap()
        check_common(s, running=True)
        assert sdiff(s[0], s[1]) >= 470
    await e.wr(CTRL, 0)
    await e.wait_drained()


# req: REQ-16, REQ-07
@cocotb.test()
async def test_counter_wrap(dut):
    e = await Env.create(dut)
    await e.wr(CTRL, 1)
    await e.idle(5000)
    await e.wr(CTRL, 0)
    s = await e.wait_drained()
    check_common(s)
    assert near(s[0], e.msnap[0], 8)
    assert 5000 > M and s[0] < 5000 - M + 100, "WORDS_W must have wrapped at COUNTER_WIDTH"
    assert s[2] == 0
    # CLEAR, then STALL_W and WORDS_W wrap in slow-read mode
    await e.wr(CTRL, 4)
    await e.idle(40)
    assert await e.snap() == [0] * 7
    await e.wr(CTRL, 3)
    await e.idle(9000)
    await e.wr(CTRL, 2)
    await e.idle(5)
    s = await e.wait_drained()
    check_common(s)
    assert near(s[5], e.msnap[5], 100), (s[5], e.msnap[5])
    assert near(s[0], e.msnap[0], 60), (s[0], e.msnap[0])
    assert s[6] == 512


# req: REQ-54, REQ-55, REQ-40, REQ-48, REQ-49
@cocotb.test()
async def test_reset_midrun(dut):
    e = await Env.create(dut)
    await e.wr(8, 0x12345678)
    await e.wr(CTRL, 3 | 8)
    await e.idle(1000)
    await e.snap()
    # asynchronous assert between clock edges
    await Timer(7, "ns")
    dut.rst.value = 1
    for _ in range(5):
        await RisingEdge(dut.clk)
    await Timer(2, "ns")
    dut.rst.value = 0                      # released after a clock edge
    e.m.reset()
    await e.idle(10)
    assert await e.rd(8) == 0
    assert await e.rd(CTRL) == 0
    assert await e.rd(0) == DESIGN_ID
    assert e.led_bits() in (0, None)
    s = await e.snap()
    assert s == [0] * 7, s
    # the design works after reset: FIFO empty, sequences from the seed
    await e.wr(CTRL, 1)
    await e.idle(400)
    await e.wr(CTRL, 0)
    s = await e.wait_drained()
    check_common(s)
    assert s[2] == 0 and s[0] == s[1] and near(s[0], 400, 30)
    # a second reset pulse while idle
    await Timer(11, "ns")
    dut.rst.value = 1
    for _ in range(3):
        await RisingEdge(dut.clk)
    await Timer(2, "ns")
    dut.rst.value = 0
    e.m.reset()
    await e.idle(10)
    assert await e.rd(CTRL) == 0
    assert await e.snap() == [0] * 7


# req: REQ-05, REQ-06, REQ-07, REQ-11, REQ-13, REQ-15, REQ-18, REQ-39, REQ-35, REQ-36, REQ-46, REQ-47, REQ-48, REQ-52, REQ-53
@cocotb.test()
async def test_random_traffic(dut):
    seed = int(getattr(cocotb, "RANDOM_SEED", 1) or 1)
    e = await Env.create(dut, seed)
    rng = e.rng
    prev = [0] * 7
    errs_expected = 0
    scratch = 0
    for seg in range(10):
        slow = rng.random() < 0.5
        n = rng.randint(200, 1500) if not slow else rng.randint(1000, 3000)
        inject_at = rng.randint(50, n - 50) if rng.random() < 0.6 else None
        ctrl = 1 | (2 if slow else 0)
        await e.wr(CTRL, ctrl)
        t = 0
        while t < n:
            step = min(rng.randint(10, 200), n - t)
            await e.idle(step)
            t += step
            op = rng.random()
            if op < 0.25:
                scratch = rng.getrandbits(32)
                await e.wr(8, scratch)
                assert await e.rd(8) == scratch
                t += 5
            elif op < 0.4:
                a = rng.choice([0x34, 0x38, 0x100, 0x7FC, 0xC, 0xFFC])
                await e.wr(a, rng.getrandbits(32))
                assert await e.rd(a) == 0
                t += 6
            elif op < 0.55:
                s = await e.snap()
                check_common(s, running=True)
                t += 100
            elif op < 0.65:
                slow = not slow
                ctrl = 1 | (2 if slow else 0)
                await e.wr(CTRL, ctrl)
            if inject_at is not None and t >= inject_at:
                await e.wr(CTRL, ctrl | 8)
                errs_expected += 1
                inject_at = None
                await e.idle(30)
        # CLEAR ignored while running
        if rng.random() < 0.3:
            await e.wr(CTRL, ctrl | 4)
            await e.idle(20)
            assert (await e.rd(CTRL)) & 1 == 1
        await e.wr(CTRL, 2 if slow else 0)
        s = await e.wait_drained()
        check_common(s)
        assert s[2] == errs_expected % M, "DATA_ERRS %d != injected %d" % (s[2], errs_expected)
        assert s[0] == s[1]
        assert near(s[0], e.msnap[0], 250)
        assert (s[0] - prev[0]) % M > 0
        assert await e.rd(8) == scratch
        prev = s
        if rng.random() < 0.3:
            await e.wr(CTRL, 4)
            await e.idle(40)
            s = await e.snap()
            assert s == [0] * 7
            prev = s
            errs_expected = 0
