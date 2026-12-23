"""cocotb bench for t1_press_classifier_top: RTL against model.py (the blind reference model).

Lock-step: the bench steps the model once per RTL clock with the same BTNC / CPU_RESETN values and compares LED and
the shell-read registers at quiescent points (button stable for longer than the debounce and latency).  Timing
claims with a window (press_to_led within 3 clocks) are checked with the tolerance the spec gives.
"""
import inspect
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model as refmodel  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import ClockCycles, RisingEdge, Timer  # noqa: E402

PARAMS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=500, BUILD_STAMP=0x1234ABCD,
              DEBOUNCE_CYCLES=10, LONG_CYCLES=1000, TICK_CYCLES=4)
CPB = PARAMS["CLKS_PER_BIT"]
TMO = PARAMS["TIMEOUT_CYCLES"]
DEB = PARAMS["DEBOUNCE_CYCLES"]
LONG = PARAMS["LONG_CYCLES"]
TICK = PARAMS["TICK_CYCLES"]
WIN = 0x80
DESIGN_ID = 0x50525343


def xor8(bs):
    r = 0
    for x in bs:
        r ^= x
    return r


def encode_request(cmd, addr, data=0):
    body = bytes([cmd, addr]) + data.to_bytes(4, "little")
    return bytes([0xA5]) + body + bytes([xor8(body)])


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = refmodel.Model(**PARAMS)
        self.cycle = 0
        self.sched = {}
        self.led_watch = None
        self.last_out = {"LED": 0, "UART_RXD_OUT": 1}
        self.led = 0
        self.rxd = 1
        self.rec = False
        self.hist = []
        self.hist_base = 0
        self.watch = False
        self.pending_fall = None
        self.frame_end = 0
        self.resp_wait = 0

    # ------------------------------------------------------------------ setup
    def start_clock(self):
        c = Clock(self.dut.CLK100MHZ, 10, "ns").start()
        if inspect.iscoroutine(c):
            c = cocotb.start_soon(c)
        self.clk_task = c

    def stop_clock(self):
        t = self.clk_task
        if hasattr(t, "cancel"):
            t.cancel()
        else:
            t.kill()

    @classmethod
    async def start(cls, dut):
        b = cls(dut)
        dut.BTNC.value = 0
        dut.UART_TXD_IN.value = 1
        dut.CPU_RESETN.value = 0
        b.start_clock()
        await RisingEdge(dut.CLK100MHZ)
        await Timer(1, "ns")
        for _ in range(4):
            await b.tick(btn=0, rx=1, rstn=0)
        await b.tick(rstn=1)
        return b

    # ------------------------------------------------------------------ clocking
    async def tick(self, btn=None, rx=None, rstn=None):
        d = self.dut
        if btn is None:
            btn = self.sched.pop(self.cycle, None)
        inp = {}
        if btn is not None:
            d.BTNC.value = btn
            inp["BTNC"] = btn
        if rx is not None:
            d.UART_TXD_IN.value = rx
        if rstn is not None:
            d.CPU_RESETN.value = rstn
            inp["CPU_RESETN"] = rstn
        await RisingEdge(d.CLK100MHZ)
        await Timer(1, "ns")
        self.last_out = self.m.step(inp)
        self.cycle += 1
        self.led = int(d.LED.value)
        prev = self.rxd
        self.rxd = int(d.UART_RXD_OUT.value)
        assert self.led & 0xFC == 0, f"LED[7:2] not 0: {self.led:#06x}"
        if self.led_watch is not None:
            assert self.led == self.led_watch, f"LED changed while held: {self.led:#06x} vs {self.led_watch:#06x}"
        if self.rec:
            self.hist.append(self.rxd)
        if self.watch and prev == 1 and self.rxd == 0 and self.pending_fall is None:
            self.pending_fall = self.cycle

    async def ticks(self, n, btn=None):
        for i in range(n):
            await self.tick(btn=btn if i == 0 else None, rx=1)

    async def idle(self, n, btn=None):
        """n clocks; the first applies btn; long stretches use the fast path (no per-clock checks)."""
        if n <= 0:
            return
        await self.tick(btn=btn)
        n -= 1
        if n >= 8 and not self.sched and self.led_watch is None and not self.rec:
            await ClockCycles(self.dut.CLK100MHZ, n)
            await Timer(1, "ns")
            for _ in range(n):
                self.last_out = self.m.step({})
            self.cycle += n
            self.led = int(self.dut.LED.value)
            self.rxd = int(self.dut.UART_RXD_OUT.value)
            assert self.led & 0xFC == 0, f"LED[7:2] not 0: {self.led:#06x}"
        else:
            for _ in range(n):
                await self.tick()

    def read_led(self):
        return int(self.dut.LED.value)

    def check_led(self, tag=""):
        # the model's LED is rebuilt from its current state: a shell write after the last step changes SHORT_COUNT
        # without a step, so the cached step result may be stale
        exp = ((self.m.read_reg(0) & 0xFF) << 8) | (self.last_out["LED"] & 0xFF)
        got = self.read_led()
        assert got == exp, f"{tag} LED {got:#06x} != model {exp:#06x}"

    async def press(self, n, settle=None):
        """BTNC high for exactly n clocks then low, settle clocks, LED compared with the model."""
        await self.idle(n, btn=1)
        await self.idle(DEB + 12 if settle is None else settle, btn=0)
        self.check_led(f"press({n})")

    # ------------------------------------------------------------------ UART shell
    async def rx_byte(self, limit=4000):
        n = 0
        while self.pending_fall is None:
            await self.tick(rx=1)
            n += 1
            assert n < limit, "no response from the shell"
        f = self.pending_fall
        self.pending_fall = None
        self.watch = False
        samples = []
        for i in range(10):
            target = f + CPB // 2 + i * CPB
            while self.cycle < target:
                await self.tick(rx=1)
            samples.append(self.hist[target - self.hist_base - 1])
        assert samples[0] == 0, "start bit"
        assert samples[9] == 1, "stop bit (framing)"
        v = 0
        for i in range(8):
            v |= samples[1 + i] << i
        self.watch = True
        return v, f

    async def transact(self, cmd, addr, data=0, gap=0, partial=None, resp=True):
        req = encode_request(cmd, addr, data)
        if partial is not None:
            req = req[:partial]
        levels = []
        for i, byte in enumerate(req):
            for bit in [0] + [(byte >> j) & 1 for j in range(8)] + [1]:
                levels += [bit] * CPB
            if i < len(req) - 1:
                levels += [1] * gap
        self.hist = []
        self.hist_base = self.cycle
        self.rec = True
        self.watch = True
        self.pending_fall = None
        for lv in levels:
            await self.tick(rx=lv)
        self.frame_end = self.cycle
        if not resp:
            self.rec = False
            self.watch = False
            await self.ticks(2)
            return None
        frame = []
        first_fall = None
        for _ in range(7):
            v, f = await self.rx_byte()
            if first_fall is None:
                first_fall = f
            frame.append(v)
        self.resp_wait = first_fall - self.frame_end
        self.rec = False
        self.watch = False
        self.pending_fall = None
        assert frame[0] == 0x5A, f"response sync {frame[0]:#x}"
        assert xor8(frame[1:6]) == frame[6], "response checksum"
        status = frame[1]
        rdata = int.from_bytes(bytes(frame[2:6]), "little")
        await self.ticks(CPB)
        return status, rdata

    async def sh_read(self, addr, gap=0):
        return await self.transact(1, addr, 0, gap=gap)

    async def sh_write(self, addr, val):
        return await self.transact(2, addr, val)

    async def rd(self, off, expect=True):
        st, v = await self.sh_read(WIN + off)
        assert st == 0, f"read window {off:#x}: status {st}"
        if expect:
            exp = self.m.read_reg(off)
            assert v == exp, f"reg {off:#x}: RTL {v:#x} model {exp:#x}"
        return v

    async def wr(self, off, val):
        st, _ = await self.sh_write(WIN + off, val)
        assert st == 0, f"write window {off:#x}: status {st}"
        self.m.write_reg(off, val)

    async def check_regs(self):
        for off in range(4):
            await self.rd(off)


def rng_for(tag):
    base = getattr(cocotb, "RANDOM_SEED", 1) or 1
    return random.Random(base * 7919 + tag)


# =========================================================================== tests
# req: REQ-12, REQ-13, REQ-15, REQ-20, REQ-21, REQ-22, REQ-30, REQ-31
@cocotb.test()
async def test_reset_values(dut):
    b = await Bench.start(dut)
    assert b.read_led() == 0
    assert int(dut.UART_RXD_OUT.value) == 1
    for off in range(4):
        v = await b.rd(off)
        assert v == 0, f"reset value of reg {off}: {v:#x}"
    st, v = await b.sh_read(0x00)
    assert st == 0 and v == DESIGN_ID


# req: REQ-16, REQ-18, REQ-13, REQ-15, REQ-21, REQ-22
@cocotb.test()
async def test_design_id_and_unmapped(dut):
    b = await Bench.start(dut)
    st, v = await b.sh_read(0x00)
    assert (st, v) == (0, DESIGN_ID), f"design id {v:#x}"
    assert v.to_bytes(4, "big") == b"PRSC"
    st, v = await b.sh_read(0x02)
    assert (st, v) == (0, PARAMS["BUILD_STAMP"]), "BUILD_STAMP parameter takes effect"
    await b.press(40)
    await b.press(LONG + 20)
    await b.check_regs()
    # unmapped window offsets read 0, writes to them and to RO registers are ignored
    for off in (4, 5, 0x10, 0x3F, 0x7F):
        st, v = await b.sh_read(WIN + off)
        assert (st, v) == (0, 0), f"unmapped {off:#x} read {st},{v:#x}"
    for off in (4, 0x20, 0x7F, 2, 3):
        st, _ = await b.sh_write(WIN + off, 0xFFFFFFFF)
        assert st == 0
        b.m.write_reg(off, 0xFFFFFFFF)
    for off in (4, 0x20, 0x7F):
        st, v = await b.sh_read(WIN + off)
        assert (st, v) == (0, 0)
    await b.check_regs()
    b.check_led("after ignored writes")
    assert await b.rd(0) == 1 and await b.rd(1) == 1


# req: REQ-01
@cocotb.test()
async def test_debounce(dut):
    b = await Bench.start(dut)
    # pulses shorter than DEBOUNCE_CYCLES (differing for fewer than DEB consecutive clocks) never register
    for p in (1, 2, 5, DEB - 1):
        await b.idle(p, btn=1)
        await b.idle(DEB + 12, btn=0)
        b.check_led(f"glitch {p}")
        assert b.read_led() == 0, f"glitch of {p} clocks registered"
    # restarting counter: DEB-2 high, 1 low, repeatedly
    for _ in range(4):
        await b.idle(DEB - 2, btn=1)
        await b.idle(1, btn=0)
    await b.idle(DEB + 12, btn=0)
    assert b.read_led() == 0, "bouncing input registered"
    await b.check_regs()
    # a pulse of exactly DEB clocks is accepted (one SHORT press)
    await b.idle(DEB, btn=1)
    await b.idle(DEB + 12, btn=0)
    b.check_led("pulse DEB")
    assert (b.read_led() & 0xFF03) == 0x0101, f"pulse of DEB clocks: LED {b.read_led():#06x}"
    # bounce on the press edge and on the release edge: one press only
    await b.idle(3, btn=1)
    await b.idle(2, btn=0)
    await b.idle(4, btn=1)
    await b.idle(DEB - 2, btn=0)
    await b.idle(120, btn=1)
    await b.idle(DEB - 2, btn=0)
    await b.idle(30, btn=1)
    await b.idle(DEB - 2, btn=0)
    await b.idle(30, btn=1)
    await b.idle(DEB + 20, btn=0)
    b.check_led("bounce press")
    await b.check_regs()
    assert await b.rd(0) == 2


# req: REQ-22, REQ-15, REQ-01
@cocotb.test()
async def test_status_register(dut):
    b = await Bench.start(dut)
    assert await b.rd(3) == 0
    # held: the level bit is 1; bits [2:1] mirror LED[1:0] (and the model)
    await b.idle(DEB + 20, btn=1)
    v = await b.rd(3)
    assert (v & 1) == 1 and (v >> 3) == 0, f"STATUS while held {v:#x}"
    assert ((v >> 1) & 3) == (b.read_led() & 3) == 0
    await b.idle(DEB + 20, btn=0)          # the hold was long (a UART read took > LONG_CYCLES): a LONG press
    v = await b.rd(3)
    assert v == 0b100 and ((v >> 1) & 3) == (b.read_led() & 3) == 0b10
    await b.press(30)
    v = await b.rd(3)
    assert v == 0b110 and ((v >> 1) & 3) == (b.read_led() & 3) == 0b11
    await b.press(30)
    v = await b.rd(3)
    assert v == 0b100 and ((v >> 1) & 3) == (b.read_led() & 3) == 0b10
    await b.press(LONG + 5)
    v = await b.rd(3)
    assert v == 0 and b.read_led() & 3 == 0
    await b.press(30)
    v = await b.rd(3)
    assert v == 0b010 and b.read_led() & 3 == 1
    # level bit while held with LED[0] set
    await b.idle(DEB + 20, btn=1)
    v = await b.rd(3)
    assert v == 0b011, f"STATUS held {v:#x}"
    await b.idle(DEB + 20, btn=0)
    # writes to STATUS are ignored
    await b.wr(3, 0xFFFFFFFF)
    v = await b.rd(3)
    assert (v & 1) == 0 and ((v >> 1) & 3) == (b.read_led() & 3)


# req: REQ-03, REQ-05, REQ-07, REQ-08, REQ-10, REQ-15, REQ-21, REQ-31
@cocotb.test()
async def test_short_presses(dut):
    b = await Bench.start(dut)
    n_s = 0
    for n in (DEB + 3, 15, 16, 17, 18, 19, 33, 100, 255, 256, LONG - 5):
        await b.press(n)
        n_s += 1
        led = b.read_led()
        assert led & 1 == n_s & 1, "LED[0] toggles per SHORT"
        assert (led >> 1) & 1 == 0, "LED[1] untouched by SHORT"
        assert (led >> 8) == n_s & 0xFF, "LED[15:8] = SHORT_COUNT low byte"
        last = await b.rd(2)
        assert last >> 16 == 0, "LAST_LONG clear for SHORT"
        assert abs(last - n // TICK) <= 1, f"LAST {last} for hold {n}"
    assert await b.rd(0) == n_s
    assert await b.rd(1) == 0
    await b.rd(3)


# req: REQ-02, REQ-06, REQ-09, REQ-07, REQ-15, REQ-21
@cocotb.test()
async def test_long_presses(dut):
    b = await Bench.start(dut)
    n_l = 0
    for n in (LONG, LONG + 1, LONG + 37, 1500):
        await b.press(n)
        n_l += 1
        led = b.read_led()
        assert (led >> 1) & 1 == n_l & 1, "LED[1] toggles per LONG"
        assert led & 1 == 0 and (led >> 8) == 0, "SHORT side untouched by LONG"
        last = await b.rd(2)
        assert (last >> 16) == 1, "LAST_LONG set"
        assert abs((last & 0xFFFF) - n // TICK) <= 1
        assert await b.rd(1) == n_l
    assert await b.rd(0) == 0
    await b.rd(3)


# req: REQ-02, REQ-03
@cocotb.test()
async def test_classification_boundary(dut):
    b = await Bench.start(dut)
    ns = nl = 0
    for n in (LONG - 2, LONG - 1, LONG, LONG + 1, LONG + 2):
        await b.press(n)
        if n >= LONG:
            nl += 1
        else:
            ns += 1
        last = await b.rd(2)
        assert (last >> 16) == (1 if n >= LONG else 0), f"class of hold {n}"
        assert await b.rd(0) == ns, f"SHORT_COUNT after hold {n}"
        assert await b.rd(1) == nl, f"LONG_COUNT after hold {n}"
        led = b.read_led()
        assert (led & 1) == ns & 1 and ((led >> 1) & 1) == nl & 1


# req: REQ-04
@cocotb.test()
async def test_no_change_while_held(dut):
    b = await Bench.start(dut)
    await b.press(30)
    await b.press(LONG + 3)
    before = b.read_led()
    assert before == 0x0103
    # part 1: per-clock watch through a ~700-clock hold with sub-debounce release bounces
    b.led_watch = before
    await b.tick(btn=1)
    for i in range(699):
        if i in (200, 450):
            await b.idle(DEB - 2, btn=0)
        else:
            await b.tick(btn=1)
    b.led_watch = None
    await b.idle(DEB + 12, btn=0)
    b.check_led("after held")
    # one more SHORT press: LED[0] toggled 1 -> 0, count 2
    assert b.read_led() == 0x0202, f"LED {b.read_led():#06x}"
    await b.check_regs()
    # part 2: UART reads in the middle of a hold: nothing changes, STATUS shows the level
    before = b.read_led()
    await b.idle(DEB + 20, btn=1)
    b.led_watch = before
    for off in range(4):
        v = await b.rd(off)
        if off == 3:
            assert (v & 1) == 1
    assert await b.rd(0) == 2 and await b.rd(1) == 1
    b.led_watch = None
    await b.idle(DEB + 12, btn=0)
    b.check_led("after long hold")
    assert await b.rd(1) == 2
    await b.check_regs()


# req: REQ-08, REQ-09, REQ-10, REQ-05, REQ-06, REQ-31
@cocotb.test()
async def test_led_and_count_sequence(dut):
    b = await Bench.start(dut)
    ns = nl = 0
    for kind in "SSLSLLS":
        if kind == "S":
            await b.press(25)
            ns += 1
        else:
            await b.press(LONG + 10)
            nl += 1
        led = b.read_led()
        assert led & 1 == ns & 1 and (led >> 1) & 1 == nl & 1 and (led >> 8) == ns
    # LED[15:8] follow the low byte through the 8-bit wrap
    for _ in range(260):
        await b.press(DEB + 4, settle=DEB + 8)
        ns += 1
        led = b.read_led()
        assert (led >> 8) == ns & 0xFF, f"LED byte {led >> 8:#x} count {ns}"
        assert led & 1 == ns & 1
    v = await b.rd(0)
    assert v == ns and v > 255
    assert await b.rd(1) == nl


# req: REQ-14, REQ-20, REQ-30, REQ-31, REQ-10
@cocotb.test()
async def test_clear_by_write(dut):
    b = await Bench.start(dut)
    for _ in range(3):
        await b.press(30)
    for _ in range(2):
        await b.press(LONG + 3)
    assert await b.rd(0) == 3 and await b.rd(1) == 2
    led_before = b.read_led()
    await b.wr(0, 0xFFFFFFFF)
    # count is 0 once the write has completed (clear latency): LED byte, register
    assert (b.read_led() >> 8) == 0, "SHORT_COUNT not 0 after the write completed"
    assert (b.read_led() & 3) == (led_before & 3), "LED toggles are not cleared by a count write"
    assert await b.rd(0) == 0
    assert await b.rd(1) == 2, "LONG_COUNT untouched by write to SHORT_COUNT"
    await b.wr(1, 0x1234)
    assert await b.rd(1) == 0
    assert await b.rd(0) == 0
    await b.wr(0, 0)
    await b.wr(1, 0)
    await b.press(30)
    assert await b.rd(0) == 1
    await b.press(LONG + 3)
    assert await b.rd(1) == 1
    await b.wr(0, 5)
    assert await b.rd(0) == 0, "write of non-zero data still clears"
    await b.check_regs()


async def _sweep_point(b, which, k):
    """One write-vs-release trial; the debounced fall lands about frame_end-15+k.  Returns the count."""
    await b.idle(DEB + 12, btn=0)
    lead = 0 if which == "S" else 400
    if lead:
        await b.idle(lead, btn=1)
    fl = 8 * 10 * CPB
    fs = b.cycle
    if lead == 0:
        b.sched[fs] = 1
    b.sched[fs + fl - DEB - 18 + k] = 0
    if which == "S":
        await b.transact(2, WIN + 0, 0xFFFF)
    else:
        await b.transact(2, WIN + 1, 0xFFFF)
    b.sched.clear()
    await b.idle(DEB + 30, btn=0)
    if which == "S":
        return (b.read_led() >> 8) & 0xFF
    st, v = await b.sh_read(WIN + 1)
    assert st == 0
    return v


# req: REQ-28, REQ-14
# Reading asserted: the write clears the count, a release strictly after the write increments it, and a release on
# the same clock as the write (or before it) leaves 0.  The sweep over the release time must therefore be
# 0...0 1...1 (monotone, both values seen) and the SHORT and LONG counts must switch at the same release time.
@cocotb.test()
async def test_write_release_coincidence(dut):
    b = await Bench.start(dut)
    await b.transact(2, WIN + 0, 0)           # calibration: response latency after the frame
    r = max(b.resp_wait, 0)
    kmax = r + 30
    short = []
    for k in range(kmax):
        short.append(await _sweep_point(b, "S", k))
    assert all(v in (0, 1) for v in short), f"SHORT_COUNT values {short}"
    assert short[0] == 0 and short[-1] == 1, f"sweep did not cross the write: {short}"
    ks = short.index(1)
    assert all(v == 1 for v in short[ks:]) and all(v == 0 for v in short[:ks]), f"not monotone: {short}"
    # LONG_COUNT: bisection plus neighbours
    lo, hi = 0, kmax - 1
    assert await _sweep_point(b, "L", lo) == 0
    assert await _sweep_point(b, "L", hi) == 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if await _sweep_point(b, "L", mid) == 0:
            lo = mid
        else:
            hi = mid
    assert hi == ks, f"LONG switches at {hi}, SHORT at {ks}"
    assert await _sweep_point(b, "L", hi + 2) == 1
    assert await _sweep_point(b, "L", max(lo - 2, 0)) == 0


# req: REQ-08, REQ-09, REQ-05, REQ-06
# timing.latency.press_to_led: LED toggles and count increments within 3 clocks after the debounced level falls.
# The model toggles on the clock the level falls; allow +-1 for the debounce phase plus the 3-clock budget.
@cocotb.test()
async def test_press_latency(dut):
    b = await Bench.start(dut)
    for n, tog_mask, cnt_mask in ((40, 0x0001, 0xFF00), (LONG + 50, 0x0002, 0)):
        await b.idle(n, btn=1)
        base = b.read_led()
        mbase = b.last_out["LED"]
        t_r = {}
        t_m = {}
        for i in range(DEB + 25):
            await b.tick(btn=0)
            for name, mask in (("tog", tog_mask), ("cnt", cnt_mask)):
                if mask == 0:
                    continue
                if name not in t_r and (b.led & mask) != (base & mask):
                    t_r[name] = i
                if name not in t_m and (b.last_out["LED"] & mask) != (mbase & mask):
                    t_m[name] = i
        for name in t_m:
            assert name in t_r, f"RTL never changed {name} (hold {n})"
            d = t_r[name] - t_m[name]
            assert -2 <= d <= 4, f"{name} latency {d} clocks vs model (hold {n})"
        await b.idle(10, btn=0)
        b.check_led("latency")


# req: REQ-27, REQ-07
@cocotb.test()
async def test_last_saturation(dut):
    b = await Bench.start(dut)
    n = TICK * 0x10000 + 1
    await b.idle(n, btn=1)
    await b.idle(DEB + 12, btn=0)
    b.check_led("saturating press")
    last = await b.rd(2)
    assert (last & 0xFFFF) == 0xFFFF, f"LAST must saturate at 0xFFFF, got {last:#x}"
    assert last >> 16 == 1
    assert await b.rd(1) == 1 and await b.rd(0) == 0
    # a normal press after the saturating one gives the normal value again (no stuck counter)
    await b.press(301)
    last = await b.rd(2)
    assert last == 301 // TICK


# req: REQ-12, REQ-24, REQ-32
@cocotb.test()
async def test_reset(dut):
    b = await Bench.start(dut)
    await b.press(50)
    await b.press(LONG + 100)
    assert b.read_led() == 0x0103
    await b.idle(900, btn=1)           # debounced level high, hold counter near LONG
    # assertion is asynchronous: effect before any clock edge
    dut.CPU_RESETN.value = 0
    await Timer(1, "ns")
    assert int(dut.LED.value) == 0, "reset did not act without a clock edge"
    for _ in range(6):
        await b.tick(btn=1, rstn=0)
        assert b.led == 0 and b.rxd == 1
    await b.idle(3 * DEB, btn=1)
    assert b.led == 0
    # release with BTNC still held: the debouncer starts afresh, so a short high pulse registers nothing
    await b.tick(rstn=1)
    for _ in range(DEB - 4):
        await b.tick()
        assert b.led == 0
    await b.idle(DEB + 15, btn=0)
    assert b.read_led() == 0
    for off in range(4):
        assert await b.rd(off) == 0, f"reg {off} not cleared by reset"
    # hold counter restarted: a 202-clock press is SHORT with LAST = 202 // TICK
    await b.press(202)
    last = await b.rd(2)
    assert last == 202 // TICK, f"LAST {last:#x}"
    await b.check_regs()
    # reset with no clock running at all
    await b.idle(5, btn=0)
    assert b.read_led() == 0x0101
    b.stop_clock()
    dut.CPU_RESETN.value = 0
    await Timer(25, "ns")
    assert int(dut.LED.value) == 0, "reset needs no CLK100MHZ edge"
    b.start_clock()
    await b.tick(rstn=0)
    await b.tick(rstn=0)
    await b.tick(rstn=0)
    # release between clock edges, late in the cycle (synchronised release)
    await Timer(8, "ns")
    await b.tick(rstn=1)
    await b.idle(3, btn=0)
    await b.press(40)
    assert (b.read_led() & 0xFF03) == 0x0101
    for off in (0, 1, 3):
        await b.rd(off)
    # release early in the cycle, press straight after
    await b.tick(rstn=0)
    await b.tick(rstn=0)
    assert b.read_led() == 0
    await b.tick(rstn=1)
    await b.idle(3, btn=0)
    await b.press(40)
    assert (b.read_led() & 0xFF03) == 0x0101
    for off in (0, 1, 3):
        await b.rd(off)


# req: REQ-18, REQ-13
@cocotb.test()
async def test_shell_timeout_and_params(dut):
    b = await Bench.start(dut)
    # CLKS_PER_BIT=8 takes effect (everything here only works at that baud); slow bytes inside TIMEOUT_CYCLES
    st, v = await b.sh_read(0x00, gap=100)
    assert (st, v) == (0, DESIGN_ID), "frame with gaps shorter than TIMEOUT_CYCLES must be answered"
    st, v = await b.sh_read(WIN + 0, gap=100)
    assert (st, v) == (0, 0)
    # a partial frame older than TIMEOUT_CYCLES is dropped and the next request is parsed afresh
    await b.transact(1, WIN + 0, 0, partial=3, resp=False)
    await b.idle(TMO + 300)
    st, v = await b.sh_read(0x00)
    assert (st, v) == (0, DESIGN_ID), "TIMEOUT_CYCLES must drop the stale partial frame"
    st, v = await b.sh_read(0x04)
    assert st == 0 and (v >> 24) == 1, f"one frame timeout expected in STATUS, got {v:#x}"
    st, v = await b.sh_read(0x02)
    assert (st, v) == (0, PARAMS["BUILD_STAMP"])
    # DEBOUNCE_CYCLES / LONG_CYCLES / TICK_CYCLES take effect: exercised through the exact boundaries
    await b.press(LONG - 1)
    assert await b.rd(0) == 1 and await b.rd(1) == 0
    await b.press(LONG)
    assert await b.rd(1) == 1
    last = await b.rd(2)
    assert abs((last & 0xFFFF) - LONG // TICK) <= 1


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-14, REQ-15, REQ-27, REQ-28, REQ-31
@cocotb.test()
async def test_random_traffic(dut):
    b = await Bench.start(dut)
    rng = rng_for(1)
    kinds = ["glitch", "short", "boundary", "long", "bounce", "read", "write", "idle"]
    weights = [3, 6, 2, 1, 3, 5, 3, 1]
    while b.cycle < 70000:
        kind = rng.choices(kinds, weights)[0]
        if kind == "glitch":
            p = rng.randint(1, DEB - 1)
            await b.idle(p, btn=1)
            await b.idle(DEB + 12, btn=0)
        elif kind == "short":
            await b.press(rng.randint(DEB, 300), settle=rng.randint(DEB + 8, DEB + 40))
        elif kind == "boundary":
            await b.press(LONG + rng.choice((-2, -1, 0, 1, 2)))
        elif kind == "long":
            await b.press(LONG + rng.randint(0, 200))
        elif kind == "bounce":
            await b.idle(rng.randint(DEB, 80), btn=1)
            for _ in range(rng.randint(1, 3)):
                await b.idle(rng.randint(1, DEB - 2), btn=0)
                await b.idle(rng.randint(DEB, 60), btn=1)
            await b.idle(DEB + 12, btn=0)
        elif kind == "read":
            off = rng.choice((0, 1, 2, 3, rng.randint(4, 0x7F)))
            await b.rd(off)
        elif kind == "write":
            off = rng.choice((0, 1, 2, 3, rng.randint(4, 0x7F)))
            val = rng.choice((0, 1, 0xFFFFFFFF, rng.getrandbits(32)))
            await b.wr(off, val)
        else:
            await b.idle(rng.randint(1, 200), btn=0)
        b.check_led(kind)
    await b.idle(DEB + 12, btn=0)
    await b.check_regs()
