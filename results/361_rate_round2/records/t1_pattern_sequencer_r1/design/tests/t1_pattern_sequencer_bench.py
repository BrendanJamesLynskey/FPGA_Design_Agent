"""cocotb bench for t1_pattern_sequencer: every register access goes through the test shell's UART.

The shell latency between the end of a request and the window write is a constant that the bench measures once
(calibration: it replays the recorded run against model.py for each candidate latency and keeps the one that matches
exactly). After that every LED transition and every register read is compared with model.py by an offline replay.
Reads are accepted if they equal the model within +-3 clocks (a read samples the register at one instant).

Timing facts used below: a blocking write/read returns about 600 clocks after its request ended (response + gap), and
the next request's window access comes about 640 clocks after that, so two consecutive accesses are ~1240 clocks apart.

Ambiguities left out of the tests on purpose (the spec does not decide them): PAUSED after a start or stop issued while
paused, a LENGTH or DUR write while playing, a PATTERN write after DONE, a stop issued when DONE = 1.
"""
import random
import sys
from collections import defaultdict, deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402,F401
from model import Model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import FallingEdge  # noqa: E402

MP = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=4000, BUILD_STAMP=0, DEBOUNCE_CYCLES=40, TICK_CYCLES=3)
CPB = MP["CLKS_PER_BIT"]
D = MP["DEBOUNCE_CYCLES"]
T = MP["TICK_CYCLES"]

ENT = [0] * 16          # what the DUT's entries hold (they survive reset; power up 0)
CAL = {"Lw": None}      # calibrated write latency
RAN = []


def _val(sig, default=-1):
    try:
        return int(sig.value)
    except (ValueError, TypeError):
        return default


def ent(pat, dur):
    return ((dur & 0xFF) << 16) | (pat & 0xFFFF)


def runs(tr, lo, hi):
    out = []
    for i in range(max(lo, 0), min(hi, len(tr))):
        v = tr[i]
        if out and out[-1][1] == v:
            out[-1][2] += 1
        else:
            out.append([i, v, 1])
    return out


def transitions(seq, lo, hi):
    out = []
    prev = None
    for i in range(lo, hi):
        v = seq[i]
        if v != prev:
            out.append((i, v))
            prev = v
    return out


def check_inner(env, lo, hi, expect):
    # the first LED run after the start and the last before the stop are cut by the window write latency;
    # the exact edge timing is compared with the model by env.verify(), so only inner runs are length-checked here
    allr = runs(env.trace, lo, hi)
    rs = allr[1:-1]
    assert rs, "no complete LED run in the window"
    for s, v, ln in allr[2:-1]:
        if v in expect:
            assert ln == expect[v], f"LED {v:#06x} shown {ln} clocks at {s}, expected {expect[v]}"
    return rs


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.last_c = 0
        self.txv = 1
        self.busy_until = 0
        self.wipe()

    def wipe(self):
        self.trace = []
        self.events = []
        self.cyc = 0
        self.txq = deque()
        self.rxb = []
        self.rx_t0 = None
        self.rx_bits = []
        self.cmp_start = 0
        self.cmp_set = False
        self.busy_until = 0
        self.ent0 = list(ENT)

    async def start(self):
        try:
            clk = Clock(self.dut.CLK100MHZ, 10, unit="ns")
        except TypeError:
            clk = Clock(self.dut.CLK100MHZ, 10, units="ns")
        cocotb.start_soon(clk.start())
        self.dut.BTNC.value = 0
        self.dut.UART_TXD_IN.value = 1
        self.dut.CPU_RESETN.value = 1

    async def tick(self, n=1):
        for _ in range(n):
            await FallingEdge(self.dut.CLK100MHZ)
            c = self.cyc
            self.trace.append(_val(self.dut.LED))
            rx = _val(self.dut.UART_RXD_OUT, 1)
            if self.rx_t0 is None:
                if rx == 0:
                    self.rx_t0 = c
                    self.rx_bits = []
            else:
                dt = c - self.rx_t0 - CPB // 2
                if dt >= 0 and dt % CPB == 0:
                    self.rx_bits.append(rx)
                    if len(self.rx_bits) == 10:
                        b = self.rx_bits
                        byte = sum(x << i for i, x in enumerate(b[1:9]))
                        self.rxb.append(byte if (b[0] == 0 and b[9] == 1) else -1)
                        self.rx_t0 = None
            nv = self.txq.popleft() if self.txq else 1
            if nv != self.txv:
                self.txv = nv
                self.dut.UART_TXD_IN.value = nv
            self.cyc += 1

    def set_btn(self, v):
        self.dut.BTNC.value = v
        self.events.append(("btn", self.cyc, v))

    async def press(self, hold):
        self.set_btn(1)
        await self.tick(hold)
        self.set_btn(0)

    async def reset_seq(self, low=6, settle=16):
        self.dut.CPU_RESETN.value = 0
        r = self.cyc
        self.events.append(("rst", r, 0))
        await self.tick(low)
        self.dut.CPU_RESETN.value = 1
        self.events.append(("rst", self.cyc, 1))
        await self.tick(settle)
        if not self.cmp_set:
            self.cmp_start = self.cyc
            self.cmp_set = True
        return r

    # ---- shell link -------------------------------------------------------------------------------------------
    async def xfer(self, cmd, addr, data=0, wait=True):
        if self.busy_until > self.cyc:
            await self.tick(self.busy_until - self.cyc)
        body = bytes([cmd, addr]) + data.to_bytes(4, "little")
        chk = 0
        for b in body:
            chk ^= b
        req = bytes([0xA5]) + body + bytes([chk])
        self.rxb = []
        for b in req:
            bits = [0] + [(b >> i) & 1 for i in range(8)] + [1]
            for x in bits:
                self.txq.extend([x] * CPB)
        while self.txq:
            await self.tick()
        c_end = self.cyc
        if not wait:
            self.busy_until = c_end + 700    # the response is still on the line; the next request waits for it
            return 0, 0, c_end
        for _ in range(CPB * 10 * 12):
            if len(self.rxb) >= 7:
                break
            await self.tick()
        assert len(self.rxb) >= 7, f"no response to cmd {cmd} addr {addr:#x}"
        r = self.rxb[:7]
        assert r[0] == 0x5A and all(0 <= x < 256 for x in r), f"bad response {r}"
        x = 0
        for b in r[1:6]:
            x ^= b
        assert x == r[6], f"response checksum {r}"
        await self.tick(3 * CPB)
        return r[1], int.from_bytes(bytes(r[2:6]), "little"), c_end

    async def write(self, off, val, wait=True):
        st, _, c = await self.xfer(2, 0x80 + off, val, wait)
        assert st == 0, f"write {off:#x} status {st}"
        self.events.append(("w", c, off, val))
        if 0x10 <= off <= 0x1F:
            ENT[off - 0x10] = val & 0xFFFFFF
        self.last_c = c
        return c

    async def read(self, off):
        st, data, c = await self.xfer(1, 0x80 + off)
        assert st == 0, f"read {off:#x} status {st}"
        self.events.append(("r", c, off, data))
        self.last_c = c
        return data

    async def read_abs(self, addr):
        st, data, c = await self.xfer(1, addr)
        assert st == 0
        return data

    async def load(self, entries):
        for i, (p, d) in entries.items():
            await self.write(0x10 + i, ent(p, d))

    # ---- model replay -----------------------------------------------------------------------------------------
    def replay(self, Lw, tol):
        m = Model(**MP)
        for i, v in enumerate(self.ent0):
            m.write_reg(0x10 + i, v)
        N = len(self.trace)
        wr = defaultdict(list)
        rd = defaultdict(list)
        inp = defaultdict(dict)
        reads = []
        for e in self.events:
            k = e[0]
            if k == "w":
                wr[max(0, e[1] + Lw)].append((e[2], e[3]))
            elif k == "r":
                rec = {"off": e[2], "data": e[3], "vals": set()}
                reads.append(rec)
                for w in range(e[1] + Lw - 3, e[1] + Lw + 4):
                    if w >= 0:
                        rd[w].append(rec)
            elif k == "btn":
                inp[e[1]]["BTNC"] = e[2]
            elif k == "rst":
                inp[e[1]]["CPU_RESETN"] = e[2]
        mled = [0] * N
        for n in range(N):
            if n in wr:
                for off, val in wr[n]:
                    m.write_reg(off, val)
            if n in rd:
                for rec in rd[n]:
                    rec["vals"].add(m.read_reg(rec["off"]))
            mled[n] = m.step(inp.get(n))["LED"]
        errs = []
        for rec in reads:
            if rec["data"] not in rec["vals"]:
                errs.append(f"read {rec['off']:#x} = {rec['data']:#x}, model {sorted(hex(x) for x in rec['vals'])}")
        lo = self.cmp_start
        hi = N - tol - 2
        if hi > lo + 2:
            dt = transitions(self.trace, lo, hi)
            mt = transitions(mled, lo, hi)
            if dt[0][1] != mt[0][1]:
                errs.append(f"LED at start {dt[0][1]:#x}, model {mt[0][1]:#x}")
            dt, mt = dt[1:], mt[1:]
            if len(dt) != len(mt):
                errs.append(f"{len(dt)} LED transitions, model {len(mt)}; first dut {dt[:4]} model {mt[:4]}")
            for a, b in zip(dt, mt):
                if a[1] != b[1] or abs(a[0] - b[0]) > tol:
                    errs.append(f"LED transition dut {a[0]}:{a[1]:#x}, model {b[0]}:{b[1]:#x} (tol {tol})")
                    break
        return errs

    def verify(self, tol=0):
        Lw = CAL["Lw"] if CAL["Lw"] is not None else 0
        errs = self.replay(Lw, tol)
        assert not errs, "model mismatch (Lw=%d): " % Lw + " | ".join(errs[:6])

    async def calibrate(self):
        await self.write(0x10, ent(0x00A5, 2))
        await self.write(0x11, ent(0x005A, 3))
        await self.write(0x12, ent(0x0F0F, 1))
        await self.write(1, 3)
        await self.write(0, 1, wait=False)
        await self.tick(150)
        await self.write(0, 0)
        await self.tick(30)
        found = None
        last = None
        for Lw in range(-CPB - 8, 80):
            e = self.replay(Lw, 0)
            if not e:
                found = Lw
                break
            last = e
        assert found is not None, f"calibration: no write latency makes the LED trace match the model: {last}"
        CAL["Lw"] = found

    async def setup(self, cal=True):
        await self.start()
        await self.reset_seq()
        if cal and CAL["Lw"] is None:
            await self.calibrate()
            self.wipe()
            await self.reset_seq()


# ====================================================================================================================
# req: REQ-36, REQ-14, REQ-30, REQ-15, REQ-29, REQ-19, REQ-01
@cocotb.test()
async def test_powerup_defaults(dut):
    RAN.append(1)
    env = Env(dut)
    await env.setup(cal=False)
    assert await env.read(0) == 0          # CTRL
    assert await env.read(1) == 4          # LENGTH resets to 4
    assert await env.read(2) == 0          # INDEX
    assert await env.read(3) == 0          # STATUS
    assert await env.read(4) == 0          # LOOPS
    for i in range(16):
        v = await env.read(0x10 + i)
        assert v == ENT[i], f"entry {i} reads {v:#x}, expected {ENT[i]:#x} (0 at power-up)"
    for off in (0x05, 0x0F, 0x20, 0x7F):
        assert await env.read(off) == 0
    assert all(v == 0 for v in env.trace[env.cmp_start:]), "LED not 0 after reset"
    env.verify(0)


# req: REQ-25
@cocotb.test()
async def test_design_id(dut):
    env = Env(dut)
    await env.setup(cal=False)
    v = await env.read_abs(0x00)
    assert v == 0x50534551, f"DESIGN_ID {v:#x}, expected 'PSEQ'"


# req: REQ-26, REQ-34
@cocotb.test()
async def test_top_interface(dut):
    # the build applied the five parameter overrides of the pytest entry; the top handle carries the spec's name
    try:
        assert dut._name == "t1_pattern_sequencer_top"
    except AttributeError:
        pass
    assert len(dut.LED) == 16
    assert hasattr(dut, "BTNC") and hasattr(dut, "UART_TXD_IN") and hasattr(dut, "UART_RXD_OUT")
    assert hasattr(dut, "CPU_RESETN")


# req: REQ-01, REQ-02, REQ-04, REQ-05, REQ-17, REQ-21, REQ-22, REQ-23
@cocotb.test()
async def test_playback_loop(dut):
    env = Env(dut)
    await env.setup()
    pats = [0x0001, 0x0002, 0x0004, 0x0008]
    durs = [1, 2, 3, 5]
    await env.load({i: (pats[i], durs[i]) for i in range(4)})
    c0 = await env.write(0, 1)
    await env.tick(150)
    idx = await env.read(2)
    loops = await env.read(4)
    assert 0 <= idx <= 3
    assert 30 < loops < 150, f"LOOPS {loops}"
    st = await env.read(3)
    assert st == 1, f"STATUS {st}"
    c1 = await env.write(0, 0)
    check_inner(env, c0 - 5, c1 - 30, {pats[i]: durs[i] * T for i in range(4)})
    rs = runs(env.trace, c0 + 20, c1 - 30)
    seq = [v for _, v, _ in rs]
    assert all(seq[i + 1] == pats[(pats.index(seq[i]) + 1) % 4] for i in range(len(seq) - 1)), seq
    env.verify(0)


# req: REQ-03, REQ-02
@cocotb.test()
async def test_dur_zero_and_limits(dut):
    env = Env(dut)
    await env.setup()
    await env.load({0: (0x0100, 0), 1: (0x0200, 255), 2: (0x0400, 1)})
    await env.write(1, 3)
    c0 = await env.write(0, 1)
    await env.tick(3300)
    check_inner(env, c0 - 5, env.cyc, {0x0100: 256 * T, 0x0200: 255 * T, 0x0400: 1 * T})
    rs = runs(env.trace, c0 - 5, env.cyc)
    assert any(v == 0x0100 and ln == 256 * T for _, v, ln in rs[1:-1]), "DUR=0 entry not shown 256 ticks"
    await env.write(0, 0)
    env.verify(0)


# req: REQ-06, REQ-07, REQ-28, REQ-33, REQ-22, REQ-04, REQ-23
@cocotb.test()
async def test_oneshot_done(dut):
    env = Env(dut)
    await env.setup()
    await env.load({0: (0x1111, 2), 1: (0x2222, 1), 2: (0x4444, 3)})
    await env.write(1, 3)
    c0 = await env.write(0, 3)
    await env.tick(120)
    rs = runs(env.trace, c0 - 5, env.cyc)
    assert [v for _, v, _ in rs] == [0, 0x1111, 0x2222, 0x4444], [(hex(v), ln) for _, v, ln in rs]
    # the first run is cut/shifted by the write latency (+-1 clock); the exact edge is compared by env.verify(1)
    assert abs(rs[1][2] - 2 * T) <= 1 and abs(rs[2][2] - 1 * T) <= 1, [(hex(v), ln) for _, v, ln in rs]
    assert await env.read(3) == 4
    assert await env.read(2) == 2
    assert await env.read(4) == 1
    assert await env.read(0) == 2
    assert env.trace[-1] == 0x4444 and all(v == 0x4444 for v in env.trace[-3000:]), "LED does not hold last pattern"
    # restart from DONE with two 768-clock entries first: the next access lands ~1240 clocks after the start
    await env.write(0x10, ent(0x1111, 0))
    await env.write(0x11, ent(0x2222, 0))
    await env.write(0, 3)
    st = await env.read(3)
    assert st == 1, f"STATUS after restart {st}"
    await env.tick(400)
    assert await env.read(3) == 4
    assert await env.read(4) == 1
    await env.write(0, 3)
    lp = await env.read(4)
    assert lp == 0, f"LOOPS after restart {lp}"
    env.verify(1)


# req: REQ-04, REQ-22, REQ-23, REQ-29
@cocotb.test()
async def test_restart_and_stop(dut):
    env = Env(dut)
    await env.setup()
    await env.load({0: (0x0010, 20), 1: (0x0020, 20), 2: (0x0040, 20), 3: (0x0080, 20)})
    await env.write(0, 1)
    await env.tick(3000)
    l1 = await env.read(4)
    assert 10 <= l1 <= 25, l1
    await env.write(0, 1)                   # start while running: back to entry 0, LOOPS cleared
    l2 = await env.read(4)                  # ~1240 clocks after the restart = 5 passes of 240
    assert 4 <= l2 <= 6 and l2 < l1, f"LOOPS after restart {l2} (before {l1})"
    c = await env.write(0, 0)
    await env.tick(250)
    assert all(v == 0 for v in env.trace[c + 30:]), "LED not 0 after stop"
    assert await env.read(3) == 0
    await env.load({0: (0x00F0, 1), 1: (0x0F00, 200)})
    await env.write(1, 2)
    await env.write(0, 1)                   # pass = 3 + 600 clocks
    await env.tick(270)                     # the stop's window write is ~1510 clocks after the start: pass 2, entry 1
    c = await env.write(0, 0)
    assert await env.read(2) == 1, "INDEX not kept at stop"
    assert await env.read(4) == 2, "LOOPS not kept at stop"
    assert await env.read(3) == 0
    assert all(v == 0 for v in env.trace[c + 30:]), "LED not 0 after stop"
    await env.write(0, 1)
    await env.tick(870)                     # stop ~2110 clocks after the start: pass 3, entry 1
    c = await env.write(0, 0)
    assert await env.read(4) == 3, "LOOPS not kept at stop"
    assert await env.read(2) == 1
    assert all(v == 0 for v in env.trace[c + 30:])
    env.verify(0)


# req: REQ-18, REQ-05, REQ-01
@cocotb.test()
async def test_length_rules(dut):
    env = Env(dut)
    await env.setup()
    assert await env.read(1) == 4
    for w, exp in [(0, 4), (17, 4), (31, 4), (20, 4), (16, 16), (18, 16), (0, 16), (1, 1), (17, 1), (5, 5)]:
        await env.write(1, w)
        r = await env.read(1)
        assert r == exp, f"LENGTH after write {w} reads {r}, expected {exp}"
    await env.load({i: (0x1000 + i, 1) for i in range(16)})
    await env.write(1, 16)
    for w in (17, 0, 31):
        await env.write(1, w)
    assert await env.read(1) == 16
    c0 = await env.write(0, 1)
    await env.tick(160)
    c1 = await env.write(0, 0)
    rs = check_inner(env, c0 - 5, c1 - 30, {0x1000 + i: T for i in range(16)})
    seq = [v for _, v, _ in rs]
    assert 0x100F in seq and 0x1010 not in seq
    assert all(seq[i + 1] == 0x1000 + ((seq[i] - 0x1000 + 1) % 16) for i in range(len(seq) - 1)), seq
    await env.write(1, 1)
    await env.write(0, 1)
    await env.tick(100)
    lp = await env.read(4)
    assert lp > 100, lp
    await env.write(0, 0)
    env.verify(0)


# req: REQ-01, REQ-17, REQ-19, REQ-31, REQ-37, REQ-38, REQ-20, REQ-21, REQ-22, REQ-23
@cocotb.test()
async def test_register_map(dut):
    env = Env(dut)
    await env.setup()
    for i in range(16):
        v = ((0xA0 + i) << 24) | (((0x30 + 7 * i) & 0xFF) << 16) | ((0x1357 * (i + 1)) & 0xFFFF)
        await env.write(0x10 + i, v)
    for i in range(16):
        r = await env.read(0x10 + i)
        assert r == ENT[i] & 0xFFFFFF, f"entry {i}: {r:#x} vs {ENT[i]:#x}"
    await env.write(0, 2)
    assert await env.read(0) == 2
    assert await env.read(3) == 0
    await env.write(0, 0)
    assert await env.read(0) == 0
    await env.load({0: (0x0111, 1), 1: (0x0222, 1), 2: (0x0444, 1)})
    await env.write(1, 3)
    await env.write(0, 3)
    await env.tick(60)
    assert (await env.read(3), await env.read(2), await env.read(4), await env.read(0)) == (4, 2, 1, 2)
    for off in (2, 3, 4):
        await env.write(off, 0xFFFFFFFF)
    for off in (2, 3, 4):
        await env.write(off, 0)
    assert (await env.read(3), await env.read(2), await env.read(4), await env.read(0)) == (4, 2, 1, 2)
    un_w = [0x05, 0x08, 0x0F, 0x20, 0x30, 0x31, 0x50, 0x70, 0x7F]
    for off in un_w:
        await env.write(off, 0x00AA5500 | off)
    for off in [0x05, 0x06, 0x08, 0x0A, 0x0F, 0x20, 0x21, 0x30, 0x31, 0x40, 0x50, 0x60, 0x70, 0x7F]:
        r = await env.read(off)
        assert r == 0, f"offset {off:#x} reads {r:#x}"
    for i in (0, 1):
        assert await env.read(0x10 + i) == ENT[i] & 0xFFFFFF
    assert await env.read(1) == 3
    assert await env.read(0) == 2
    assert await env.read(3) == 4
    env.verify(0)


# req: REQ-13
@cocotb.test()
async def test_pattern_write_live(dut):
    env = Env(dut)
    await env.setup()
    await env.load({0: (0x0A01, 0), 1: (0x0A02, 0)})
    await env.write(1, 2)
    c0 = await env.write(0, 1)
    c2 = await env.write(0x11, ent(0x0BEE, 0))     # entry 1 is the one playing now (768..1536 clocks)
    first = next(i for i in range(c0 - 5, len(env.trace)) if env.trace[i] != 0)
    d_start = first - c0
    assert env.trace[c2 - 40] == 0x0A02
    chg = next(i for i in range(c2 - 40, len(env.trace)) if env.trace[i] != 0x0A02)
    assert env.trace[chg] == 0x0BEE
    d_pat = chg - c2
    assert abs(d_pat - d_start) <= 1, f"pattern write shows after {d_pat}, a run start after {d_start}"
    c3 = await env.write(0x10, ent(0x0C0C, 0))     # entry 0 is not playing: LED unchanged
    assert all(v == 0x0BEE for v in env.trace[c3 - 20:c3 + 80]), "write to another entry changed LED"
    await env.tick(100)
    await env.write(0, 0)
    env.verify(2)


async def _pause_variant(env, A, h1, g, h2, read_mid):
    await env.write(0, 0)
    await env.tick(20)
    c0 = await env.write(0, 1, wait=False)
    await env.tick(A)
    env.set_btn(1)
    a = env.cyc
    await env.tick(h1)
    env.set_btn(0)
    if read_mid:
        st = await env.read(3)
        assert st == 3, f"STATUS while paused {st}"
    await env.tick(g)
    env.set_btn(1)
    b = env.cyc
    await env.tick(h2)
    env.set_btn(0)
    await env.tick(400)
    assert all(v == 0x0AAA for v in env.trace[a + D + 12:b + 2]), "LED changed while paused"
    idx = next(i for i in range(c0 - 5, len(env.trace)) if env.trace[i] == 0x0555)
    return idx - c0, b - a


# req: REQ-09, REQ-11, REQ-35, REQ-12, REQ-32, REQ-08
@cocotb.test()
async def test_pause_resume(dut):
    env = Env(dut)
    await env.setup()
    await env.load({0: (0x0AAA, 60), 1: (0x0555, 60)})
    await env.write(1, 2)
    await env.write(0, 0)
    await env.tick(20)
    c0 = await env.write(0, 1, wait=False)
    await env.tick(400)
    t_ref = next(i for i in range(c0 - 5, len(env.trace)) if env.trace[i] == 0x0555) - c0
    for (A, h1, g, h2, rm) in [(10, 60, 0, 60, True), (11, 61, 300, 60, False),
                               (12, 62, 301, 70, False), (13, 63, 302, 60, False)]:
        t, gap = await _pause_variant(env, A, h1, g, h2, rm)
        assert t - t_ref == gap, f"pause added {t - t_ref} clocks, presses were {gap} apart (A={A})"
    assert await env.read(3) == 1
    await env.write(0, 0)
    env.verify(4)


# req: REQ-08, REQ-09, REQ-32
@cocotb.test()
async def test_debounce(dut):
    env = Env(dut)
    await env.setup()
    await env.load({0: (0x0AAA, 0), 1: (0x0555, 0)})
    await env.write(1, 2)
    await env.write(0, 1)
    await env.tick(50)
    await env.press(D - 8)                  # shorter than the debounce time: ignored
    await env.tick(30)
    assert await env.read(3) == 1
    for _ in range(6):                       # contact bounce
        await env.press(10)
        await env.tick(10)
    assert await env.read(3) == 1
    await env.press(D + 10)
    await env.tick(20)
    assert await env.read(3) == 3
    await env.press(50)                      # resume; a release shorter than the debounce time is no new press
    await env.tick(10)
    await env.press(50)
    await env.tick(20)
    assert await env.read(3) == 1
    await env.press(3)
    await env.tick(60)
    assert await env.read(3) == 1
    await env.write(0, 0)
    env.verify(4)


# req: REQ-10, REQ-09
@cocotb.test()
async def test_button_stopped_or_done(dut):
    env = Env(dut)
    await env.setup()
    await env.press(D + 20)
    await env.tick(30)
    assert await env.read(3) == 0
    await env.press(D + 20)
    await env.tick(30)
    assert await env.read(3) == 0
    await env.load({0: (0x00C3, 3)})
    await env.write(1, 1)
    await env.write(0, 1)
    assert await env.read(3) == 1, "stopped press left PAUSED set"
    await env.write(0, 0)
    await env.write(0, 3)
    await env.tick(60)
    await env.press(D + 20)
    await env.tick(30)
    assert await env.read(3) == 4
    assert env.trace[-1] == 0x00C3
    env.verify(4)


# req: REQ-14, REQ-30, REQ-15, REQ-16, REQ-29, REQ-21, REQ-32, REQ-33, REQ-22, REQ-23
@cocotb.test()
async def test_reset_behaviour(dut):
    env = Env(dut)
    await env.setup()
    await env.load({0: (0x1234, 5), 1: (0x4321, 5)})
    await env.write(1, 2)
    await env.write(0, 1)
    await env.tick(500)
    await env.press(D + 10)
    await env.tick(30)
    assert await env.read(3) == 3
    r = await env.reset_seq(low=6)
    assert all(v == 0 for v in env.trace[r + 3:r + 6]), "LED not 0 while reset is low"
    assert await env.read(0) == 0
    assert await env.read(1) == 4
    assert await env.read(2) == 0
    assert await env.read(3) == 0
    assert await env.read(4) == 0
    assert await env.read(0x10) == ent(0x1234, 5)
    assert await env.read(0x11) == ent(0x4321, 5)
    assert all(v == 0 for v in env.trace[r + 3:]), "LED not 0 after reset"
    await env.write(1, 2)
    await env.write(0, 3)
    await env.tick(100)
    assert await env.read(3) == 4
    assert env.trace[-1] == 0x4321
    r = await env.reset_seq(low=5)
    assert all(v == 0 for v in env.trace[r + 3:r + 5])
    assert await env.read(3) == 0
    assert await env.read(0) == 0
    assert await env.read(1) == 4
    assert await env.read(2) == 0
    assert await env.read(4) == 0
    assert all(v == 0 for v in env.trace[r + 3:])
    for i in range(16):
        assert await env.read(0x10 + i) == ENT[i]
    env.verify(4)


# req: REQ-02, REQ-05, REQ-06, REQ-07, REQ-13, REQ-17, REQ-22, REQ-23, REQ-09, REQ-18
@cocotb.test()
async def test_random_traffic(dut):
    rng = random.Random(getattr(cocotb, "RANDOM_SEED", 1) or 1)
    env = Env(dut)
    await env.setup()
    for rnd in range(4):
        await env.reset_seq()
        L = rng.randint(2, 5)
        for i in range(L):
            await env.write(0x10 + i, ent(rng.getrandbits(16), rng.choice([1, 1, 2, 2, 3, 4, 6, 9, 0])))
        if rng.random() < 0.5:
            await env.write(1, rng.choice([0, 17, 31, 20]))
        await env.write(1, L)
        oneshot = rng.random() < 0.4
        await env.write(0, 1 | (oneshot << 1))
        paused = False
        for _ in range(rng.randint(2, 5)):
            act = rng.choice(["wait", "read", "read", "press", "restart", "pat"])
            if act == "wait":
                await env.tick(rng.randint(20, 400))
            elif act == "read":
                off = rng.choice([0, 1, 2, 3, 4, 0x10 + rng.randrange(16), 0x05, 0x25, 0x7F])
                await env.read(off)
            elif act == "press" and not oneshot:
                await env.press(rng.randint(D + 8, D + 30))
                paused = not paused
                await env.tick(rng.randint(5, 50))
            elif act == "restart" and not paused:
                await env.write(0, 1 | (oneshot << 1))
            elif act == "pat" and not oneshot:
                i = rng.randrange(L)
                await env.write(0x10 + i, (ENT[i] & 0xFF0000) | rng.getrandbits(16))
        if paused:
            await env.press(D + 10)
            await env.tick(20)
        if not oneshot:
            await env.write(0, 0)
        await env.tick(rng.randint(10, 50))
    env.verify(4)


# req: REQ-24, REQ-23
@cocotb.test()
async def test_loops_wrap(dut):
    env = Env(dut)
    await env.setup()
    await env.load({0: (0x00FF, 1)})
    await env.write(1, 1)
    c0 = await env.write(0, 1)
    vals = []
    while env.cyc < c0 + 65536 * T + 3500:
        vals.append(await env.read(4))
    wraps = [i for i in range(len(vals) - 1) if vals[i + 1] < vals[i]]
    assert len(wraps) == 1, f"LOOPS reads {vals[:3]}...{vals[-5:]}"
    assert vals[wraps[0]] > 60000 and vals[wraps[0] + 1] < 3000, (vals[wraps[0]], vals[wraps[0] + 1])
    env.verify(0)
