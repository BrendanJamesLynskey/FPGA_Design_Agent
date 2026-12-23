"""cocotb bench for the pattern sequencer: RTL against model.py.

Method: every register access goes through the shell's UART (the only way in), while BTNC and
CPU_RESETN are driven directly.  Per test the bench records, for every clock edge, LED / BTNC /
CPU_RESETN and the register accesses it made (with the estimated clock of acceptance).  At the end the
reference model is replayed over that record and compared:
  * LED transitions: same values, times within a tolerance (1 clock for steady playback);
  * every register read: the RTL value must be one the model held somewhere inside the read window.
The START write is aligned on the first clock the LED shows entry 0 (the latency is a spec item).

Readings chosen (spec ambiguities): LED holds the last pattern after DONE (model); a CTRL write with RUN=1 while
paused only updates ONESHOT and leaves the pause; ENTRY bits [31:24] read 0.
"""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model as model_mod  # noqa: E402

# keep in step with parameters= in test_t1_pattern_sequencer_r1_rtl.py
CPB = 8
TICK = 100
DEB = 40
TIMEOUT = 100000
PARAMS = dict(CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=TIMEOUT, BUILD_STAMP=0,
              DEBOUNCE_CYCLES=DEB, TICK_CYCLES=TICK)

MODEL = model_mod.Model(**PARAMS)   # persists over the tests: entries survive reset, like the RTL
WRITTEN = False                     # has any test written an entry yet (power-up zero check)
SLACK = 12                          # read-window slack, clocks
LOOSE = 24                          # LED transition tolerance after a mid-run write, clocks
START = 6                           # first trace index compared


def make_clock(sig):
    try:
        return Clock(sig, 10, unit="ns")
    except TypeError:
        return Clock(sig, 10, units="ns")


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.led = []
        self.btn = []
        self.rstn = []
        self.actions = {}
        self.reads = []
        self.forced = set()
        self.loose_from = None
        self.tref = 0
        self.rng = random.Random(getattr(cocotb, "RANDOM_SEED", 1))

    # ---------------------------------------------------------------- basics
    @staticmethod
    def _int(h):
        try:
            return int(h.value)
        except (ValueError, TypeError):
            return -1

    async def _monitor(self):
        d = self.dut
        while True:
            await RisingEdge(d.CLK100MHZ)
            await ReadOnly()
            self.led.append(self._int(d.LED))
            self.btn.append(self._int(d.BTNC) & 1)
            self.rstn.append(self._int(d.CPU_RESETN) & 1)

    async def cycles(self, n):
        if n > 0:
            await ClockCycles(self.dut.CLK100MHZ, int(n), rising=False)

    async def wait_until(self, idx):
        await self.cycles(idx - len(self.led))

    def set_btn(self, v):
        self.dut.BTNC.value = v

    async def begin(self):
        d = self.dut
        d.CPU_RESETN.value = 0
        d.BTNC.value = 0
        d.UART_TXD_IN.value = 1
        cocotb.start_soon(make_clock(d.CLK100MHZ).start())
        cocotb.start_soon(self._monitor())
        await FallingEdge(d.CLK100MHZ)
        await self.cycles(4)
        d.CPU_RESETN.value = 1
        await self.cycles(10)

    async def do_reset(self, hold=3):
        d = self.dut
        await FallingEdge(d.CLK100MHZ)
        r0 = len(self.led)
        d.CPU_RESETN.value = 0
        await Timer(1, "ns")
        led_now = self._int(d.LED)
        await self.cycles(hold)
        d.CPU_RESETN.value = 1
        await self.cycles(12)
        return r0, led_now

    def loose(self):
        if self.loose_from is None:
            self.loose_from = len(self.led)

    # ---------------------------------------------------------------- UART
    async def send_byte(self, b, last=False):
        d = self.dut
        bits = [0] + [(b >> i) & 1 for i in range(8)] + [1]
        for i, bit in enumerate(bits):
            d.UART_TXD_IN.value = bit
            if last and i == 9:
                await self.cycles(CPB // 2)
            else:
                await self.cycles(CPB)

    async def recv_byte(self, first=False):
        d = self.dut
        limit = 30000 if first else CPB * 40
        n = 0
        while self._int(d.UART_RXD_OUT) != 0:
            await FallingEdge(d.CLK100MHZ)
            n += 1
            assert n < limit, "UART response timeout"
        st = len(self.led) - 1
        await self.cycles(CPB // 2)
        assert self._int(d.UART_RXD_OUT) == 0, "start bit not low at its middle"
        b = 0
        for i in range(8):
            await self.cycles(CPB)
            b |= (self._int(d.UART_RXD_OUT) & 1) << i
        await self.cycles(CPB)
        assert self._int(d.UART_RXD_OUT) == 1, "stop bit not high"
        return b, st

    async def txn(self, cmd, addr, data=0):
        body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
        chk = 0
        for b in body:
            chk ^= b
        frame = bytes([0xA5]) + body + bytes([chk])
        req_start = len(self.led)
        for i, b in enumerate(frame):
            await self.send_byte(b, last=(i == len(frame) - 1))
        req_end = len(self.led)
        resp = []
        resp_start = None
        for i in range(7):
            b, st = await self.recv_byte(first=(i == 0))
            if i == 0:
                resp_start = st
            resp.append(b)
        await self.cycles(CPB * 2)
        c = 0
        for b in resp[1:6]:
            c ^= b
        assert resp[0] == 0x5A and resp[6] == c, f"bad response frame {resp}"
        return dict(status=resp[1], data=int.from_bytes(bytes(resp[2:6]), "little"), frame=resp,
                    req_start=req_start, req_end=req_end, resp_start=resp_start)

    async def shell_rd(self, addr):
        return await self.txn(1, addr)

    async def wr(self, off, val):
        global WRITTEN
        r = await self.txn(2, 0x80 + off, val)
        assert r["status"] == 0, f"window write {off:#x} status {r['status']}"
        idx = max(r["resp_start"] - 3, 0)
        self.actions.setdefault(idx, []).append((off, val & 0xFFFFFFFF))
        if 16 <= off <= 31:
            WRITTEN = True
        return r

    async def rd(self, off):
        r = await self.txn(1, 0x80 + off)
        assert r["status"] == 0, f"window read {off:#x} status {r['status']}"
        lo = r["req_end"] - CPB - 4 - SLACK
        hi = r["resp_start"] + 2 + SLACK
        self.reads.append((off, r["data"], lo, hi))
        return r["data"]

    async def start(self, ctrl, pat0):
        """CTRL write with RUN=1 from idle; the model's write is aligned on the LED showing entry 0."""
        assert pat0 != 0
        prev = self.led[-1] if self.led else 0
        r = await self.txn(2, 0x80, ctrl)
        assert r["status"] == 0
        t0 = max(r["resp_start"] - 3, 0)
        if prev != pat0:
            for k in range(r["req_start"], len(self.led)):
                if self.led[k] == pat0:
                    t0 = k
                    break
            else:
                raise AssertionError("LED never showed entry 0 after START")
            assert t0 <= r["resp_start"] + 6, "entry 0 not on LED soon after the START write"
        self.actions.setdefault(t0, []).append((0, ctrl))
        self.tref = t0
        return t0, r

    # ---------------------------------------------------------------- button
    async def press(self, hold=DEB + 16, rel=DEB + 16):
        self.set_btn(1)
        await self.cycles(hold)
        self.set_btn(0)
        await self.cycles(rel)

    async def press_safe(self, target=50):
        """Press so that the debounced edge lands mid-tick (away from a tick boundary). Returns press clock."""
        now = len(self.led)
        cur = (now + DEB - self.tref) % TICK
        w = (target - cur) % TICK
        await self.cycles(w)
        t = len(self.led)
        await self.press()
        return t

    # ---------------------------------------------------------------- analysis
    def segments(self, lo=0, hi=None):
        hi = len(self.led) if hi is None else hi
        segs = []
        for k in range(lo, hi):
            v = self.led[k]
            if segs and segs[-1][0] == v:
                segs[-1][2] += 1
            else:
                segs.append([v, k, 1])
        return segs

    def check(self, tol=1):
        m = MODEL
        n = len(self.led)
        assert n > START + 2
        active = {}
        for ri, (off, val, lo, hi) in enumerate(self.reads):
            for k in range(max(lo, 0), min(hi, n - 1) + 1):
                active.setdefault(k, []).append(ri)
        seen = [set() for _ in self.reads]
        led_m = []
        for k in range(n):
            for (off, val) in self.actions.get(k, ()):
                m.write_reg(off, val)
            rin = 0 if k in self.forced else self.rstn[k]
            out = m.step({"BTNC": self.btn[k], "CPU_RESETN": rin})
            led_m.append(out["LED"])
            for ri in active.get(k, ()):
                seen[ri].add(m.read_reg(self.reads[ri][0]))
        errs = []
        for ri, (off, val, lo, hi) in enumerate(self.reads):
            if val not in seen[ri]:
                errs.append(f"read of offset {off:#x} returned {val:#x}; model held {sorted(seen[ri])} "
                            f"in clocks {lo}..{hi}")
        assert -1 not in self.led[3:], "LED is X/Z after reset"

        def trans(seq):
            out = []
            prev = seq[START]
            for k in range(START + 1, n):
                if seq[k] != prev:
                    out.append((k, seq[k]))
                    prev = seq[k]
            return out

        tm, tr = trans(led_m), trans(self.led)
        if led_m[START] != self.led[START]:
            errs.append(f"LED at clock {START}: rtl {self.led[START]:#x} model {led_m[START]:#x}")
        if len(tm) != len(tr):
            errs.append(f"LED transitions: model {len(tm)} rtl {len(tr)}; "
                        f"model {[(a, hex(b)) for a, b in tm[:14]]} rtl {[(a, hex(b)) for a, b in tr[:14]]}")
        else:
            for (km, vm), (kr, vr) in zip(tm, tr):
                t = tol
                if self.loose_from is not None and km >= self.loose_from - 2:
                    t = max(tol, LOOSE)
                if vm != vr or abs(km - kr) > t:
                    errs.append(f"LED transition model (clk {km}, {vm:#x}) rtl (clk {kr}, {vr:#x}) tol {t}")
                    break
        assert not errs, "; ".join(errs[:6])


async def set_entries(env, ents):
    for i, (p, d) in enumerate(ents):
        await env.wr(0x10 + i, p | (d << 16))


# ===================================================================== tests
# req: REQ-01, REQ-02, REQ-22, REQ-23, REQ-24, REQ-21, REQ-27, REQ-28, REQ-29, REQ-32
@cocotb.test()
async def test_powerup_and_id(dut):
    env = Env(dut)
    await env.begin()
    r = await env.shell_rd(0x00)   # design ID "PSEQ", MSB first
    assert r["data"] == 0x50534551, hex(r["data"])
    assert r["frame"][:6] == [0x5A, 0x00, 0x51, 0x45, 0x53, 0x50]
    assert (await env.rd(0)) == 0
    assert (await env.rd(1)) == 4
    assert (await env.rd(2)) == 0
    assert (await env.rd(3)) == 0
    assert (await env.rd(4)) == 0
    for i in range(16):
        v = await env.rd(0x10 + i)
        if not WRITTEN:
            assert v == 0, f"entry {i} does not power up 0: {v:#x}"
    assert set(env.led[START:]) == {0}
    env.check()


# req: REQ-01, REQ-02, REQ-25
@cocotb.test()
async def test_entry_rw(dut):
    env = Env(dut)
    await env.begin()
    vec = [(0xFFFF, 0), (0x0000, 1), (0x8001, 255), (0x5555, 128), (0xAAAA, 2), (0x0001, 3), (0x8000, 4),
           (0x00FF, 5), (0xFF00, 6), (0x1234, 7), (0xBEEF, 0x7F), (0x0F0F, 0x80), (0xF0F0, 9), (0x3C3C, 10),
           (0xC3C3, 11), (0x7FFF, 12)]
    for i, (p, d) in enumerate(vec):
        top = (0xA5 if i % 2 else 0) << 24      # bits [31:24] are not stored
        await env.wr(0x10 + i, p | (d << 16) | top)
    for i in range(16):
        assert (await env.rd(0x10 + i)) == vec[i][0] | (vec[i][1] << 16), f"entry {i}"
    await env.wr(0x15, 0x1111 | (0x22 << 16))   # one entry changes, no other does
    vec[5] = (0x1111, 0x22)
    for i in (15, 4, 5, 6, 0):
        assert (await env.rd(0x10 + i)) == vec[i][0] | (vec[i][1] << 16), f"entry {i} after rewrite"
    env.check()


# req: REQ-05, REQ-06, REQ-26
@cocotb.test()
async def test_length_reg(dut):
    env = Env(dut)
    await env.begin()
    for v in range(1, 17):
        await env.wr(1, v)
        assert (await env.rd(1)) == v
    for bad in (0, 17, 18, 24, 31):
        await env.wr(1, bad)
        assert (await env.rd(1)) == 16, f"LENGTH write {bad} was not ignored"
    await env.wr(1, 7)
    assert (await env.rd(1)) == 7
    await env.wr(1, 4)
    assert (await env.rd(0)) == 0
    env.check()


# req: REQ-30, REQ-31, REQ-38, REQ-27, REQ-28, REQ-29
@cocotb.test()
async def test_unmapped_and_ro(dut):
    env = Env(dut)
    await env.begin()
    ents = [(0x0101, 30), (0x0202, 30), (0x0404, 30), (0x0808, 30)]
    await set_entries(env, ents)
    await env.wr(1, 4)
    unm = [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 0x20, 0x21, 0x30, 0x40, 0x55, 0x7F]
    for off in unm:
        assert (await env.rd(off)) == 0, f"offset {off:#x} reads non-zero"
    for off in unm:
        await env.wr(off, 0xFFFFFFFF)
    for off in unm[:6] + unm[-4:]:
        assert (await env.rd(off)) == 0
    for i, (p, d) in enumerate(ents):
        assert (await env.rd(0x10 + i)) == p | (d << 16)
    assert (await env.rd(1)) == 4
    assert (await env.rd(0)) == 0
    await env.wr(2, 0xF)
    await env.wr(3, 0x7)
    await env.wr(4, 0x1234)
    assert (await env.rd(2)) == 0 and (await env.rd(3)) == 0 and (await env.rd(4)) == 0
    assert set(env.led[START:]) == {0}
    # RO writes while running change nothing
    t0, _ = await env.start(1, 0x0101)
    await env.wait_until(t0 + 500)
    env.loose()
    await env.wr(2, 5)
    await env.wr(3, 7)
    await env.wr(4, 9)
    await env.wr(0x25, 0x1234)
    assert (await env.rd(3)) == 1
    idx = await env.rd(2)
    assert idx <= 3
    await env.rd(4)
    await env.wr(0, 0)
    await env.cycles(10)
    assert (await env.rd(3)) == 0
    env.check(tol=1)


# req: REQ-04, REQ-08, REQ-09, REQ-12, REQ-02, REQ-01, REQ-29, REQ-28, REQ-27, REQ-25, REQ-26
@cocotb.test()
async def test_playback_loop(dut):
    env = Env(dut)
    await env.begin()
    ents = [(0x1234, 1), (0xA5A5, 2), (0x0F0F, 3), (0x8001, 1)]
    await set_entries(env, ents)
    await env.wr(1, 4)
    t0, r = await env.start(1, 0x1234)     # latency start: entry 0 on LED soon after the write
    await env.cycles(2400)
    assert (await env.rd(0)) == 1
    assert (await env.rd(3)) == 1
    await env.rd(2)
    loops = await env.rd(4)
    assert loops >= 2, f"LOOPS {loops}"
    env.loose()
    await env.wr(0, 0)
    await env.cycles(10)
    segs = env.segments(t0)
    exp = [(0x1234, 1), (0xA5A5, 2), (0x0F0F, 3), (0x8001, 1)] * 2
    for (v, d), s in zip(exp, segs[:8]):     # step_advance: durations are DUR * TICK_CYCLES
        assert s[0] == v and abs(s[2] - d * TICK) <= 2, f"segment {s} expected {v:#x} for {d * TICK}"
    assert env.led[-1] == 0
    env.check(tol=1)


# req: REQ-03, REQ-04, REQ-10, REQ-11, REQ-29
@cocotb.test()
async def test_dur_zero_256(dut):
    env = Env(dut)
    await env.begin()
    await set_entries(env, [(0xBEEF, 0), (0x0042, 1)])
    await env.wr(1, 2)
    t0, _ = await env.start(3, 0xBEEF)
    await env.wait_until(t0 + 25900)
    assert (await env.rd(3)) == 4
    assert (await env.rd(2)) == 1
    assert (await env.rd(4)) == 1
    segs = env.segments(t0)
    assert segs[0][0] == 0xBEEF and abs(segs[0][2] - 256 * TICK) <= 3, segs[0]
    assert segs[1][0] == 0x0042
    env.loose()
    await env.wr(0, 0)
    env.check(tol=1)


# req: REQ-10, REQ-11, REQ-14, REQ-18, REQ-27, REQ-28, REQ-29, REQ-15
@cocotb.test()
async def test_oneshot_done_restart(dut):
    env = Env(dut)
    await env.begin()
    await set_entries(env, [(0x0101, 1), (0x0202, 2), (0x0404, 1)])
    await env.wr(1, 3)
    loops0 = await env.rd(4)
    assert loops0 == 0
    await env.start(3, 0x0101)
    await env.cycles(900)
    assert (await env.rd(3)) == 4              # DONE, RUN 0
    assert (await env.rd(2)) == 2
    assert (await env.rd(4)) == loops0 + 1
    assert (await env.rd(0)) == 2              # ONESHOT stays, RUN 0
    await env.press()                          # BTNC has no effect when DONE = 1
    assert (await env.rd(3)) == 4
    await env.start(3, 0x0101)                 # START from DONE: DONE clears, LOOPS is kept
    await env.cycles(900)
    assert (await env.rd(3)) == 4
    assert (await env.rd(4)) == loops0 + 2
    await env.start(1, 0x0101)                 # loop mode now
    await env.cycles(1500)
    assert (await env.rd(3)) == 1
    assert (await env.rd(4)) >= loops0 + 3
    env.loose()
    await env.wr(0, 0)
    await env.cycles(10)
    assert (await env.rd(3)) == 0
    env.check(tol=1)


# req: REQ-13, REQ-14, REQ-26, REQ-10
@cocotb.test()
async def test_start_while_running(dut):
    env = Env(dut)
    await env.begin()
    pats = [0x0011, 0x0022, 0x0044, 0x0088, 0x0111]
    await set_entries(env, [(p, 20) for p in pats])
    await env.wr(1, 5)
    t0, _ = await env.start(1, 0x0011)
    await env.wait_until(t0 + 2500)
    env.loose()
    await env.wr(0, 1)                         # START while running: no restart from entry 0
    assert (await env.rd(0)) == 1
    assert (await env.rd(2)) >= 1
    await env.wr(0, 3)                         # only ONESHOT changes
    assert (await env.rd(0)) == 3
    await env.wait_until(t0 + 10300)
    assert (await env.rd(3)) == 4
    assert (await env.rd(4)) == 1
    vals = [s[0] for s in env.segments(t0)]
    assert vals[:5] == pats, [hex(v) for v in vals]
    await env.wr(0, 0)
    env.check(tol=1)


# req: REQ-12, REQ-15, REQ-16, REQ-21, REQ-27, REQ-28
@cocotb.test()
async def test_stop(dut):
    env = Env(dut)
    await env.begin()
    await set_entries(env, [(0x0111, 40), (0x0222, 40), (0x0444, 40)])
    await env.wr(1, 3)
    t0, _ = await env.start(1, 0x0111)
    await env.wait_until(t0 + 1500)
    env.loose()
    await env.wr(0, 0)                         # STOP
    await env.cycles(10)
    assert env.led[-1] == 0
    assert (await env.rd(3)) == 0
    assert (await env.rd(2)) == 0
    t0, _ = await env.start(1, 0x0111)         # START from idle: INDEX 0
    assert env.led[t0] == 0x0111
    await env.wait_until(t0 + 5000)
    await env.wr(0, 0)                         # STOP inside entry 1: INDEX keeps the last entry
    await env.cycles(10)
    assert env.led[-1] == 0
    assert (await env.rd(3)) == 0
    assert (await env.rd(2)) == 1
    t0, _ = await env.start(1, 0x0111)         # restart goes to entry 0
    await env.cycles(300)
    assert env.led[-1] == 0x0111
    await env.press_safe()                     # pause, then STOP clears PAUSED
    await env.cycles(20)
    assert (await env.rd(3)) == 3
    await env.wr(0, 0)
    await env.cycles(10)
    assert env.led[-1] == 0
    assert (await env.rd(3)) == 0
    assert (await env.rd(2)) == 0
    env.check(tol=12)


# req: REQ-05, REQ-07, REQ-08
@cocotb.test()
async def test_length_midrun(dut):
    env = Env(dut)
    await env.begin()
    P = [0x0001, 0x0002, 0x0004, 0x0008, 0x0010, 0x0020]
    await set_entries(env, [(p, 60) for p in P])
    await env.wr(1, 6)
    t0, _ = await env.start(1, P[0])
    await env.wait_until(t0 + 6500)            # inside entry 1
    env.loose()
    await env.wr(1, 3)                         # takes effect at the end of entry 2
    await env.wait_until(t0 + 19000)           # inside entry 0 of the second pass
    await env.wr(1, 5)
    await env.wait_until(t0 + 44000)
    assert (await env.rd(1)) == 5
    assert (await env.rd(2)) == 4
    await env.wr(0, 0)
    await env.cycles(10)
    vals = [s[0] for s in env.segments(t0)]
    assert vals == [P[0], P[1], P[2], P[0], P[1], P[2], P[3], P[4], 0], [hex(v) for v in vals]
    env.check(tol=1)


# req: REQ-19
@cocotb.test()
async def test_live_edit(dut):
    env = Env(dut)
    await env.begin()
    await set_entries(env, [(0x0101, 60), (0x0202, 60), (0x0404, 60), (0x0808, 60)])
    await env.wr(1, 4)
    t0, _ = await env.start(1, 0x0101)
    await env.wait_until(t0 + 1500)
    env.loose()
    r = await env.wr(0x10, 0x7777 | (60 << 16))     # pattern of the entry being shown
    for k in range(r["req_start"], len(env.led)):
        if env.led[k] == 0x7777:
            break
    else:
        raise AssertionError("LED did not follow a write to the current entry")
    assert r["req_end"] - CPB - 2 <= k <= r["resp_start"] + 6, (k, r["req_end"], r["resp_start"])
    await env.wr(0x12, 0x5A5A | (60 << 16))         # an entry that is not shown: LED unchanged now
    assert env.led[-1] == 0x7777
    await env.wait_until(t0 + 13000)
    vals = [s[0] for s in env.segments(t0)]
    assert vals == [0x0101, 0x7777, 0x0202, 0x5A5A], [hex(v) for v in vals]
    await env.wr(0, 0)
    env.check(tol=1)


# req: REQ-17, REQ-18, REQ-06, REQ-12, REQ-27
@cocotb.test()
async def test_pause_debounce(dut):
    env = Env(dut)
    await env.begin()
    P = [0x0AAA, 0x0555, 0x0CCC]
    await set_entries(env, [(p, 80) for p in P])
    await env.wr(1, 3)
    await env.press()                           # RUN 0: no effect
    assert (await env.rd(3)) == 0
    t0, _ = await env.start(1, P[0])
    await env.cycles(200)
    env.set_btn(1)                              # shorter than DEBOUNCE_CYCLES: ignored
    await env.cycles(DEB - 8)
    env.set_btn(0)
    await env.cycles(DEB + 16)
    env.set_btn(1)                              # bouncing: never DEBOUNCE_CYCLES stable
    await env.cycles(25)
    env.set_btn(0)
    await env.cycles(1)
    env.set_btn(1)
    await env.cycles(25)
    env.set_btn(0)
    await env.cycles(DEB + 16)
    assert (await env.rd(3)) == 1
    t1 = await env.press_safe()                 # stable long enough: toggles PAUSED
    await env.cycles(20)
    assert (await env.rd(3)) == 3
    assert (await env.rd(2)) == 0
    p0 = len(env.led)
    await env.cycles(10000)                     # longer than an entry: paused show must not advance
    assert (await env.rd(3)) == 3
    assert (await env.rd(2)) == 0
    assert set(env.led[p0:]) == {P[0]}
    t2 = len(env.led)
    await env.press()                           # second press resumes
    env.tref += t2 - t1
    await env.cycles(20)
    assert (await env.rd(3)) == 1
    await env.cycles(9000)
    await env.rd(2)
    await env.rd(4)
    env.loose()
    await env.wr(0, 0)
    await env.cycles(10)
    env.check(tol=12)


# req: REQ-20, REQ-21, REQ-22, REQ-23, REQ-24, REQ-26, REQ-27
@cocotb.test()
async def test_reset_behaviour(dut):
    env = Env(dut)
    await env.begin()
    ents = [(0x1000 + i * 0x111, 1) for i in range(16)]
    await set_entries(env, ents)
    await env.wr(1, 2)
    await env.start(1, ents[0][0])
    await env.cycles(900)
    assert (await env.rd(4)) >= 2
    env.loose()
    await env.wr(0, 0)
    ents[0] = (ents[0][0], 50)
    await env.wr(0x10, ents[0][0] | (50 << 16))
    await env.wr(1, 7)
    t0, _ = await env.start(3, ents[0][0])      # one-shot, long entry
    await env.wait_until(t0 + 1000)
    await env.press_safe()                      # paused
    await env.cycles(20)
    assert (await env.rd(3)) == 3
    assert (await env.rd(0)) == 3
    saved = [await env.rd(0x10 + i) for i in range(16)]
    r0, led_now = await env.do_reset()          # asserted between clock edges: LED clears at once
    assert led_now == 0, "reset is not asynchronous"
    assert (await env.rd(0)) == 0
    assert (await env.rd(1)) == 4
    assert (await env.rd(2)) == 0
    assert (await env.rd(3)) == 0
    assert (await env.rd(4)) == 0
    for i in range(16):
        assert (await env.rd(0x10 + i)) == saved[i], f"entry {i} changed by reset"
    assert all(v == 0 for v in env.led[r0:]), "LED not 0 after reset"
    # reset out of DONE
    await env.wr(0x10, ents[0][0] | (1 << 16))
    await env.wr(1, 1)
    await env.start(3, ents[0][0])
    await env.cycles(400)
    assert (await env.rd(3)) == 4
    r0, led_now = await env.do_reset(hold=2)
    assert led_now == 0
    assert (await env.rd(3)) == 0
    assert (await env.rd(0)) == 0
    assert (await env.rd(1)) == 4
    assert (await env.rd(4)) == 0
    assert all(v == 0 for v in env.led[r0:])
    env.check(tol=12)


# req: REQ-20, REQ-21, REQ-23
@cocotb.test()
async def test_reset_async_glitch(dut):
    """A reset pulse that never spans a clock edge still resets (asynchronous assert)."""
    env = Env(dut)
    d = dut
    await env.begin()
    await set_entries(env, [(0x7777, 50), (0x0001, 50), (0x0002, 50)])
    await env.wr(1, 3)
    t0, _ = await env.start(1, 0x7777)
    await env.wait_until(t0 + 800)
    await FallingEdge(d.CLK100MHZ)
    await Timer(1, "ns")
    env.forced.add(len(env.led))               # the next edge sees no reset, the model is told it did
    d.CPU_RESETN.value = 0
    await Timer(1, "ns")
    assert env._int(d.LED) == 0, "LED not cleared by an asynchronous reset"
    await Timer(2, "ns")
    d.CPU_RESETN.value = 1
    await FallingEdge(d.CLK100MHZ)
    await env.cycles(20)
    assert (await env.rd(3)) == 0
    assert (await env.rd(1)) == 4
    assert (await env.rd(2)) == 0
    assert env.led[-1] == 0
    env.check(tol=1)


# req: REQ-33, REQ-34, REQ-35, REQ-36
@cocotb.test()
async def test_structural_top_and_ports(dut):
    nm = getattr(dut, "_name", None) or getattr(dut, "name", None)
    if isinstance(nm, str) and nm not in ("TOP", "top"):
        assert nm == "t1_pattern_sequencer_top", nm
    for p in ("CLK100MHZ", "CPU_RESETN", "BTNC", "LED", "UART_TXD_IN", "UART_RXD_OUT"):
        assert hasattr(dut, p), f"port {p} missing"
    for name, val in (("CLKS_PER_BIT", CPB), ("TIMEOUT_CYCLES", TIMEOUT), ("DEBOUNCE_CYCLES", DEB),
                      ("TICK_CYCLES", TICK), ("BUILD_STAMP", 0)):
        h = getattr(dut, name, None)
        if h is None:
            continue
        try:
            v = int(h.value)
        except Exception:
            continue
        assert v == val, f"{name} = {v}"


# req: REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-16, REQ-17, REQ-18, REQ-27, REQ-28, REQ-29, REQ-30, REQ-31, REQ-38, REQ-01, REQ-02, REQ-25
@cocotb.test()
async def test_random_traffic(dut):
    """Constrained random: random configuration, starts, stops, pauses, reads; model compared at the end.
    Playback-affecting writes happen only when idle, done or paused (their clock is then irrelevant);
    button presses are timed to land mid-tick."""
    env = Env(dut)
    rng = env.rng
    await env.begin()
    pats = [0] * 16
    for i in range(16):
        pats[i] = rng.randint(1, 0xFFFF)
        await env.wr(0x10 + i, pats[i] | (rng.randint(1, 3) << 16))
    os_ = 0
    pause_t = 0
    for it in range(24):
        st = await env.rd(3)
        run, paused = st & 1, (st >> 1) & 1
        if not run:
            op = rng.choice(["entry", "len", "start", "start", "start", "unm", "ro", "read", "stopw", "btn"])
            if op == "entry":
                i = rng.randrange(16)
                pats[i] = rng.randint(1, 0xFFFF)
                await env.wr(0x10 + i, pats[i] | (rng.randint(1, 4) << 16) | (rng.getrandbits(8) << 24))
            elif op == "len":
                await env.wr(1, rng.choice([0, 1, 2, 3, 5, 8, 16, 16, 17, 31, rng.randint(1, 16)]))
            elif op == "start":
                os_ = rng.randint(0, 1)
                await env.start(1 | (os_ << 1), pats[0])
                await env.cycles(rng.randint(200, 1500))
            elif op == "unm":
                off = rng.choice([5, 9, 15, 32, 100, 127])
                await env.wr(off, rng.getrandbits(32))
                await env.rd(off)
            elif op == "ro":
                await env.wr(rng.choice([2, 3, 4]), rng.getrandbits(32))
            elif op == "read":
                await env.rd(rng.choice([0, 1, 2, 3, 4, 16 + rng.randrange(16)]))
            elif op == "stopw":
                os_ = rng.randint(0, 1)
                await env.wr(0, os_ << 1)
            else:
                await env.press()
        elif not paused:
            if os_ == 0:
                op = rng.choice(["wait", "wait", "press", "read"])
                if op == "wait":
                    await env.cycles(rng.randint(100, 1500))
                elif op == "press":
                    pause_t = await env.press_safe()
                else:
                    await env.rd(rng.choice([0, 2, 4]))
            else:
                await env.cycles(rng.randint(300, 1500))
        else:
            op = rng.choice(["resume", "resume", "stop", "len", "entry", "ctrl", "read"])
            if op == "resume":
                t2 = len(env.led)
                await env.press()
                env.tref += t2 - pause_t
            elif op == "stop":
                os_ = rng.randint(0, 1)
                await env.wr(0, os_ << 1)
            elif op == "len":
                await env.wr(1, rng.choice([0, 1, 2, 4, 7, 16, 20, rng.randint(1, 16)]))
            elif op == "entry":
                idx = await env.rd(2)
                i = rng.choice([j for j in range(16) if j != idx])
                pats[i] = rng.randint(1, 0xFFFF)
                await env.wr(0x10 + i, pats[i] | (rng.randint(1, 4) << 16))
            elif op == "ctrl":
                os_ = rng.randint(0, 1)
                await env.wr(0, 1 | (os_ << 1))
            else:
                await env.rd(rng.choice([1, 2, 3, 4, 16 + rng.randrange(16)]))
    st = await env.rd(3)
    if st & 1:
        env.loose()
        await env.wr(0, 0)
    await env.cycles(20)
    env.check(tol=12)
