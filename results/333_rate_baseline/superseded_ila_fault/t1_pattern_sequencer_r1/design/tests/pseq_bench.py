"""cocotb bench for t1_pattern_sequencer_top, checked against model.py cycle by cycle.

All register access goes through the test shell (UART, window at shell address 0x80 + offset).
Because the UART write takes ~1000 clocks, the exact clock at which a CTRL write (or a live
PATTERN write) is accepted is not visible on the ports.  The bench therefore keeps a lagging
copy of the reference model (K clocks behind the DUT) and applies the model write at the clock
where the DUT's LED first reacts (start: LED leaves its old value, stop: LED becomes 0).  From
there every clock of LED is compared with the model.  Register reads are checked against the
set of values the model held between the end of the request and the end of the response.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model as refmodel  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

# keep identical to PARAMS in test_t1_pattern_sequencer_r1_rtl.py
P = dict(CLKS_PER_BIT=10, TIMEOUT_CYCLES=3000, DEBOUNCE_CYCLES=40, TICK_CYCLES=50)
CLKS = P["CLKS_PER_BIT"]
DEB = P["DEBOUNCE_CYCLES"]
TICK = P["TICK_CYCLES"]
K = 3  # model lag in clocks
DESIGN_ID = 0x50534551  # "PSEQ"
INIT_CYCLES = 6  # clocks with CPU_RESETN low at the start of every test

_MODEL = None


def get_model():
    """One model for the whole simulation: the entries survive reset in the DUT and in the model."""
    global _MODEL
    if _MODEL is None:
        _MODEL = refmodel.Model(**P)
    return _MODEL


def PAT(i):
    return 0x8001 + i * 0x0111  # distinct, non-zero


def segments(vals, start):
    segs = []
    cur, ln = vals[start], 0
    for v in vals[start:]:
        if v == cur:
            ln += 1
        else:
            segs.append((cur, ln))
            cur, ln = v, 1
    segs.append((cur, ln))
    return segs


def _bit(sig, default):
    try:
        return int(sig.value)
    except ValueError:
        return default


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = get_model()
        self.n = 0
        self.led = []
        self.rxd = [1]
        self.rst_in = []
        self.btn_in = []
        self.cmp = []
        self.hist = []
        self.ops = []
        self.mn = 0
        self.cmp_on = False
        self.cmp_hold = 0
        self.force_rst = False
        self.prev_led = 0
        self.arm = None
        self.edge = None
        self.req_end = 0
        self.resp_end = 0
        self.resp_first = None
        self.last_start = 0

    # ------------------------------------------------------------------ clocking
    async def tick(self):
        d = self.dut
        self.rst_in.append(0 if self.force_rst else _bit(d.CPU_RESETN, 0))
        self.force_rst = False
        self.btn_in.append(_bit(d.BTNC, 0))
        await RisingEdge(d.CLK100MHZ)
        await Timer(1, "ns")
        try:
            led = int(d.LED.value)
        except ValueError:
            led = -1
        try:
            rx = int(d.UART_RXD_OUT.value)
        except ValueError:
            rx = 1
        n = self.n
        self.led.append(led)
        self.rxd.append(rx)
        self.cmp.append(self.cmp_on and self.cmp_hold <= 0)
        if self.cmp_hold > 0:
            self.cmp_hold -= 1
        a = self.arm
        if a is not None and led >= 0:
            hit = (led == 0) if a["cond"] == "zero" else (led != a["ref"])
            if hit:
                self.ops.append((n, a["fn"]))
                self.edge = n
                self.arm = None
        if led >= 0:
            self.prev_led = led
        self.n += 1
        self._advance()

    def _advance(self):
        while self.mn <= self.n - 1 - K:
            c = self.mn
            rest = []
            for at, fn in self.ops:
                if at <= c:
                    fn()
                else:
                    rest.append((at, fn))
            self.ops = rest
            out = self.m.step({"CPU_RESETN": self.rst_in[c], "BTNC": self.btn_in[c]})
            self.hist.append(tuple(self.m.read_reg(i) for i in range(5)))
            if self.cmp[c]:
                assert self.led[c] == out["LED"], (
                    f"clock {c}: LED dut=0x{self.led[c]:04x} model=0x{out['LED']:04x}")
            self.mn += 1

    async def idle(self, cycles):
        for _ in range(cycles):
            await self.tick()

    async def wait_led(self, val, maxc):
        for _ in range(maxc):
            if self.led[-1] == val:
                return
            await self.tick()
        raise AssertionError(f"LED never became 0x{val:04x}")

    async def init(self):
        d = self.dut
        d.BTNC.value = 0
        d.UART_TXD_IN.value = 1
        d.CPU_RESETN.value = 0
        await Timer(1, "ns")  # let the driven values propagate before the first sample
        cocotb.start_soon(Clock(d.CLK100MHZ, 10, "ns").start())
        await self.idle(INIT_CYCLES)
        d.CPU_RESETN.value = 1
        self.cmp_hold = 8
        self.cmp_on = True
        await self.idle(10)

    async def finish(self):
        await self.idle(K + 4)

    def led_after_reset(self):
        """LED samples from the first clock after the initial reset was released."""
        return self.led[INIT_CYCLES:]

    # ------------------------------------------------------------------ reset
    async def reset_sync(self, cycles=4):
        self.cmp_hold = cycles + 8
        self.arm = None
        self.dut.CPU_RESETN.value = 0
        await self.idle(cycles)
        self.dut.CPU_RESETN.value = 1
        await self.idle(2)

    async def reset_glitch(self):
        """CPU_RESETN low for 2 ns between two clock edges: only an asynchronous reset sees it."""
        self.cmp_hold = 10
        self.arm = None
        self.dut.CPU_RESETN.value = 0
        await Timer(2, "ns")
        self.dut.CPU_RESETN.value = 1
        self.force_rst = True

    async def press(self, cycles):
        self.dut.BTNC.value = 1
        p = self.n
        await self.idle(cycles)
        self.dut.BTNC.value = 0
        return p

    # ------------------------------------------------------------------ UART
    async def send_byte(self, b):
        bits = [0] + [(b >> i) & 1 for i in range(8)] + [1]
        for bit in bits:
            self.dut.UART_TXD_IN.value = bit
            await self.idle(CLKS)

    async def recv_byte(self, wait=30000):
        for _ in range(wait):
            if self.rxd[-1] == 0:
                break
            await self.tick()
        else:
            raise AssertionError("no UART response")
        if self.resp_first is None:
            self.resp_first = self.n - 1
        await self.idle(CLKS // 2)
        assert self.rxd[-1] == 0, "start bit not low at its middle"
        v = 0
        for i in range(8):
            await self.idle(CLKS)
            v |= self.rxd[-1] << i
        await self.idle(CLKS)
        assert self.rxd[-1] == 1, "stop bit low"
        return v

    async def txn(self, cmd, addr, data=0):
        body = bytes([cmd, addr]) + data.to_bytes(4, "little")
        chk = 0
        for x in body:
            chk ^= x
        frame = bytes([0xA5]) + body + bytes([chk])
        for i, x in enumerate(frame):
            if i == len(frame) - 1:
                self.last_start = self.n
            await self.send_byte(x)
        self.dut.UART_TXD_IN.value = 1
        self.req_end = self.n
        self.resp_first = None
        resp = [await self.recv_byte() for _ in range(7)]
        self.resp_end = self.n
        await self.idle(max(2 * CLKS, K + 4))
        assert resp[0] == 0x5A, f"response sync {resp[0]:02x}"
        c = 0
        for x in resp[1:6]:
            c ^= x
        assert c == resp[6], "response checksum"
        return resp[1], int.from_bytes(bytes(resp[2:6]), "little")

    # ------------------------------------------------------------------ register access
    def mw(self, off, val):
        self.ops.append((self.resp_end, lambda: self.m.write_reg(off, val)))

    async def wr(self, off, val, expect=0):
        st, _ = await self.txn(2, 0x80 + off, val)
        assert st == expect, f"write 0x{off:02x}: status {st}"
        self.mw(off, val)

    async def set_entry(self, i, pat, dur, junk=False):
        v = pat | (dur << 16) | (0xAB000000 if junk else 0)
        await self.wr(0x10 + i, v)

    async def rd(self, off, strict=False):
        st, val = await self.txn(1, 0x80 + off)
        assert st == 0, f"read 0x{off:02x}: status {st}"
        t0, t1 = self.req_end, self.resp_end
        await self.idle(K + 2)
        if off <= 4:
            exp = {self.hist[c][off] for c in range(t0, min(t1 + 1, len(self.hist)))}
        else:
            exp = {self.m.read_reg(off)}
        assert val in exp, f"read 0x{off:02x}: got 0x{val:x}, model {sorted(exp)}"
        if strict:
            assert len(exp) == 1, f"read 0x{off:02x}: model value not stable {sorted(exp)}"
        return val

    async def ctrl(self, val, align=True):
        """CTRL write.  align: the model write is applied where the LED reacts."""
        if align:
            cond = "ne" if val & 1 else "zero"
            self.arm = {"ref": self.prev_led, "cond": cond,
                        "fn": lambda: self.m.write_reg(0, val)}
        st, _ = await self.txn(2, 0x80, val)
        assert st == 0
        if align:
            for _ in range(12):
                if self.arm is None:
                    break
                await self.tick()
            assert self.arm is None, "LED did not react to the CTRL write"
        else:
            self.mw(0, val)

    async def run_until_done(self, maxc=60000):
        for _ in range(maxc):
            if (self.m.read_reg(3) >> 2) & 1:
                break
            await self.tick()
        else:
            raise AssertionError("DONE never reached")
        await self.idle(K + 20)

    async def stop_if_active(self):
        await self.idle(K + 2)
        if self.m.read_reg(3) & 5:
            await self.ctrl(0)


# ====================================================================== tests
# NOTE: test_powerup_reset_values must stay first: it checks the power-up value of the entries.

# req: REQ-14, REQ-15, REQ-22, REQ-23, REQ-24, REQ-26, REQ-27
@cocotb.test()
async def test_powerup_reset_values(dut):
    b = Bench(dut)
    await b.init()
    await b.idle(40)
    assert all(v == 0 for v in b.led_after_reset()), "LED not 0 before the first start"
    for i in range(16):
        v = await b.rd(0x10 + i)
        assert v == 0, f"entry {i} powers up as 0x{v:x}"
    assert await b.rd(0, strict=True) == 0       # CTRL reads 0 after reset
    assert await b.rd(1, strict=True) == 4       # LENGTH resets to 4
    assert await b.rd(2, strict=True) == 0
    assert await b.rd(3, strict=True) == 0       # RUN, PAUSED, DONE = 0
    assert await b.rd(4, strict=True) == 0
    assert all(v == 0 for v in b.led_after_reset()), "LED moved without a start"
    await b.finish()


# req: REQ-01, REQ-02, REQ-28, REQ-34
@cocotb.test()
async def test_register_map(dut):
    b = Bench(dut)
    await b.init()
    pats = [0xFFFF, 0x0001, 0x8000, 0x5555, 0xAAAA, 0x1234, 0xFEDC, 0x0F0F,
            0xF0F0, 0x00FF, 0xFF00, 0x7FFF, 0x0002, 0x4000, 0xBEEF, 0xC0DE]
    durs = [1, 2, 3, 255, 0, 17, 128, 5, 9, 1, 255, 0, 64, 33, 7, 2]
    for i in range(16):
        await b.set_entry(i, pats[i], durs[i], junk=(i % 3 == 0))
    for i in range(16):
        v = await b.rd(0x10 + i)
        assert v == pats[i] | (durs[i] << 16), f"entry {i}: 0x{v:08x}"  # bits 31:24 read 0
    assert await b.rd(1, strict=True) == 4
    await b.ctrl(2, align=False)                     # ONESHOT only, RUN = 0
    assert await b.rd(0, strict=True) == 2
    assert await b.rd(3, strict=True) == 0
    await b.ctrl(0, align=False)
    assert await b.rd(0, strict=True) == 0
    assert all(v == 0 for v in b.led_after_reset())
    await b.finish()


# req: REQ-29, REQ-35, REQ-36, REQ-37, REQ-41, REQ-42, REQ-43, REQ-44
@cocotb.test()
async def test_length_unmapped_ro(dut):
    b = Bench(dut)
    await b.init()
    for v in (1, 16, 7):
        await b.wr(1, v)
        assert await b.rd(1, strict=True) == v
    for bad in (0, 17, 18, 31):                      # ignored: LENGTH stays 7
        await b.wr(1, bad)
        assert await b.rd(1, strict=True) == 7, f"LENGTH write {bad} was accepted"
    await b.set_entry(0, 0x1357, 9)
    await b.set_entry(15, 0x2468, 200)
    offs = [5, 6, 0xF, 0x20, 0x21, 0x40, 0x7F]
    for o in offs:
        assert await b.rd(o) == 0
    for o in offs:
        await b.wr(o, 0xFFFFFFFF)                    # ignored (window never answers an error)
    for o in offs:
        assert await b.rd(o) == 0
    assert await b.rd(1, strict=True) == 7
    assert await b.rd(0x10) == 0x1357 | (9 << 16)
    assert await b.rd(0x1F) == 0x2468 | (200 << 16)
    assert await b.rd(0, strict=True) == 0
    for o in (2, 3, 4):                              # RO registers
        await b.wr(o, 0xFFFFFFFF)
        assert await b.rd(o, strict=True) == 0
    st, val = await b.txn(1, 0x00)                   # design_id is a shell constant
    assert st == 0 and val == DESIGN_ID, f"design_id 0x{val:08x}"
    st, _ = await b.txn(2, 0x00, 0x12345678)
    assert st == 4                                   # READ_ONLY
    st, val = await b.txn(1, 0x00)
    assert st == 0 and val == DESIGN_ID
    assert await b.rd(0, strict=True) == 0
    await b.finish()


# req: REQ-03, REQ-05, REQ-06, REQ-09, REQ-12, REQ-14, REQ-16, REQ-30, REQ-31, REQ-32, REQ-33
@cocotb.test()
async def test_loop_playback(dut):
    # Reading: starting does not clear LOOPS (spec leaves it open; the defaulted answer is "not cleared")
    b = Bench(dut)
    await b.init()
    durs = [1, 2, 3]
    for i in range(3):
        await b.set_entry(i, PAT(i), durs[i])
    await b.wr(1, 3)
    await b.ctrl(1)
    c0 = b.edge
    assert b.led[c0] == PAT(0), "playback does not begin at entry 0"
    await b.idle(900)
    assert await b.rd(0, strict=True) == 1
    assert await b.rd(3, strict=True) == 1           # RUN only
    await b.rd(2)
    await b.rd(4)
    await b.idle(137)
    await b.ctrl(0)                                  # stop
    c1 = b.edge
    assert b.led[c1] == 0
    await b.idle(100)
    assert all(v == 0 for v in b.led[c1:]), "LED not 0 when stopped"
    assert await b.rd(3, strict=True) == 0
    idx = await b.rd(2, strict=True)
    loops = await b.rd(4, strict=True)
    segs = segments(b.led[:c1], c0)
    want = {PAT(0): 50, PAT(1): 100, PAT(2): 150}
    order = [PAT(0), PAT(1), PAT(2)]
    for k, (v, ln) in enumerate(segs[:-1]):
        assert v == order[k % 3], f"segment {k} shows 0x{v:04x}"
        assert ln == want[v], f"segment {k} lasts {ln} clocks"
    seq = b.led[c0:c1]
    passes = sum(1 for a, c in zip(seq, seq[1:]) if a == PAT(2) and c == PAT(0))
    assert loops == passes and passes >= 3, f"LOOPS {loops}, observed passes {passes}"
    assert idx == (len(segs) - 1) % 3, f"INDEX {idx}"
    # restart from stopped: entry 0 again, LOOPS kept
    await b.ctrl(1)
    assert b.led[b.edge] == PAT(0)
    await b.idle(60)
    await b.ctrl(0)
    assert await b.rd(4, strict=True) >= loops
    await b.finish()


# req: REQ-02, REQ-03, REQ-04, REQ-05, REQ-10, REQ-11, REQ-13
@cocotb.test()
async def test_dur_boundaries(dut):
    b = Bench(dut)
    await b.init()
    durs = [1, 0, 255, 2]
    for i in range(4):
        await b.set_entry(i, PAT(i), durs[i])
    await b.wr(1, 4)
    await b.ctrl(3)                                  # RUN | ONESHOT
    c0 = b.edge
    await b.run_until_done(40000)
    segs = segments(b.led, c0)
    ticks = [1, 256, 255, 2]                         # DUR 0 is 256 ticks, never longer
    assert len(segs) == 4, f"segments {segs}"
    for k in range(3):
        assert segs[k] == (PAT(k), ticks[k] * TICK), f"entry {k}: {segs[k]}"
    assert segs[3][0] == PAT(3) and segs[3][1] > ticks[3] * TICK, "LED does not hold the last PATTERN"
    assert await b.rd(3, strict=True) == 4           # RUN 0, PAUSED 0, DONE 1
    assert await b.rd(2, strict=True) == 3
    assert await b.rd(4, strict=True) == 1           # one pass in once mode
    assert await b.rd(0, strict=True) == 2
    await b.finish()


# req: REQ-06, REQ-08, REQ-10, REQ-11, REQ-13, REQ-16, REQ-30, REQ-31, REQ-32, REQ-33, REQ-36
@cocotb.test()
async def test_once_mode(dut):
    # Reading: a start does not clear LOOPS (open in the spec; defaulted answer "only reset clears it")
    b = Bench(dut)
    await b.init()
    for i in range(3):
        await b.set_entry(i, PAT(i), 1)
    await b.wr(1, 3)
    await b.ctrl(3)
    c0 = b.edge
    await b.run_until_done()
    segs = segments(b.led, c0)
    assert [s[0] for s in segs] == [PAT(0), PAT(1), PAT(2)]
    assert segs[0][1] == 50 and segs[1][1] == 50 and segs[2][1] > 50
    assert await b.rd(3, strict=True) == 4
    assert await b.rd(2, strict=True) == 2
    assert await b.rd(4, strict=True) == 1
    assert await b.rd(0, strict=True) == 2
    for o in (2, 3, 4):
        await b.wr(o, 0xFFFFFFFF)                    # RO: ignored
    assert await b.rd(3, strict=True) == 4
    assert await b.rd(2, strict=True) == 2
    assert await b.rd(4, strict=True) == 1
    assert b.led[-1] == PAT(2)
    await b.ctrl(0)                                  # stop after DONE: LED 0, DONE 0
    assert b.led[b.edge] == 0
    await b.idle(50)
    assert b.led[-1] == 0
    assert await b.rd(3, strict=True) == 0
    await b.rd(2, strict=True)
    assert await b.rd(4, strict=True) == 1           # LOOPS kept by stop
    # start again (oneshot): LOOPS 1 -> 2
    await b.ctrl(3)
    assert b.led[b.edge] == PAT(0)
    await b.run_until_done()
    assert await b.rd(4, strict=True) == 2
    # start straight from DONE: DONE clears, entry 0 again; long steps so STATUS can be read
    await b.set_entry(0, PAT(0), 100)
    await b.set_entry(1, PAT(1), 100)
    await b.wr(1, 2)
    await b.ctrl(3)
    assert b.led[b.edge] == PAT(0)
    assert await b.rd(3, strict=True) == 1
    await b.ctrl(0)
    # LENGTH = 1: a single entry, DONE after it
    await b.set_entry(0, PAT(0), 1)
    await b.wr(1, 1)
    await b.ctrl(3)
    c1 = b.edge
    await b.run_until_done()
    assert segments(b.led, c1)[0][0] == PAT(0)
    assert await b.rd(2, strict=True) == 0
    assert await b.rd(3, strict=True) == 4
    assert await b.rd(4, strict=True) == 3
    await b.finish()


# req: REQ-07, REQ-17, REQ-18, REQ-32
@cocotb.test()
async def test_pause_debounce(dut):
    # Readings named: a BTNC press while stopped does not toggle PAUSED (spec assumption "only while
    # running"); the toggle happens when the debounce interval has elapsed with BTNC stable at 1.
    b = Bench(dut)
    await b.init()
    step = 100 * TICK
    await b.set_entry(0, PAT(0), 100)
    await b.set_entry(1, PAT(1), 100)
    await b.wr(1, 2)
    await b.press(3 * DEB)
    await b.idle(2 * DEB)
    assert await b.rd(3, strict=True) == 0           # idle press: no pause
    await b.ctrl(1)
    c0 = b.edge
    assert b.led[c0] == PAT(0)
    await b.idle(100)
    for _ in range(3):                               # bounce: never DEBOUNCE_CYCLES stable
        await b.press(DEB - 8)
        await b.idle(3)
    await b.idle(3 * DEB)
    assert await b.rd(3, strict=True) == 1           # PAUSED still 0
    b.cmp_on = False                                 # pause timing is checked by measurement below
    p1 = await b.press(DEB + 20)                     # accepted press: PAUSED = 1
    await b.idle(2 * DEB)
    assert await b.rd(3, strict=True) == 3
    assert await b.rd(2, strict=True) == 0
    await b.idle(1200)
    p2 = await b.press(DEB + 20)                     # second press: resume
    frozen = b.led[p1 + DEB + 12:p2]
    assert frozen and all(v == PAT(0) for v in frozen), "LED changed while paused"
    for _ in range(3 * step):
        if b.led[-1] != PAT(0):
            break
        await b.tick()
    ch = len(b.led) - 1
    assert b.led[ch] == PAT(1)
    want = c0 + step + (p2 - p1)                     # remaining time continues after resume
    assert abs(ch - want) <= 4, f"step ended at {ch}, expected {want}"
    assert await b.rd(3, strict=True) == 1
    await b.press(DEB + 20)                          # pause again, then stop and start
    await b.idle(2 * DEB)
    assert await b.rd(3, strict=True) == 3
    await b.ctrl(0)
    await b.idle(20)
    assert b.led[-1] == 0
    await b.ctrl(1)
    assert b.led[b.edge] == PAT(0)                   # begins at entry 0
    assert await b.rd(3, strict=True) == 1           # PAUSED = 0 after the start
    await b.ctrl(0)
    await b.finish()


# req: REQ-19, REQ-28
@cocotb.test()
async def test_live_update(dut):
    # Reading: "the write being accepted" is not visible on the ports; the shell answers after it has
    # driven the window write, so the LED must have changed by 2 clocks after the response starts
    # (and cannot change before the request's last byte has begun).
    b = Bench(dut)
    await b.init()
    await b.set_entry(0, PAT(0), 255)
    await b.set_entry(1, PAT(1), 255)
    await b.wr(1, 2)
    await b.ctrl(1)
    assert b.led[b.edge] == PAT(0)

    async def live(i, pat, dur):
        v = pat | (dur << 16)
        b.arm = {"ref": b.led[-1], "cond": "ne", "fn": lambda: b.m.write_reg(0x10 + i, v)}
        st, _ = await b.txn(2, 0x80 + 0x10 + i, v)
        assert st == 0
        for _ in range(8):
            if b.arm is None:
                break
            await b.tick()
        assert b.arm is None, "LED did not follow the PATTERN write of the playing entry"
        assert b.last_start <= b.edge <= b.resp_first + 2, (
            f"LED changed at {b.edge}; request last byte {b.last_start}, response {b.resp_first}")
        assert b.led[b.edge] == pat

    async def quiet(i, pat, dur):
        before = b.led[-1]
        n0 = b.n
        await b.wr(0x10 + i, pat | (dur << 16))
        assert all(v == before for v in b.led[n0:]), "LED changed for a write to another entry"

    await live(0, 0xBEEF, 255)
    await quiet(1, 0x0F0F, 255)
    await live(0, 0x4321, 255)
    await b.ctrl(0)
    await b.idle(30)
    await b.set_entry(0, PAT(0), 1)
    await b.set_entry(1, 0x00AA, 255)
    await b.ctrl(1)
    await b.wait_led(0x00AA, 400)                    # entry 1 now playing
    await live(1, 0x7777, 255)
    await quiet(0, 0x1111, 1)
    await live(1, 0x2222, 255)
    await b.ctrl(0)
    await b.finish()


# req: REQ-20, REQ-22, REQ-23, REQ-24, REQ-25, REQ-27, REQ-45, REQ-46
@cocotb.test()
async def test_reset_behaviour(dut):
    b = Bench(dut)
    await b.init()
    await b.set_entry(0, PAT(0), 3)
    await b.set_entry(1, PAT(1), 3)
    await b.wr(1, 2)
    await b.ctrl(1)
    await b.idle(500)                                # LOOPS >= 1
    b.cmp_on = False
    await b.press(DEB + 20)
    await b.idle(2 * DEB)
    assert await b.rd(3, strict=True) == 3           # RUN and PAUSED
    assert await b.rd(4) >= 1
    # asynchronous assertion: a 2 ns pulse between clock edges still resets the design
    await b.reset_glitch()
    await b.idle(3)
    assert b.led[-1] == 0, "LED not 0 after CPU_RESETN pulse"
    await b.idle(60)
    assert all(v == 0 for v in b.led[-60:]), "playback continued after reset"
    b.cmp_on = True
    assert await b.rd(0, strict=True) == 0
    assert await b.rd(1, strict=True) == 4
    assert await b.rd(2, strict=True) == 0
    assert await b.rd(3, strict=True) == 0
    assert await b.rd(4, strict=True) == 0
    assert await b.rd(0x10) == PAT(0) | (3 << 16)    # entries unchanged by reset
    assert await b.rd(0x11) == PAT(1) | (3 << 16)
    # once-mode DONE state, then a held reset
    await b.wr(1, 2)
    await b.ctrl(3)
    await b.run_until_done()
    assert await b.rd(3, strict=True) == 4
    assert await b.rd(4, strict=True) == 1
    await b.reset_sync(4)
    await b.idle(20)
    assert all(v == 0 for v in b.led[-20:])
    assert await b.rd(0, strict=True) == 0           # ONESHOT cleared
    assert await b.rd(1, strict=True) == 4
    assert await b.rd(2, strict=True) == 0
    assert await b.rd(3, strict=True) == 0           # DONE cleared
    assert await b.rd(4, strict=True) == 0
    assert await b.rd(0x10) == PAT(0) | (3 << 16)
    await b.ctrl(1)                                  # design runs normally after the release
    assert b.led[b.edge] == PAT(0)
    await b.idle(200)
    await b.ctrl(0)
    await b.finish()


# req: REQ-03, REQ-06, REQ-09, REQ-10, REQ-12, REQ-13, REQ-16, REQ-29, REQ-30, REQ-31, REQ-32, REQ-33, REQ-34, REQ-35, REQ-36, REQ-44
@cocotb.test()
async def test_random_traffic(dut):
    rnd = random.Random(int(cocotb.RANDOM_SEED))
    b = Bench(dut)
    await b.init()
    for it in range(6):
        await b.stop_if_active()
        if rnd.random() < 0.3:
            await b.wr(1, rnd.choice([0, 17, 18, 31]))       # ignored value first
        length = rnd.choice([1, 2, 3, 3, 4, 5, 6, 8, 16] if it == 5 else [1, 2, 3, 3, 4, 5, 6])
        await b.wr(1, length)
        await b.idle(K + 2)                                  # the lagging model applies the write
        eff = b.m.read_reg(1)
        assert eff == length
        for i in range(eff):
            e = b.m.read_reg(0x10 + i)
            pat, dur = e & 0xFFFF, (e >> 16) & 0xFF
            if pat == 0 or not 1 <= dur <= 4 or rnd.random() < 0.3:
                await b.set_entry(i, rnd.randint(1, 0xFFFF), rnd.randint(1, 4), junk=rnd.random() < 0.3)
        if rnd.random() < 0.5:
            await b.wr(rnd.choice([2, 3, 4, 5, 0x0A, 0x20, 0x50, 0x7F]), rnd.getrandbits(32))
        oneshot = rnd.random() < 0.5
        await b.ctrl(1 | (oneshot << 1))
        await b.idle(rnd.randint(50, 900))
        for _ in range(rnd.randint(0, 2)):
            await b.rd(rnd.choice([0, 1, 2, 3, 4, 0x10, 0x10 + rnd.randrange(16), 0x05, 0x30]))
        if oneshot:
            await b.run_until_done(20000)
            assert await b.rd(3, strict=True) == 4
            assert await b.rd(2, strict=True) == eff - 1
        elif rnd.random() < 0.7:
            await b.ctrl(0)
            await b.idle(20)
            assert await b.rd(3, strict=True) == 0
            await b.rd(4, strict=True)
    await b.stop_if_active()
    await b.finish()
