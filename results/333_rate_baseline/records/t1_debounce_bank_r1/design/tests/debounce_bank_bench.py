"""cocotb bench for t1_debounce_bank_top, checked against model.py (the blind reference model).

Small parameters keep it fast: DEBOUNCE_CYCLES=20, CLKS_PER_BIT=8, TIMEOUT_CYCLES=1000 (the pytest entry passes
the same values to the RTL).  The model is stepped once per clock by a background monitor that reads the pins at
every rising edge, so LED is compared with the model on EVERY clock.  Registers are read through the real UART
shell (window addresses 0x80 + offset) and compared with model.read_reg only when the inputs have been quiet for
longer than the debounce time (the UART latency is not modelled).

Not observable at the pins (so not checked cycle-exactly): the 1-clock flag_set latency and a flag set in the same
clock as a UART clear (the clock of a UART write is not controllable).  Flags are checked after settling.
"""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ReadOnly, RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model import Model  # noqa: E402

D = 20
CPB = 8
TMO = 1000
PARAMS = dict(CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=TMO, BUILD_STAMP=0, DEBOUNCE_CYCLES=D)
ALL = 0xFFFF


def xor8(bs):
    r = 0
    for b in bs:
        r ^= b
    return r


def enc_req(cmd, addr, data=0):
    body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
    return bytes([0xA5]) + body + bytes([xor8(body)])


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = Model(**PARAMS)
        self.errors = []
        self.tr_rstn = []
        self.tr_raw = []
        self.tr_led = []
        self.raw = 0
        self.sw0 = 0

    # ------------------------------------------------------------------ setup
    @classmethod
    async def create(cls, dut, raw_at_reset=0):
        b = cls(dut)
        dut.CPU_RESETN.value = 0
        dut.UART_TXD_IN.value = 1
        b.set_raw(raw_at_reset)
        cocotb.start_soon(Clock(dut.CLK100MHZ, 10, "ns").start())
        cocotb.start_soon(b.monitor())
        await b.reset(raw_at_reset, cycles=4)
        await b.clk(20)
        return b

    async def reset(self, raw=None, cycles=3):
        if raw is not None:
            self.set_raw(raw)
        self.dut.CPU_RESETN.value = 0
        await self.clk(cycles)
        self.dut.CPU_RESETN.value = 1

    async def monitor(self):
        dut = self.dut
        while True:
            await RisingEdge(dut.CLK100MHZ)
            rstn = int(dut.CPU_RESETN.value)
            sw = int(dut.SW.value)
            btnc = int(dut.BTNC.value)
            if not rstn:
                self.m.reset()
                exp = 0
            else:
                exp = self.m.step({"SW": sw, "BTNC": btnc, "UART_TXD_IN": int(dut.UART_TXD_IN.value)})["LED"]
            await ReadOnly()
            n = len(self.tr_led)
            try:
                led = int(dut.LED.value)
            except Exception:
                led = -1
            self.tr_rstn.append(rstn)
            self.tr_raw.append((sw & 0xFFFE) | (btnc & 1))
            self.tr_led.append(led)
            if led != exp and not (led == -1 and n < 2):
                if len(self.errors) < 5:
                    self.errors.append(f"edge {n}: LED=0x{led:04x} model=0x{exp:04x}")

    def check(self):
        assert not self.errors, "LED differs from model: " + "; ".join(self.errors)

    # ------------------------------------------------------------------ drive helpers
    def set_raw(self, raw):
        self.raw = raw & ALL
        self.dut.BTNC.value = self.raw & 1
        self.dut.SW.value = (self.raw & 0xFFFE) | self.sw0

    async def clk(self, n=1):
        for _ in range(n):
            await RisingEdge(self.dut.CLK100MHZ)
        await Timer(1, "ns")  # after the monitor's ReadOnly of this edge
        self.check()

    async def settle(self, n=D + 8):
        await self.clk(n)

    async def play(self, seq):
        for v in seq:
            self.set_raw(v)
            await self.clk(1)

    async def pulse(self, k, width, gap=2):
        base = self.raw
        self.set_raw(base ^ (1 << k))
        await self.clk(width)
        self.set_raw(base)
        await self.clk(gap)

    async def toggle(self, n, mask, hold=D + 3):
        for _ in range(n):
            self.set_raw(self.raw ^ mask)
            await self.clk(hold)

    def led(self):
        return int(self.dut.LED.value)

    def bits(self, s, e, k):
        return [(v >> k) & 1 for v in self.tr_led[s:e]]

    # ------------------------------------------------------------------ UART
    async def uart_send(self, data):
        for byte in data:
            for bit in [0] + [(byte >> i) & 1 for i in range(8)] + [1]:
                self.dut.UART_TXD_IN.value = bit
                await self.clk(CPB)

    async def uart_recv(self, n, first_timeout=6000):
        out = []
        for i in range(n):
            lim = first_timeout if i == 0 else 4 * CPB
            cnt = 0
            while int(self.dut.UART_RXD_OUT.value) == 1:
                await self.clk(1)
                cnt += 1
                assert cnt < lim, f"no UART response (byte {i})"
            await self.clk(CPB + CPB // 2)
            v = 0
            for bit in range(8):
                v |= int(self.dut.UART_RXD_OUT.value) << bit
                await self.clk(CPB)
            assert int(self.dut.UART_RXD_OUT.value) == 1, "UART framing error in response"
            out.append(v)
        return bytes(out)

    async def transact(self, cmd, addr, data=0):
        await self.uart_send(enc_req(cmd, addr, data))
        r = await self.uart_recv(7)
        await self.clk(2 * CPB)
        assert r[0] == 0x5A, f"bad sync {r.hex()}"
        assert xor8(r[1:6]) == r[6], f"bad checksum {r.hex()}"
        return r[1], int.from_bytes(r[2:6], "little"), r

    async def rd(self, off):
        st, val, _ = await self.transact(1, 0x80 + off)
        assert st == 0, f"read 0x{off:02x} status {st}"
        return val

    async def rd_chk(self, off):
        val = await self.rd(off)
        exp = self.m.read_reg(off)
        assert val == exp, f"reg 0x{off:02x}: RTL 0x{val:08x} model 0x{exp:08x}"
        return val

    async def wr(self, off, value):
        st, val, _ = await self.transact(2, 0x80 + off, value)
        assert st == 0, f"write 0x{off:02x} status {st}"
        assert val == value & 0xFFFFFFFF, f"write echo 0x{val:08x}"
        self.m.write_reg(off, value & 0xFFFFFFFF)

    async def compare_all(self):
        out = []
        for off in range(8):
            out.append(await self.rd_chk(off))
        return out


def packed(cnts, bank):
    return sum((cnts[bank * 4 + i] & 0xFF) << (8 * i) for i in range(4))


# ====================================================================== tests
# req: REQ-13, REQ-18, REQ-22
@cocotb.test()
async def test_reset_defaults(dut):
    b = await Bench.create(dut)
    exp = {0: 0, 1: 0, 2: 0xFFFF, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0}
    for off, v in exp.items():
        got = await b.rd_chk(off)
        assert got == v, f"reset value of reg {off}: 0x{got:x}"
    assert b.led() == 0
    # design ID: shell register 0x00, "DBNK" MSB first
    st, val, raw = await b.transact(1, 0x00)
    assert st == 0 and val == 0x44424E4B, f"DESIGN_ID 0x{val:08x}"
    assert raw[2:6] == b"KNBD" and val.to_bytes(4, "big") == b"DBNK"
    b.check()


# req: REQ-13
@cocotb.test()
async def test_reset_mid_activity(dut):
    b = await Bench.create(dut)
    b.set_raw(ALL)
    await b.settle()
    assert b.led() == ALL
    await b.wr(3, 0x00F0)
    await b.wr(2, 0x1234)
    assert await b.rd(1) == ALL and await b.rd(4) == 0x01010101
    # a falling debounce is pending when reset is asserted asynchronously (between clock edges)
    b.set_raw(0)
    await b.clk(5)
    await Timer(2, "ns")
    dut.CPU_RESETN.value = 0
    await Timer(1, "ns")
    assert b.led() == 0, "reset must clear the LEDs asynchronously"
    b.set_raw(ALL)  # input activity during reset is ignored
    await b.clk(3)
    b.set_raw(0)
    await b.clk(1)
    dut.CPU_RESETN.value = 1
    await b.clk(D + 10)
    assert b.led() == 0
    vals = await b.compare_all()
    assert vals == [0, 0, 0xFFFF, 0, 0, 0, 0, 0], vals


# req: REQ-01, REQ-02, REQ-03, REQ-21
@cocotb.test()
async def test_input_mapping(dut):
    b = await Bench.create(dut)
    for k in range(16):
        b.set_raw(1 << k)  # input 0 is BTNC, input k is SW[k]
        await b.settle()
        # pin writes are applied by now (a write is not visible until the simulator has advanced)
        if k == 0:
            assert int(dut.BTNC.value) == 1 and int(dut.SW.value) == 0
        else:
            assert int(dut.BTNC.value) == 0 and int(dut.SW.value) == (1 << k)
        assert b.led() == 1 << k, f"input {k}: LED 0x{b.led():04x}"
        assert await b.rd(0) == 1 << k
        b.set_raw(0)
        await b.settle()
        assert b.led() == 0
    # SW[0] is unused
    b.sw0 = 1
    b.set_raw(0)
    await b.settle(2 * D + 8)
    assert b.led() == 0
    b.sw0 = 0
    b.set_raw(0)
    await b.clk(2)
    vals = await b.compare_all()
    assert vals[1] == ALL and vals[4:] == [0x02020202] * 4, vals


# req: REQ-04, REQ-06, REQ-21
@cocotb.test()
async def test_latency(dut):
    b = await Bench.create(dut)
    for k in (0, 1, 8, 15):
        for newlevel in (1, 0):
            s = len(b.tr_led)
            b.set_raw((newlevel << k))
            await b.clk(D + 12)
            i_r = next(i for i in range(s, len(b.tr_raw)) if ((b.tr_raw[i] >> k) & 1) == newlevel)
            i_l = next(i for i in range(s, len(b.tr_led)) if ((b.tr_led[i] >> k) & 1) == newlevel)
            lat = i_l - i_r + 1  # edges from the first sampling edge up to the one after which LED shows it
            # 2 clocks of synchroniser + DEBOUNCE_CYCLES (+1 for the registered LED)
            assert D + 2 <= lat <= D + 3, f"input {k} -> {newlevel}: latency {lat}"
    b.check()


# req: REQ-06, REQ-07
@cocotb.test()
async def test_debounce_boundary(dut):
    b = await Bench.create(dut)
    for k in (0, 7, 15):
        # --- rising direction from clean 0
        s = len(b.tr_led)
        for w in range(1, D):
            await b.pulse(k, w, gap=2)  # every width below DEBOUNCE_CYCLES: nothing
        for _ in range(4):
            await b.pulse(k, D - 1, gap=1)  # counter restarts on each return: nothing
        await b.settle()
        e = len(b.tr_led)
        assert all(v == 0 for v in b.tr_led[s:e]), f"input {k}: LED changed on a short pulse"
        # exactly DEBOUNCE_CYCLES clocks: the change happens
        s = len(b.tr_led)
        await b.pulse(k, D, gap=1)
        await b.settle(2 * D + 8)
        assert 1 in b.bits(s, len(b.tr_led), k), f"input {k}: pulse of DEBOUNCE_CYCLES did not change the level"
        assert b.led() == 0
        # --- falling direction from clean 1
        b.set_raw(1 << k)
        await b.settle()
        assert b.led() == 1 << k
        s = len(b.tr_led)
        for w in range(1, D):
            await b.pulse(k, w, gap=2)
        for _ in range(4):
            await b.pulse(k, D - 1, gap=1)
        await b.settle()
        assert all(v == 1 << k for v in b.tr_led[s:]), f"input {k}: LED changed on a short low pulse"
        s = len(b.tr_led)
        await b.pulse(k, D, gap=1)
        await b.settle(2 * D + 8)
        assert 0 in b.bits(s, len(b.tr_led), k)
        assert b.led() == 1 << k
        b.set_raw(0)
        await b.settle()
        assert b.led() == 0
    vals = await b.compare_all()  # counts and flags against the model
    assert vals[0] == 0
    b.check()


# req: REQ-05, REQ-07
@cocotb.test()
async def test_independence(dut):
    b = await Bench.create(dut)
    pairs = [(0, 1), (1, 0), (15, 14), (3, 12), (8, 7)]
    for a, c in pairs:
        for o in range(-3, D + 3):  # B starts at every clock of (and around) A's short pulse
            ta = 4
            tb = ta + o
            n = ta + 2 * D + 12 + max(o, 0)
            seq = [0] * n
            for t in range(ta, ta + D - 1):
                seq[t] |= 1 << a
            for t in range(tb, tb + D + 6):
                seq[t] |= 1 << c
            s = len(b.tr_led)
            await b.play(seq)
            b.set_raw(0)
            await b.clk(D + 6)
            e = len(b.tr_led)
            assert not any(b.bits(s, e, a)), f"pulse on {a} leaked (B={c}, offset {o})"
            assert any(b.bits(s, e, c)), f"input {c} did not change (offset {o})"
            assert all((v & ~(1 << c)) == 0 for v in b.tr_led[s:e])
            assert b.tr_led[e - 1] == 0
    # all sixteen short pulses at once, then staggered by one clock each
    s = len(b.tr_led)
    b.set_raw(ALL)
    await b.clk(D - 1)
    b.set_raw(0)
    await b.clk(D + 6)
    seq = [0] * (D + 24)
    for k in range(16):
        for t in range(k + 1, k + D):
            seq[t] |= 1 << k
    await b.play(seq)
    await b.settle()
    assert all(v == 0 for v in b.tr_led[s:]), "short pulses changed a level"
    # all sixteen long, staggered
    seq = [0] * (D + 40)
    for k in range(16):
        for t in range(k + 1, D + 40):
            seq[t] |= 1 << k
    await b.play(seq)
    await b.settle()
    assert b.led() == ALL
    b.set_raw(0)
    await b.settle()
    vals = await b.compare_all()
    assert vals[4:] == [0x02020202] * 4 or vals[4:] != [0] * 4


# req: REQ-08, REQ-09
@cocotb.test()
async def test_counters_wrap(dut):
    b = await Bench.create(dut)
    mask = (1 << 5) | (1 << 12)  # COUNT1 byte 1 and COUNT3 byte 0
    await b.toggle(255, mask)
    v1 = await b.rd(5)
    v3 = await b.rd(7)
    assert v1 == 255 << 8 and v3 == 255, (hex(v1), hex(v3))
    assert await b.rd(4) == 0 and await b.rd(6) == 0
    await b.toggle(1, mask)
    v1 = await b.rd(5)
    v3 = await b.rd(7)
    assert v1 == 0 and v3 == 0, "COUNT must wrap from 255 to 0"
    await b.toggle(2, mask)
    assert await b.rd(5) == 2 << 8 and await b.rd(7) == 2
    await b.compare_all()


# req: REQ-10, REQ-11, REQ-12, REQ-16, REQ-17
@cocotb.test()
async def test_edges_select(dut):
    b = await Bench.create(dut)
    rise, fall = 0xAAAA, 0xCCCC  # k%4: 0 none, 1 rise, 2 fall, 3 both
    await b.wr(2, rise)
    await b.wr(3, fall)
    assert await b.rd(2) == rise and await b.rd(3) == fall
    b.set_raw(ALL)
    await b.settle()
    assert await b.rd(1) == rise & ALL, "rising edges only where RISE_EN"
    await b.wr(1, 0xFFFF)
    assert await b.rd(1) == 0
    b.set_raw(0)
    await b.settle()
    assert await b.rd(1) == fall, "falling edges only where FALL_EN"
    await b.wr(1, 0x00C0)  # clears bits 6, 7 only
    assert await b.rd(1) == fall & ~0x00C0 & ALL
    await b.wr(1, 0x0000)  # writing 0 leaves the flags
    assert await b.rd(1) == fall & ~0x00C0 & ALL
    await b.wr(1, 0x2222)  # bits that are not set stay clear, others untouched
    cur = fall & ~0x00C0 & ALL & ~0x2222
    assert await b.rd(1) == cur
    # sticky: more events OR into the register, nothing clears it
    b.set_raw(ALL)
    await b.settle()
    cur |= rise
    assert await b.rd(1) == cur
    b.set_raw(0)
    await b.settle()
    cur |= fall
    assert await b.rd(1) == cur
    # both 0: nothing; both 1: both edges
    await b.wr(1, ALL)
    await b.wr(2, 0)
    await b.wr(3, 0)
    b.set_raw(ALL)
    await b.settle()
    b.set_raw(0)
    await b.settle()
    assert await b.rd(1) == 0
    await b.wr(2, ALL)
    await b.wr(3, ALL)
    b.set_raw(ALL)
    await b.settle()
    assert await b.rd(1) == ALL
    await b.wr(1, ALL)
    b.set_raw(0)
    await b.settle()
    assert await b.rd(1) == ALL
    # single inputs, rise only on odd inputs and fall only on even ones
    await b.wr(1, ALL)
    await b.wr(2, 0xAAAA)
    await b.wr(3, 0x5555)
    for k in (0, 5, 10, 15):
        b.set_raw(1 << k)
        await b.settle()
        exp_up = (1 << k) if (k % 2) else 0
        assert await b.rd(1) == exp_up
        await b.wr(1, ALL)
        b.set_raw(0)
        await b.settle()
        exp_dn = 0 if (k % 2) else (1 << k)
        assert await b.rd(1) == exp_dn
        await b.wr(1, ALL)
    await b.compare_all()


# req: REQ-24, REQ-08
@cocotb.test()
async def test_count_clear(dut):
    b = await Bench.create(dut)
    c = [1 + (k % 5) for k in range(16)]
    for r in range(5):
        mask = sum(1 << k for k in range(16) if c[k] > r)
        await b.toggle(1, mask, hold=D + 4)
    await b.settle()
    # each input toggled c[k] times; the number of clean changes is c[k]
    cnt = list(c)
    for bank in range(4):
        assert await b.rd(4 + bank) == packed(cnt, bank), f"COUNT{bank}"
    await b.compare_all()
    lvl = await b.rd(0)
    edges = await b.rd(1)
    for bank, junk in ((0, 0x12345678), (2, 0), (3, 0xFFFFFFFF), (1, 0x00000001)):
        await b.wr(4 + bank, junk)
        for i in range(4):
            cnt[bank * 4 + i] = 0
        for bk in range(4):
            assert await b.rd(4 + bk) == packed(cnt, bk), f"after clearing COUNT{bank}: COUNT{bk}"
        assert await b.rd(0) == lvl and await b.rd(1) == edges
    assert cnt == [0] * 16
    # counting restarts from zero
    await b.toggle(1, 1 << 9)
    assert await b.rd(6) == 0x00000100
    await b.compare_all()


# req: REQ-22, REQ-23
@cocotb.test()
async def test_unmapped(dut):
    b = await Bench.create(dut)
    await b.toggle(2, 0x0006)  # inputs 1, 2: up and down, count 2 each
    await b.toggle(1, 0x8001)  # inputs 15 and 0 up, count 1 each
    before = await b.compare_all()
    assert before[0] == 0x8001, hex(before[0])
    assert before[4] == 0x00020201 and before[7] == 0x01000000, [hex(v) for v in before]
    for off in (0x08, 0x09, 0x0F, 0x10, 0x20, 0x40, 0x7E, 0x7F):
        assert await b.rd(off) == 0, f"offset 0x{off:02x} must read 0"
    for off in (0x08, 0x0C, 0x30, 0x7F, 0x00):  # unmapped and LEVEL: writes ignored, no error
        await b.wr(off, 0xFFFFFFFF)
    for off in (0x08, 0x7F):
        assert await b.rd(off) == 0
    after = await b.compare_all()
    assert after == before, "ignored writes changed state"
    assert await b.rd(0) == 0x8001


# req: REQ-15, REQ-16, REQ-17, REQ-18, REQ-22
@cocotb.test()
async def test_shell_regs(dut):
    b = await Bench.create(dut)
    st, val, raw = await b.transact(1, 0x00)
    assert raw[:2] == b"\x5a\x00" and raw[2:6] == bytes([0x4B, 0x4E, 0x42, 0x44]), raw.hex()
    for off in (2, 3):
        for v in (0, 0xFFFF, 0x5A5A, 0xA5A5, 0x0001, 0x8000, 0x1234):
            await b.wr(off, v)
            assert await b.rd(off) == v
            await b.rd_chk(off)
    await b.wr(2, 0xFFFF)
    await b.wr(3, 0)
    b.set_raw(0x0F0F)
    await b.settle()
    assert await b.rd(0) == 0x0F0F
    assert await b.rd(1) == 0x0F0F
    await b.wr(1, 0x000F)
    assert await b.rd(1) == 0x0F00
    # inputs 0-3 -> COUNT0, 4-7 -> COUNT1, 8-11 -> COUNT2, 12-15 -> COUNT3
    assert await b.rd(4) == 0x01010101 and await b.rd(5) == 0
    assert await b.rd(6) == 0x01010101 and await b.rd(7) == 0
    await b.wr(1, 0xFFFF)
    assert await b.rd(1) == 0
    await b.compare_all()


# req: REQ-14, REQ-13
@cocotb.test()
async def test_reset_up_switch(dut):
    b = await Bench.create(dut, raw_at_reset=ALL)
    await b.clk(D + 12)
    first_active = next(i for i, r in enumerate(b.tr_rstn) if r == 1)
    first_led = next(i for i, v in enumerate(b.tr_led) if v != 0)
    lat = first_led - first_active + 1
    assert D + 2 <= lat <= D + 3, f"rising edge {lat} clocks after reset release"
    assert b.led() == ALL
    vals = await b.compare_all()
    assert vals[0] == ALL and vals[1] == ALL and vals[4:] == [0x01010101] * 4, vals
    # a switch that is up at reset and drops before DEBOUNCE_CYCLES gives nothing
    await b.reset(ALL, cycles=3)
    s = len(b.tr_led)
    await b.clk(D - 5)
    b.set_raw(0)
    await b.settle(2 * D)
    assert all(v == 0 for v in b.tr_led[s:])
    vals = await b.compare_all()
    assert vals == [0, 0, ALL, 0, 0, 0, 0, 0], vals


# req: REQ-06, REQ-07, REQ-08, REQ-10, REQ-11, REQ-12, REQ-15, REQ-24
@cocotb.test()
async def test_random_activity(dut):
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    rng = random.Random(seed)
    b = await Bench.create(dut)
    widths = [1, 2, D - 2, D - 1, D, D + 1, 2 * D, 3 * D]
    for phase in range(9):
        mode = rng.choice(["glitchy", "steps", "pulses"])
        if mode == "glitchy":
            for _ in range(150):
                m = 0
                if rng.random() < 0.25:
                    for _ in range(rng.randint(1, 3)):
                        m |= 1 << rng.randrange(16)
                b.set_raw(b.raw ^ m)
                await b.clk(1)
        elif mode == "steps":
            for _ in range(5):
                m = rng.getrandbits(16) & rng.getrandbits(16)
                b.set_raw(b.raw ^ m)
                await b.clk(rng.choice(widths))
        else:
            for _ in range(8):
                k = rng.randrange(16)
                await b.pulse(k, rng.choice(widths), gap=rng.randint(1, 4))
        await b.settle(D + 10)
        for _ in range(3):
            await b.rd_chk(rng.randrange(8))
        op = rng.choice(["edges", "rise", "fall", "count", "none"])
        if op == "edges":
            await b.wr(1, rng.getrandbits(16))
        elif op == "rise":
            await b.wr(2, rng.getrandbits(16))
        elif op == "fall":
            await b.wr(3, rng.getrandbits(16))
        elif op == "count":
            await b.wr(4 + rng.randrange(4), rng.getrandbits(32))
        await b.rd_chk(rng.choice([1, 4, 5, 6, 7]))
    await b.compare_all()
    b.check()
