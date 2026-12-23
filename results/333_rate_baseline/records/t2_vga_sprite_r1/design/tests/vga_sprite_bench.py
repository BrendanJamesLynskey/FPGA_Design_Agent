"""cocotb bench for t2_vga_sprite_top: lock-step against model.py, plus checks derived from the spec alone.

Conventions
- The bench steps the model once per rising edge and compares the five VGA outputs at every sample point
  (every cycle in "dense" windows, every ~37 cycles elsewhere).
- Independent of the model, every sample is also checked against the spec formulas (HS/VS windows, zero outside the
  visible area, sprite pixel colour from the intended register values).  Coordinates are derived from the first
  observed HS fall (pixel 656 of line 0).
- Registers are accessed over the UART shell with CLKS_PER_BIT = 8 and TIMEOUT_CYCLES = 1000 (small values; the
  model ignores both).
- Host writes that change live state (sprite rows, EN) are made while the beam is outside the sprite lines; X, Y and the
  colours are latched at the frame start (line 490, column 0), so they are written before it.
- Reading of the spec: the model starts counting some 0..3 cycles after the reset release (release synchroniser);
  the bench measures that lag once per reset and aligns the model with it.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import ClockCycles, FallingEdge, Timer  # noqa: E402

from model import Model  # noqa: E402

PARAMS = {"CLKS_PER_BIT": 8, "TIMEOUT_CYCLES": 1000}
CPB = PARAMS["CLKS_PER_BIT"]
LINE = 3200
FRAME_CYC = 800 * 525 * 4
DESIGN_ID = 0x53505254
RESET_VALUES = {**{i: 0 for i in range(16)}, 16: 0, 17: 0, 18: 4095, 19: 0, 20: 1, 21: 0}


def seed():
    return int(getattr(cocotb, "RANDOM_SEED", 1))


def mkcfg(x, y, rows, sc, bg, en=1):
    return {"x": x, "y": y, "rows": list(rows), "sc": sc, "bg": bg, "en": en}


def spec_color(cfg, h, v):
    if cfg["en"]:
        dx = h - cfg["x"]
        dy = v - cfg["y"]
        if 0 <= dx < 16 and 0 <= dy < 16 and (cfg["rows"][dy] >> (15 - dx)) & 1:
            return cfg["sc"]
    return cfg["bg"]


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.clk = dut.CLK100MHZ
        self.m = None
        self.cyc = 0
        self.t_hs0 = None
        self.cfg = None
        self.compare = False
        self.prev = None
        self.prev_cyc = None
        self.changes = []
        self.lag = None

    # ------------------------------------------------------------------ clock / reset
    async def start(self):
        d = self.dut
        d.CPU_RESETN.value = 0
        d.UART_TXD_IN.value = 1
        cocotb.start_soon(Clock(self.clk, 10, "ns").start())
        await ClockCycles(self.clk, 2)
        await FallingEdge(self.clk)

    def sample(self):
        d = self.dut
        return (int(d.VGA_R.value), int(d.VGA_G.value), int(d.VGA_B.value),
                int(d.VGA_HS.value), int(d.VGA_VS.value))

    async def reset_dut(self, hold=3):
        d = self.dut
        d.UART_TXD_IN.value = 1
        d.CPU_RESETN.value = 0
        self.t_hs0 = None
        self.m = None
        self.compare = False
        self.cfg = None
        await ClockCycles(self.clk, hold)
        await FallingEdge(self.clk)
        s = self.sample()
        assert s == (0, 0, 0, 1, 1), f"outputs not idle in reset: {s}"
        d.CPU_RESETN.value = 1
        await self.align()

    async def align(self):
        """CPU_RESETN was just released (between edges).  Record the outputs until the first HS fall and align
        the model to the measured start-up lag; the recorded trace must equal the model's trace cycle by cycle."""
        trace = []
        n = 0
        while True:
            await ClockCycles(self.clk, 1)
            await FallingEdge(self.clk)
            n += 1
            s = self.sample()
            trace.append(s)
            if s[3] == 0:
                break
            assert n < 3500, "no HS fall after reset release"
        probe = Model(**PARAMS)
        probe.step({"CPU_RESETN": 0})
        k = 0
        while True:
            o = probe.step({"CPU_RESETN": 1})
            k += 1
            if o["VGA_HS"] == 0:
                break
        lag = n - k
        assert -4 <= lag <= 4, f"start-up lag {lag} cycles is outside the release-synchroniser reading"
        m = Model(**PARAMS)
        m.step({"CPU_RESETN": 0})
        outs = []
        if lag >= 0:
            for i in range(n):
                outs.append(m.step({"CPU_RESETN": 0 if i < lag else 1}))
        else:
            for _ in range(-lag):
                m.step({"CPU_RESETN": 1})
            for i in range(n):
                outs.append(m.step({"CPU_RESETN": 1}))
        for i, (t, o) in enumerate(zip(trace, outs)):
            e = (o["VGA_R"], o["VGA_G"], o["VGA_B"], o["VGA_HS"], o["VGA_VS"])
            assert t == e, f"after reset release cycle {i + 1}: rtl {t} model {e} (lag {lag})"
        self.m = m
        self.cyc = n
        self.t_hs0 = n
        self.lag = lag
        self.prev = trace[-1]
        self.prev_cyc = n
        self.changes = []

    # ------------------------------------------------------------------ stepping and checking
    async def wait(self, n):
        await ClockCycles(self.clk, n)
        await FallingEdge(self.clk)
        self.cyc += n
        m = self.m
        for _ in range(n - 1):
            m.step()
        out = m.step()
        if self.compare:
            self.check(out, n)

    def check(self, out, n):
        got = self.sample()
        exp = (out["VGA_R"], out["VGA_G"], out["VGA_B"], out["VGA_HS"], out["VGA_VS"])
        assert got == exp, f"cycle {self.cyc}: rtl {got} model {exp}"
        u = self.cyc - self.t_hs0 + 2624
        f = u % FRAME_CYC
        v = f // LINE
        h = (f % LINE) >> 2
        r, g, bb, hs, vs = got
        assert hs == (0 if 656 <= h < 752 else 1), f"HS wrong at h={h} v={v}"
        assert vs == (0 if 490 <= v < 492 else 1), f"VS wrong at h={h} v={v}"
        if h >= 640 or v >= 480:
            assert (r, g, bb) == (0, 0, 0), f"colour not 0 outside visible area h={h} v={v}: {got}"
        elif self.cfg is not None:
            c = spec_color(self.cfg, h, v)
            assert (r, g, bb) == ((c >> 8) & 15, (c >> 4) & 15, c & 15), \
                f"pixel h={h} v={v}: rtl {got[:3]} expected colour {c:03x}"
        if n == 1 and self.prev_cyc == self.cyc - 1 and got != self.prev:
            assert (self.cyc - self.t_hs0) % 4 == 0, f"output changed off the 4-cycle pixel grid at cycle {self.cyc}"
            self.changes.append(self.cyc)
        self.prev = got
        self.prev_cyc = self.cyc

    async def sparse(self, n, stride=37):
        while n > 0:
            k = min(stride, n)
            await self.wait(k)
            n -= k

    async def dense(self, n):
        for _ in range(n):
            await self.wait(1)

    def frame_pos(self):
        return (self.cyc - self.t_hs0 + 2624) % FRAME_CYC

    async def run_to(self, v, h=0, stride=37):
        target = v * LINE + h * 4
        delta = (target - self.frame_pos()) % FRAME_CYC
        await self.sparse(delta, stride)

    def assert_lines(self, lo, hi):
        f = self.frame_pos()
        assert lo * LINE <= f < hi * LINE, f"host traffic left the safe window: line {f / LINE:.2f}"

    async def scan_visible(self, last=480):
        """From (0,0): lines 0..last-1, dense around the sprite box, sparse elsewhere; ends at (last, 0)."""
        cfg = self.cfg
        dl = set()
        if cfg is not None:
            for ln in range(cfg["y"] - 1, cfg["y"] + 17):
                if 0 <= ln < last:
                    dl.add(ln)
        v = 0
        while v < last:
            if v in dl:
                a = max(cfg["x"] - 2, 0)
                e = min(cfg["x"] + 18, 800)
                if e > a:
                    await self.run_to(v, a)
                    await self.dense((e - a) * 4)
                v += 1
                await self.run_to(v)
            else:
                nxt = min([ln for ln in dl if ln > v] + [last])
                await self.run_to(nxt)
                v = nxt

    # ------------------------------------------------------------------ UART shell
    async def tx_byte(self, byte):
        for bit in [0] + [(byte >> i) & 1 for i in range(8)] + [1]:
            self.dut.UART_TXD_IN.value = bit
            await self.wait(CPB)

    async def rx_byte(self, limit):
        n = 0
        while int(self.dut.UART_RXD_OUT.value) == 1:
            await self.wait(1)
            n += 1
            assert n < limit, "no UART response"
        await self.wait(CPB // 2)
        assert int(self.dut.UART_RXD_OUT.value) == 0, "start bit glitch"
        v = 0
        for i in range(8):
            await self.wait(CPB)
            v |= int(self.dut.UART_RXD_OUT.value) << i
        await self.wait(CPB)
        assert int(self.dut.UART_RXD_OUT.value) == 1, "stop bit low"
        return v

    async def txn(self, cmd, addr, data=0):
        body = [cmd, addr] + list(data.to_bytes(4, "little"))
        chk = 0
        for x in body:
            chk ^= x
        for x in [0xA5] + body + [chk]:
            await self.tx_byte(x)
        resp = []
        for i in range(7):
            resp.append(await self.rx_byte(80 * CPB if i == 0 else 4 * CPB))
        c = 0
        for x in resp[1:6]:
            c ^= x
        assert resp[0] == 0x5A and c == resp[6], f"bad response frame {resp}"
        await self.wait(CPB)
        return resp[1], int.from_bytes(bytes(resp[2:6]), "little")

    async def reg_write(self, off, val, check_status=True):
        st, _ = await self.txn(2, 0x80 + off, val)
        if check_status:
            assert st == 0, f"write {off:#x} status {st}"
        self.m.write_reg(off, val)

    async def reg_read(self, off):
        st, val = await self.txn(1, 0x80 + off)
        assert st == 0, f"read {off:#x} status {st}"
        exp = self.m.read_reg(off)
        assert val == exp, f"read {off:#x}: rtl {val:#x} model {exp:#x}"
        return val


async def make_bench(dut):
    b = Bench(dut)
    await b.start()
    await b.reset_dut()
    return b


# ---------------------------------------------------------------------- register tests
# (VGA comparison is off here: row writes land while the beam crosses the sprite rows, and the exact write instant
# of the RTL is not observable; the register values are compared with the model and with literal expectations.)
# req: REQ-07, REQ-07a, REQ-07b, REQ-08, REQ-08b, REQ-08c, REQ-08d, REQ-09, REQ-09b, REQ-10b, REQ-10c, REQ-16b, REQ-16c, REQ-16d, REQ-16e, REQ-17, REQ-19, REQ-18b
@cocotb.test()
async def test_registers(dut):
    b = await make_bench(dut)
    rnd = random.Random(seed())
    st, did = await b.txn(1, 0x00)
    assert st == 0 and did == DESIGN_ID, f"DESIGN_ID {did:#x}"
    # reset values (literal table from the spec, and the model)
    for off in range(0x16):
        v = await b.reg_read(off)
        assert v == RESET_VALUES[off], f"reset value of {off:#x}: {v:#x}"
    # rows: full 32-bit writes, only [15:0] kept, no crosstalk
    vals = [rnd.getrandbits(32) for _ in range(16)]
    vals[3] = 0xFFFFFFFF
    vals[7] = 0xFFFF0000
    vals[11] = 0x0000FFFF
    for i, v in enumerate(vals):
        await b.reg_write(i, v)
    for i, v in enumerate(vals):
        got = await b.reg_read(i)
        assert got == v & 0xFFFF, f"ROW{i}: {got:#x}"
    # X / Y (10 bits), colours (12 bits), CTRL (4 bits)
    cases = [(16, 0xFFFFFFFF, 0x3FF), (16, 0x155, 0x155), (17, 0xFFFFFFFF, 0x3FF), (17, 0x2AA, 0x2AA),
             (17, 0x400, 0), (16, 0x400, 0), (18, 0xFFFFF987, 0x987), (18, 0xABC, 0xABC),
             (19, 0xFFFFF123, 0x123), (19, 0xFFF, 0xFFF), (20, 0xFFFFFFF5, 0x5), (20, 0xA, 0xA), (20, 0x0, 0x0),
             (20, 0xFFFFFFFF, 0xF)]
    for off, w, exp in cases:
        await b.reg_write(off, w)
        got = await b.reg_read(off)
        assert got == exp, f"reg {off:#x} wrote {w:#x} read {got:#x} expected {exp:#x}"
    # every row still intact after the others were written
    for i, v in enumerate(vals):
        assert await b.reg_read(i) == v & 0xFFFF
    # FRAME is read-only; unmapped offsets read 0 and ignore writes
    await b.reg_write(21, 0x1234, check_status=False)
    assert await b.reg_read(21) == 0
    for off in (0x16, 0x17, 0x20, 0x40, 0x7F):
        await b.reg_write(off, 0xFFFFFFFF, check_status=False)
    for off in range(0x16, 0x80):
        assert await b.reg_read(off) == 0, f"unmapped {off:#x}"
    for off in range(0x16):
        await b.reg_read(off)  # unchanged by the ignored writes (compared with the model)


# req: REQ-07, REQ-07b, REQ-08, REQ-08b, REQ-09, REQ-09b, REQ-10b, REQ-16c, REQ-16d, REQ-16e
@cocotb.test()
async def test_random_traffic(dut):
    b = await make_bench(dut)
    rnd = random.Random(seed() * 7919 + 1)
    for _ in range(160):
        off = rnd.randrange(0, 0x16) if rnd.random() < 0.8 else rnd.randrange(0x16, 0x80)
        if rnd.random() < 0.5:
            cls = rnd.choice(["zero", "one", "max", "rand", "rand"])
            val = {"zero": 0, "one": 1, "max": 0xFFFFFFFF, "rand": rnd.getrandbits(32)}[cls]
            await b.reg_write(off, val, check_status=False)
        else:
            await b.reg_read(off)
    for off in range(0x16):
        await b.reg_read(off)


# ---------------------------------------------------------------------- reset
# req: REQ-21, REQ-21b
@cocotb.test()
async def test_reset_async(dut):
    b = await make_bench(dut)
    b.compare = True
    lag0 = b.lag
    await b.reg_write(18, 0x123)
    await b.reg_write(8, 0xFFFF)  # ROW8 lit: sprite pixels appear on line 8 at the left edge
    await b.run_to(8, 0)
    for _ in range(40):
        if sum(b.sample()[:3]) != 0:
            break
        await b.wait(1)
    else:
        raise AssertionError("sprite pixel never appeared on line 8")
    # asynchronous assertion: between clock edges, colours go to 0 at once
    dut.CPU_RESETN.value = 0
    await Timer(1, "ns")
    assert b.sample() == (0, 0, 0, 1, 1), f"reset did not act at once: {b.sample()}"
    b.compare = False
    for _ in range(3):
        await ClockCycles(b.clk, 1)
        await FallingEdge(b.clk)
        assert b.sample() == (0, 0, 0, 1, 1)
    # release 1 ns after a rising edge (not on the falling edge): still synchronised to the clock
    await ClockCycles(b.clk, 1)
    await Timer(1, "ns")
    dut.CPU_RESETN.value = 1
    await b.align()
    assert b.lag == lag0, f"release phase changed the start-up lag: {b.lag} vs {lag0}"
    b.compare = True
    assert await b.reg_read(18) == 0xFFF
    assert await b.reg_read(8) == 0
    assert await b.reg_read(20) == 1
    # asynchronous assertion during HS low
    await b.run_to(3, 660)
    assert b.sample()[3] == 0, "HS expected low here"
    dut.CPU_RESETN.value = 0
    await Timer(1, "ns")
    assert b.sample() == (0, 0, 0, 1, 1), f"HS did not return high at once: {b.sample()}"
    b.compare = False
    await ClockCycles(b.clk, 2)
    await FallingEdge(b.clk)
    dut.CPU_RESETN.value = 1
    await b.align()
    assert b.lag == lag0
    b.compare = True
    await b.dense(200)


# ---------------------------------------------------------------------- frame chain
# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-04b, REQ-06, REQ-06b, REQ-07c, REQ-09c, REQ-10, REQ-11, REQ-11b, REQ-12, REQ-12b, REQ-13, REQ-15, REQ-16, REQ-22, REQ-22b, REQ-23, REQ-23b, REQ-21b
@cocotb.test()
async def test_frame_chain(dut):
    b = await make_bench(dut)
    b.compare = True
    rnd = random.Random(seed() * 104729 + 3)
    b.cfg = mkcfg(0, 0, [0] * 16, 0xFFF, 0)
    await b.run_to(480)  # frame 1 visible area: default state, all colours 0
    # window A1 (before the frame start at line 490): colours and position are latched at that start
    sc1 = rnd.randint(1, 0xFFF)
    bg1 = rnd.randint(1, 0xFFF)
    while bg1 == sc1:
        bg1 = rnd.randint(1, 0xFFF)
    await b.reg_write(18, sc1)
    await b.reg_write(19, bg1)
    await b.reg_write(16, 627)
    await b.reg_write(17, 466)
    b.assert_lines(480, 488)
    await b.run_to(489)
    await b.dense(4 * LINE)  # vertical sync start (line 490), HS pulses, back to line 493
    # window B1
    b.assert_lines(493, 494)
    assert await b.reg_read(21) == 1  # FRAME after the first frame start
    assert await b.reg_read(16) == 627
    assert await b.reg_read(17) == 466  # no bounce: unchanged
    assert await b.reg_read(18) == sc1
    assert await b.reg_read(19) == bg1
    assert await b.reg_read(20) == 1
    rows1 = [rnd.getrandbits(16) for _ in range(16)]
    rows1[0] = 0x8000
    rows1[5] = 0xAAAA
    rows1[15] = 0x0001
    for i, r in enumerate(rows1):
        await b.reg_write(i, r)
    await b.reg_write(16, 624)  # X + 16 = 640: reverses at the next frame start
    await b.reg_write(17, 464)  # Y + 16 = 480
    await b.reg_write(20, 0x3)  # EN, BOUNCE, moving right/down
    b.assert_lines(493, 520)
    # frame 2 visible: sprite latched at the first frame start, partly outside the area (clip at 640 and 480)
    b.cfg = mkcfg(627, 466, rows1, sc1, bg1, 1)
    await b.run_to(0)
    await b.scan_visible()
    # window A2: host-written position visible before the frame start, then hide the sprite (EN = 0)
    assert await b.reg_read(16) == 624
    assert await b.reg_read(17) == 464
    assert await b.reg_read(20) == 3
    await b.reg_write(20, 0x2)
    b.assert_lines(480, 488)
    await b.run_to(489)
    await b.dense(4 * LINE)
    # window B2: second frame start: X 624 -> 623 (reversed), Y 464 -> 463, DX_NEG = DY_NEG = 1
    assert await b.reg_read(21) == 2
    assert await b.reg_read(16) == 623
    assert await b.reg_read(17) == 463
    assert await b.reg_read(20) == 0xE
    b.cfg = mkcfg(623, 463, rows1, sc1, bg1, 0)  # EN = 0: every visible pixel BG_COLOR
    await b.run_to(0)
    await b.scan_visible()
    gaps = [b2 - a for a, b2 in zip(b.changes, b.changes[1:])]
    assert b.changes and min(gaps) == 4, f"pixel clock enable spacing: min gap {min(gaps) if gaps else None}"


# req: REQ-06, REQ-06b, REQ-07c, REQ-09c, REQ-11, REQ-11b, REQ-12, REQ-12b, REQ-16, REQ-08, REQ-08b
@cocotb.test()
async def test_bounce_origin_interior(dut):
    b = await make_bench(dut)
    b.compare = True
    rnd = random.Random(seed() * 31337 + 5)
    b.cfg = mkcfg(0, 0, [0] * 16, 0xFFF, 0)
    await b.run_to(480)
    sc1 = rnd.randint(1, 0xFFF)
    bg1 = rnd.randint(1, 0xFFF)
    while bg1 == sc1:
        bg1 = rnd.randint(1, 0xFFF)
    await b.reg_write(18, sc1)
    await b.reg_write(19, bg1)
    await b.reg_write(16, 0)
    await b.reg_write(17, 0)
    await b.reg_write(20, 0xF)  # bounce, moving left/up, at X = 0 and Y = 0: both reverse
    b.assert_lines(480, 488)
    await b.run_to(489)
    await b.dense(4 * LINE)
    assert await b.reg_read(21) == 1
    assert await b.reg_read(16) == 1
    assert await b.reg_read(17) == 1
    assert await b.reg_read(20) == 0x3
    rows = [rnd.getrandbits(16) for _ in range(16)]
    rows[0] = 0x8000
    rows[1] = 0x0001
    rows[2] = 0xFFFF
    rows[3] = 0x0000
    rows[4] = 0xAAAA
    rows[15] = 0x8001
    for i, r in enumerate(rows):
        await b.reg_write(i, r)
    b.cfg = mkcfg(1, 1, rows, sc1, bg1, 1)
    await b.run_to(0)
    await b.scan_visible(last=40)


# req: REQ-14, REQ-13, REQ-22c, REQ-23c, REQ-15
@cocotb.test()
async def test_sprite_offscreen(dut):
    b = await make_bench(dut)
    b.compare = True
    rnd = random.Random(seed() * 7 + 11)
    b.cfg = mkcfg(0, 0, [0] * 16, 0xFFF, 0)
    await b.run_to(480)
    sc1 = rnd.randint(1, 0xFFF)
    bg1 = rnd.randint(1, 0xFFF)
    while bg1 == sc1:
        bg1 = rnd.randint(1, 0xFFF)
    await b.reg_write(18, sc1)
    await b.reg_write(19, bg1)
    await b.reg_write(16, 700)
    await b.reg_write(17, 470)
    await b.reg_write(20, 0xF)  # bounce, DX_NEG = DY_NEG = 1: X >= 624 and Y >= 464 keep decreasing
    b.assert_lines(480, 488)
    await b.run_to(489)
    await b.dense(4 * LINE)
    assert await b.reg_read(21) == 1
    assert await b.reg_read(16) == 699
    assert await b.reg_read(17) == 469
    assert await b.reg_read(20) == 0xF
    rows = [0xFFFF] * 16
    for i, r in enumerate(rows):
        await b.reg_write(i, r)
    b.cfg = mkcfg(699, 469, rows, sc1, bg1, 1)  # x is beyond the right edge: nothing drawn
    await b.run_to(0)
    await b.scan_visible()
