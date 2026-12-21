"""cocotb bench for p5_async_fifo_core (toplevel), checked against model.py.

Lock-step: one tick = one clk_25 edge = one model.step().  The reader clock
(156.25 MHz) is driven with a 6400 ps period, exactly 6.25x the writer clock.

Timing-sensitive counters (the RTL's CDC latencies are not those of the
model) are compared with tolerances; deterministic things (registers, error
counts, over/underflows, ID) are compared exactly.

Known limits (no RTL visibility): the PRBS word contents are not observable
from the ports; only DATA_ERRS shows them.  A 32-bit counter wrap cannot be
reached in simulation.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

import model as refmodel

PARAMS = {"LED_TOGGLE_WORDS_LOG2": 6}
DEPTH = 512
ID_VALUE = 0x20950001
M32 = 0xFFFFFFFF
A_ID, A_BUILD, A_SCR, A_CTRL, A_SNAP = 0x000, 0x004, 0x008, 0x010, 0x030
REGS = [("W", 0x14), ("R", 0x18), ("E", 0x1C), ("O", 0x20), ("U", 0x24),
        ("S", 0x28), ("M", 0x2C)]
UNMAPPED = [0x00C, 0x034, 0x038, 0x03C, 0x040, 0x0FC, 0x100, 0x400, 0x800,
            0xFFC, 0x408, 0x808, 0x818, 0xC10, 0xC14]


def safe_int(h):
    try:
        return int(h.value)
    except (ValueError, TypeError):
        return -1


def near(name, got, exp, tol):
    assert abs(got - exp) <= tol, f"{name}: got {got}, expected {exp} +-{tol}"


def find_gt(dut):
    names = ["gt_refclk", "gt_clk", "clk_gt", "gt_refclk_bufg", "rd_clk",
             "rclk", "clk_rd", "clk_r", "rdclk", "clk_156", "clk156",
             "refclk", "clk_gt_ref", "gtclk", "clk_read", "clk_156_25"]
    for n in names:
        if hasattr(dut, n):
            return [(getattr(dut, n), True)]
    if hasattr(dut, "gt_refclk_p") and hasattr(dut, "gt_refclk_n"):
        return [(dut.gt_refclk_p, True), (dut.gt_refclk_n, False)]
    for h in dut:
        nm = h._name.lower()
        if nm not in ("clk", "rst") and "clk" in nm and not nm.startswith("h_"):
            return [(h, True)]
    raise AssertionError("no reader clock port found on the core")


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.m = refmodel.Model(**PARAMS)
        self.n = 0
        self.mr = {}
        self.addr = 0
        self.sfp = dut.sfp_tx_disable if hasattr(dut, "sfp_tx_disable") else None
        self.led = dut.led if hasattr(dut, "led") else None

    async def start(self):
        d = self.dut
        for s in ("rst", "h_we", "h_re", "h_addr", "h_wdata"):
            getattr(d, s).value = 0
        cocotb.start_soon(Clock(d.clk, 40000, "ps").start())
        for h, hi in find_gt(d):
            cocotb.start_soon(Clock(h, 6400, "ps").start(start_high=hi))
        await Timer(1, "ns")

    async def tick(self, we=0, re=0, addr=None, wd=0, rst=0):
        d = self.dut
        if addr is None:
            addr = self.addr
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wd
        d.rst.value = rst
        await RisingEdge(d.clk)
        self.mr = self.m.step({"h_we": we, "h_re": re, "h_addr": addr,
                               "h_wdata": wd, "rst": rst})
        self.n += 1
        await Timer(1, "ns")
        if self.sfp is not None and self.n > 2:
            v = safe_int(self.sfp)
            if v != -1:
                assert v == 1, "sfp_tx_disable must be constant 1"
        return safe_int(d.h_rdata)

    async def idle(self, n):
        for _ in range(n):
            await self.tick()

    async def reset(self):
        for _ in range(4):
            await self.tick(rst=1)
        await self.idle(10)

    async def write(self, addr, val):
        self.addr = addr
        await self.tick(we=1, addr=addr, wd=val)
        k = self.n  # index of the edge that sampled h_we
        await self.tick(addr=addr)
        return k

    async def ctrl(self, v):
        return await self.write(A_CTRL, v)

    async def read(self, addr):
        self.addr = addr
        await self.tick(re=1, addr=addr)
        mv = self.mr["h_rdata"]
        await self.tick(addr=addr)
        v = await self.tick(addr=addr)
        return v, mv

    async def rd_eq(self, addr, exp=None, mask=M32):
        v, mv = await self.read(addr)
        if exp is None:
            exp = mv
        assert v != -1, f"h_rdata unresolved at {addr:#x}"
        assert (v & mask) == (exp & mask), \
            f"read {addr:#x}: got {v:#x} expected {exp:#x} (mask {mask:#x})"
        return v

    async def snapshot(self, wait=24, val=0xDEADBEEF):
        k = await self.write(A_SNAP, val)
        await self.idle(wait)
        d, m = {"k": k}, {}
        for key, a in REGS:
            v, mv = await self.read(a)
            assert v != -1, f"unresolved snapshot reg {a:#x}"
            d[key] = v
            m[key] = mv
        return d, m

    def led_val(self):
        return None if self.led is None else safe_int(self.led)


async def fresh(dut):
    env = Env(dut)
    await env.start()
    await env.reset()
    return env


# req: REQ-32, REQ-47, REQ-49, REQ-37, REQ-31, REQ-33, REQ-05
@cocotb.test()
async def test_reset_and_id(dut):
    env = await fresh(dut)
    await env.rd_eq(A_ID, ID_VALUE)
    v, _ = await env.read(A_BUILD)
    assert v != -1, "BUILD must read a resolved value"
    await env.rd_eq(A_SCR, 0)
    await env.rd_eq(A_CTRL, 0)
    for _, a in REGS:
        await env.rd_eq(a, 0)
    await env.rd_eq(A_SNAP, 0)
    lv = env.led_val()
    if lv is not None:
        assert lv == 0, f"led after reset {lv}"
    if env.sfp is not None:
        assert safe_int(env.sfp) == 1


# req: REQ-27, REQ-28, REQ-29, REQ-30, REQ-34, REQ-45, REQ-32
@cocotb.test()
async def test_bus_scratch_latency(dut):
    env = await fresh(dut)
    pats = [0, M32, 0xA5A5A5A5, 0x5A5A5A5A, 0x80000001, 0x12345678]
    pats += [1 << k for k in range(32)]
    for p in pats:
        await env.write(A_SCR, p)
        await env.rd_eq(A_SCR, p)
    # latency: prime h_rdata with the ID, then read SCRATCH; shown by +2 clocks
    pat = 0x0F1E2D3C
    await env.write(A_SCR, pat)
    await env.rd_eq(A_ID, ID_VALUE)
    await env.tick(re=1, addr=A_SCR)
    await env.tick(addr=A_SCR)
    v2 = await env.tick(addr=A_SCR)
    assert v2 == pat, f"h_rdata {v2:#x} not shown within 2 clocks"
    # holds after being shown, even if the address changes and no h_re
    for a in (0x00C, A_ID, 0x014, A_SCR):
        v = await env.tick(addr=a)
        assert v == pat, f"h_rdata did not hold: {v:#x}"
    # ID and BUILD are read-only
    await env.write(A_ID, M32)
    await env.write(A_BUILD, M32)
    await env.rd_eq(A_ID, ID_VALUE)
    await env.rd_eq(A_SCR, pat)
    # a read with the address then changed still returns the addressed reg
    await env.tick(re=1, addr=A_ID)
    await env.tick(addr=A_SCR)
    v = await env.tick(addr=A_SCR)
    assert v == ID_VALUE, f"{v:#x}"


# req: REQ-31, REQ-46, REQ-22, REQ-18, REQ-19
@cocotb.test()
async def test_unmapped_and_ro(dut):
    env = await fresh(dut)
    await env.write(A_SCR, 0x1234ABCD)
    for a in UNMAPPED:
        await env.rd_eq(a, 0)
    for a in UNMAPPED:
        await env.write(a, M32)
    for a in UNMAPPED:
        await env.write(a, 0x1)
    await env.rd_eq(A_SCR, 0x1234ABCD)
    await env.rd_eq(A_CTRL, 0)
    await env.rd_eq(A_ID, ID_VALUE)
    assert env.led_val() in (None, 0), "unmapped/aliased write started RUN"
    for _, a in REGS:
        await env.rd_eq(a, 0)
    # run so that counters are non-zero, then check RO regs ignore writes
    await env.ctrl(1)
    await env.idle(300)
    await env.ctrl(0)
    await env.idle(40)
    s, _ = await env.snapshot()
    assert s["W"] > 200
    for _, a in REGS:
        await env.write(a, M32)
    await env.write(0x034, 0)
    for key, a in REGS:
        v, _ = await env.read(a)
        assert v == s[key], f"RO reg {a:#x} changed by write: {v:#x} != {s[key]:#x}"
    await env.rd_eq(A_SNAP, 0)  # write-only
    await env.rd_eq(A_SCR, 0x1234ABCD)


# req: REQ-13, REQ-41, REQ-42
@cocotb.test()
async def test_ctrl_bits(dut):
    env = await fresh(dut)
    for v in (0x1, 0x3, 0x2, 0x0, 0x1, 0x0):
        await env.ctrl(v)
        await env.idle(3)
        await env.rd_eq(A_CTRL, v & 3)
        lv = env.led_val()
        if lv is not None:
            assert (lv & 1) == (v & 1), f"led[0] {lv} for CTRL {v}"
    # self-clearing bits read back 0 after a clock
    await env.ctrl(0x4)
    await env.idle(3)
    await env.rd_eq(A_CTRL, 0)
    await env.ctrl(0x6)
    await env.idle(3)
    await env.rd_eq(A_CTRL, 0x2)
    await env.ctrl(0x1)
    await env.idle(300)
    await env.ctrl(0x9)
    await env.idle(3)
    await env.rd_eq(A_CTRL, 0x1)
    # CLEAR self-cleared: counters keep running afterwards (no repeated clear)
    s1, _ = await env.snapshot()
    await env.idle(300)
    s2, _ = await env.snapshot()
    assert s2["W"] > s1["W"] + 200, "CLEAR did not clear itself (or writer stopped)"
    await env.ctrl(0)


# req: REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-11, REQ-15, REQ-16, REQ-17, REQ-18, REQ-19, REQ-20, REQ-21, REQ-43, REQ-51, REQ-25
@cocotb.test()
async def test_run_vs_model(dut):
    env = await fresh(dut)
    k0 = await env.ctrl(1)
    await env.idle(2000)
    s1, m1 = await env.snapshot()
    k1 = s1["k"]
    # coherent running snapshot
    near("W running", s1["W"], k1 - k0, 14)
    near("W vs model", s1["W"], m1["W"], 14)
    assert abs(s1["W"] - s1["R"]) <= 16, f"W {s1['W']} R {s1['R']}"
    assert s1["E"] == 0 and s1["O"] == 0 and s1["U"] == 0 and s1["S"] == 0, s1
    assert 1 <= s1["M"] <= 32, f"OCC_MAX {s1['M']}"
    # snapshot registers hold while the counters run
    await env.idle(300)
    await env.rd_eq(0x14, s1["W"])
    await env.rd_eq(0x18, s1["R"])
    s1b, _ = await env.snapshot()
    near("W advance", s1b["W"] - s1["W"], s1b["k"] - k1, 10)
    near("R advance", s1b["R"] - s1["R"], s1b["k"] - k1, 12)
    await env.idle(1000)
    kstop = await env.ctrl(0)
    await env.idle(60)
    s2, m2 = await env.snapshot()
    near("W final", s2["W"], kstop - k0, 4)
    near("W final vs model", s2["W"], m2["W"], 3)
    assert 0 <= s2["W"] - s2["R"] <= 10, f"W {s2['W']} R {s2['R']}"
    near("R final vs model", s2["R"], m2["R"], 6)
    assert s2["E"] == 0 and s2["O"] == 0 and s2["U"] == 0 and s2["S"] == 0, s2
    assert s2["M"] >= 1 and s2["M"] >= s2["W"] - s2["R"]
    assert m2["O"] == 0 and m2["U"] == 0
    s3, _ = await env.snapshot()
    for key in "WRMEOUS":
        assert s3[key] == s2[key], f"{key} moved while RUN=0: {s3[key]} vs {s2[key]}"


# req: REQ-08, REQ-09, REQ-06, REQ-07, REQ-02, REQ-20, REQ-21, REQ-51, REQ-52
@cocotb.test()
async def test_slow_read_fill(dut):
    env = await fresh(dut)
    await env.ctrl(0x3)
    await env.idle(4200)
    s1, _ = await env.snapshot()
    assert s1["S"] > 0, "writer never stalled with SLOW_READ=1"
    assert 500 <= s1["W"] - s1["R"] <= DEPTH, f"fill {s1['W'] - s1['R']}"
    assert 508 <= s1["M"] <= DEPTH, f"OCC_MAX {s1['M']}"
    assert s1["M"] >= s1["W"] - s1["R"], "OCC_MAX below true fill"
    assert s1["O"] == 0 and s1["U"] == 0 and s1["E"] == 0, s1
    await env.idle(2000)
    s2, _ = await env.snapshot()
    dt = s2["k"] - s1["k"]
    dW, dR, dS = s2["W"] - s1["W"], s2["R"] - s1["R"], s2["S"] - s1["S"]
    near("reads per 8 reader clocks", dR, dt * 6.25 / 8, 8)
    near("writes follow reads when full", dW, dR, 6)
    near("stalls + writes = clocks", dS + dW, dt, 8)
    assert s2["O"] == 0 and s2["U"] == 0 and s2["E"] == 0, s2
    assert s2["M"] >= 508 and s2["M"] <= DEPTH
    # leave slow mode: FIFO drains, writer resumes, no error
    await env.ctrl(0x1)
    await env.idle(2500)
    await env.ctrl(0)
    await env.idle(60)
    s3, _ = await env.snapshot()
    assert s3["W"] - s3["R"] <= 10, f"did not drain {s3['W'] - s3['R']}"
    assert s3["O"] == 0 and s3["U"] == 0 and s3["E"] == 0, s3
    assert s3["S"] >= s2["S"]
    assert 508 <= s3["M"] <= DEPTH


# req: REQ-10, REQ-53, REQ-54, REQ-55, REQ-42
# Reading asserted: an INJECT written while RUN=0 stays pending (accepted
# regardless of RUN) until the next received word; a second INJECT while one
# is pending is ignored; after the word is consumed a new INJECT works.
@cocotb.test()
async def test_inject(dut):
    env = await fresh(dut)
    # running inject: exactly one error
    await env.ctrl(1)
    await env.idle(300)
    await env.ctrl(0x9)
    await env.idle(300)
    s, _ = await env.snapshot()
    assert s["E"] == 1, f"E {s['E']}"
    await env.idle(600)
    s, _ = await env.snapshot()
    assert s["E"] == 1, f"inject not once: E {s['E']}"
    await env.ctrl(0x9)
    await env.idle(300)
    s, _ = await env.snapshot()
    assert s["E"] == 2, f"E {s['E']}"
    assert s["O"] == 0 and s["U"] == 0
    await env.ctrl(0)
    await env.idle(60)
    await env.write(A_CTRL, 0x4)  # CLEAR, RUN=0
    await env.idle(30)
    # pending inject with nothing received
    await env.ctrl(0x8)
    await env.idle(200)
    await env.ctrl(0x8)  # second INJECT while pending
    await env.idle(200)
    s, _ = await env.snapshot()
    assert s["E"] == 0 and s["W"] == 0 and s["R"] == 0, s
    await env.ctrl(0x1)
    await env.idle(800)
    await env.ctrl(0)
    await env.idle(60)
    s, m = await env.snapshot()
    assert s["E"] == 1, f"pending/dup inject: E {s['E']}"
    assert m["E"] == 1
    assert s["W"] > 600
    # a new inject after the first is consumed works again
    await env.ctrl(0x8)
    await env.ctrl(0x1)
    await env.idle(500)
    await env.ctrl(0)
    await env.idle(60)
    s, _ = await env.snapshot()
    assert s["E"] == 2, f"E {s['E']}"
    assert s["O"] == 0 and s["U"] == 0
    # inject during slow read (FIFO full): still exactly one
    await env.write(A_CTRL, 0x4)
    await env.idle(30)
    await env.ctrl(0x3)
    await env.idle(300)
    await env.ctrl(0xB)
    await env.idle(400)
    await env.ctrl(0)
    await env.idle(60)
    s, _ = await env.snapshot()
    assert s["E"] == 1, f"slow-mode inject: E {s['E']}"


# req: REQ-14, REQ-56, REQ-57
# Reading asserted: CLEAR with RUN=0 also empties the FIFO, so the reloaded
# sequences line up (model.py's reading); no CLEAR is written together with a
# RUN change.
@cocotb.test()
async def test_clear(dut):
    env = await fresh(dut)
    k0 = await env.ctrl(1)
    await env.idle(500)
    s0, _ = await env.snapshot()
    # CLEAR while RUN=1 changes nothing
    await env.ctrl(0x5)
    await env.idle(300)
    s1, _ = await env.snapshot()
    assert s1["W"] >= s0["W"] + 300, f"counters changed by CLEAR@RUN=1: {s0['W']} -> {s1['W']}"
    assert s1["R"] >= s0["R"] + 280
    assert s1["E"] == 0, "sequences disturbed by CLEAR@RUN=1"
    assert s1["M"] >= s0["M"]
    await env.ctrl(0x1)
    await env.idle(100)
    await env.ctrl(0)
    await env.idle(60)
    s2, _ = await env.snapshot()
    assert s2["W"] > 800
    # CLEAR at RUN=0: every counter back to 0
    await env.ctrl(0x4)
    await env.idle(30)
    s3, m3 = await env.snapshot()
    for key in "WRMEOUS":
        assert s3[key] == 0, f"{key}={s3[key]} after CLEAR"
        assert m3[key] == 0
    # sequences reloaded: run again without errors, count restarts
    ks = await env.ctrl(1)
    await env.idle(800)
    ke = await env.ctrl(0)
    await env.idle(60)
    s4, _ = await env.snapshot()
    near("W after CLEAR", s4["W"], ke - ks, 4)
    assert s4["E"] == 0, f"E {s4['E']} after CLEAR (sequences not reloaded)"
    assert 0 <= s4["W"] - s4["R"] <= 10
    # CLEAR with a full FIFO: stale words must not reach the checker
    await env.ctrl(0x2)
    await env.write(A_CTRL, 0x4)
    await env.idle(30)
    await env.ctrl(0x3)
    await env.idle(3500)
    s5, _ = await env.snapshot()
    assert s5["W"] - s5["R"] > 400
    await env.ctrl(0x2)
    await env.idle(60)
    await env.ctrl(0x6)
    await env.idle(60)
    s6, _ = await env.snapshot()
    for key in "WRMEOUS":
        assert s6[key] == 0, f"{key}={s6[key]} after CLEAR"
    ks = await env.ctrl(0x1)
    await env.idle(600)
    ke = await env.ctrl(0)
    await env.idle(60)
    s7, _ = await env.snapshot()
    near("W after CLEAR/full", s7["W"], ke - ks, 4)
    assert s7["E"] == 0, f"stale data after CLEAR: E {s7['E']}"
    assert s7["W"] - s7["R"] <= 10, "FIFO not emptied by CLEAR"
    assert s7["O"] == 0 and s7["U"] == 0


# req: REQ-35, REQ-03
@cocotb.test()
async def test_led_toggle(dut):
    env = await fresh(dut)
    if env.led is None:
        dut._log.warning("core has no led port: LED check skipped")
        return
    step = 1 << PARAMS["LED_TOGGLE_WORDS_LOG2"]
    assert env.led_val() == 0
    k0 = await env.ctrl(1)
    last = safe_int(env.led) >> 1
    edges = []
    for _ in range(1000):
        await env.tick()
        lv = env.led_val()
        assert lv & 1 == 1
        b = lv >> 1
        if b != last:
            edges.append(env.n)
            last = b
    exp = 1000 // step
    assert abs(len(edges) - exp) <= 1, f"{len(edges)} toggles, expected ~{exp}"
    for a, b in zip(edges, edges[1:]):
        assert abs((b - a) - step) <= 2, f"toggle spacing {b - a}, expected {step}"
    near("first toggle", edges[0] - k0, step, 4)
    await env.ctrl(0)
    await env.idle(5)
    assert env.led_val() & 1 == 0


# req: REQ-48, REQ-49, REQ-47
@cocotb.test()
async def test_reset_midrun(dut):
    env = await fresh(dut)
    await env.write(A_SCR, 0xCAFE0001)
    await env.ctrl(0x3)
    await env.idle(3500)
    s, _ = await env.snapshot()
    assert s["W"] > 3000 and s["S"] > 0
    await env.tick()
    lv = env.led_val()
    if lv is not None:
        assert lv & 1 == 1
    dut.rst.value = 1
    await Timer(4, "ns")  # inside the clock period: asynchronous assert
    if lv is not None:
        assert env.led_val() & 1 == 0, "RUN not cleared asynchronously by rst"
    for _ in range(3):
        await env.tick(rst=1)
    await env.idle(10)
    await env.rd_eq(A_SCR, 0)
    await env.rd_eq(A_CTRL, 0)
    await env.rd_eq(A_ID, ID_VALUE)
    for _, a in REGS:
        await env.rd_eq(a, 0)
    s, _ = await env.snapshot()
    for key in "WRMEOUS":
        assert s[key] == 0, f"{key}={s[key]} after reset"
    # restarts clean: FIFO empty, sequences at seed
    ks = await env.ctrl(1)
    await env.idle(500)
    ke = await env.ctrl(0)
    await env.idle(60)
    s, _ = await env.snapshot()
    near("W after reset", s["W"], ke - ks, 4)
    assert s["E"] == 0 and s["O"] == 0 and s["U"] == 0, s
    assert s["W"] - s["R"] <= 10


# req: REQ-12
# Limit: a 2^32 wrap needs 2^32 words (171 s of writer time); it cannot be
# reached in simulation, so only the 32-bit width of the reads is checked here.
@cocotb.test()
async def test_counter_width(dut):
    env = await fresh(dut)
    await env.write(A_SCR, M32)
    await env.rd_eq(A_SCR, M32)
    await env.ctrl(1)
    await env.idle(500)
    s, m = await env.snapshot()
    for key, a in REGS:
        assert 0 <= s[key] <= M32
        assert 0 <= m[key] <= M32
    assert s["W"] > 400


# req: REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-10, REQ-11, REQ-13, REQ-14, REQ-31, REQ-34, REQ-46, REQ-57
@cocotb.test()
async def test_random_traffic(dut):
    env = await fresh(dut)
    rng = random.Random(getattr(cocotb, "RANDOM_SEED", 1))
    run = slow = 0
    scratch = 0
    for it in range(45):
        op = rng.choice(["scratch", "readmap", "unmapped", "ctrl", "ctrl",
                         "run", "run", "snap"])
        if op == "scratch":
            cls = rng.choice(["zero", "one", "max", "rand"])
            scratch = {"zero": 0, "one": 1, "max": M32,
                       "rand": rng.getrandbits(32)}[cls]
            await env.write(A_SCR, scratch)
            await env.rd_eq(A_SCR, scratch)
        elif op == "readmap":
            a = rng.choice([A_ID, A_SCR, A_CTRL, A_SNAP])
            exp = {A_ID: ID_VALUE, A_SCR: scratch, A_CTRL: run | (slow << 1),
                   A_SNAP: 0}[a]
            await env.rd_eq(a, exp)
        elif op == "unmapped":
            a = rng.choice(UNMAPPED)
            await env.write(a, rng.getrandbits(32))
            await env.rd_eq(a, 0)
            await env.rd_eq(A_SCR, scratch)
        elif op == "ctrl":
            new_run, new_slow = rng.getrandbits(1), rng.getrandbits(1)
            clear = rng.random() < 0.25
            if clear:
                new_run = run  # no CLEAR together with a RUN change
            inject = (run == 1 and new_run == 1 and rng.random() < 0.3)
            v = new_run | (new_slow << 1) | (4 if clear else 0) | (8 if inject else 0)
            await env.ctrl(v)
            run, slow = new_run, new_slow
            if inject:
                await env.idle(40)  # let the pending inject be consumed
        elif op == "run":
            await env.idle(rng.randint(10, 600))
        else:
            s, m = await env.snapshot()
            assert s["O"] == 0 and s["U"] == 0, s
            assert abs(s["E"] - m["E"]) <= 1, (s["E"], m["E"])
            assert abs(s["W"] - s["R"]) <= DEPTH + 16, s
            assert s["M"] <= DEPTH
            if s["W"] >= s["R"] + 1 and s["M"] != 0:
                pass
            for key in "WRMEOUS":
                assert 0 <= s[key] <= M32
    await env.ctrl(0)
    await env.idle(60)
    s, m = await env.snapshot()
    assert s["E"] == m["E"], (s["E"], m["E"])
    assert s["O"] == 0 and s["U"] == 0
    assert s["M"] <= DEPTH
    assert s["M"] >= min(DEPTH, max(0, s["W"] - s["R"]))
    await env.rd_eq(A_SCR, scratch)


# req: REQ-11, REQ-43, REQ-22, REQ-15
@cocotb.test()
async def test_snapshot_any_write(dut):
    env = await fresh(dut)
    await env.ctrl(1)
    await env.idle(600)
    await env.write(A_SNAP, 0)
    await env.idle(30)
    v1, _ = await env.read(0x14)
    assert v1 >= 500, f"snapshot (data 0) did not latch: {v1}"
    await env.idle(300)
    v1b, _ = await env.read(0x14)
    assert v1b == v1, "snapshot register moved without a SNAPSHOT write"
    await env.write(A_SNAP, M32)
    await env.idle(30)
    v2, _ = await env.read(0x14)
    assert v2 >= v1 + 280, f"snapshot (data all-ones) did not latch: {v1} -> {v2}"
    await env.write(A_SNAP, 0x1)
    await env.idle(30)
    v3, _ = await env.read(0x14)
    assert v3 > v2
    await env.rd_eq(A_SNAP, 0)
    await env.ctrl(0)
