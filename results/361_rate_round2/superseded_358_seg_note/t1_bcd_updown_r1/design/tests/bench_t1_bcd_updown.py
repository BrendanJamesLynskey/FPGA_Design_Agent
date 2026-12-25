"""cocotb bench for t1_bcd_updown_top, checked against model.py (lock-step, compared once settled)."""
import random
import sys
from itertools import groupby
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

PARAMS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=4000, BUILD_STAMP=0,
              DEBOUNCE_CYCLES=16, REFRESH_BITS=4)
DEB = PARAMS["DEBOUNCE_CYCLES"]
RB = PARAMS["REFRESH_BITS"]
CPB = PARAMS["CLKS_PER_BIT"]
HOLD = DEB + 8      # clearly past the debounce time (exact boundary depends on synchroniser depth)
GAP = DEB + 8       # clearly long enough for the debounced level to fall again
SHORT = DEB - 5     # clearly shorter than the debounce time
DESIGN_ID = 0x42434455  # "BCDU"
SEG = {0: 0x3F, 1: 0x06, 2: 0x5B, 3: 0x4F, 4: 0x66, 5: 0x6D, 6: 0x7D, 7: 0x07, 8: 0x7F, 9: 0x6F}
STEPS = (1, 2, 5, 10)


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model(**PARAMS)
        self.cur = dict(CPU_RESETN=0, BTNU=0, BTND=0, SW=0, UART_TXD_IN=1)
        self.checking = False
        self.resp_led = None
        self.wraps_known = True

    @staticmethod
    def val(sig):
        try:
            return int(sig.value)
        except ValueError:
            return None

    def sample(self):
        d = self.dut
        return dict(LED=self.val(d.LED), AN=self.val(d.AN), seg=self.val(d.seg),
                    rx=self.val(d.UART_RXD_OUT))

    def apply(self, upd):
        upd = {k: int(v) for k, v in upd.items()}
        self.cur.update(upd)
        for k, v in upd.items():
            getattr(self.dut, k).value = v
        self.m.step(upd)

    async def tick(self, **upd):
        """One clock: at the falling edge sample the outputs, then drive the inputs for the next rising edge."""
        await FallingEdge(self.dut.CLK100MHZ)
        out = self.sample()
        if self.checking:
            if out["LED"] is not None:
                assert out["LED"] >> 14 == 0, "LED[15:14] must be 0"
            if out["AN"] is not None:
                assert out["AN"] >> 4 == 0xF, "AN[7:4] must be off"
        self.apply(upd)
        return out

    async def idle(self, n):
        for _ in range(n):
            await self.tick()

    async def check_led(self, exp=None):
        o = await self.tick()
        assert o["LED"] == self.m.count, f"LED {o['LED']} != model count {self.m.count}"
        if exp is not None:
            assert o["LED"] == exp, f"LED {o['LED']} != expected {exp}"


async def start(dut):
    cocotb.start_soon(Clock(dut.CLK100MHZ, 10, "ns").start())
    env = Env(dut)
    env.apply(dict(env.cur))
    await env.idle(6)
    await env.tick(CPU_RESETN=1)
    await env.idle(6)
    env.checking = True
    return env


# ---------------------------------------------------------------- shell over UART
async def uart_tx(env, b):
    for bit in [0] + [(b >> i) & 1 for i in range(8)] + [1]:
        for _ in range(CPB):
            await env.tick(UART_TXD_IN=bit)


async def uart_rx(env, limit=4000):
    n = 0
    while True:
        o = await env.tick()
        if o["rx"] == 0:
            break
        n += 1
        assert n < limit, "no response from the shell"
    first_led = o["LED"]
    for _ in range(CPB + CPB // 2):
        o = await env.tick()
    v = 0
    for i in range(8):
        if i:
            for _ in range(CPB):
                o = await env.tick()
        v |= (o["rx"] & 1) << i
    for _ in range(CPB):
        o = await env.tick()
    assert o["rx"] == 1, "stop bit"
    return v, first_led


def xor8(bs):
    r = 0
    for b in bs:
        r ^= b
    return r


async def transact(env, cmd, addr, data=0):
    body = [cmd, addr] + list(data.to_bytes(4, "little"))
    for b in [0xA5] + body + [xor8(body)]:
        await uart_tx(env, b)
    resp = []
    for i in range(7):
        b, led = await uart_rx(env)
        if i == 0:
            env.resp_led = led
        resp.append(b)
    assert resp[0] == 0x5A
    assert xor8(resp[1:6]) == resp[6], "response checksum"
    await env.idle(10)
    return resp[1], int.from_bytes(bytes(resp[2:6]), "little")


async def sh_read(env, addr):
    st, d = await transact(env, 1, addr)
    assert st == 0, f"read 0x{addr:02X} status {st}"
    return d


async def sh_write(env, addr, v):
    st, _ = await transact(env, 2, addr, v)
    assert st == 0, f"write 0x{addr:02X} status {st}"


async def reg_read(env, off):
    return await sh_read(env, 0x80 + off)


async def reg_write(env, off, v):
    await sh_write(env, 0x80 + off, v)
    env.m.write_reg(off, v)
    if off == 0:
        env.wraps_known = False   # effect of a COUNT write on WRAPS is not specified
    if off == 2:
        env.wraps_known = True


async def check_regs(env, wraps=True):
    for off in (0, 1, 2, 3):
        if off == 2 and not (wraps and env.wraps_known):
            continue
        got = await reg_read(env, off)
        exp = env.m.read_reg(off)
        assert got == exp, f"reg {off}: dut {got:#x} model {exp:#x}"
    await env.check_led()


# ---------------------------------------------------------------- buttons
async def press(env, up=0, down=0, hold=HOLD, gap=GAP):
    await env.tick(BTNU=up, BTND=down)
    await env.idle(hold - 1)
    await env.tick(BTNU=0, BTND=0)
    await env.idle(gap)


async def press_skew(env, first, second, skew, hold=HOLD):
    """`first` button rises, `second` rises `skew` clocks later, both released together."""
    await env.tick(**{first: 1})
    await env.idle(skew - 1)
    await env.tick(**{second: 1})
    await env.idle(hold - 1)
    await env.tick(BTNU=0, BTND=0)
    await env.idle(GAP)


async def set_sw(env, sel, noise=0):
    await env.tick(SW=((sel & 3) << 1) | (noise & 0xFFF9))
    await env.idle(4)


def bcd(v):
    return int(f"{v:04d}", 16)


# ---------------------------------------------------------------- tests
# req: REQ-10, REQ-10b, REQ-10c, REQ-15, REQ-11, REQ-11b, REQ-13, REQ-14
@cocotb.test()
async def test_reset_values_and_id(dut):
    env = await start(dut)
    assert await sh_read(env, 0x00) == DESIGN_ID
    assert await sh_read(env, 0x01) == 0x00010001
    assert await reg_read(env, 0) == 0
    assert await reg_read(env, 1) == 0
    assert await reg_read(env, 2) == 0
    assert await reg_read(env, 3) == 1
    await env.check_led(0)


# req: REQ-11, REQ-11b, REQ-12, REQ-12b, REQ-13, REQ-13b, REQ-14, REQ-14b, REQ-14c, REQ-14d, REQ-09
@cocotb.test()
async def test_shell_registers(dut):
    env = await start(dut)
    for v in (0, 1, 9, 10, 99, 100, 1234, 9999, 4321):
        await reg_write(env, 0, v)
        # count updated (LED follows) by the time the response starts
        assert env.resp_led == v, f"LED {env.resp_led} at response start, wrote {v}"
        assert await reg_read(env, 0) == v
        assert await reg_read(env, 1) == bcd(v)
        await env.check_led(v)
    # writes of 10000 or more leave the count unchanged
    for bad in (10000, 10001, 0x4000 + 5, 0xFFFF, 0xFFFFFFFF, 0x80000000, 65535):
        await reg_write(env, 0, bad)
        assert await reg_read(env, 0) == 4321
        await env.check_led(4321)
    # WRAPS: clear, count one wrap, clear by writing any value
    await reg_write(env, 2, 0)
    assert await reg_read(env, 2) == 0
    await reg_write(env, 0, 9999)
    await reg_write(env, 2, 0)
    await press(env, up=1)
    assert await reg_read(env, 2) == 1
    assert await reg_read(env, 0) == 0
    await reg_write(env, 2, 0xFF)
    assert await reg_read(env, 2) == 0
    # STEP follows the switches
    for sel in range(4):
        await set_sw(env, sel, noise=random.Random(sel).getrandbits(16))
        assert await reg_read(env, 3) == STEPS[sel]
    await set_sw(env, 0)
    # writes to RO registers are ignored
    await reg_write(env, 0, 4321)
    await reg_write(env, 2, 0)
    for off, v in ((1, 0x1234), (1, 0), (3, 0xF), (3, 0x7)):
        await sh_write(env, 0x80 + off, v)
        await check_regs(env)
    # unmapped offsets 0x04..0x7F read 0, writes ignored
    for off in (4, 5, 6, 0x10, 0x40, 0x7E, 0x7F):
        assert await reg_read(env, off) == 0
        await sh_write(env, 0x80 + off, 0xFFFFFFFF)
        assert await reg_read(env, off) == 0
    await check_regs(env)


# req: REQ-01, REQ-02, REQ-05, REQ-05b, REQ-05c, REQ-09, REQ-09b
@cocotb.test()
async def test_button_up_down(dut):
    env = await start(dut)
    exp = 0
    for btn, step_dir in (("u", 1), ("u", 1), ("u", 1), ("d", -1), ("d", -1), ("d", -1), ("d", -1)):
        await press(env, up=btn == "u", down=btn == "d")
        exp = (exp + step_dir) % 10000
        await env.check_led(exp)
    assert exp == 9999
    # a long hold gives exactly one step, no repeat
    await env.tick(BTNU=1)
    await env.idle(6 * DEB)
    await env.tick(BTNU=0)
    await env.idle(GAP)
    exp = (exp + 1) % 10000
    await env.check_led(exp)
    await env.tick(BTND=1)
    await env.idle(6 * DEB)
    await env.tick(BTND=0)
    await env.idle(GAP)
    exp = (exp - 1) % 10000
    await env.check_led(exp)
    assert await reg_read(env, 0) == exp
    assert await reg_read(env, 1) == bcd(exp)
    assert await reg_read(env, 2) == env.m.wraps


# req: REQ-03, REQ-14, REQ-01, REQ-02
# Reading: the step is SW[2:1] as stable at the press (SW is held steady through each press).
@cocotb.test()
async def test_step_select(dut):
    env = await start(dut)
    rng = random.Random(7)
    for sel in (0, 1, 2, 3, 3, 2, 1, 0):
        await set_sw(env, sel, noise=rng.getrandbits(16))
        await reg_write(env, 0, 100)
        assert await reg_read(env, 3) == STEPS[sel]
        await press(env, up=1)
        await env.check_led(100 + STEPS[sel])
        await press(env, down=1)
        await env.check_led(100)
        await press(env, down=1)
        await env.check_led(100 - STEPS[sel])


# req: REQ-04
@cocotb.test()
async def test_debounce_short_pulse(dut):
    env = await start(dut)
    await reg_write(env, 0, 50)
    c = 50
    for btn in ("BTNU", "BTND"):
        for n in (1, 2, 3, SHORT):
            await env.tick(**{btn: 1})
            await env.idle(n - 1)
            await env.tick(**{btn: 0})
            await env.idle(GAP)
            await env.check_led(c)
        # bounce on the way in: many short highs then a stable level, one step in all
        for _ in range(4):
            await env.tick(**{btn: 1})
            await env.idle(4)
            await env.tick(**{btn: 0})
            await env.idle(2)
        await env.tick(**{btn: 1})
        await env.idle(HOLD)
        await env.tick(**{btn: 0})
        await env.idle(GAP)
        c += 1 if btn == "BTNU" else -1
        await env.check_led(c)
    # bounce on the way out after acceptance gives no second step
    await env.tick(BTNU=1)
    await env.idle(HOLD)
    await env.tick(BTNU=0)
    await env.idle(3)
    await env.tick(BTNU=1)
    await env.idle(HOLD)
    await env.tick(BTNU=0)
    await env.idle(GAP)
    c += 1
    await env.check_led(c)
    # both buttons short together: nothing
    await env.tick(BTNU=1, BTND=1)
    await env.idle(SHORT - 1)
    await env.tick(BTNU=0, BTND=0)
    await env.idle(GAP)
    await env.check_led(c)


# req: REQ-05b, REQ-05c, REQ-06, REQ-06b
@cocotb.test()
async def test_wrap_count(dut):
    env = await start(dut)
    cases = [(9998, 2, "u", 3, 1), (3, 2, "d", 9998, 1), (9990, 3, "u", 0, 1), (9, 3, "d", 9999, 1),
             (10, 3, "d", 0, 0), (9989, 3, "u", 9999, 0), (9999, 0, "u", 0, 1), (0, 0, "d", 9999, 1),
             (9995, 2, "u", 0, 1), (4, 2, "d", 9999, 1), (5, 2, "d", 0, 0), (9994, 2, "u", 9999, 0)]
    for start_c, sel, b, exp_c, exp_w in cases:
        await set_sw(env, sel)
        await reg_write(env, 0, start_c)
        await reg_write(env, 2, 0)
        await press(env, up=b == "u", down=b == "d")
        await env.check_led(exp_c)
        w = await reg_read(env, 2)
        assert w == exp_w, f"{start_c} step{STEPS[sel]} {b}: wraps {w} expected {exp_w}"
    # roll over from 255 to 0
    await set_sw(env, 0)
    await reg_write(env, 0, 9999)
    await reg_write(env, 2, 0)
    for k in range(1, 256):
        up = k % 2 == 1
        await press(env, up=up, down=not up)
        await env.check_led(0 if up else 9999)
    # after 255 wraps (last one up) the count is 0, so the 256th wrap is a down press
    assert await reg_read(env, 2) == 255
    assert env.m.wraps == 255
    await press(env, down=1)        # 256th wrap: 0 -> 9999
    await env.check_led(9999)
    assert await reg_read(env, 2) == 0
    await press(env, up=1)          # 9999 -> 0, wrap
    await env.check_led(0)
    assert await reg_read(env, 2) == 1


# req: REQ-20, REQ-20b, REQ-20c
# Reading: "same clock" = the two inputs rise on the same clock (so the debounced presses are accepted on the
# same clock).  One clock or more apart the presses are separate and both act (asserted as the model says).
@cocotb.test()
async def test_same_clock_presses(dut):
    env = await start(dut)
    for c in (500, 0, 9999, 3):
        for sel in (0, 3):
            await set_sw(env, sel)
            await reg_write(env, 0, c)
            await reg_write(env, 2, 0)
            await press(env, up=1, down=1)
            await env.check_led(c)
            assert await reg_read(env, 2) == 0
            assert await reg_read(env, 0) == c
    # skewed by 1 and by 5 clocks: two separate presses, both act
    await set_sw(env, 0)
    for skew in (1, 5):
        await reg_write(env, 0, 0)
        await reg_write(env, 2, 0)
        await press_skew(env, "BTND", "BTNU", skew)     # 0 -> 9999 -> 0, two wraps
        await env.check_led(0)
        assert await reg_read(env, 2) == 2
        assert env.m.wraps == 2
        await reg_write(env, 0, 0)
        await reg_write(env, 2, 0)
        await press_skew(env, "BTNU", "BTND", skew)     # 0 -> 1 -> 0, no wrap
        await env.check_led(0)
        assert await reg_read(env, 2) == 0
    # a single press still works after the pair
    await reg_write(env, 0, 10)
    await press(env, up=1)
    await env.check_led(11)


# req: REQ-10, REQ-10b, REQ-10c, REQ-10d, REQ-10e, REQ-10f
@cocotb.test()
async def test_reset_async(dut):
    env = await start(dut)
    # (A) a reset pulse shorter than a clock, between two edges, still clears at once (asynchronous)
    await reg_write(env, 0, 9999)
    await reg_write(env, 2, 0)
    await press(env, up=1)             # wraps = 1, count 0
    await reg_write(env, 0, 4321)
    await FallingEdge(dut.CLK100MHZ)
    await Timer(1, "ns")
    dut.CPU_RESETN.value = 0
    await Timer(2, "ns")
    dut.CPU_RESETN.value = 1
    env.m.step({"CPU_RESETN": 0})
    env.m.step({"CPU_RESETN": 1})
    env.wraps_known = True
    await env.idle(8)
    assert await reg_read(env, 0) == 0
    assert await reg_read(env, 1) == 0
    assert await reg_read(env, 2) == 0
    await env.check_led(0)
    # (B) long reset: outputs clear before any clock edge
    await reg_write(env, 0, 1234)
    await FallingEdge(dut.CLK100MHZ)
    await Timer(1, "ns")
    dut.CPU_RESETN.value = 0
    await Timer(1, "ns")
    assert env.val(dut.LED) == 0, "count not cleared at once by CPU_RESETN low"
    for _ in range(3):
        await env.tick(CPU_RESETN=0)
    await env.tick(CPU_RESETN=1)
    env.wraps_known = True
    await env.idle(8)
    await check_regs(env)
    assert await reg_read(env, 0) == 0
    # (C) debounce counter is cleared: button held almost long enough, reset, release reset, still held
    await env.tick(BTNU=1)
    await env.idle(DEB - 4)
    for _ in range(3):
        await env.tick(CPU_RESETN=0)
    await env.tick(CPU_RESETN=1)
    await env.idle(DEB - 6)
    await env.check_led(0)
    await env.idle(HOLD)
    await env.check_led(1)             # one press after the release of reset
    await env.tick(BTNU=0)
    await env.idle(GAP)
    await env.check_led(1)
    # (D) debounced level cleared: accepted press, reset while still held, release reset: a new press is seen
    await reg_write(env, 0, 0)
    await env.tick(BTNU=1)
    await env.idle(HOLD)
    await env.check_led(1)
    for _ in range(3):
        await env.tick(CPU_RESETN=0)
    await env.check_led(0)
    await env.tick(CPU_RESETN=1)
    await env.idle(HOLD + DEB)
    await env.check_led(1)
    await env.tick(BTNU=0)
    await env.idle(GAP)
    await env.check_led(1)
    env.wraps_known = True
    await check_regs(env)


async def check_display(env, count):
    n = 2 * 4 * (1 << RB) + 10
    await env.idle(4 * (1 << RB) + 6)
    lit = set()
    for _ in range(n):
        o = await env.tick()
        an, seg = o["AN"], o["seg"]
        assert an >> 4 == 0xF
        low = [d for d in range(4) if not (an >> d) & 1]
        assert len(low) <= 1, f"AN {an:#x}"
        assert o["LED"] == count
        if low:
            d = low[0]
            lit.add(d)
            digit = (count // 10 ** d) % 10
            if d > 0 and count < 10 ** d:
                assert seg & 0x7F == 0x7F, f"count {count}: leading zero digit {d} not blank"
            else:
                assert seg & 0x7F == (~SEG[digit]) & 0x7F, f"count {count} digit {d}: seg {seg:#x}"
    for d in range(4):
        if d == 0 or count >= 10 ** d:
            assert d in lit, f"count {count}: digit {d} never lit"


# req: REQ-07, REQ-08, REQ-09, REQ-09b, REQ-17
@cocotb.test()
async def test_display(dut):
    env = await start(dut)
    for v in (0, 7, 10, 99, 100, 999, 1000, 1234, 9999, 5, 50, 4096, 8190):
        await reg_write(env, 0, v)
        await check_display(env, v)
    # each digit lit for 2**REFRESH_BITS clocks
    await reg_write(env, 0, 1234)
    await env.idle(10)
    samples = []
    for _ in range(8 * (1 << RB) + 7):
        o = await env.tick()
        samples.append(o["AN"] & 0xF)
    runs = [len(list(g)) for _, g in groupby(samples)]
    interior = runs[1:-1]
    assert len(interior) >= 4
    assert all(r == (1 << RB) for r in interior), f"digit run lengths {runs}"
    assert len(set(k for k, _ in groupby(samples))) == 4
    # display and LEDs follow button counts
    await press(env, up=1)
    await check_display(env, 1235)


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-05b, REQ-05c, REQ-06, REQ-07, REQ-09, REQ-11, REQ-11b, REQ-12, REQ-12b, REQ-13, REQ-13b, REQ-14, REQ-20, REQ-20b, REQ-20c
@cocotb.test()
async def test_random_traffic(dut):
    env = await start(dut)
    rng = random.Random(getattr(cocotb, "RANDOM_SEED", 1) or 1)
    for _ in range(45):
        a = rng.choice(["up", "up", "down", "down", "both", "glitch", "write", "write_big", "clear",
                        "read", "sw", "sw"])
        if a == "sw":
            await env.tick(SW=rng.getrandbits(16))
            await env.idle(4)
        elif a in ("up", "down"):
            await press(env, up=a == "up", down=a == "down")
        elif a == "both":
            await press(env, up=1, down=1)
        elif a == "glitch":
            btn = rng.choice(["BTNU", "BTND"])
            await env.tick(**{btn: 1})
            await env.idle(rng.randint(0, SHORT - 1))
            await env.tick(**{btn: 0})
            await env.idle(GAP)
        elif a == "write":
            v = rng.choice([0, 1, 9999, rng.randint(9990, 9999), rng.randint(0, 9999), rng.randint(0, 20)])
            await reg_write(env, 0, v)
        elif a == "write_big":
            await reg_write(env, 0, rng.choice([10000, 10001, rng.randint(10000, 0xFFFFFFFF), 0xFFFFFFFF]))
        elif a == "clear":
            await reg_write(env, 2, rng.getrandbits(32))
        else:
            off = rng.choice([0, 1, 2, 3, 4, 0x20])
            if off == 2 and not env.wraps_known:
                off = 0
            assert await reg_read(env, off) == env.m.read_reg(off)
        await env.check_led()
    await check_regs(env)
    await check_display(env, env.m.count)
