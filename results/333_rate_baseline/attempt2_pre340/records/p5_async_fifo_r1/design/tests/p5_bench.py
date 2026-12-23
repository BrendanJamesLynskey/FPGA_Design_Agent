"""cocotb bench for the p5 async FIFO soak register core, checked against model.py.

The RTL crosses two unrelated clocks, so the model (which only approximates the CDC
latency) is compared with tolerances on the counters and exactly on the registers
that do not depend on the clock crossing (ID, BUILD, SCRATCH, CTRL, unmapped).
Hard properties (no overflow/underflow/errors, ww-wr <= 512, rates, inject count) are
asserted on the RTL itself.

Readings chosen where the spec is open:
- RUN and CLEAR/INJECT are never written in the same CTRL write (which RUN applies is open).
- RUN 1 -> 0 -> 1 is always separated by CLEAR (whether a plain resume continues the
  sequences is open).
- Two INJECT writes in consecutive clocks: +1 (second ignored while pending) or more if
  the reader already consumed the first; the test only bounds the result.
"""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

CW = int(os.environ.get("P5_CW", "32"))
M = 1 << CW
DESIGN_ID = 0x20950001

CTRL, SNAP = 0x10, 0x30
CNT = {"ww": 0x14, "wr": 0x18, "err": 0x1C, "ovf": 0x20, "unf": 0x24, "stall": 0x28, "occ": 0x2C}
NAMES = ["ww", "wr", "err", "ovf", "unf", "stall", "occ"]
RUN, SLOW, CLEAR, INJ = 1, 2, 4, 8


def dm(a, b):
    return ((a - b + M // 2) % M) - M // 2


def close(a, b, tol):
    return abs(dm(a, b)) <= tol


def pick(dut, *names):
    for n in names:
        if hasattr(dut, n):
            return getattr(dut, n)
    return None


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.clk = pick(dut, "clk", "clk_wr")
        self.clk_rd = pick(dut, "clk_rd")
        self.led = pick(dut, "led")
        self.sfp = pick(dut, "sfp_tx_disable")
        self.m = Model(COUNTER_WIDTH=CW)
        self.rst = 1
        self.n = 0
        self.nsnap = 0
        for s in ("h_we", "h_re", "h_addr", "h_wdata"):
            getattr(dut, s).value = 0
        dut.rst.value = 1
        cocotb.start_soon(Clock(self.clk, 40000, "ps").start())
        if self.clk_rd is not None:
            cocotb.start_soon(Clock(self.clk_rd, 6400, "ps").start())

    async def cycle(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.rst.value = self.rst
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        await RisingEdge(self.clk)
        self.m.step({"rst": self.rst, "h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata})
        self.n += 1
        if self.rst:
            self.nsnap = 0
        await Timer(1, "ns")
        if self.sfp is not None and self.n > 1:
            assert int(self.sfp.value) == 1, "sfp_tx_disable must be 1 at all times"

    async def idle(self, n):
        for _ in range(n):
            await self.cycle()

    async def do_reset(self, cyc=6):
        self.rst = 1
        await self.idle(cyc)
        self.rst = 0
        await self.idle(6)

    async def wr(self, off, val):
        await self.cycle(we=1, addr=off, wdata=val)
        if off == SNAP:
            self.nsnap += 1
        await self.cycle()

    async def rd(self, off):
        await self.cycle(re=1, addr=off)
        await self.cycle()
        await self.cycle()
        v = int(self.dut.h_rdata.value)
        if off not in range(0x14, 0x30, 4):
            assert v == self.m.rdata, f"read 0x{off:x}: rtl 0x{v:x} model 0x{self.m.rdata:x}"
        elif self.nsnap == 0:
            assert v == 0, f"counter 0x{off:x} reads 0x{v:x} before any snapshot"
        assert v < (1 << 32)
        return v

    async def snap(self, wait=20):
        t = self.n
        await self.wr(SNAP, 0x1)
        await self.idle(wait)
        s = {}
        for nme in NAMES:
            s[nme] = await self.rd(CNT[nme])
        s["t"] = t
        s["m"] = dict(zip(NAMES, self.m.snap))
        return s

    def leds(self):
        return int(self.led.value) if self.led is not None else None

    async def clear_start(self, ctrl):
        """stop, CLEAR, then start with ctrl (RUN set)."""
        await self.wr(CTRL, 0)
        await self.wr(CTRL, CLEAR)
        await self.wr(CTRL, ctrl)


async def start(dut):
    env = Env(dut)
    await env.do_reset()
    return env


def check_invariants(s, fast=False):
    assert s["ovf"] == 0 and s["unf"] == 0, f"overflow/underflow {s}"
    d = dm(s["ww"], s["wr"])
    assert 0 <= d <= 512, f"ww-wr {d}"
    if fast:
        assert d <= 12, f"fast reader backlog {d}"
    assert s["occ"] >= d or (s["occ"] == 0 and d == 0), f"occ {s['occ']} < fill {d}"


# req: REQ-35, REQ-37, REQ-46, REQ-29, REQ-30, REQ-21, REQ-39, REQ-36
@cocotb.test()
async def test_smoke_reset_values(dut):
    env = await start(dut)
    assert await env.rd(0x00) == DESIGN_ID
    assert await env.rd(0x04) == 0  # BUILD reads 0 in simulation (assumption)
    assert await env.rd(0x08) == 0
    assert await env.rd(CTRL) == 0
    for nme in NAMES:
        assert await env.rd(CNT[nme]) == 0
    assert await env.rd(SNAP) == 0
    if env.led is not None:
        assert env.leds() == 0
    # ID is read-only, BUILD read-only
    await env.wr(0x00, 0xDEADBEEF)
    await env.wr(0x04, 0xCAFEF00D)
    assert await env.rd(0x00) == DESIGN_ID
    assert await env.rd(0x04) == 0
    # SCRATCH round trip with several patterns
    for v in (0xFFFFFFFF, 0x0, 0x12345678, 0x80000000, 0x1, 0xA5A5A5A5, 0x5A5A5A5A):
        await env.wr(0x08, v)
        assert await env.rd(0x08) == v
        assert await env.rd(0x00) == DESIGN_ID


# req: REQ-31, REQ-32, REQ-45, REQ-29
@cocotb.test()
async def test_bus_timing(dut):
    env = await start(dut)
    # write takes effect within 1 clock: one idle clock after h_we, a read sees it
    await env.cycle(we=1, addr=0x08, wdata=0x0BADF00D)
    await env.cycle()
    await env.cycle(re=1, addr=0x08)
    await env.cycle()
    await env.cycle()
    assert int(dut.h_rdata.value) == 0x0BADF00D
    await env.wr(0x08, 0x11111111)
    # h_rdata shows the value within 2 clocks after h_re and holds it until the next h_re
    await env.cycle(re=1, addr=0x00)
    await env.cycle()
    await env.cycle()
    assert int(dut.h_rdata.value) == DESIGN_ID
    for i in range(30):
        # other addresses on the bus, writes: no h_re, so no change
        await env.cycle(we=(i % 3 == 0), addr=(0x08, 0x0C, 0x34, 0x38)[i % 4], wdata=0x1000 + i)
        assert int(dut.h_rdata.value) == DESIGN_ID, "h_rdata must hold until next h_re"
    await env.cycle(re=1, addr=0x08)
    await env.cycle()
    await env.cycle()
    assert int(dut.h_rdata.value) == env.m.rdata
    # holds a counter register across counter activity (running design)
    await env.wr(CTRL, RUN)
    await env.idle(100)
    s = await env.snap()
    await env.cycle(re=1, addr=CNT["ww"])
    await env.cycle()
    await env.cycle()
    v0 = int(dut.h_rdata.value)
    assert v0 == s["ww"]
    for _ in range(60):
        await env.cycle()
        assert int(dut.h_rdata.value) == v0
    # back-to-back reads of two registers
    await env.cycle(re=1, addr=0x00)
    await env.cycle(re=1, addr=0x08)
    await env.cycle()
    await env.cycle()
    assert int(dut.h_rdata.value) == env.m.rdata


# req: REQ-33, REQ-34, REQ-21, REQ-30
@cocotb.test()
async def test_unmapped_and_ro_writes(dut):
    env = await start(dut)
    await env.wr(0x08, 0x600D600D)
    await env.wr(CTRL, RUN)
    await env.idle(300)
    await env.wr(CTRL, 0)
    await env.idle(40)
    unm = [0x00C, 0x034, 0x038, 0x03C, 0x040, 0x0FC, 0x100, 0x200, 0x400, 0x800, 0xFFC, 0x0C0]
    for a in unm:
        assert await env.rd(a) == 0, f"unmapped 0x{a:x} must read 0"
    for a in unm:
        await env.wr(a, 0xFFFFFFFF)
    for a in unm:
        assert await env.rd(a) == 0
    # writes to unmapped changed nothing: scratch, ctrl, id, and no snapshot was triggered
    assert await env.rd(0x08) == 0x600D600D
    assert await env.rd(CTRL) == 0
    assert await env.rd(0x00) == DESIGN_ID
    for nme in NAMES:
        assert await env.rd(CNT[nme]) == 0, "unmapped write must not snapshot"
    s1 = await env.snap()
    assert s1["ww"] > 200
    # RO registers ignore writes; SNAPSHOT is write-only (reads 0)
    for a in list(CNT.values()) + [0x00, 0x04]:
        await env.wr(a, 0xFFFFFFFF)
    assert await env.rd(SNAP) == 0
    s2 = await env.snap()
    for nme in NAMES:
        assert s1[nme] == s2[nme], f"{nme} changed by RO write / stopped run"
    assert await env.rd(0x00) == DESIGN_ID


# req: REQ-22, REQ-41, REQ-42, REQ-43, REQ-21, REQ-23
@cocotb.test()
async def test_ctrl_bits(dut):
    env = await start(dut)
    for v, exp in ((SLOW, SLOW), (RUN | SLOW, RUN | SLOW), (RUN, RUN), (0, 0), (SLOW, SLOW), (0, 0)):
        await env.wr(CTRL, v)
        assert await env.rd(CTRL) == exp
        if env.led is not None:
            assert env.leds() & 1 == (exp & RUN)
    # CLEAR (RUN 0) and INJECT (RUN 1) self-clear
    await env.wr(CTRL, CLEAR)
    assert await env.rd(CTRL) == 0
    await env.wr(CTRL, RUN)
    await env.wr(CTRL, RUN | INJ)
    assert await env.rd(CTRL) == RUN
    await env.idle(50)
    assert await env.rd(CTRL) == RUN
    await env.wr(CTRL, 0)
    await env.wr(CTRL, SLOW | CLEAR)
    assert await env.rd(CTRL) == SLOW
    # led[0] follows RUN
    await env.wr(CTRL, RUN)
    if env.led is not None:
        assert env.leds() & 1 == 1
    await env.wr(CTRL, 0)
    if env.led is not None:
        assert env.leds() & 1 == 0


# req: REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-04, REQ-39
@cocotb.test()
async def test_run_fast(dut):
    env = await start(dut)
    await env.wr(CTRL, RUN)
    await env.idle(2000)
    s = await env.snap()
    m = s["m"]
    check_invariants(s, fast=True)
    assert 1900 <= s["ww"] <= 2100, s
    assert close(s["ww"], m["ww"], 6), (s, m)
    assert close(s["wr"], m["wr"], 10), (s, m)
    assert s["ww"] - s["wr"] <= 12
    assert s["err"] == 0 and s["stall"] == 0
    assert 1 <= s["occ"] <= 16, s
    if env.led is not None:
        assert env.leds() == 1
    # writer rate: one word per clock while not full
    s2 = await env.snap()
    el = s2["t"] - s["t"]
    assert abs((s2["ww"] - s["ww"]) - el) <= 10, (el, s, s2)
    assert abs((s2["wr"] - s["wr"]) - el) <= 12
    # stop: both sides stop
    await env.wr(CTRL, 0)
    await env.idle(60)
    a = await env.snap()
    await env.idle(300)
    b = await env.snap()
    assert a["ww"] == b["ww"] and a["wr"] == b["wr"]
    assert a["err"] == 0 and a["ovf"] == 0 and a["unf"] == 0
    # CLEAR zeroes, restart from the seed gives no error
    await env.wr(CTRL, CLEAR)
    z = await env.snap()
    assert all(z[k] == 0 for k in NAMES), z
    await env.wr(CTRL, RUN)
    await env.idle(500)
    c = await env.snap()
    assert c["err"] == 0 and c["ww"] > 400
    check_invariants(c, fast=True)


# req: REQ-16, REQ-17, REQ-14, REQ-15, REQ-04, REQ-07, REQ-12, REQ-13
@cocotb.test()
async def test_slow_read_fill(dut):
    env = await start(dut)
    await env.wr(CTRL, RUN | SLOW)
    await env.idle(3200)
    a = await env.snap()
    m = a["m"]
    check_invariants(a)
    assert a["stall"] > 0, a
    assert 510 <= a["occ"] <= 512, a
    assert 505 <= dm(a["ww"], a["wr"]) <= 512, a
    assert close(a["ww"], m["ww"], 12), (a, m)
    assert close(a["wr"], m["wr"], 12), (a, m)
    assert a["err"] == 0
    await env.idle(4000)
    b = await env.snap()
    el = b["t"] - a["t"]
    check_invariants(b)
    dwr = dm(b["wr"], a["wr"])
    dww = dm(b["ww"], a["ww"])
    dst = dm(b["stall"], a["stall"])
    exp_rd = el * 6.25 / 8.0
    assert exp_rd - 40 <= dwr <= exp_rd + 15, (dwr, exp_rd)
    assert abs(dww - dwr) <= 12
    assert abs(dst - (el - exp_rd)) <= 40, (dst, el - exp_rd)
    assert b["err"] == 0 and b["occ"] >= 510
    # leave SLOW: the FIFO drains, stall stops, OCC_MAX stays
    await env.wr(CTRL, RUN)
    await env.idle(600)
    c = await env.snap()
    await env.idle(2000)
    d = await env.snap()
    assert dm(d["stall"], c["stall"]) <= 2, (c, d)
    assert d["err"] == 0 and d["ovf"] == 0 and d["unf"] == 0
    assert d["occ"] >= 510
    assert dm(d["ww"], d["wr"]) <= 12
    if env.led is not None:
        assert env.leds() == 1


# req: REQ-18, REQ-24, REQ-43, REQ-49, REQ-50, REQ-53, REQ-11
@cocotb.test()
async def test_inject(dut):
    env = await start(dut)
    await env.wr(CTRL, RUN)
    await env.idle(300)
    s = await env.snap()
    assert s["err"] == 0
    if env.led is not None:
        assert env.leds() == 1
    await env.wr(CTRL, RUN | INJ)
    await env.idle(100)
    s = await env.snap()
    assert s["err"] == 1, s
    if env.led is not None:
        assert env.leds() == 3
    await env.idle(300)
    s = await env.snap()
    assert s["err"] == 1, "INJECT flips exactly one word"
    assert await env.rd(CTRL) == RUN
    # repeated injects, spaced: one error each
    for i in range(20):
        await env.wr(CTRL, RUN | INJ)
        await env.idle(30 + i)
    s = await env.snap()
    assert s["err"] == 21, s
    await env.idle(500)
    s = await env.snap()
    assert s["err"] == 21 and s["ovf"] == 0 and s["unf"] == 0
    # INJECT with a full FIFO (slow read): exactly one more error
    await env.clear_start(RUN | SLOW)
    await env.idle(3000)
    await env.wr(CTRL, RUN | SLOW | INJ)
    await env.idle(300)
    s = await env.snap()
    assert s["err"] == 1, s
    # INJECT written while RUN is 0 is ignored (and is not retained for the next run)
    await env.wr(CTRL, 0)
    await env.wr(CTRL, CLEAR)
    await env.wr(CTRL, INJ)
    await env.wr(CTRL, RUN)
    await env.idle(300)
    s = await env.snap()
    assert s["err"] == 0, s
    await env.wr(CTRL, 0)
    await env.wr(CTRL, CLEAR)
    await env.wr(CTRL, INJ | SLOW)
    await env.wr(CTRL, RUN | SLOW)
    await env.idle(300)
    s = await env.snap()
    assert s["err"] == 0, s
    # Consecutive INJECT writes: bounded (see module docstring)
    await env.clear_start(RUN)
    await env.idle(200)
    await env.cycle(we=1, addr=CTRL, wdata=RUN | INJ)
    await env.cycle(we=1, addr=CTRL, wdata=RUN | INJ)
    await env.cycle(we=1, addr=CTRL, wdata=RUN | INJ)
    await env.idle(200)
    s = await env.snap()
    assert s["err"] in (1, 2, 3), s
    for k in range(6):
        e0 = s["err"]
        for _ in range(k + 2):
            await env.cycle(we=1, addr=CTRL, wdata=RUN | INJ)
        await env.idle(150)
        s = await env.snap()
        assert 1 <= s["err"] - e0 <= k + 2, (k, e0, s)


# req: REQ-23, REQ-48, REQ-51, REQ-42, REQ-08
@cocotb.test()
async def test_clear(dut):
    env = await start(dut)
    # CLEAR while RUN is 1 is ignored
    await env.wr(CTRL, RUN)
    await env.idle(500)
    a = await env.snap()
    await env.wr(CTRL, RUN | CLEAR)
    assert await env.rd(CTRL) == RUN
    await env.idle(200)
    b = await env.snap()
    assert dm(b["ww"], a["ww"]) > 150, (a, b)
    assert b["err"] == 0
    await env.wr(CTRL, RUN | SLOW | CLEAR)
    await env.idle(200)
    c = await env.snap()
    assert dm(c["ww"], b["ww"]) > 150
    # error and LED sticky until CLEAR
    await env.wr(CTRL, RUN | INJ)
    await env.idle(100)
    e = await env.snap()
    assert e["err"] == 1
    if env.led is not None:
        assert env.leds() == 3
    await env.wr(CTRL, 0)
    await env.idle(50)
    if env.led is not None:
        assert env.leds() == 2, "led[1] sticky until CLEAR, led[0] follows RUN"
    await env.wr(CTRL, CLEAR)
    if env.led is not None:
        assert env.leds() == 0
    z = await env.snap()
    assert all(z[k] == 0 for k in NAMES), z
    # CLEAR with a part-filled FIFO empties it and restarts both sequences
    await env.wr(CTRL, RUN | SLOW)
    await env.idle(1500)
    f = await env.snap()
    assert dm(f["ww"], f["wr"]) > 300
    await env.wr(CTRL, 0)
    await env.wr(CTRL, CLEAR)
    await env.wr(CTRL, RUN | SLOW)
    await env.idle(200)
    g = await env.snap()
    assert g["err"] == 0 and g["ovf"] == 0 and g["unf"] == 0, g
    assert g["ww"] < 400 and dm(g["ww"], g["wr"]) <= 400
    assert g["occ"] < 400
    await env.idle(200)
    # CLEAR clears a pending INJECT: arm it and stop at once, then CLEAR and restart
    for gap in range(4):
        await env.clear_start(RUN)
        await env.idle(50)
        await env.cycle(we=1, addr=CTRL, wdata=RUN | INJ)
        for _ in range(gap):
            await env.cycle()
        await env.cycle(we=1, addr=CTRL, wdata=0)
        await env.idle(5)
        await env.wr(CTRL, CLEAR)
        await env.wr(CTRL, RUN)
        await env.idle(200)
        s = await env.snap()
        assert s["err"] == 0, (gap, s)


# req: REQ-19, REQ-21, REQ-20, REQ-12, REQ-13
@cocotb.test()
async def test_snapshot(dut):
    env = await start(dut)
    await env.wr(CTRL, RUN | SLOW)
    await env.idle(300)
    # nothing visible before a SNAPSHOT write
    for nme in NAMES:
        assert await env.rd(CNT[nme]) == 0
    # latency: all counters visible 16 clocks after the SNAPSHOT write
    await env.cycle(we=1, addr=SNAP, wdata=0)
    env.nsnap += 1
    await env.idle(13)
    vals = {}
    for nme in NAMES:
        await env.cycle(re=1, addr=CNT[nme])
        await env.cycle()
        await env.cycle()
        vals[nme] = int(dut.h_rdata.value)
    assert vals["ww"] > 250 and vals["wr"] > 0 and vals["occ"] > 0, vals
    # values frozen between snapshots although the counters run
    await env.idle(200)
    for nme in NAMES:
        assert await env.rd(CNT[nme]) == vals[nme], nme
    # many snapshots at arbitrary instants: counters are one consistent instant
    last = vals
    for i in range(24):
        await env.idle(7 + 13 * i)
        s = await env.snap(wait=16)
        check_invariants(s)
        assert dm(s["ww"], last["ww"]) > 0 and dm(s["wr"], last["wr"]) >= 0
        last = s
    # the data written to SNAPSHOT does not matter
    await env.wr(CTRL, 0)
    await env.idle(40)
    await env.wr(SNAP, 0xFFFFFFFF)
    await env.idle(20)
    x = [await env.rd(CNT[n]) for n in NAMES]
    await env.wr(SNAP, 0)
    await env.idle(20)
    y = [await env.rd(CNT[n]) for n in NAMES]
    assert x == y


# req: REQ-20, REQ-09, REQ-10
@cocotb.test()
async def test_counter_wrap(dut):
    env = await start(dut)
    await env.wr(CTRL, RUN)
    n = M + 3000 if CW < 32 else 600
    t0 = env.n
    await env.idle(n)
    s = await env.snap()
    el = s["t"] - t0
    m = s["m"]
    for k in ("ww", "wr"):
        assert s[k] < M and (s[k] >> CW) == 0
    assert close(s["ww"], el, 10), (s, el)
    assert close(s["wr"], el, 14), (s, el)
    assert close(s["ww"], m["ww"], 6) and close(s["wr"], m["wr"], 10), (s, m)
    if CW < 32:
        assert el > M, "counter must have wrapped"
    assert s["err"] == 0 and s["ovf"] == 0 and s["unf"] == 0


# req: REQ-52, REQ-54, REQ-55, REQ-37, REQ-46, REQ-39, REQ-22
@cocotb.test()
async def test_reset_event(dut):
    env = await start(dut)
    for rnd in range(3):
        await env.wr(0x08, 0xA5A50000 + rnd)
        await env.wr(CTRL, RUN | SLOW)
        await env.idle(200 + 37 * rnd)
        await env.cycle(we=1, addr=CTRL, wdata=RUN | SLOW | INJ)
        await env.idle(rnd)
        s = await env.snap()
        assert s["ww"] > 0
        if env.led is not None:
            assert env.leds() & 1 == 1
        # assert rst asynchronously, in the middle of a clock period
        await Timer(9 + rnd, "ns")
        dut.rst.value = 1
        env.rst = 1
        await Timer(2, "ns")
        if env.led is not None:
            assert env.leds() == 0, "rst asserts asynchronously"
        await env.idle(3)
        # release synchronously (changes right after a clock edge)
        env.rst = 0
        await env.idle(6)
        assert await env.rd(0x08) == 0
        assert await env.rd(CTRL) == 0
        assert await env.rd(0x00) == DESIGN_ID
        for nme in NAMES:
            assert await env.rd(CNT[nme]) == 0, "snapshot registers reset"
        z = await env.snap()
        assert all(z[k] == 0 for k in NAMES), z
        if env.led is not None:
            assert env.leds() == 0
        # the pending INJECT did not survive reset
        await env.wr(CTRL, RUN)
        await env.idle(300)
        s = await env.snap()
        assert s["err"] == 0 and s["ww"] > 200, s
        await env.wr(CTRL, 0)
    # registers writable again after release
    await env.wr(0x08, 0x13572468)
    assert await env.rd(0x08) == 0x13572468


# req: REQ-39, REQ-38, REQ-22
@cocotb.test()
async def test_sfp_and_led(dut):
    env = await start(dut)
    await env.wr(CTRL, RUN | SLOW)
    await env.idle(500)
    await env.wr(CTRL, RUN | SLOW | INJ)
    await env.idle(200)
    if env.led is not None:
        assert env.leds() == 3
    await env.wr(CTRL, 0)
    await env.wr(CTRL, CLEAR)
    if env.led is not None:
        assert env.leds() == 0
    # sfp_tx_disable is checked in every cycle of every test (Env.cycle)
    await env.idle(50)


# req: REQ-05, REQ-07, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16, REQ-18, REQ-19, REQ-21, REQ-23, REQ-24, REQ-33, REQ-34, REQ-37, REQ-48, REQ-49, REQ-50, REQ-53
@cocotb.test()
async def test_random_traffic(dut):
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    rng = random.Random(seed)
    dut._log.info(f"random seed {seed}")
    env = await start(dut)
    scratch = 0
    for phase in range(8):
        slow = rng.choice((0, SLOW))
        # stopped part: random register traffic including unmapped writes
        for _ in range(rng.randint(2, 8)):
            op = rng.choice(("scratch", "unm", "rdid", "rdunm", "ctrlrd"))
            if op == "scratch":
                scratch = rng.getrandbits(32)
                await env.wr(0x08, scratch)
            elif op == "unm":
                await env.wr(rng.choice((0x00C, 0x034, 0x100, 0x7FC, 0xFFC)), rng.getrandbits(32))
            elif op == "rdid":
                assert await env.rd(0x00) == DESIGN_ID
                assert await env.rd(0x08) == scratch
            elif op == "rdunm":
                assert await env.rd(rng.choice((0x00C, 0x03C, 0x044, 0x800))) == 0
            else:
                await env.rd(CTRL)  # compared with the model inside rd
        await env.wr(CTRL, CLEAR | slow)
        z = await env.snap()
        assert all(z[k] == 0 for k in NAMES), z
        await env.wr(CTRL, RUN | slow)
        injects = 0
        await env.idle(rng.randint(100, 400))
        for _ in range(rng.randint(3, 9)):
            op = rng.choice(("inject", "snap", "scratch", "idle", "slow", "clear_ignored", "unm", "rd"))
            if op == "inject":
                await env.wr(CTRL, RUN | slow | INJ)
                injects += 1
                await env.idle(60)
            elif op == "snap":
                s = await env.snap()
                check_invariants(s)
                assert s["err"] <= injects
            elif op == "scratch":
                scratch = rng.getrandbits(32)
                await env.wr(0x08, scratch)
                assert await env.rd(0x08) == scratch
            elif op == "idle":
                await env.idle(rng.randint(1, 300))
            elif op == "slow":
                slow = rng.choice((0, SLOW))
                await env.wr(CTRL, RUN | slow)
                await env.idle(rng.randint(5, 100))
            elif op == "clear_ignored":
                await env.wr(CTRL, RUN | slow | CLEAR)
                await env.idle(5)
                assert await env.rd(CTRL) == RUN | slow
            elif op == "unm":
                await env.wr(rng.choice((0x034, 0x0F0, 0x300)), rng.getrandbits(32))
            else:
                assert await env.rd(CTRL) == RUN | slow
                assert await env.rd(0x08) == scratch
        await env.idle(100)
        s = await env.snap()
        check_invariants(s)
        assert s["err"] == injects, (s, injects)
        if env.led is not None:
            assert env.leds() == (1 | (2 if injects else 0))
        await env.wr(CTRL, 0 | slow)
        await env.idle(30)
        a = await env.snap()
        await env.idle(100)
        b = await env.snap()
        assert a["ww"] == b["ww"] and a["wr"] == b["wr"]
