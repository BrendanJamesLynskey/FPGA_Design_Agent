"""cocotb bench for t1_bcd_updown_top, checked cycle by cycle against model.py.

Reading choices (spec gaps, named here):
  * LED "follows count within 1 clock": the DUT LED must equal the model count of this clock or of the
    previous clock (a registered LED is accepted; one clock early is not).
  * "accepted in the same clock": two buttons raised in the same clock are accepted in the same clock;
    raised one clock apart they are accepted in different clocks and both act.
  * the display phase is not compared with the model (the release synchroniser shifts it): the digits,
    their order, blanking and the 2^REFRESH_BITS dwell are decoded from the pins.
  * outputs may read X before the first reset has taken effect; X is tolerated only while not strict.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402,F401
from model import Model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

PARAMS = dict(CLKS_PER_BIT=12, TIMEOUT_CYCLES=2000, BUILD_STAMP=0,
              DEBOUNCE_CYCLES=12, REFRESH_BITS=4)
D = PARAMS["DEBOUNCE_CYCLES"]
CPB = PARAMS["CLKS_PER_BIT"]
RB = PARAMS["REFRESH_BITS"]
P = 1 << RB
STEPS = (1, 2, 5, 10)
# segments a..g, a = bit 6 (on = 1)
SEG = {0: 0b1111110, 1: 0b0110000, 2: 0b1101101, 3: 0b1111001, 4: 0b0110011,
       5: 0b1011011, 6: 0b1011111, 7: 0b1110000, 8: 0b1111111, 9: 0b1111011}
SEG_PINS = ("CA", "CB", "CC", "CD", "CE", "CF", "CG")
DESIGN_ID = 0x42434455  # "BCDU", MSB first


def _frame(cmd, addr, data):
    body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
    chk = 0
    for x in body:
        chk ^= x
    return bytes([0xA5]) + body + bytes([chk])


class Bench:
    def __init__(self, dut, sw=0):
        self.d = dut
        self.m = Model(**PARAMS)
        self.inp = {"CPU_RESETN": 0, "BTNU": 0, "BTND": 0, "SW": sw, "UART_TXD_IN": 1}
        self.applied = {}
        self.strict = False
        self.trace = []
        self.prev_led = 0
        self.led = 0
        self.an = 0xFF
        self.seg = 0
        self.info = {}

    # ------------------------------------------------------------------ clocking
    def _drive(self):
        for k, v in self.inp.items():
            if self.applied.get(k) != v:
                getattr(self.d, k).value = v
                self.applied[k] = v

    def _iv(self, sig, default):
        """int value of a pin; X/Z is accepted (as default) only while not strict."""
        v = sig.value
        if v.is_resolvable:
            return int(v)
        assert not self.strict, f"{sig._name} is X/Z after reset"
        return default

    async def start(self):
        cocotb.start_soon(Clock(self.d.CLK100MHZ, 10, "ns").start())
        await self.reset_dut()

    async def reset_dut(self):
        self.strict = False
        self.inp.update(BTNU=0, BTND=0, CPU_RESETN=0)
        for _ in range(4):
            await self.tick()
        self.inp["CPU_RESETN"] = 1
        for _ in range(8):
            await self.tick()
        self.strict = True

    async def tick(self, **kw):
        if kw:
            self.inp.update(kw)
        self._drive()
        d = self.d
        await RisingEdge(d.CLK100MHZ)
        await Timer(1, "ns")
        out = self.m.step(dict(self.inp))
        led = self._iv(d.LED, 0)
        an = self._iv(d.AN, 0xFF)
        seg = 0
        for k, nm in enumerate(SEG_PINS):
            seg |= (1 - self._iv(getattr(d, nm), 1)) << (6 - k)
        dp = self._iv(d.DP, 1)
        self.trace.append(self._iv(d.UART_RXD_OUT, 1))
        assert led >> 14 == 0, f"LED[15:14] not 0: {led:#x}"
        assert led <= 9999, f"LED shows count above 9999: {led}"
        assert an >> 4 == 0xF, f"AN[7:4] not dark: {an:#x}"
        assert dp == 1, "DP not held high"
        if self.strict:
            assert led in (out["LED"], self.prev_led), \
                f"LED {led} != model {out['LED']} (prev {self.prev_led})"
        self.prev_led = out["LED"]
        self.led, self.an, self.seg = led, an, seg
        return out

    async def idle(self, n):
        for _ in range(n):
            await self.tick()

    async def set_sw(self, v):
        for _ in range(5):
            await self.tick(SW=v)

    # ------------------------------------------------------------------ expectations (spec level)
    def snap(self):
        return (self.m.count, self.m.wraps, STEPS[(self.inp["SW"] >> 1) & 3])

    def verify(self, s, dirn):
        c0, w0, st = s
        if dirn == 0:
            ec, ew = c0, w0
        else:
            e = c0 + dirn * st
            ec = e % 10000
            ew = (w0 + (1 if (e < 0 or e >= 10000) else 0)) & 0xFF
        assert self.m.count == ec, f"model count {self.m.count} != spec {ec}"
        assert self.m.wraps == ew, f"model wraps {self.m.wraps} != spec {ew}"
        assert self.led == ec, f"LED {self.led} != spec count {ec}"

    # ------------------------------------------------------------------ buttons
    async def press(self, u=0, d=0, hold=None):
        hold = D + 8 if hold is None else hold
        for _ in range(hold):
            await self.tick(BTNU=u, BTND=d)
        for _ in range(D + 8):
            await self.tick(BTNU=0, BTND=0)

    async def press_expect(self, u=0, d=0, hold=None):
        s = self.snap()
        await self.press(u, d, hold)
        self.verify(s, 1 if (u and not d) else (-1 if (d and not u) else 0))

    async def pulse(self, btn, w, gap=None):
        for _ in range(w):
            await self.tick(**{btn: 1})
        for _ in range(D + 8 if gap is None else gap):
            await self.tick(**{btn: 0})

    async def bounce(self, btn, pat_press, pat_release):
        for i, dur in enumerate(pat_press):
            for _ in range(dur):
                await self.tick(**{btn: 1 if i % 2 == 0 else 0})
        for _ in range(D + 10):
            await self.tick(**{btn: 1})
        for i, dur in enumerate(pat_release):
            for _ in range(dur):
                await self.tick(**{btn: 0 if i % 2 == 0 else 1})
        for _ in range(D + 8):
            await self.tick(**{btn: 0})

    # ------------------------------------------------------------------ shell over UART
    async def send_byte(self, b):
        bits = [0] + [(b >> i) & 1 for i in range(8)] + [1]
        for bit in bits:
            for _ in range(CPB):
                await self.tick(UART_TXD_IN=bit)

    async def recv(self, mark):
        tr = self.trace

        async def at(i):
            while len(tr) <= i:
                await self.tick(UART_TXD_IN=1)
            return tr[i]

        i = mark
        limit = mark + 40 * 10 * CPB
        while await at(i) == 1:
            i += 1
            assert i < limit, "no response from the shell"
        starts = [i]
        vals = []
        pos = i
        for n in range(7):
            assert await at(pos + CPB // 2) == 0, "start bit not low"
            v = 0
            for k in range(8):
                v |= (await at(pos + CPB * (k + 1) + CPB // 2)) << k
            assert await at(pos + CPB * 9 + CPB // 2) == 1, "stop bit not high"
            vals.append(v)
            if n < 6:
                j = pos + CPB * 9 + CPB // 2
                lim = j + 4 * CPB
                while await at(j) == 1:
                    j += 1
                    assert j < lim, "gap inside response too long"
                pos = j
                starts.append(j)
        run = 0
        while await at(i + run) == 0:
            run += 1
        chk = 0
        for x in vals[1:6]:
            chk ^= x
        assert vals[0] == 0x5A, f"bad response sync {vals[0]:#x}"
        assert vals[6] == chk, "bad response checksum"
        self.info = {"low_run": run,
                     "gaps": [starts[k + 1] - starts[k] for k in range(6)]}
        return vals[1], int.from_bytes(bytes(vals[2:6]), "little")

    async def txn(self, cmd, addr, data=0):
        req = _frame(cmd, addr, data)
        self.strict = False
        mark = 0
        for i, b in enumerate(req):
            if i == 7:
                mark = len(self.trace)
            await self.send_byte(b)
        st, val = await self.recv(mark)
        for _ in range(3):
            await self.tick(UART_TXD_IN=1)
        return st, val

    async def sh_read(self, addr):
        st, val = await self.txn(1, addr)
        self.strict = True
        return st, val

    async def sh_write(self, addr, val):
        st, v = await self.txn(2, addr, val)
        self.strict = True
        return st, v

    async def win_read(self, off):
        st, val = await self.sh_read(0x80 + off)
        assert st == 0, f"read window {off:#x}: status {st}"
        return val

    async def win_write(self, off, val):
        prev = self.m.count
        st, _ = await self.txn(2, 0x80 + off, val)
        assert st == 0, f"write window {off:#x}: status {st}"
        self.m.write_reg(off, val)
        self.strict = True
        if off == 0:
            exp = val if val <= 9999 else prev
            assert self.m.count == exp, "model COUNT write differs from spec"
        if off == 2:
            assert self.m.wraps == 0
        await self.tick()
        await self.tick()
        assert self.led == self.m.count, f"LED {self.led} != count {self.m.count} after write"

    async def check_regs(self):
        c = self.m.count
        v = await self.win_read(0)
        assert v == c and v >> 14 == 0, f"COUNT {v} != {c}"
        v = await self.win_read(1)
        assert v == int(f"{c:04d}", 16) and v >> 16 == 0, f"BCD {v:#x} for count {c}"
        v = await self.win_read(2)
        assert v == self.m.wraps, f"WRAPS {v} != {self.m.wraps}"
        v = await self.win_read(3)
        assert v == STEPS[(self.inp["SW"] >> 1) & 3], f"STEP {v}"

    # ------------------------------------------------------------------ display decode
    async def observe_display(self, count, scans=3):
        n = scans * 4 * P + P
        log = []
        for _ in range(n):
            await self.tick()
            log.append((self.an & 0xF, self.seg))
        s = str(count)
        nd = len(s)
        for an, seg in log:
            lit = [i for i in range(4) if not (an >> i) & 1]
            assert len(lit) <= 1, f"more than one digit lit: {an:#x}"
            if lit:
                sel = lit[0]
                assert sel < nd, f"digit {sel} lit for count {count} (leading zero not blanked)"
                digit = int(s[nd - 1 - sel])
                assert seg == SEG[digit], f"count {count} digit {sel}: seg {seg:#09b} != {SEG[digit]:#09b}"
        runs = []
        for i, (an, _) in enumerate(log):
            if runs and runs[-1][0] == an:
                runs[-1][1] += 1
            else:
                runs.append([an, 1, i])
        inner = runs[1:-1]
        assert len(inner) >= 4
        for an, ln, _ in inner:
            assert ln % P == 0, f"run of {ln} clocks is not a multiple of 2^REFRESH_BITS"
            if an != 0xF:
                assert ln == P, f"digit lit for {ln} clocks, expected {P}"
        lits = [[i for i in range(4) if not (an >> i) & 1][0] for an, _, _ in runs if an != 0xF]
        for a, c in zip(lits, lits[1:]):
            assert c == (a + 1) % nd, f"digit order {a} -> {c} for {nd} digits"
        assert set(lits) == set(range(nd)), f"digits seen {set(lits)}"
        st0 = [st for an, _, st in runs if an == 0xE]
        for a, c in zip(st0, st0[1:]):
            assert c - a == 4 * P, f"scan period {c - a}, expected {4 * P}"


async def _setup(dut, sw=0):
    b = Bench(dut, sw=sw)
    await b.start()
    return b


# ====================================================================================== tests

# req: REQ-15, REQ-29, REQ-39, REQ-30, REQ-35, REQ-36, REQ-41
@cocotb.test()
async def test_reset_values(dut):
    b = await _setup(dut)
    assert b.led == 0
    assert await b.win_read(0) == 0
    assert await b.win_read(1) == 0
    assert await b.win_read(2) == 0
    assert await b.win_read(3) == 1
    await b.check_regs()
    await b.observe_display(0, scans=2)


# req: REQ-21, REQ-30
@cocotb.test()
async def test_shell_wraps_step_id(dut):
    rng = random.Random(7)
    b = await _setup(dut)
    st, v = await b.sh_read(0x00)
    assert st == 0 and v == DESIGN_ID, f"design id {v:#x}"
    for code in range(4):  # REQ-20/43: the step value, not the raw SW code; other SW bits ignored
        sw = (code << 1) | (rng.getrandbits(14) << 2 & 0xFFF8) | rng.getrandbits(1)
        sw = (sw & ~0b110 & 0xFFFF) | (code << 1)
        await b.set_sw(sw)
        v = await b.win_read(3)
        assert v == STEPS[code], f"STEP {v} for SW[2:1]={code}"
        assert v == b.m.read_reg(3)
    await b.set_sw(0)
    await b.press_expect(d=1)  # 0 -> 9999, WRAPS 1
    assert await b.win_read(2) == 1
    await b.win_write(2, 0x55)  # any write sets 0
    assert await b.win_read(2) == 0
    await b.press_expect(u=1)  # 9999 -> 0, WRAPS 1
    assert await b.win_read(2) == 1
    await b.win_write(2, 0xFFFFFFFF)
    assert await b.win_read(2) == 0
    await b.press_expect(d=1)
    await b.win_write(2, 0)
    assert await b.win_read(2) == 0
    await b.press_expect(u=1)
    # writes to the RO registers are ignored
    c0 = b.m.count
    await b.win_write(3, 7)
    assert await b.win_read(3) == 1
    await b.win_write(1, 0x1234)
    assert await b.win_read(1) == int(f"{c0:04d}", 16)
    assert await b.win_read(0) == c0
    assert await b.win_read(2) == 1


# req: REQ-16, REQ-17, REQ-18, REQ-35, REQ-36, REQ-42, REQ-30
@cocotb.test()
async def test_shell_count_bcd(dut):
    b = await _setup(dut)
    await b.press_expect(d=1)  # WRAPS = 1, count 9999
    exp = b.m.count
    seq = [0, 7, 1234, 9999, 5678, 9990, 10000, 10001, 16384, 65535, 0x10005, 0xFFFFFFFF, 0x2710, 42]
    for v in seq:
        await b.win_write(0, v)
        if v <= 9999:
            exp = v
        got = await b.win_read(0)
        assert got == exp and got >> 14 == 0, f"COUNT after write {v}: {got}, expected {exp}"
        assert b.led == exp
        if v <= 9999 and v in (0, 7, 1234, 9999, 5678, 42):
            bcd = await b.win_read(1)
            assert bcd == int(f"{exp:04d}", 16) and bcd >> 16 == 0, f"BCD {bcd:#x}"
    assert await b.win_read(2) == 1, "COUNT write changed WRAPS"


# req: REQ-31, REQ-32, REQ-33, REQ-30
@cocotb.test()
async def test_shell_unmapped(dut):
    b = await _setup(dut)
    await b.press_expect(d=1)
    await b.win_write(0, 1234)
    for off in (4, 5, 0x10, 0x3F, 0x7F):
        st, v = await b.sh_read(0x80 + off)
        assert st == 0 and v == 0, f"offset {off:#x} reads {v:#x} status {st}"
    for off, val in ((4, 0xFFFFFFFF), (0x20, 5), (0x7F, 0x1234)):
        st, _ = await b.sh_write(0x80 + off, val)
        assert st == 0
        b.m.write_reg(off, val)
    assert await b.win_read(0) == 1234
    assert await b.win_read(2) == 1
    assert await b.win_read(1) == 0x1234


# req: REQ-25
@cocotb.test()
async def test_uart_baud(dut):
    b = await _setup(dut)
    st, v = await b.sh_read(0x00)
    assert st == 0 and v == DESIGN_ID
    # response byte 0x5A: start bit + data bit 0 are both low = 2 bit times
    assert abs(b.info["low_run"] - 2 * CPB) <= 1, f"low run {b.info['low_run']}"
    for g in b.info["gaps"]:
        assert 10 * CPB - 1 <= g <= 11 * CPB, f"byte spacing {g} clocks, expected {10 * CPB}"
    await b.win_write(0, 4321)
    assert await b.win_read(0) == 4321


# req: REQ-03, REQ-20, REQ-43, REQ-01, REQ-02
@cocotb.test()
async def test_step_select(dut):
    b = await _setup(dut)
    for code in range(4):
        await b.set_sw((code << 1) | (0xA5A0 & 0xFFF8))
        assert await b.win_read(3) == STEPS[code]
        await b.win_write(0, 1234)
        await b.press_expect(u=1)
        assert b.m.count == 1234 + STEPS[code]
        await b.press_expect(d=1)
        await b.press_expect(d=1)
        assert b.m.count == 1234 - STEPS[code]
        await b.press_expect(u=1)
        assert await b.win_read(0) == 1234


# req: REQ-01, REQ-02
@cocotb.test()
async def test_press_up_down(dut):
    b = await _setup(dut)
    await b.win_write(0, 100)
    for code in range(4):
        await b.set_sw(code << 1)
        for _ in range(3):
            await b.press_expect(u=1)
        for _ in range(2):
            await b.press_expect(d=1)
    assert b.m.count == 100 + 3 * 18 - 2 * 18
    assert await b.win_read(0) == 118


# req: REQ-01, REQ-02
@cocotb.test()
async def test_press_latency(dut):
    b = await _setup(dut)
    first = None
    for i in range(D + 12):
        await b.tick(BTNU=1)
        if first is None and b.led != 0:
            first = i
    # model: count updates on clock D+3 (index D+2); a registered LED shows it one clock later
    assert first in (D + 2, D + 3), f"count first visible after {first + 1 if first is not None else None} clocks"
    for _ in range(D + 8):
        await b.tick(BTNU=0)
    assert b.led == 1


# req: REQ-01
@cocotb.test()
async def test_hold_no_repeat(dut):
    b = await _setup(dut)
    await b.set_sw(0b100)  # step 5
    await b.press_expect(u=1, hold=8 * D)
    assert b.m.count == 5
    await b.press_expect(d=1, hold=8 * D)
    assert b.m.count == 0
    await b.press_expect(u=1, hold=3 * D)
    assert b.m.count == 5


# req: REQ-07, REQ-26, REQ-27, REQ-06
@cocotb.test()
async def test_wrap_up_down(dut):
    b = await _setup(dut)
    await b.set_sw(0b110)  # step 10
    await b.win_write(0, 9995)
    await b.press_expect(u=1)
    assert b.m.count == 5 and b.m.wraps == 1
    assert await b.win_read(2) == 1
    await b.win_write(0, 3)
    await b.press_expect(d=1)
    assert b.m.count == 9993 and b.m.wraps == 2
    await b.win_write(0, 9990)
    await b.press_expect(u=1)  # exactly 10000 -> 0
    assert b.m.count == 0 and b.m.wraps == 3
    await b.set_sw(0b100)  # step 5
    await b.win_write(0, 5)
    await b.press_expect(d=1)  # 5 - 5 = 0, no wrap
    assert b.m.count == 0 and b.m.wraps == 3
    await b.set_sw(0)  # step 1
    await b.press_expect(d=1)
    assert b.m.count == 9999 and b.m.wraps == 4
    await b.press_expect(u=1)
    assert b.m.count == 0 and b.m.wraps == 5
    await b.win_write(0, 9999)
    await b.press_expect(d=1)  # 9998, no wrap
    assert b.m.wraps == 5
    assert await b.win_read(2) == 5
    assert await b.win_read(0) == 9998


# req: REQ-08, REQ-09, REQ-27
@cocotb.test()
async def test_wraps_8bit(dut):
    b = await _setup(dut)
    # count 0, step 1: down wraps, up wraps; alternate so every press wraps
    for i in range(255):
        await b.press_expect(d=1) if i % 2 == 0 else await b.press_expect(u=1)
    assert b.m.wraps == 255
    assert await b.win_read(2) == 255
    await b.press_expect(u=1)  # 256th wrap
    assert b.m.wraps == 0
    assert await b.win_read(2) == 0, "WRAPS did not go from 255 to 0"
    await b.press_expect(d=1)
    assert await b.win_read(2) == 1
    assert await b.win_read(0) == b.m.count


# req: REQ-04
@cocotb.test()
async def test_debounce_short_pulse(dut):
    b = await _setup(dut)
    await b.set_sw(0b010)  # step 2
    for btn in ("BTNU", "BTND"):
        for w in range(1, D):
            s = b.snap()
            await b.pulse(btn, w)
            b.verify(s, 0)
        # a level of D or D+1 clocks sits on the accept boundary: only the model decides
        for w in (D, D + 1):
            await b.pulse(btn, w)
        s = b.snap()
        await b.pulse(btn, D + 4)
        b.verify(s, 1 if btn == "BTNU" else -1)
        # two short highs split by a low clock never add up
        s = b.snap()
        for _ in range(D - 2):
            await b.tick(**{btn: 1})
        await b.tick(**{btn: 0})
        for _ in range(D - 2):
            await b.tick(**{btn: 1})
        for _ in range(D + 8):
            await b.tick(**{btn: 0})
        b.verify(s, 0)
    # short low glitch inside a held high does not retrigger
    s = b.snap()
    for _ in range(D + 8):
        await b.tick(BTNU=1)
    await b.tick(BTNU=0)
    for _ in range(D + 8):
        await b.tick(BTNU=1)
    for _ in range(D + 8):
        await b.tick(BTNU=0)
    b.verify(s, 1)


# req: REQ-05, REQ-01, REQ-02
@cocotb.test()
async def test_bounce_single_press(dut):
    b = await _setup(dut)
    await b.set_sw(0b100)  # step 5
    pats = [([2, 1, 3, 1, 2, 2, 1, 3, 1, 2, 1, 1, 3, 2, 1], [1, 2, 1, 1, 3, 1, 2]),
            ([1, 1, 1, 1, 1, 1, 1], [3, 3, 3, 3, 3]),
            ([3, 2, 3, 2, 3, 2, 3, 2, 3], [1])]
    for btn, dirn in (("BTNU", 1), ("BTND", -1), ("BTNU", 1), ("BTND", -1)):
        for pp, pr in pats:
            s = b.snap()
            await b.bounce(btn, pp, pr)
            b.verify(s, dirn)
    assert await b.win_read(0) == b.m.count


# req: REQ-48, REQ-49
@cocotb.test()
async def test_simultaneous_presses(dut):
    b = await _setup(dut)
    # reading: "same clock" = both raised in the same clock; one clock apart they are two accepted presses
    await b.press_expect(u=1, d=1)  # count 0: unchanged, no wrap
    assert b.m.count == 0 and b.m.wraps == 0
    assert await b.win_read(2) == 0
    await b.win_write(0, 5)
    await b.press_expect(u=1, d=1)
    assert b.m.count == 5
    await b.win_write(0, 9999)  # up would wrap here
    await b.press_expect(u=1, d=1)
    assert b.m.count == 9999 and b.m.wraps == 0
    assert await b.win_read(0) == 9999
    assert await b.win_read(2) == 0
    await b.set_sw(0b110)  # step 10
    await b.win_write(0, 0)
    await b.press_expect(u=1, d=1, hold=3 * D)
    assert await b.win_read(2) == 0
    await b.set_sw(0)
    await b.win_write(0, 0)
    for k in (1, 2, 3):
        # BTND first, BTNU k clocks later: 0 -> 9999 (wrap) -> 0 (wrap)
        w0 = b.m.wraps
        for _ in range(k):
            await b.tick(BTND=1, BTNU=0)
        for _ in range(D + 8):
            await b.tick(BTND=1, BTNU=1)
        for _ in range(D + 10):
            await b.tick(BTND=0, BTNU=0)
        assert b.m.count == 0 and b.m.wraps == w0 + 2, f"stagger {k}: {b.m.count} {b.m.wraps}"
        assert b.led == 0
        # BTNU first: 0 -> 1 -> 0, no wrap
        w0 = b.m.wraps
        for _ in range(k):
            await b.tick(BTND=0, BTNU=1)
        for _ in range(D + 8):
            await b.tick(BTND=1, BTNU=1)
        for _ in range(D + 10):
            await b.tick(BTND=0, BTNU=0)
        assert b.m.count == 0 and b.m.wraps == w0
    assert await b.win_read(2) == b.m.wraps


# req: REQ-10, REQ-11, REQ-28, REQ-13, REQ-12
@cocotb.test()
async def test_display_digits(dut):
    b = await _setup(dut)
    await b.observe_display(0)
    for v in (7, 10, 99, 100, 999, 1000, 1234, 5050, 9000, 8001, 9999, 0):
        await b.win_write(0, v)
        await b.observe_display(v)
    await b.win_write(0, 10000)  # ignored: display keeps showing 0
    await b.observe_display(0, scans=2)


# req: REQ-14, REQ-06
@cocotb.test()
async def test_led_binary(dut):
    b = await _setup(dut)
    for v in (0, 1, 255, 1023, 4096, 8191, 9999, 5000):
        await b.win_write(0, v)
        assert b.led == v and b.led & 0xC000 == 0, f"LED {b.led} for count {v}"
    await b.win_write(0, 0x3FFF)  # 16383 is above 9999: ignored
    assert b.led == 5000


# req: REQ-37, REQ-38, REQ-15, REQ-29, REQ-39
@cocotb.test()
async def test_reset_async(dut):
    d = dut
    b = await _setup(dut)
    await b.set_sw(0b110)  # step 10
    st, _ = await b.sh_write(0x03, 0x12345678)  # shell SCRATCH
    assert st == 0
    await b.win_write(0, 9995)
    await b.press_expect(u=1)
    await b.win_write(0, 1234)
    assert await b.win_read(2) == 1
    # a reset pulse that sees no clock edge at all: only an asynchronous reset can act
    d.CPU_RESETN.value = 0
    b.applied["CPU_RESETN"] = 0
    await Timer(1, "ns")
    assert int(d.LED.value) == 0, "reset did not clear the count without a clock edge"
    await Timer(1, "ns")
    d.CPU_RESETN.value = 1
    b.applied["CPU_RESETN"] = 1
    b.strict = False
    b.m.reset()
    await b.idle(10)
    b.strict = True
    assert await b.win_read(0) == 0
    assert await b.win_read(1) == 0
    assert await b.win_read(2) == 0
    assert await b.win_read(3) == 10  # STEP follows the switches, not reset
    st, v = await b.sh_read(0x03)
    assert v == 0, f"shell SCRATCH {v:#x} after reset"
    # a long reset, asserted between clock edges
    await b.win_write(0, 4321)
    await b.press_expect(d=1)
    d.CPU_RESETN.value = 0
    b.applied["CPU_RESETN"] = 0
    await Timer(1, "ns")
    assert int(d.LED.value) == 0
    b.inp["CPU_RESETN"] = 0
    b.strict = False
    for _ in range(3):
        await b.tick()
    await b.tick(SW=0b010)  # switches change during reset
    for _ in range(3):
        await b.tick()
    await b.tick(CPU_RESETN=1)
    await b.idle(10)
    b.strict = True
    await b.check_regs()
    assert b.m.count == 0 and b.m.wraps == 0
    assert await b.win_read(3) == 2


# req: REQ-38
@cocotb.test()
async def test_reset_release_phases(dut):
    d = dut
    b = await _setup(dut)
    for extra in (0, 3, 8):
        b.strict = False
        b.inp["CPU_RESETN"] = 0
        for _ in range(3):
            await b.tick()
        # release between clock edges at three phases of the clock
        await Timer(extra, "ns") if extra else None
        d.CPU_RESETN.value = 1
        b.applied["CPU_RESETN"] = 1
        b.inp["CPU_RESETN"] = 1
        await b.idle(10)
        b.strict = True
        s = b.snap()
        await b.press_expect(u=1)
        assert b.m.count == 1 and s[0] == 0
        assert await b.win_read(0) == 1


# req: REQ-40, REQ-15, REQ-29, REQ-39
@cocotb.test()
async def test_reset_debounce_levels(dut):
    d = dut
    b = await _setup(dut)
    await b.set_sw(0b110)  # step 10
    for btn, exp_count, exp_wraps in (("BTNU", 10, 0), ("BTND", 9990, 1)):
        await b.reset_dut()
        for _ in range(D + 8):
            await b.tick(**{btn: 1})
        assert b.led == exp_count, f"{btn}: count {b.led}"
        d.CPU_RESETN.value = 0
        b.applied["CPU_RESETN"] = 0
        await Timer(1, "ns")
        assert int(d.LED.value) == 0
        b.inp["CPU_RESETN"] = 0
        b.strict = False
        for _ in range(4):
            await b.tick()
        # release with the button still held: the debounced level restarts from 0, so the held level is a new press
        for _ in range(2 * D + 20):
            await b.tick(CPU_RESETN=1)
        assert b.m.count == exp_count and b.led == exp_count, \
            f"{btn}: debounced level not cleared by reset (count {b.led})"
        for _ in range(D + 10):
            await b.tick(**{btn: 0})
        b.strict = True
        await b.tick()
        assert await b.win_read(0) == exp_count
        assert await b.win_read(2) == exp_wraps


# req: REQ-41, REQ-43, REQ-20
@cocotb.test()
async def test_step_no_reset(dut):
    b = await _setup(dut, sw=0b110)
    assert await b.win_read(3) == 10, "STEP after reset must follow the switches"
    b.inp["SW"] = 0b100
    await b.reset_dut()
    assert await b.win_read(3) == 5
    await b.set_sw(0b000)
    assert await b.win_read(3) == 1
    await b.set_sw(0b110)
    await b.press_expect(u=1)
    assert b.m.count == 10


# req: REQ-22, REQ-23, REQ-24, REQ-44, REQ-45, REQ-46, REQ-47, REQ-50
@cocotb.test()
async def test_top_ports_present(dut):
    for nm in ("CLK100MHZ", "CPU_RESETN", "BTNU", "BTND", "SW", "LED", "CA", "CB", "CC", "CD",
               "CE", "CF", "CG", "DP", "AN", "UART_TXD_IN", "UART_RXD_OUT"):
        assert hasattr(dut, nm), f"top has no port {nm}"
    for nm, val in PARAMS.items():  # parameters, where the simulator exposes them
        try:
            h = getattr(dut, nm)
            got = int(h.value)
        except Exception:
            continue
        assert got == val, f"parameter {nm} = {got}, run override {val}"


# req: REQ-01, REQ-02, REQ-04, REQ-05, REQ-07, REQ-26, REQ-27, REQ-18, REQ-42, REQ-16, REQ-17, REQ-19, REQ-20, REQ-31, REQ-32, REQ-33, REQ-34, REQ-48, REQ-49, REQ-06
@cocotb.test()
async def test_random_traffic(dut):
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    rng = random.Random(seed)
    b = await _setup(dut)
    classes = ["zero", "one", "max", "over", "over1", "rand", "rand32", "near_top", "near_bot", "b16383"]
    for it in range(36):
        a = rng.choice(["sw", "up", "down", "both", "short", "bounce", "wr_count", "wr_count", "wr_wraps",
                        "rd", "rd", "wr_ro", "near", "idle", "hold"])
        if a == "sw":
            await b.set_sw(rng.getrandbits(16))
        elif a == "up":
            await b.press_expect(u=1, hold=D + 8 + rng.randrange(20))
        elif a == "down":
            await b.press_expect(d=1, hold=D + 8 + rng.randrange(20))
        elif a == "both":
            await b.press_expect(u=1, d=1, hold=D + 8 + rng.randrange(10))
        elif a == "hold":
            await b.press_expect(u=rng.randrange(2), d=0, hold=4 * D)
        elif a == "short":
            btn = rng.choice(["BTNU", "BTND"])
            s = b.snap()
            await b.pulse(btn, rng.randrange(1, D))
            b.verify(s, 0)
        elif a == "bounce":
            btn = rng.choice(["BTNU", "BTND"])
            n1 = rng.choice([3, 5, 7, 9])
            n2 = rng.choice([1, 3, 5])
            s = b.snap()
            await b.bounce(btn, [rng.randrange(1, 4) for _ in range(n1)],
                           [rng.randrange(1, 4) for _ in range(n2)])
            b.verify(s, 1 if btn == "BTNU" else -1)
        elif a == "wr_count":
            c = rng.choice(classes)
            v = {"zero": 0, "one": 1, "max": 9999, "over": 10000, "over1": 10001,
                 "rand": rng.randrange(10000), "rand32": rng.getrandbits(32),
                 "near_top": 9990 + rng.randrange(10), "near_bot": rng.randrange(10),
                 "b16383": 16383}[c]
            await b.win_write(0, v)
        elif a == "near":
            await b.win_write(0, rng.choice([9999, 9998, 9995, 0, 1, 4]))
        elif a == "wr_wraps":
            await b.win_write(2, rng.getrandbits(32))
        elif a == "wr_ro":
            off = rng.choice([1, 3, 4, rng.randrange(4, 0x80)])
            await b.win_write(off, rng.getrandbits(32))
        elif a == "rd":
            off = rng.choice([0, 1, 2, 3, rng.randrange(4, 0x80)])
            v = await b.win_read(off)
            assert v == b.m.read_reg(off), f"read {off:#x}: {v:#x} != {b.m.read_reg(off):#x}"
        else:
            await b.idle(rng.randrange(1, 60))
    await b.check_regs()
