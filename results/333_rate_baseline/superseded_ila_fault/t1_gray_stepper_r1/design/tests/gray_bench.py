"""cocotb bench for t1_gray_stepper_top, checked against model.py (lock-step, per cycle)."""
import random
import sys
from collections import deque
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

# must equal the parameters passed by the pytest entry
PARAMS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=400, BUILD_STAMP=0,
              DEBOUNCE_CYCLES=20, TICK_CYCLES=2)
D = PARAMS["DEBOUNCE_CYCLES"]
T = PARAMS["TICK_CYCLES"]


def g2b(g):
    b = 0
    while g:
        b ^= g
        g >>= 1
    return b


def b2g(b):
    return b ^ (b >> 1)


def xor8(bs):
    r = 0
    for x in bs:
        r ^= x
    return r


def enc(cmd, addr, data=0):
    body = bytes([cmd, addr]) + data.to_bytes(4, "little")
    return bytes([0xA5]) + body + bytes([xor8(body)])


def dec(rb):
    assert len(rb) == 7, f"response length {len(rb)}: {bytes(rb).hex()}"
    assert rb[0] == 0x5A, f"bad sync {bytes(rb).hex()}"
    assert xor8(rb[1:6]) == rb[6], f"bad response checksum {bytes(rb).hex()}"
    return rb[1], int.from_bytes(bytes(rb[2:6]), "little")


def byte_bits(b, stop=1):
    return [0] + [(b >> i) & 1 for i in range(8)] + [stop]


def make_clock(sig):
    try:
        return Clock(sig, 10, unit="ns")
    except TypeError:
        return Clock(sig, 10, units="ns")


class Bench:
    def __init__(self, dut, tol=1):
        self.dut = dut
        self.tol = tol
        self.C = PARAMS["CLKS_PER_BIT"]
        self.m = model.Model(**PARAMS)
        self.btn = 0
        self.sw = 0
        self.rstn = 0
        self.txq = deque()
        self.cyc = 0
        self.nocmp = False
        self.compare = True
        self.rh = deque(maxlen=tol + 1)
        self.mh = deque(maxlen=2 * tol + 1)
        self.led = 0
        self.last_led = None
        self.prev_ml = None
        self.last15 = 0
        self.allow_jump = False
        self.pending = None
        self.rx = None
        self.rx_bytes = []
        self.cur_low = 0
        self.first_low = None
        self.clear_logs()

    # ---------------------------------------------------------------- helpers
    def clear_logs(self):
        self.ev_r = []
        self.ev_m = []
        self.chg = []
        self.rise15 = None
        self.fall15 = None

    def mled(self):
        return self.m.read_reg(0) | (0x8000 if (self.m.read_reg(2) & 1) else 0)

    def reset_hist(self):
        self.rh.clear()
        self.mh.clear()
        ml = self.mled()
        self.mh.append(ml)
        self.prev_ml = ml

    def apply_pending(self):
        if self.pending is not None:
            reg, val = self.pending
            self.m.write_reg(reg, val)
            self.pending = None
            self.allow_jump = False
            self.reset_hist()

    async def start(self):
        d = self.dut
        d.BTNU.value = 0
        d.SW.value = 0
        d.CPU_RESETN.value = 0
        d.UART_TXD_IN.value = 1
        cocotb.start_soon(make_clock(d.CLK100MHZ).start())
        await self.reset()

    async def reset(self, n=4):
        self.rstn = 0
        self.btn = 0
        self.sw = 0
        self.txq.clear()
        self.rx = None
        self.pending = None
        self.allow_jump = False
        for _ in range(n):
            await self.cycle()
        self.rstn = 1
        self.clear_logs()
        self.reset_hist()
        for _ in range(6):
            await self.cycle()

    async def cycle(self):
        d = self.dut
        d.BTNU.value = self.btn
        d.SW.value = self.sw
        d.CPU_RESETN.value = self.rstn
        d.UART_TXD_IN.value = self.txq.popleft() if self.txq else 1
        await RisingEdge(d.CLK100MHZ)
        await Timer(1, "ns")
        self.cyc += 1
        self.m.step({"BTNU": self.btn, "SW": self.sw, "CPU_RESETN": self.rstn})
        led = int(d.LED.value)
        rxd = int(d.UART_RXD_OUT.value)
        self.led = led
        ml = self.mled()
        assert (led >> 10) & 0x1F == 0, f"LED[14:10] not 0: {led:#06x}"
        # change monitor (a reset clears BIN in one go: not a step)
        if self.last_led is not None and (led & 0x3FF) != (self.last_led & 0x3FF):
            x = (led ^ self.last_led) & 0x3FF
            if not self.allow_jump and self.rstn:
                assert bin(x).count("1") == 1, f"cycle {self.cyc}: LED[9:0] changed {x:#x}"
            nb = g2b(led & 0x3FF)
            ob = g2b(self.last_led & 0x3FF)
            self.ev_r.append(self.cyc)
            self.chg.append((self.cyc, nb, (nb - ob) % 1024))
        if self.prev_ml is not None and (ml & 0x3FF) != (self.prev_ml & 0x3FF):
            self.ev_m.append(self.cyc)
        l15 = (led >> 15) & 1
        if l15 and not self.last15:
            self.rise15 = self.cyc
        if self.last15 and not l15:
            self.fall15 = self.cyc
        self.last15 = l15
        self.last_led = led
        self.prev_ml = ml
        self.mh.append(ml)
        self.rh.append(led)
        # pending write reconciliation (uart write whose effect time is not known)
        if self.pending is not None:
            reg, val = self.pending
            hit = False
            if reg == 2 and l15 != (self.m.read_reg(2) & 1):
                hit = True
            elif reg == 1 and (led & 0x3FF) != (ml & 0x3FF):
                hit = True
            if hit:
                self.apply_pending()
                ml2 = self.mled()
                if reg == 1:
                    assert (led & 0x3FF) == (ml2 & 0x3FF), \
                        f"BIN write: LED {led:#x} model {ml2:#x}"
                self.rh.clear()
                self.mh.clear()
                self.mh.append(ml2)
                self.prev_ml = ml2
        if self.compare and not self.nocmp and len(self.rh) == self.rh.maxlen:
            assert self.rh[0] in self.mh, (
                f"cycle {self.cyc}: LED {self.rh[0]:#06x} not in model window "
                f"{[hex(x) for x in self.mh]}")
        self.rx_step(rxd)

    async def idle(self, n):
        for _ in range(n):
            await self.cycle()

    async def drain(self):
        await self.idle(D + 8)

    async def hold_btn(self, n):
        self.btn = 1
        await self.idle(n)
        self.btn = 0

    async def press(self, n=None, gap=None):
        await self.hold_btn(D + 4 if n is None else n)
        await self.idle(D + 8 if gap is None else gap)

    async def pattern(self, pat):
        for lvl, n in pat:
            self.btn = lvl
            await self.idle(n)
        self.btn = 0

    async def wait_event(self, maxc=3000):
        n = len(self.chg)
        for _ in range(maxc):
            await self.cycle()
            if len(self.chg) > n:
                return self.chg[-1]
        raise AssertionError("no LED step seen")

    # ------------------------------------------------------------------- UART
    def rx_step(self, v):
        if v == 0:
            self.cur_low += 1
        else:
            if self.cur_low and self.first_low is None:
                self.first_low = self.cur_low
            self.cur_low = 0
        C = self.C
        if self.rx is None:
            if v == 0:
                self.rx = [0, []]
            return
        st = self.rx
        st[0] += 1
        off = st[0] - C // 2
        if off >= 0 and off % C == 0:
            idx = off // C
            if idx == 0:
                if v != 0:
                    self.rx = None
            elif idx <= 8:
                st[1].append(v)
            else:
                assert v == 1, "response byte with low stop bit"
                self.rx_bytes.append(sum(bit << i for i, bit in enumerate(st[1])))
                self.rx = None

    async def send_bits(self, bits, pending=None, nresp=7, extra=0):
        C = self.C
        for v in bits:
            self.txq.extend([v] * C)
        self.rx_bytes = []
        self.rx = None
        self.first_low = None
        self.cur_low = 0
        self.compare = False
        self.pending = pending
        self.allow_jump = bool(pending and pending[0] == 1)
        limit = (len(bits) + 130) * C
        n = 0
        if nresp:
            while len(self.rx_bytes) < nresp and n < limit:
                await self.cycle()
                n += 1
        else:
            for _ in range(len(bits) * C + extra):
                await self.cycle()
        self.apply_pending()
        self.compare = True
        self.reset_hist()
        await self.idle(3 * C)
        return list(self.rx_bytes)

    async def send(self, req, pending=None, nresp=7):
        bits = []
        for byte in req:
            bits += byte_bits(byte)
        return await self.send_bits(bits, pending, nresp)

    async def raw_read(self, addr):
        rb = await self.send(enc(1, addr))
        return dec(rb)

    async def raw_write(self, addr, val, pending=None):
        rb = await self.send(enc(2, addr, val), pending)
        return dec(rb)

    async def win_rd(self, off, check=True, expect=None):
        st, val = await self.raw_read(0x80 + off)
        assert st == 0, f"window read {off:#x} status {st}"
        if check:
            exp = self.m.read_reg(off)
            assert val == exp, f"reg {off} read {val:#x} model {exp:#x}"
        if expect is not None:
            assert val == expect, f"reg {off} read {val:#x} expected {expect:#x}"
        if off == 2:
            assert (val & 1) == ((self.led >> 15) & 1), "LED[15] != AUTO"
        return val

    async def win_wr(self, off, val):
        st, _ = await self.raw_write(0x80 + off, val, pending=(off, val))
        assert st == 0, f"window write {off:#x} status {st}"


def check_grid(b, t0, period, tend):
    """auto steps occur exactly every `period` clocks from t0 (a press may add events)."""
    s = set(b.ev_r)
    k = 0
    while t0 + period * (k + 1) < tend - period:
        assert t0 + period * k in s, f"missing auto step at {t0 + period * k}"
        k += 1
    return k


# ===================================================================== tests
# req: REQ-16, REQ-17, REQ-18, REQ-19, REQ-22, REQ-23, REQ-26, REQ-29, REQ-33, REQ-35, REQ-43, REQ-44, REQ-45
@cocotb.test()
async def test_reset_and_defaults(dut):
    b = Bench(dut)
    await b.start()
    assert b.led == 0
    await b.win_rd(0, expect=0)
    await b.win_rd(1, expect=0)
    await b.win_rd(2, expect=0)
    await b.win_rd(3, expect=250)
    await b.win_rd(4, expect=0)
    for off in (5, 6, 0x10, 0x7F):
        await b.win_rd(off, expect=0)
    rb = await b.send(enc(1, 0x00))
    idle_le = (0x47524159).to_bytes(4, "little")
    exp = bytes([0x5A, 0]) + idle_le + bytes([xor8([0] + list(idle_le))])
    assert bytes(rb) == exp, bytes(rb).hex()
    st, v = await b.raw_read(0x01)
    assert st == 0 and (v >> 16) == 1, f"shell version {v:#x}"
    st, v = await b.raw_read(0x02)
    assert st == 0 and v == PARAMS["BUILD_STAMP"]
    await b.idle(50)


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-11, REQ-12, REQ-26
@cocotb.test()
async def test_button_steps(dut):
    b = Bench(dut, tol=1)
    await b.start()
    for k in range(1, 4):
        t_press = b.cyc + 1
        await b.hold_btn(D + 4)
        await b.drain()
        assert g2b(b.led & 0x3FF) == k
        assert b.led == b2g(k)
        assert len(b.chg) == k
        lat = b.chg[-1][0] - t_press
        assert D <= lat <= D + 8, f"latency {lat}"
        await b.idle(2)
    await b.win_rd(4, expect=3)
    await b.win_rd(1, expect=3)
    # down
    b.sw = 0x8000
    await b.idle(6)
    await b.win_rd(2, expect=0x100)
    await b.press()
    assert g2b(b.led & 0x3FF) == 2
    await b.win_rd(4, expect=4)
    # wrap 1023 -> 0 (up) and 0 -> 1023 (down)
    b.sw = 0
    await b.idle(6)
    await b.win_wr(1, 1023)
    assert b.led == b2g(1023)
    await b.press()
    assert b.led == 0, f"LED after 1023 up: {b.led:#x}"
    b.sw = 0x8000
    await b.idle(6)
    await b.press()
    assert b.led == b2g(1023), f"LED after 0 down: {b.led:#x}"
    await b.win_rd(1, expect=1023)
    await b.win_rd(0, expect=b2g(1023))
    await b.win_rd(4, expect=6)


# req: REQ-05, REQ-40
@cocotb.test()
async def test_debounce_short(dut):
    b = Bench(dut, tol=1)
    await b.start()
    for L in (1, 2, D // 2, D - 3, D - 2, D - 1):
        await b.hold_btn(L)
        await b.drain()
        assert b.led == 0, f"pulse {L} gave a step"
    await b.win_rd(4, expect=0)
    await b.win_rd(1, expect=0)
    # a low glitch inside a long high level: the level was not stable, then stable D+6 -> one step
    await b.pattern([(1, D // 2), (0, 1), (1, D + 6), (0, D + 8)])
    await b.idle(4)
    await b.win_rd(4)
    # exactly DEBOUNCE_CYCLES (reading: "stable DEBOUNCE_CYCLES clocks") and just above
    n0 = len(b.chg)
    await b.hold_btn(D)
    await b.drain()
    await b.hold_btn(D + 1)
    await b.drain()
    await b.win_rd(1)
    await b.win_rd(4)
    assert len(b.chg) >= n0 + 1


# req: REQ-06, REQ-02, REQ-05
@cocotb.test()
async def test_bounce(dut):
    b = Bench(dut, tol=1)
    await b.start()
    press_pat = [(1, 3), (0, 2), (1, 1), (0, 4), (1, 2), (0, 1), (1, D + 10),
                 (0, 2), (1, 3), (0, 1), (1, 2), (0, D + 10)]
    await b.pattern(press_pat)
    await b.idle(10)
    assert b.led == b2g(1), f"bounced press: {b.led:#x}"
    await b.win_rd(4, expect=1)
    await b.pattern(press_pat)
    await b.idle(10)
    assert b.led == b2g(2)
    await b.win_rd(4, expect=2)
    await b.win_rd(1, expect=2)


# req: REQ-07, REQ-14, REQ-25, REQ-28, REQ-36, REQ-41, REQ-10
@cocotb.test()
async def test_auto_period(dut):
    b = Bench(dut, tol=2)
    await b.start()
    N = 7
    P = N * T
    await b.win_wr(3, N)
    await b.win_rd(3, expect=N)
    await b.idle(60)
    assert len(b.ev_r) == 0, "step with AUTO=0"
    await b.win_wr(2, 1)
    assert b.rise15 is not None and ((b.led >> 15) & 1) == 1
    first = b.ev_r[0]
    assert P - 3 <= first - b.rise15 <= P + 3, f"first auto step after {first - b.rise15}"
    for i in range(1, len(b.ev_r)):
        assert b.ev_r[i] - b.ev_r[i - 1] == P, f"auto interval {b.ev_r[i] - b.ev_r[i - 1]}"
    assert len(b.ev_r) >= 10
    # direction is the live SW[15] at each step
    sw = 0
    e = await b.wait_event()
    prev = e[0]
    for k in range(8):
        await b.idle(5)
        sw ^= 1
        b.sw = sw << 15
        e = await b.wait_event()
        assert e[0] - prev == P
        assert e[2] == (1023 if sw else 1), f"step {k} delta {e[2]} sw {sw}"
        prev = e[0]
    b.sw = 0
    await b.idle(6)
    await b.win_wr(2, 0)
    assert b.fall15 is not None and (b.led >> 15) == 0
    evs = [e for e in b.ev_r if b.rise15 <= e <= b.fall15]
    for i in range(1, len(evs)):
        assert evs[i] - evs[i - 1] == P
    n = len(b.ev_r)
    await b.idle(3 * P)
    assert len(b.ev_r) == n, "step after AUTO cleared"
    await b.win_rd(4, expect=len(b.ev_r) & 0xFFFF)
    await b.win_rd(1)


# req: REQ-08, REQ-14, REQ-25, REQ-28
@cocotb.test()
async def test_rate_zero(dut):
    b = Bench(dut, tol=2)
    await b.start()
    await b.win_wr(3, 0)
    await b.win_wr(2, 1)
    assert (b.led >> 15) == 1
    await b.idle(40 * T + 300)
    assert len(b.ev_r) == 0, "automatic step with RATE=0"
    await b.win_rd(4, expect=0)
    await b.win_rd(2, expect=1)
    await b.win_wr(2, 0)
    assert (b.led >> 15) == 0
    # AUTO=0 with RATE nonzero: also no step
    await b.win_wr(3, 3)
    await b.idle(100)
    assert len(b.ev_r) == 0


# req: REQ-09, REQ-10, REQ-37, REQ-38, REQ-07
@cocotb.test()
async def test_auto_button_interplay(dut):
    b = Bench(dut, tol=2)
    await b.start()
    N = 7
    P = N * T
    await b.win_wr(3, N)
    await b.win_wr(2, 1)
    t0 = b.ev_r[0]
    # press period 57 = 4*14+1: the press phase against the automatic period sweeps every clock
    # (two inputs in one clock: includes the press whose step lands on the automatic step's clock)
    for k in range(P + 2):
        await b.hold_btn(D + 4)
        await b.idle(57 - (D + 4))
    await b.win_wr(2, 0)
    await b.idle(30)
    kk = check_grid(b, t0, P, b.fall15)
    assert kk > 40
    lim = b.fall15 - 6
    er = [e for e in b.ev_r if e < lim]
    em = [e for e in b.ev_m if e < lim]
    assert len(er) == len(em), f"events rtl {len(er)} model {len(em)}"
    for x, y in zip(er, em):
        assert abs(x - y) <= 2, f"event time rtl {x} model {y}"
    # every RTL event is one step: STEPS == number of LED changes, BIN == the same
    await b.win_rd(4, expect=len(b.ev_r) & 0xFFFF)
    await b.win_rd(1, expect=len(b.ev_r) & 0x3FF)
    assert len(b.ev_r) > kk + P


# req: REQ-11, REQ-12, REQ-13, REQ-15, REQ-29
@cocotb.test()
async def test_steps_wrap_sweep(dut):
    b = Bench(dut)
    await b.start()
    b.nocmp = True
    await b.win_wr(3, 1)
    await b.win_wr(2, 1)
    NA = 65536 + 20
    while len(b.ev_r) < NA:
        await b.cycle()
    b.sw = 0x8000
    await b.idle(5)
    ib = len(b.chg)
    while len(b.chg) < ib + 1100:
        await b.cycle()
    await b.win_wr(2, 0)
    await b.idle(10)
    tot = len(b.chg)
    up = {((c[1] - c[2]) % 1024, c[1]) for c in b.chg[:ib] if c[2] == 1}
    down = {((c[1] - c[2]) % 1024, c[1]) for c in b.chg[ib + 2:] if c[2] == 1023}
    assert all(c[2] in (1, 1023) for c in b.chg)
    assert len(up) == 1024, f"up pairs {len(up)}"
    assert len(down) == 1024, f"down pairs {len(down)}"
    assert (1023, 0) in up and (0, 1023) in down
    await b.win_rd(4, check=False, expect=tot & 0xFFFF)
    await b.win_rd(1, check=False, expect=b.chg[-1][1])
    await b.win_rd(0, check=False, expect=b2g(b.chg[-1][1]))
    assert tot > 65536 + 1000


# req: REQ-22, REQ-23, REQ-24, REQ-25, REQ-26, REQ-27, REQ-28, REQ-29, REQ-30, REQ-31, REQ-32, REQ-39, REQ-47, REQ-48
@cocotb.test()
async def test_shell_registers(dut):
    b = Bench(dut, tol=1)
    await b.start()
    for v in (0x3FF, 0, 0x155, 0x2AA, 0x200, 1):
        await b.win_wr(1, v)
        assert b.led == b2g(v), f"LED {b.led:#x} after BIN={v:#x}"
        await b.win_rd(1, expect=v)
        await b.win_rd(0, expect=b2g(v))
    await b.win_wr(1, 0xFFFFFC00)
    await b.win_rd(1, expect=0)
    await b.win_wr(1, 0x12345)
    await b.win_rd(1, expect=0x345)
    await b.win_rd(0, expect=b2g(0x345))
    # STEPS unchanged by a BIN write, counts presses
    await b.press()
    await b.press()
    await b.win_rd(4, expect=2)
    await b.win_wr(1, 7)
    await b.win_rd(4, expect=2)
    # GRAY and STEPS writes ignored
    await b.win_wr(0, 0x3FF)
    await b.win_rd(1, expect=7)
    await b.win_rd(0, expect=b2g(7))
    await b.win_wr(4, 0xFFFF)
    await b.win_rd(4, expect=2)
    await b.win_wr(4, 0)
    await b.win_rd(4, expect=2)
    # RATE
    await b.win_wr(3, 0xABCD)
    await b.win_rd(3, expect=0xABCD)
    await b.win_wr(3, 0xFFFFFFFF)
    await b.win_rd(3, expect=0xFFFF)
    await b.win_wr(3, 0x12345678)
    await b.win_rd(3, expect=0x5678)
    await b.win_wr(3, 0)
    await b.win_rd(3, expect=0)
    # CTRL (RATE=0, so AUTO does not step)
    await b.win_wr(2, 0xFFFFFFFF)
    await b.win_rd(2, expect=1)
    assert (b.led >> 15) == 1
    await b.win_wr(2, 0x100)
    await b.win_rd(2, expect=0)
    assert (b.led >> 15) == 0
    await b.win_wr(2, 0xFFFFFFFE)
    await b.win_rd(2, expect=0)
    await b.win_wr(2, 1)
    b.sw = 0x8000
    await b.idle(6)
    await b.win_rd(2, expect=0x101)
    await b.win_wr(2, 0)
    await b.win_rd(2, expect=0x100)
    b.sw = 0x7FFF
    await b.idle(6)
    await b.win_rd(2, expect=0)
    # unmapped window offsets: read 0, writes ignored and not errors
    for off in (5, 6, 0x20, 0x7F):
        await b.win_rd(off, expect=0)
        await b.win_wr(off, 0xFFFFFFFF)
        await b.win_rd(off, expect=0)
    await b.win_rd(1, expect=7)
    await b.win_rd(3, expect=0)
    await b.win_rd(4, expect=2)
    await b.win_rd(2, expect=0)
    rng = random.Random(cocotb.RANDOM_SEED)
    for _ in range(6):
        v = rng.randrange(1024)
        await b.win_wr(1, v)
        await b.win_rd(0, expect=b2g(v))
        assert b.led == b2g(v)


# req: REQ-16, REQ-17, REQ-18, REQ-19, REQ-20, REQ-21, REQ-49, REQ-50
@cocotb.test()
async def test_reset_behaviour(dut):
    b = Bench(dut, tol=2)
    await b.start()
    N = 7
    P = N * T
    await b.win_wr(3, N)
    await b.win_wr(1, 5)
    await b.win_wr(2, 1)
    await b.raw_write(0x03, 0x1234)
    await b.send(bytes([0xA5, 0x01, 0x00, 0, 0, 0, 0, 0x00]))  # bad checksum, counted in STATUS
    await b.wait_event()
    await b.idle(9)
    await b.press()
    await b.press()
    # asynchronous assertion: a glitch shorter than a clock, no clock edge inside it
    dut.CPU_RESETN.value = 0
    await Timer(3, "ns")
    assert int(dut.LED.value) == 0, "LED not cleared by asynchronous reset"
    dut.CPU_RESETN.value = 1
    b.m.reset()
    b.reset_hist()
    b.clear_logs()
    b.last_led = 0
    b.last15 = 0
    await b.idle(8)
    assert b.led == 0
    await b.win_rd(1, expect=0)
    await b.win_rd(2, expect=0)
    await b.win_rd(3, expect=250)
    await b.win_rd(4, expect=0)
    await b.win_rd(0, expect=0)
    st, v = await b.raw_read(0x03)
    assert v == 0, "SCRATCH not reset"
    st, v = await b.raw_read(0x04)
    assert v == 0, f"STATUS not reset {v:#x}"
    # counters restart: the first auto step comes a full period after AUTO is set
    await b.win_wr(3, N)
    await b.win_wr(2, 1)
    assert b.ev_r and P - 3 <= b.ev_r[0] - b.rise15 <= P + 3, f"{b.ev_r[:2]} {b.rise15}"
    await b.win_wr(2, 0)
    # reset in the middle of a press: no step after release
    await b.reset()
    await b.hold_btn(D // 2 + 3)
    b.rstn = 0
    await b.idle(3)
    b.rstn = 1
    await b.idle(D * 3)
    assert b.led == 0 and len(b.ev_r) == 0
    # long reset, released at a different clock phase
    await b.win_wr(1, 9)
    b.rstn = 0
    await b.idle(5)
    await Timer(5, "ns")
    dut.CPU_RESETN.value = 1
    b.rstn = 1
    await b.idle(10)
    await b.win_rd(1, check=False, expect=0)
    await b.win_rd(3, check=False, expect=250)


# req: REQ-33, REQ-34, REQ-35, REQ-42, REQ-30, REQ-31
@cocotb.test()
async def test_shell_protocol(dut):
    b = Bench(dut, tol=1)
    await b.start()
    C = b.C
    # worked bytes: write SCRATCH
    rb = await b.send(bytes([0xA5, 0x02, 0x03, 0x78, 0x56, 0x34, 0x12, 0x09]))
    assert bytes(rb) == bytes.fromhex("5A007856341208"), bytes(rb).hex()
    # baud rate: response byte 0x5A starts with start bit + D0 = 2 low bit times
    assert b.first_low is not None and abs(b.first_low - 2 * C) <= 1, f"low run {b.first_low}"
    rb = await b.send(bytes([0xA5, 0x01, 0x03, 0, 0, 0, 0, 0x02]))
    assert bytes(rb) == bytes.fromhex("5A007856341208"), bytes(rb).hex()
    st, v = await b.raw_read(0x00)
    assert st == 0 and v == 0x47524159, f"ID {v:#x}"
    st, v = await b.raw_write(0x04, 0)
    assert st == 0 and v == 0
    # bad checksum
    rb = await b.send(bytes([0xA5, 0x01, 0x00, 0, 0, 0, 0, 0x55]))
    assert bytes(rb) == bytes.fromhex("5A010000000001"), bytes(rb).hex()
    # bad command
    rb = await b.send(enc(0x03, 0x00))
    assert dec(rb)[0] == 2
    # bad address
    rb = await b.send(enc(1, 0x06))
    assert dec(rb) == (3, 0)
    rb = await b.send(enc(1, 0x7F))
    assert dec(rb) == (3, 0)
    # read-only writes
    rb = await b.send(enc(2, 0x00, 0x12345678))
    assert bytes(rb) == bytes.fromhex("5A040000000004"), bytes(rb).hex()
    rb = await b.send(enc(2, 0x01, 0))
    assert dec(rb)[0] == 4
    # window offsets 0x05.. are never an error from the shell, read 0, writes ignored
    for addr in (0x85, 0xA0, 0xFF):
        st, v = await b.raw_read(addr)
        assert (st, v) == (0, 0)
        st, _ = await b.raw_write(addr, 0xDEADBEEF)
        assert st == 0
        st, v = await b.raw_read(addr)
        assert (st, v) == (0, 0)
    st, v = await b.raw_read(0x04)
    assert st == 0
    assert (v & 0xFF) == 1, f"checksum errors {v:#x}"
    assert ((v >> 8) & 0xFF) == 5, f"request errors {v:#x}"
    # timeout: a part frame is dropped without answer after TIMEOUT_CYCLES
    bits = []
    for byte in (0xA5, 0x01, 0x00):
        bits += byte_bits(byte)
    rb = await b.send_bits(bits, nresp=0, extra=PARAMS["TIMEOUT_CYCLES"] + 12 * C)
    assert rb == [], "answer to a partial frame"
    st, v = await b.raw_read(0x00)
    assert (st, v) == (0, 0x47524159)
    # framing error: a byte with a low stop bit abandons the frame, no answer
    bits = byte_bits(0xA5) + byte_bits(0x01, stop=0) + [1] * 4
    rb = await b.send_bits(bits, nresp=0, extra=6 * C)
    assert rb == []
    await b.idle(4 * 10 * C)
    st, v = await b.raw_read(0x00)
    assert (st, v) == (0, 0x47524159)
    st, v = await b.raw_read(0x04)
    assert ((v >> 16) & 0xFF) >= 1, f"framing errors {v:#x}"
    assert ((v >> 24) & 0xFF) >= 1, f"timeouts {v:#x}"
    st, v = await b.raw_write(0x04, 0xFFFFFFFF)
    assert st == 0 and v == 0
    st, v = await b.raw_read(0x04)
    assert (st, v) == (0, 0)
    for val in (0, 0xFFFFFFFF, 0xA5A5A5A5):
        await b.raw_write(0x03, val)
        st, v = await b.raw_read(0x03)
        assert (st, v) == (0, val)


# req: REQ-03, REQ-04, REQ-26, REQ-36
@cocotb.test()
async def test_dir_and_sw(dut):
    b = Bench(dut, tol=1)
    await b.start()
    # other switches do not matter; only SW[15]
    b.sw = 0x7FFF
    await b.idle(6)
    await b.win_rd(2, expect=0)
    await b.press()
    assert g2b(b.led & 0x3FF) == 1
    b.sw = 0x8000
    await b.idle(6)
    await b.win_rd(2, expect=0x100)
    await b.press()
    assert g2b(b.led & 0x3FF) == 0
    b.sw = 0xFFFF
    await b.idle(6)
    await b.press()
    assert g2b(b.led & 0x3FF) == 1023
    b.sw = 0x0001
    await b.idle(6)
    await b.press()
    assert g2b(b.led & 0x3FF) == 0
    # SW[15] changes during the debounce time: the live value at the step is used
    b.btn = 1
    await b.idle(5)
    b.sw = 0x8000
    await b.idle(D + 10)
    b.btn = 0
    await b.drain()
    assert g2b(b.led & 0x3FF) == 1023
    await b.win_rd(4, expect=5)


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-24, REQ-25, REQ-28, REQ-36, REQ-37, REQ-38, REQ-39
@cocotb.test()
async def test_random_traffic(dut):
    rng = random.Random(cocotb.RANDOM_SEED)
    b = Bench(dut, tol=2)
    await b.start()

    def auto_on():
        return bool(b.m.read_reg(2) & 1)

    def active():
        return auto_on() and b.m.read_reg(3) != 0

    for it in range(36):
        op = rng.choice(["press", "press", "bounce", "sw", "wr_bin", "wr_rate",
                         "auto_on", "auto_off", "rd", "idle", "rd_safe"])
        if op == "press":
            await b.hold_btn(rng.choice([1, 3, D - 1, D, D + 3, D + 30]))
            await b.idle(rng.randrange(0, 2 * D))
        elif op == "bounce":
            pat = []
            for _ in range(rng.randrange(1, 5)):
                pat += [(1, rng.randrange(1, 6)), (0, rng.randrange(1, 6))]
            pat += [(1, D + rng.randrange(0, 10)), (0, D + 8)]
            await b.pattern(pat)
        elif op == "sw":
            await b.idle(1)
            b.sw = rng.choice([0, 0x8000, 0x7FFF, 0xFFFF])
            await b.idle(rng.randrange(4, 12))
        elif op == "wr_bin":
            if not auto_on():
                await b.drain()
                await b.win_wr(1, rng.randrange(1 << 10) | (rng.randrange(1 << 22) << 10))
        elif op == "wr_rate":
            if not auto_on():
                await b.drain()
                await b.win_wr(3, rng.choice([0, 1, 2, 5, 11, 0xFFFF, rng.randrange(1 << 16)]))
        elif op == "auto_on":
            if not auto_on():
                await b.drain()
                if b.m.read_reg(3) > 20:
                    await b.win_wr(3, rng.choice([0, 3, 7]))
                await b.win_wr(2, rng.choice([1, 0x101, 0xFFFFFFFF]))
        elif op == "auto_off":
            if auto_on():
                await b.win_wr(2, rng.choice([0, 0x100, 0xFFFFFFFE]))
        elif op == "rd":
            await b.drain()
            if not active():
                await b.win_rd(rng.choice([0, 1, 2, 3, 4]))
            else:
                await b.win_rd(rng.choice([2, 3]))
        elif op == "rd_safe":
            await b.drain()
            await b.win_rd(rng.choice([5, 0x30, 0x7F]), expect=0)
        else:
            await b.idle(rng.randrange(1, 60))
    if auto_on():
        await b.win_wr(2, 0)
    await b.drain()
    for off in range(5):
        await b.win_rd(off)
