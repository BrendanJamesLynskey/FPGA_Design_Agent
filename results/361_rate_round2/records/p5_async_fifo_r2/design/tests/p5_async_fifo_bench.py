"""cocotb bench for p5_async_fifo_core (register-port core), checked against model.py.

Clocking: `clk` (bus and writer domain) is the 25 MHz clk_c3 (40 ns), `clk_gt` (reader) is 156.25 MHz (6.4 ns),
so one clk_c3 cycle holds 6.25 clk_gt cycles, exactly the ratio the model uses.

The model ignores synchroniser latency and the phase between the two clocks, so the bench compares
  * exactly: register reads that do not depend on that timing (ID, BUILD, SCRATCH, CTRL, unmapped, zero snapshots),
  * with a stated tolerance: counters that depend on the phase/latency (WORDS_W, OCC_MAX, rates),
  * by invariant: WORDS_R == WORDS_W after a drain, DATA_ERRS == number of INJECTs, OVERFLOWS == UNDERFLOWS == 0.
Reading taken where the spec has two readings:
  * "a write takes effect the clock after h_we": the bench only asserts that a read whose h_re is two edges
    after the write edge sees the new value (both the same-edge and the next-edge reading satisfy that).
  * CLEAR does not say whether led[1] or the old snapshot registers are cleared: not asserted after a CLEAR.
  * REQ-17 (32-bit wrap) cannot be reached in simulation (2^32 words = 170 s at 25 MHz); only the 32-bit
    register width and model agreement are checked.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import ReadOnly, RisingEdge, Timer  # noqa: E402

NAMES = ["WORDS_W", "WORDS_R", "DATA_ERRS", "OVERFLOWS", "UNDERFLOWS", "STALL_W", "OCC_MAX"]
RUN, SLOW, CLEAR, INJ = 1, 2, 4, 8
CTRL, SNAP = 0x10, 0x30
RATIO = 6.25 / 8.0  # slow-read words per clk_c3 cycle


def _v(sig):
    try:
        return int(sig.value)
    except (ValueError, TypeError):
        return None


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = Model()
        self.cyc = 0
        self.we_cyc = 0
        self.snap_cyc = 0
        self.out = {}
        self.sfp = getattr(dut, "sfp_tx_disable", None)

    async def start(self, hold=24):
        d = self.dut
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        cocotb.start_soon(Clock(d.clk, 40000, "ps").start())
        c3 = getattr(d, "clk_c3", None)
        if c3 is not None:
            cocotb.start_soon(Clock(c3, 40000, "ps").start())
        gt = None
        for n in ("clk_gt", "gt_clk", "clk_gt_i", "clk_reader"):
            gt = getattr(d, n, None)
            if gt is not None:
                break
        assert gt is not None, "core has no reader clock port (expected clk_gt)"
        cocotb.start_soon(Clock(gt, 6400, "ps").start())
        for _ in range(hold):
            await self.cycle()
        d.rst.value = 0
        self.m.reset()
        await self.idle(4)

    async def tick(self):
        d = self.dut
        await RisingEdge(d.clk)
        await ReadOnly()
        out = {"led": _v(d.led), "h_rdata": _v(d.h_rdata)}
        sfp = _v(self.sfp) if self.sfp is not None else None
        await Timer(1, "ns")
        return out, sfp

    async def cycle(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        out, sfp = await self.tick()
        self.m.step({"h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata})
        self.cyc += 1
        if sfp is not None:
            assert sfp == 1, "sfp_tx_disable must be 1 at all times"
        self.out = out
        return out

    async def idle(self, n):
        for _ in range(n):
            await self.cycle()

    async def write(self, addr, val):
        await self.cycle(we=1, addr=addr, wdata=val)
        self.we_cyc = self.cyc
        await self.cycle()

    async def read(self, addr, check=True, mask=0xFFFFFFFF, expect=None):
        await self.cycle(re=1, addr=addr)
        await self.cycle()
        o = await self.cycle()
        got = o["h_rdata"]
        assert got is not None, "h_rdata unknown"
        o2 = await self.cycle()
        assert o2["h_rdata"] == got, "h_rdata must hold until the next h_re"
        if check:
            exp = self.m.rdata if expect is None else expect
            assert (got & mask) == (exp & mask), \
                f"read {addr:#x}: got {got:#x} expected {exp:#x} (mask {mask:#x})"
        return got

    async def snap(self, data=1, settle=48):
        await self.write(SNAP, data)
        self.snap_cyc = self.we_cyc
        await self.idle(settle)
        v = {}
        for i, n in enumerate(NAMES):
            v[n] = await self.read(0x14 + 4 * i, check=False)
        return v

    def led(self):
        return self.out["led"]


def check_drained(b, v, errs, ww_tol=3, use_model=True):
    assert v["WORDS_R"] == v["WORDS_W"], f"reader did not drain: {v}"
    assert v["DATA_ERRS"] == errs, f"DATA_ERRS {v['DATA_ERRS']} expected {errs}"
    assert v["OVERFLOWS"] == 0 and v["UNDERFLOWS"] == 0, v
    assert 0 <= v["OCC_MAX"] <= 512
    if use_model:
        assert abs(v["WORDS_W"] - b.m.snap[0]) <= ww_tol, (v["WORDS_W"], b.m.snap[0])


# req: REQ-51, REQ-54, REQ-61, REQ-57, REQ-18, REQ-36
@cocotb.test()
async def test_reset_defaults(dut):
    b = Bench(dut)
    await b.start()
    assert await b.read(0) == 0x20950001
    for off in (4, 8, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28, 0x2C, 0x30):
        assert await b.read(off) == 0, f"reset value of {off:#x}"
    assert b.led() == 0


# req: REQ-45, REQ-46, REQ-47, REQ-48, REQ-49, REQ-50, REQ-53, REQ-54, REQ-36, REQ-38, REQ-51, REQ-52
@cocotb.test()
async def test_register_bus(dut):
    b = Bench(dut)
    await b.start()
    pats = [0xFFFFFFFF, 0xA5A5A5A5, 0x5A5A5A5A, 1, 0x80000000, 0] + [1 << i for i in range(32)]
    for p in pats:
        await b.write(8, p)          # write edge w, read h_re at w+2 must see the new value
        assert await b.read(8, expect=p) == p
    # h_rdata holds while other writes and idle cycles go by, until the next h_re
    await b.write(8, 0xCAFEF00D)
    await b.read(0)
    await b.write(8, 0x11111111)
    await b.idle(5)
    assert b.out["h_rdata"] == 0x20950001
    # back-to-back reads: the later address wins within 2 clocks
    await b.cycle(re=1, addr=0)
    await b.cycle(re=1, addr=8)
    await b.cycle()
    o = await b.cycle()
    assert o["h_rdata"] == 0x11111111
    await b.idle(3)
    # unmapped addresses read 0 and ignore writes
    for a in (0x00C, 0x034, 0x038, 0x03C, 0x040, 0x080, 0x100, 0x400, 0x800, 0xFFC):
        await b.write(a, 0xFFFFFFFF)
        assert await b.read(a, expect=0) == 0, f"unmapped {a:#x}"
    assert await b.read(8, expect=0x11111111) == 0x11111111
    assert await b.read(CTRL, mask=3, expect=0) & 3 == 0
    # read-only registers ignore writes; SNAPSHOT reads 0
    for a in (0x00, 0x04, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28, 0x2C):
        await b.write(a, 0xFFFFFFFF)
    assert await b.read(0, expect=0x20950001) == 0x20950001
    assert await b.read(4, expect=0) == 0
    for a in (0x14, 0x18, 0x1C, 0x20, 0x24, 0x28, 0x2C, 0x30):
        assert await b.read(a, expect=0) == 0
    assert await b.read(8, expect=0x11111111) == 0x11111111


# req: REQ-19, REQ-20, REQ-21, REQ-22
@cocotb.test()
async def test_ctrl_bits_and_led(dut):
    b = Bench(dut)
    await b.start()
    for val in (0, 2, 0, 1, 3, 1, 2, 0):
        await b.write(CTRL, val)
        await b.idle(3)
        assert (await b.read(CTRL, mask=3)) & 3 == val & 3
        assert b.led() & 1 == val & 1, "led[0] shows RUN"
    # CLEAR (RUN 0) self-clears: bit 2 does not read back
    await b.write(CTRL, CLEAR)
    await b.idle(20)
    assert (await b.read(CTRL, mask=7, expect=0)) & 4 == 0
    assert b.led() & 1 == 0


# req: REQ-01, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-17, REQ-29, REQ-37, REQ-33, REQ-35, REQ-09, REQ-10
@cocotb.test()
async def test_run_fast_counts(dut):
    b = Bench(dut)
    await b.start()
    await b.write(CTRL, RUN)
    w = b.we_cyc
    await b.idle(1200)
    assert b.led() & 1 == 1
    mid = await b.snap()
    assert mid["DATA_ERRS"] == 0 and mid["OVERFLOWS"] == 0 and mid["UNDERFLOWS"] == 0
    assert mid["WORDS_W"] > 1000
    assert -8 <= mid["WORDS_W"] - mid["WORDS_R"] <= 40
    await b.idle(1500)
    await b.write(CTRL, 0)
    s = b.we_cyc
    await b.idle(200)
    v = await b.snap()
    T = s - w
    assert abs(v["WORDS_W"] + v["STALL_W"] - T) <= 4, (v, T)
    assert v["STALL_W"] == 0, "reader is faster than writer: no stall"
    check_drained(b, v, 0)
    assert 1 <= v["OCC_MAX"] <= 24
    assert v["OCC_MAX"] >= b.m.snap[6] - 1
    assert b.led() == 0
    for n in NAMES:
        assert 0 <= v[n] < (1 << 32)


# req: REQ-16, REQ-36, REQ-37, REQ-38, REQ-39
@cocotb.test()
async def test_snapshot_semantics(dut):
    b = Bench(dut)
    await b.start()
    await b.write(CTRL, RUN)
    await b.idle(500)
    # counters run but the registers show only the latched snapshot (zero before any snapshot)
    for a in (0x14, 0x18, 0x2C):
        assert await b.read(a, expect=0) == 0
    a1 = await b.snap(data=0)               # any data latches
    assert a1["WORDS_W"] > 400
    await b.idle(300)
    again = [await b.read(0x14 + 4 * i, check=False) for i in range(7)]
    assert again == [a1[n] for n in NAMES], "snapshot registers hold between snapshots"
    a2 = await b.snap(data=0xDEADBEEF)
    assert a2["WORDS_W"] > a1["WORDS_W"] + 300
    assert a2["WORDS_R"] >= a1["WORDS_R"] + 300
    assert -8 <= a2["WORDS_W"] - a2["WORDS_R"] <= 40
    # writes to the read-only registers do not change the latched values
    await b.write(0x14, 0)
    assert await b.read(0x14, check=False) == a2["WORDS_W"]
    await b.write(CTRL, 0)
    await b.idle(200)


# req: REQ-02, REQ-06, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-16, REQ-33, REQ-35, REQ-03, REQ-30
@cocotb.test()
async def test_slow_read_full_stall(dut):
    b = Bench(dut)
    await b.start()
    await b.write(CTRL, RUN | SLOW)
    await b.idle(3200)                       # fill rate 0.22 word/cycle: full after ~2350 cycles
    s1 = await b.snap()
    c1 = b.snap_cyc
    assert s1["OCC_MAX"] == 512, "FIFO of 512 words reaches full, bound 512"
    assert 500 <= s1["WORDS_W"] - s1["WORDS_R"] <= 520, s1
    assert s1["STALL_W"] > 0
    assert s1["OVERFLOWS"] == 0 and s1["UNDERFLOWS"] == 0 and s1["DATA_ERRS"] == 0
    await b.idle(3000)
    s2 = await b.snap()
    dc = b.snap_cyc - c1
    exp = dc * RATIO
    dR = s2["WORDS_R"] - s1["WORDS_R"]
    dW = s2["WORDS_W"] - s1["WORDS_W"]
    dS = s2["STALL_W"] - s1["STALL_W"]
    assert exp * 0.95 - 4 <= dR <= exp + 8, (dR, exp)     # at most one word per 8 clk_gt cycles
    assert abs(dW + dS - dc) <= 10, (dW, dS, dc)           # every clk_c3 cycle writes or stalls
    assert abs(dW - dR) <= 10
    assert dS > 0
    assert s2["OCC_MAX"] == 512
    assert s2["OVERFLOWS"] == 0 and s2["UNDERFLOWS"] == 0 and s2["DATA_ERRS"] == 0
    # SLOW_READ 0: reader takes a word every clk_gt cycle while not empty, drains 512 words quickly
    await b.write(CTRL, 0)
    await b.idle(120)
    s3 = await b.snap()
    assert s3["WORDS_R"] == s3["WORDS_W"], "512 words drain at full reader speed"
    assert s3["DATA_ERRS"] == 0 and s3["UNDERFLOWS"] == 0 and s3["OVERFLOWS"] == 0


# req: REQ-14, REQ-15, REQ-22, REQ-28
@cocotb.test()
async def test_inject(dut):
    b = Bench(dut)
    await b.start()
    # INJECT while RUN is 0 stays pending, then flips the first word checked with RUN 1
    await b.write(CTRL, INJ)
    await b.idle(200)
    v = await b.snap()
    assert v["DATA_ERRS"] == 0 and v["WORDS_R"] == 0
    assert b.led() == 0
    await b.write(CTRL, RUN)
    await b.idle(500)
    v = await b.snap()
    assert v["DATA_ERRS"] == 1, "pending INJECT flips exactly one word"
    assert b.led() & 2, "led[1] flags the data error"
    # then three more, spaced, with the stream running: one error each, never repeated
    for k in range(3):
        await b.idle(200)
        await b.write(CTRL, RUN | INJ)
        await b.idle(80)
        v = await b.snap()
        assert v["DATA_ERRS"] == 2 + k, v
    await b.idle(1000)                       # self-cleared: no further errors
    await b.write(CTRL, 0)
    await b.idle(200)
    v = await b.snap()
    check_drained(b, v, 4, use_model=False)
    assert b.led() & 2 == 2 and b.led() & 1 == 0


# req: REQ-21, REQ-23, REQ-24, REQ-25, REQ-26, REQ-27, REQ-31, REQ-33
@cocotb.test()
async def test_clear_semantics(dut):
    b = Bench(dut)
    await b.start()
    # A: CLEAR with RUN 0 zeroes counters, sequences restart from seed
    await b.write(CTRL, RUN)
    await b.idle(600)
    await b.write(CTRL, RUN | INJ)
    await b.idle(300)
    await b.write(CTRL, 0)
    await b.idle(200)
    v = await b.snap()
    assert v["DATA_ERRS"] == 1 and v["WORDS_W"] > 800
    await b.idle(300)
    v2 = await b.snap()
    assert v2 == v, "counters keep their values with RUN 0 until CLEAR"
    await b.write(CTRL, CLEAR)
    await b.idle(40)
    assert (await b.read(CTRL, mask=7, expect=0)) & 7 == 0
    v = await b.snap()
    assert all(v[n] == 0 for n in NAMES), v
    await b.write(CTRL, RUN)
    await b.idle(800)
    await b.write(CTRL, 0)
    await b.idle(200)
    v = await b.snap()
    check_drained(b, v, 0)
    assert v["WORDS_W"] > 700
    # B: CLEAR with RUN 0 empties a nearly full FIFO that the slow reader is still draining
    await b.write(CTRL, CLEAR)
    await b.idle(40)
    await b.write(CTRL, RUN | SLOW)
    await b.idle(3200)
    await b.write(CTRL, SLOW)
    await b.write(CTRL, SLOW | CLEAR)
    await b.idle(300)
    v = await b.snap()
    assert all(v[n] == 0 for n in NAMES), f"FIFO not emptied or counters not cleared: {v}"
    await b.write(CTRL, RUN)
    await b.idle(600)
    await b.write(CTRL, 0)
    await b.idle(200)
    v = await b.snap()
    check_drained(b, v, 0)
    assert v["WORDS_W"] > 500, "sequences restarted from the seed after CLEAR (no stale words)"
    # C: CLEAR with RUN 1 is ignored: counters, sequences and FIFO unchanged
    await b.write(CTRL, CLEAR)
    await b.idle(40)
    await b.write(CTRL, RUN | SLOW)
    await b.idle(3200)
    s1 = await b.snap()
    assert s1["OCC_MAX"] == 512
    await b.write(CTRL, RUN | SLOW | CLEAR)
    await b.idle(20)
    s2 = await b.snap()
    for n in ("WORDS_W", "WORDS_R", "STALL_W"):
        assert s2[n] >= s1[n], f"{n} went backwards: CLEAR with RUN 1 not ignored"
    assert s2["OCC_MAX"] == 512 and s2["DATA_ERRS"] == 0
    assert 500 <= s2["WORDS_W"] - s2["WORDS_R"] <= 520
    assert (await b.read(CTRL, mask=7, expect=3)) & 7 == 3
    await b.write(CTRL, 0)
    await b.idle(200)
    s3 = await b.snap()
    check_drained(b, s3, 0, use_model=False)


# req: REQ-29, REQ-30, REQ-31, REQ-32
@cocotb.test()
async def test_run_stop_restart(dut):
    b = Bench(dut)
    await b.start()
    await b.write(CTRL, RUN)
    await b.idle(800)
    await b.write(CTRL, 0)
    await b.idle(200)
    a = await b.snap()
    await b.idle(500)
    a2 = await b.snap()
    assert a == a2, "writer stopped and counters hold after RUN 1 to 0"
    check_drained(b, a, 0)
    # RUN 0 to 1 restarts both sequences from the seed: no error, counting continues
    await b.write(CTRL, RUN)
    await b.idle(800)
    await b.write(CTRL, 0)
    await b.idle(200)
    c = await b.snap()
    assert c["WORDS_W"] > a["WORDS_W"] + 700
    check_drained(b, c, 0, ww_tol=6)
    # RUN 1 to 0 with the slow reader: writer stops, reader keeps reading until empty
    await b.write(CTRL, CLEAR)
    await b.idle(40)
    await b.write(CTRL, RUN | SLOW)
    await b.idle(1500)
    await b.write(CTRL, SLOW)
    await b.idle(20)
    s1 = await b.snap()
    c1 = b.snap_cyc
    assert s1["WORDS_W"] - s1["WORDS_R"] > 150
    await b.idle(150)
    s2 = await b.snap()
    dc = b.snap_cyc - c1
    assert s2["WORDS_W"] == s1["WORDS_W"], "writer stops first"
    dR = s2["WORDS_R"] - s1["WORDS_R"]
    exp = dc * RATIO
    assert exp * 0.93 - 3 <= dR <= exp + 8, (dR, exp)
    assert b.led() & 1 == 0
    await b.idle(600)
    s3 = await b.snap()
    check_drained(b, s3, 0, use_model=False)
    assert s3["WORDS_W"] == s1["WORDS_W"]


# req: REQ-33, REQ-34, REQ-35, REQ-23
@cocotb.test()
async def test_occ_max(dut):
    b = Bench(dut)
    await b.start()
    await b.write(CTRL, RUN | SLOW)
    await b.idle(1000)
    await b.write(CTRL, SLOW)
    true_occ = b.m.c["occ"]
    await b.idle(700)
    v = await b.snap()
    assert v["WORDS_R"] == v["WORDS_W"]
    assert true_occ - 6 <= v["OCC_MAX"] <= true_occ + 24, (v["OCC_MAX"], true_occ)
    assert v["OCC_MAX"] <= 512
    # maximum since CLEAR: after CLEAR a short fast run shows a small value
    await b.write(CTRL, CLEAR)
    await b.idle(40)
    z = await b.snap()
    assert z["OCC_MAX"] == 0
    await b.write(CTRL, RUN)
    await b.idle(300)
    await b.write(CTRL, 0)
    await b.idle(200)
    v = await b.snap()
    assert 1 <= v["OCC_MAX"] <= 24
    # monotonic while running
    await b.write(CTRL, CLEAR)
    await b.idle(40)
    await b.write(CTRL, RUN | SLOW)
    prev = 0
    for _ in range(4):
        await b.idle(300)
        v = await b.snap()
        assert v["OCC_MAX"] >= prev
        prev = v["OCC_MAX"]
    assert prev > 100
    await b.write(CTRL, 0)
    await b.idle(300)


# req: REQ-61, REQ-62, REQ-63, REQ-54, REQ-25, REQ-32
@cocotb.test()
async def test_reset_async(dut):
    b = Bench(dut)
    await b.start()
    await b.write(8, 0x1234ABCD)
    await b.write(CTRL, RUN | SLOW)
    await b.idle(1500)
    assert b.led() & 1 == 1
    await Timer(6, "ns")                      # between clock edges
    dut.rst.value = 1
    await Timer(2, "ns")
    assert _v(dut.led) == 0, "rst asserts asynchronously: led clears without a clock edge"
    for _ in range(6):
        await b.cycle()
    await Timer(6, "ns")                      # release between edges, taken in by the next edge
    dut.rst.value = 0
    await Timer(2, "ns")
    assert _v(dut.led) == 0
    b.m.reset()
    await b.idle(6)
    assert await b.read(8, expect=0) == 0, "SCRATCH resets to 0"
    assert await b.read(CTRL, mask=7, expect=0) & 7 == 0
    v = await b.snap()
    assert all(v[n] == 0 for n in NAMES), v
    await b.write(CTRL, RUN)
    await b.idle(600)
    await b.write(CTRL, 0)
    await b.idle(200)
    v = await b.snap()
    check_drained(b, v, 0)
    assert v["WORDS_W"] > 500, "FIFO and both sequences restarted by reset"


# req: REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-13, REQ-14, REQ-15, REQ-23, REQ-25, REQ-30, REQ-31, REQ-33, REQ-37, REQ-40, REQ-41, REQ-53, REQ-49
@cocotb.test()
async def test_random_traffic(dut):
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    rng = random.Random(seed)
    b = Bench(dut)
    await b.start()
    led1 = 0           # 0 clean, 1 flagged, None unknown (after a CLEAR of a flagged state)
    for ph in range(6):
        slow = rng.random() < 0.5
        base = RUN | (SLOW if slow else 0)
        run_len = rng.choice([300, 700, 1500]) if not slow else rng.choice([400, 1200, 3000])
        n_inj = rng.randint(0, 3)
        # noise on the bus: scratch and unmapped traffic, checked exactly against the model
        for _ in range(rng.randint(1, 4)):
            val = rng.getrandbits(32)
            await b.write(8, val)
            assert await b.read(8, expect=val) == val
            a = rng.choice([0x00C, 0x034, 0x044, 0x200, 0x7FC, 0xFF0])
            await b.write(a, rng.getrandbits(32))
            assert await b.read(a, expect=0) == 0
        await b.write(CTRL, base)
        w = b.we_cyc
        used = 0
        for _ in range(n_inj):
            gap = rng.randint(150, 400)
            await b.idle(gap)
            await b.write(CTRL, base | INJ)
            used += gap + 2
        if used < run_len:
            await b.idle(run_len - used)
        await b.write(CTRL, 0)
        s = b.we_cyc
        await b.idle(300)
        v = await b.snap()
        T = s - w
        assert abs(v["WORDS_W"] + v["STALL_W"] - T) <= 4, (ph, v, T)
        check_drained(b, v, n_inj, use_model=not slow)
        if not slow:
            assert v["STALL_W"] == 0
        if n_inj and led1 is not None:
            led1 = 1
        if led1 is not None:
            assert (b.led() >> 1) & 1 == led1, f"led[1] flag {b.led()}"
        assert b.led() & 1 == 0
        # CLEAR with RUN 0 between phases (led[1] after CLEAR is not specified)
        await b.write(CTRL, CLEAR)
        await b.idle(40)
        z = await b.snap()
        assert all(z[n] == 0 for n in NAMES), z
        if led1 == 1:
            led1 = None
    # exact check of the read path at the end
    assert await b.read(0, expect=0x20950001) == 0x20950001
    assert await b.read(4, expect=0) == 0
