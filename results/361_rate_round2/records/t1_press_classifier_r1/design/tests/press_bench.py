"""cocotb bench for t1_press_classifier_top, checked against model.py."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import ClockCycles, RisingEdge, Timer  # noqa: E402

P = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=600, BUILD_STAMP=0,
         DEBOUNCE_CYCLES=3, LONG_CYCLES=6, TICK_CYCLES=2)
CPB = P["CLKS_PER_BIT"]
DEB = P["DEBOUNCE_CYCLES"]
LONG = P["LONG_CYCLES"]
TICK = P["TICK_CYCLES"]
WIN = 0x80


def xor8(bs):
    r = 0
    for b in bs:
        r ^= b
    return r


def sim_press(high, low=60):
    """Fresh model: one raw press of `high` clocks; returns the model afterwards."""
    m = Model(**P)
    for _ in range(6):
        m.step({"BTNC": 0, "CPU_RESETN": 1})
    for _ in range(high):
        m.step({"BTNC": 1, "CPU_RESETN": 1})
    for _ in range(low):
        m.step({"BTNC": 0, "CPU_RESETN": 1})
    return m


def min_high(cls):
    for h in range(1, 400):
        m = sim_press(h)
        if (m.long if cls == "long" else m.short) == 1:
            return h
    raise AssertionError("no press length found")


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.m = Model(**P)
        self.btn = 0
        self.rstn = 0
        self.check = True
        self.seen = set()

    async def cycle(self):
        d = self.dut
        d.BTNC.value = self.btn
        d.CPU_RESETN.value = self.rstn
        await RisingEdge(d.CLK100MHZ)
        await Timer(1, "ns")
        out = self.m.step({"BTNC": self.btn, "CPU_RESETN": self.rstn})
        led = int(d.LED.value)
        self.seen.add(led)
        # REQ-11: LED[7:2] always 0
        assert (led >> 2) & 0x3F == 0, f"LED[7:2] not zero: {led:#06x}"
        if self.check:
            assert led == out["LED"], f"LED {led:#06x} != model {out['LED']:#06x}"

    async def cycles(self, n):
        for _ in range(n):
            await self.cycle()

    async def press(self, high, low=None):
        self.btn = 1
        await self.cycles(high)
        self.btn = 0
        await self.cycles(DEB + 8 if low is None else low)

    # ---- UART shell -------------------------------------------------
    async def send_byte(self, b):
        bits = [0] + [(b >> i) & 1 for i in range(8)] + [1]
        for bit in bits:
            self.dut.UART_TXD_IN.value = bit
            await self.cycles(CPB)

    async def recv_byte(self, timeout=4000):
        n = 0
        while int(self.dut.UART_RXD_OUT.value) != 0:
            await self.cycle()
            n += 1
            assert n < timeout, "no response from the shell"
        await self.cycles(CPB // 2)
        assert int(self.dut.UART_RXD_OUT.value) == 0, "start bit glitch"
        v = 0
        for i in range(8):
            await self.cycles(CPB)
            v |= int(self.dut.UART_RXD_OUT.value) << i
        await self.cycles(CPB)
        assert int(self.dut.UART_RXD_OUT.value) == 1, "stop bit low"
        return v

    async def xfer(self, cmd, addr, data=0):
        body = bytes([cmd, addr]) + data.to_bytes(4, "little")
        frame = bytes([0xA5]) + body + bytes([xor8(body)])
        for b in frame:
            await self.send_byte(b)
        self.dut.UART_TXD_IN.value = 1
        rx = []
        for _ in range(7):
            rx.append(await self.recv_byte())
        assert rx[0] == 0x5A, f"bad response sync {rx}"
        assert xor8(rx[1:6]) == rx[6], f"bad response checksum {rx}"
        await self.cycles(CPB)
        return rx[1], int.from_bytes(bytes(rx[2:6]), "little")

    async def rd(self, off):
        st, v = await self.xfer(1, WIN + off)
        assert st == 0, f"read of window offset {off:#x} status {st}"
        return v

    async def rd_shell(self, addr):
        st, v = await self.xfer(1, addr)
        assert st == 0
        return v

    async def wr(self, off, val):
        # LED compare is paused: the exact clock of the clear inside the transfer is not modelled.
        self.check = False
        st, _ = await self.xfer(2, WIN + off, val)
        self.check = True
        self.m.write_reg(off, val)
        return st

    async def check_regs(self, offs=(0, 1, 2, 3)):
        for o in offs:
            v = await self.rd(o)
            e = self.m.read_reg(o)
            assert v == e, f"reg {o}: rtl {v:#x} model {e:#x}"


async def start(dut):
    env = Env(dut)
    dut.BTNC.value = 0
    dut.UART_TXD_IN.value = 1
    dut.CPU_RESETN.value = 0
    cocotb.start_soon(Clock(dut.CLK100MHZ, 10, "ns").start())
    env.rstn = 0
    await env.cycles(4)
    env.rstn = 1
    await env.cycles(8)
    return env


async def async_reset(env, width_ns=3):
    """Pulse CPU_RESETN low between two clock edges and check that the outputs clear with no edge."""
    d = env.dut
    d.CPU_RESETN.value = 0
    await Timer(1, "ns")
    assert int(d.LED.value) == 0, "LED not cleared by asynchronous reset"
    assert int(d.UART_RXD_OUT.value) == 1, "UART idle level not restored by reset"
    await Timer(width_ns, "ns")
    d.CPU_RESETN.value = 1
    env.m.reset()


# req: REQ-12, REQ-17, REQ-18, REQ-18B, REQ-20, REQ-23, REQ-24
@cocotb.test()
async def test_reset_and_ids(dut):
    env = await start(dut)
    assert int(dut.LED.value) == 0
    did = await env.rd_shell(0x00)
    assert did == 0x50525343, f"design ID {did:#x}"   # "PRSC", MSB first
    for o in range(4):
        assert await env.rd(o) == 0
    for o in (0x04, 0x05, 0x10, 0x3F, 0x40, 0x7F):
        assert await env.rd(o) == 0, f"offset {o:#x} must read 0"
    # map: a short press shows only at offset 0, a long one only at offset 1
    hs, hl = min_high("short"), min_high("long")
    await env.press(hs + 1)
    assert await env.rd(0) == 1 and await env.rd(1) == 0
    assert (await env.rd(2)) >> 16 == 0
    await env.press(hl + 1)
    assert await env.rd(0) == 1 and await env.rd(1) == 1
    assert (await env.rd(2)) >> 16 == 1
    await env.check_regs()
    for o in (0x04, 0x20, 0x7F):
        assert await env.rd(o) == 0


# req: REQ-02, REQ-03, REQ-05, REQ-06, REQ-08, REQ-09, REQ-10, REQ-11, REQ-13, REQ-13B, REQ-15B, REQ-16B, REQ-16C
@cocotb.test()
async def test_press_classification(dut):
    env = await start(dut)
    hs, hl = min_high("short"), min_high("long")
    assert hs < hl
    ns = nl = 0
    seq = ["s", "s", "l", "s", "l", "l", "s", "s", "s", "l"]
    for i, k in enumerate(seq):
        if k == "s":
            await env.press(hs + (i % 3))
            ns += 1
        else:
            await env.press(hl + (i % 4))
            nl += 1
        led = int(dut.LED.value)
        assert led == (((ns & 0xFF) << 8) | ((nl & 1) << 1) | (ns & 1)), f"LED {led:#x} after {ns}/{nl}"
        assert await env.rd(0) == ns
        assert await env.rd(1) == nl
        last = await env.rd(2)
        assert (last >> 16) == (1 if k == "l" else 0)
        st = await env.rd(3)
        assert st == (((nl & 1) << 2) | ((ns & 1) << 1)), f"STATUS {st:#x}"
        await env.check_regs((2,))


# req: REQ-04, REQ-16, REQ-16B, REQ-16C
@cocotb.test()
async def test_hold_stable(dut):
    env = await start(dut)
    hs, hl = min_high("short"), min_high("long")
    await env.press(hs + 1)
    await env.press(hl + 1)
    await env.press(hs + 1)
    pre = [await env.rd(o) for o in range(4)]
    led_pre = int(dut.LED.value)
    assert pre[3] & 1 == 0
    env.seen = set()
    env.btn = 1
    await env.cycles(DEB + 10)
    for o in range(3):
        assert await env.rd(o) == pre[o], f"register {o} changed while held"
    st = await env.rd(3)
    assert st & 1 == 1, "debounced level not visible in STATUS while held"
    assert st >> 1 == pre[3] >> 1, "LED bits changed while held"
    assert env.seen == {led_pre}, f"LED changed while held: {env.seen}"
    await env.check_regs()
    env.btn = 0
    await env.cycles(DEB + 8)
    assert (await env.rd(3)) & 1 == 0
    assert await env.rd(1) == 2   # the long hold counted once at release
    assert await env.rd(0) == 2
    await env.check_regs()


# req: REQ-02, REQ-03, REQ-07, REQ-15, REQ-15B
@cocotb.test()
async def test_length_sweep(dut):
    env = await start(dut)
    hs, hl = min_high("short"), min_high("long")
    prev = None
    nshort = nlong = 0
    for h in range(hs, hl + 5):
        await env.press(h)
        v = await env.rd(2)
        e = env.m.read_reg(2)
        assert v == e, f"LAST for raw hold {h}: rtl {v:#x} model {e:#x}"
        is_long = h >= hl
        assert (v >> 16) == (1 if is_long else 0)
        nlong += is_long
        nshort += not is_long
        if prev is not None:
            assert 0 <= (v & 0xFFFF) - prev <= 1 or is_long and not prev_long
        prev, prev_long = v & 0xFFFF, is_long
    # long presses of widely different length: floor(H/TICK)
    for h in (hl + 9, hl + 20, hl + 41, 150):
        await env.press(h)
        v = await env.rd(2)
        assert v == env.m.read_reg(2), f"LAST for {h}"
        assert (v >> 16) == 1
        nlong += 1
    assert await env.rd(0) == nshort
    assert await env.rd(1) == nlong


# req: REQ-01
@cocotb.test()
async def test_debounce_window(dut):
    env = await start(dut)
    # isolated pulses of every width around the debounce time (both readings meet the model)
    for w in range(1, DEB + 5):
        await env.press(w)
        await env.check_regs((0, 2))
    # glitch in the low state after the rising edge, at each clock of the window
    for k in range(1, DEB + 4):
        env.btn = 1
        await env.cycles(k)
        env.btn = 0
        await env.cycles(1)
        env.btn = 1
        await env.cycles(20)
        env.btn = 0
        await env.cycles(DEB + 8)
        await env.check_regs((0, 2))
    # low gaps of every width inside a held press
    for g in range(1, DEB + 3):
        env.btn = 1
        await env.cycles(20)
        env.btn = 0
        await env.cycles(g)
        env.btn = 1
        await env.cycles(20)
        env.btn = 0
        await env.cycles(DEB + 8)
        await env.check_regs((0, 1, 2))


# req: REQ-14, REQ-14B, REQ-25, REQ-25B
@cocotb.test()
async def test_write_clear(dut):
    env = await start(dut)
    hs, hl = min_high("short"), min_high("long")
    for _ in range(3):
        await env.press(hs + 1)
    for _ in range(2):
        await env.press(hl + 1)
    pre = [await env.rd(o) for o in range(4)]
    assert pre[0] == 3 and pre[1] == 2
    # writes to RO registers and unmapped offsets are ignored
    for off, val in ((2, 0xFFFFFFFF), (3, 0x7), (4, 0x1234), (0x20, 1), (0x7F, 0xFFFFFFFF)):
        await env.wr(off, val)
        for o in range(4):
            assert await env.rd(o) == pre[o], f"write {off:#x} changed register {o}"
        assert await env.rd(off) == (pre[off] if off < 4 else 0)
    # clear SHORT_COUNT only
    await env.wr(0, 0x1234)
    assert await env.rd(0) == 0
    assert await env.rd(1) == 2
    assert (await env.rd(2)) == pre[2]
    assert (int(dut.LED.value) >> 8) == 0
    await env.press(hs + 1)
    assert await env.rd(0) == 1
    # clear LONG_COUNT only
    await env.wr(1, 0)
    assert await env.rd(1) == 0
    assert await env.rd(0) == 1
    await env.press(hl + 1)
    assert await env.rd(1) == 1
    await env.check_regs()


# req: REQ-12, REQ-20, REQ-20B, REQ-21, REQ-22
@cocotb.test()
async def test_reset_behaviour(dut):
    env = await start(dut)
    hs, hl = min_high("short"), min_high("long")
    await env.press(hs + 1)
    await env.press(hl + 1)
    await env.press(hs + 2)
    assert int(dut.LED.value) != 0
    # asynchronous assertion: no clock edge between the reset and the cleared outputs
    env.btn = 1
    await env.cycles(DEB + 10)           # debounced level is high
    await async_reset(env)
    env.btn = 0
    await env.cycles(10)
    assert int(dut.LED.value) == 0
    for o in range(4):
        assert await env.rd(o) == 0, f"register {o} not reset"
    await env.press(hs + 1)
    await env.check_regs()
    assert await env.rd(0) == 1
    # reset held across clock edges with the button held, release at mid-cycle
    env.btn = 1
    env.rstn = 0
    await env.cycles(5)
    assert int(dut.LED.value) == 0
    env.btn = 0
    await env.cycles(2)
    await Timer(4, "ns")
    dut.CPU_RESETN.value = 1
    env.rstn = 1
    await env.cycles(10)
    for o in range(4):
        assert await env.rd(o) == 0, f"register {o} not reset (held reset)"
    await env.press(hl + 1)
    assert await env.rd(1) == 1 and await env.rd(0) == 0
    await env.check_regs()
    # reset pulse that is shorter than a clock period still clears (asynchronous)
    await async_reset(env, 2)
    await env.cycles(10)
    assert int(dut.LED.value) == 0
    assert await env.rd(1) == 0
    await env.press(hs + 1)
    await env.check_regs()


# req: REQ-07, REQ-27
@cocotb.test()
async def test_saturation(dut):
    env = await start(dut)
    raw = 2 * 65536 + DEB + 30   # H is about 131100 clocks: floor(H/TICK) = 65550 would wrap
    env.btn = 1
    await env.cycles(raw)
    env.btn = 0
    await env.cycles(DEB + 8)
    v = await env.rd(2)
    assert v == 0x1FFFF, f"LAST {v:#x}, expected 0xFFFF saturated with LAST_LONG"
    assert v == env.m.read_reg(2)
    await env.press(min_high("short") + 1)
    v = await env.rd(2)
    assert v == env.m.read_reg(2) and v < 0x100, "LAST recovers after a short press"


# req: REQ-05, REQ-06, REQ-10, REQ-28, REQ-29
@cocotb.test()
async def test_count_wrap(dut):
    env = await start(dut)
    env.check = False   # long loop below runs without the lock-step model
    clk = dut.CLK100MHZ
    hs, hl = min_high("short") + 1, min_high("long") + 1
    low = DEB + 7

    async def fast(hi):
        dut.BTNC.value = 1
        await ClockCycles(clk, hi)
        dut.BTNC.value = 0
        await ClockCycles(clk, low)

    async def settle():
        env.btn = 0
        await env.cycles(low)

    # SHORT_COUNT
    for _ in range(65535):
        await fast(hs)
    await settle()
    assert await env.rd(0) == 0xFFFF
    assert (int(dut.LED.value) >> 8) == 0xFF
    assert await env.rd(1) == 0
    assert (await env.rd(3)) >> 1 == 1          # 65535 toggles of LED[0]
    await env.press(hs)
    assert await env.rd(0) == 0, "SHORT_COUNT wraps to 0 at 65536"
    assert (int(dut.LED.value) >> 8) == 0
    assert (await env.rd(3)) >> 1 == 0
    await env.press(hs)
    assert await env.rd(0) == 1
    assert (int(dut.LED.value) >> 8) == 1
    assert await env.rd(1) == 0
    # LONG_COUNT
    for _ in range(65535):
        await fast(hl)
    await settle()
    assert await env.rd(1) == 0xFFFF
    assert await env.rd(0) == 1
    assert ((await env.rd(3)) >> 2) & 1 == 1
    await env.press(hl)
    assert await env.rd(1) == 0, "LONG_COUNT wraps to 0 at 65536"
    assert ((await env.rd(3)) >> 2) & 1 == 0
    await env.press(hl)
    assert await env.rd(1) == 1
    assert await env.rd(0) == 1


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-13, REQ-15, REQ-16, REQ-25B
@cocotb.test()
async def test_random_traffic(dut):
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    rng = random.Random(seed)
    env = await start(dut)
    widths = [1, 2, DEB - 1, DEB, DEB + 1, DEB + 2, LONG - 1, LONG, LONG + 1, LONG + DEB,
              LONG + DEB + 1, LONG + DEB + 2]
    for it in range(22):
        level = 1
        for _ in range(rng.randint(1, 6)):
            w = rng.choice(widths) if rng.random() < 0.7 else rng.randint(1, 3 * LONG)
            env.btn = level
            await env.cycles(w)
            level ^= 1
        env.btn = 0
        await env.cycles(DEB + 8)
        r = rng.random()
        if r < 0.15:
            await env.wr(rng.choice([0, 1]), rng.choice([0, 1, 0xFFFFFFFF, rng.getrandbits(32)]))
        elif r < 0.3:
            await env.wr(rng.choice([2, 3, 4, 0x30, 0x7F]), rng.getrandbits(32))
        offs = rng.sample(range(4), rng.randint(1, 4)) + [rng.choice([4, 5, 0x11, 0x7E])]
        for o in offs:
            v = await env.rd(o)
            assert v == env.m.read_reg(o), f"iter {it} reg {o:#x}: rtl {v:#x} model {env.m.read_reg(o):#x}"
