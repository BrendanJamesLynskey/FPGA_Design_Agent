"""cocotb bench for t1_bcd_updown_top: RTL checked against model.py (blind reference model).

Small timing parameters are used for speed; the model gets the same values.
The shell is driven over the UART pins with the real frame protocol (shell PROTOCOL.md).
Register window offsets 0..3 are shell addresses 0x80..0x83.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

PARAMS = dict(CLKS_PER_BIT=20, TIMEOUT_CYCLES=4000, BUILD_STAMP=0, DEBOUNCE_CYCLES=8, REFRESH_BITS=5)
DEB = PARAMS["DEBOUNCE_CYCLES"]
CPB = PARAMS["CLKS_PER_BIT"]
RB = PARAMS["REFRESH_BITS"]
PER = 1 << RB
WIN = 0x80
DESIGN_ID = 0x42434455  # "BCDU", MSB first

SEGS = {0: "abcdef", 1: "bc", 2: "abdeg", 3: "abcdg", 4: "bcfg",
        5: "acdfg", 6: "acdefg", 7: "abc", 8: "abcdefg", 9: "abcdfg"}
CATH = ("CA", "CB", "CC", "CD", "CE", "CF", "CG")


def val(sig):
    try:
        return int(sig.value)
    except (ValueError, TypeError):
        return None


def exp_cath(count, sel):
    digs = [count % 10, (count // 10) % 10, (count // 100) % 10, count // 1000]
    if sel > 0 and count < 10 ** sel:
        return [1] * 7
    on = SEGS[digs[sel]]
    return [0 if c in on else 1 for c in "abcdefg"]


def sw_for(step, noise=0):
    return ({1: 0, 2: 1, 5: 2, 10: 3}[step] << 1) | noise


def xor8(bs):
    r = 0
    for b in bs:
        r ^= b
    return r


class Env:
    def __init__(self, dut, seed=1):
        self.dut = dut
        self.m = model.Model(**PARAMS)
        self.cur = {"CPU_RESETN": 0, "BTNU": 0, "BTND": 0, "SW": 0, "UART_TXD_IN": 1}
        self.live = False
        self.rng = random.Random(seed)

    def drive(self, **kw):
        for k, v in kw.items():
            self.cur[k] = v
            getattr(self.dut, k).value = v

    async def start(self):
        cocotb.start_soon(Clock(self.dut.CLK100MHZ, 10, "ns").start())
        self.drive(**self.cur)
        await self.tick(6)
        self.drive(CPU_RESETN=1)
        await self.tick(10)
        self.live = True

    def monitor(self):
        d = self.dut
        led, an, dp = val(d.LED), val(d.AN), val(d.DP)
        assert led is not None and an is not None and dp is not None, "outputs unresolved"
        assert led >> 14 == 0, "LED[15:14] not zero"
        assert led <= 9999, f"count out of range {led}"
        assert an >> 4 == 0xF, f"AN[7:4] not high: {an:#x}"
        assert (an & 0xF) in (0xE, 0xD, 0xB, 0x7), f"AN[3:0] not one digit: {an:#x}"
        assert dp == 1, "DP lit"

    async def tick(self, n=1):
        for _ in range(n):
            await RisingEdge(self.dut.CLK100MHZ)
            self.m.step(dict(self.cur))
            if self.live:
                self.monitor()

    # ---------------- buttons
    async def press(self, names, hold=None):
        hold = hold or (DEB + 6)
        for n in names:
            self.drive(**{n: 1})
        await self.tick(hold)
        for n in names:
            self.drive(**{n: 0})
        await self.tick(DEB + 10)

    def chk_led(self, msg=""):
        led = val(self.dut.LED)
        exp = self.m.read_reg(0)
        assert led == exp, f"LED {led} != model count {exp} {msg}"
        return led

    # ---------------- UART shell
    async def uart_send(self, data):
        for b in data:
            for bit in [0] + [(b >> i) & 1 for i in range(8)] + [1]:
                self.drive(UART_TXD_IN=bit)
                await self.tick(CPB)

    async def uart_recv(self, n, timeout=6000):
        out = []
        for _ in range(n):
            t = 0
            while val(self.dut.UART_RXD_OUT) != 0:
                await self.tick()
                t += 1
                assert t < timeout, "no response from shell"
            await self.tick(CPB + CPB // 2)
            b = 0
            for i in range(8):
                b |= (val(self.dut.UART_RXD_OUT) or 0) << i
                if i < 7:
                    await self.tick(CPB)
            await self.tick(CPB)
            assert val(self.dut.UART_RXD_OUT) == 1, "stop bit low"
            out.append(b)
        return out

    async def txn(self, cmd, addr, data=0):
        body = [cmd, addr] + list(data.to_bytes(4, "little"))
        await self.uart_send([0xA5] + body + [xor8(body)])
        raw = await self.uart_recv(7)
        assert raw[0] == 0x5A, f"bad sync {raw}"
        assert xor8(raw[1:6]) == raw[6], f"bad response checksum {raw}"
        await self.tick(4)
        return raw[1], int.from_bytes(bytes(raw[2:6]), "little")

    async def sh_read_abs(self, addr):
        st, d = await self.txn(1, addr)
        assert st == 0, f"read {addr:#x} status {st}"
        return d

    async def rd(self, off):
        return await self.sh_read_abs(WIN + off)

    async def wr(self, off, v):
        st, _ = await self.txn(2, WIN + off, v)
        assert st == 0, f"write {off} status {st}"
        self.m.write_reg(off, v)

    async def regs_check(self, offs=(0, 1, 2, 3)):
        for o in offs:
            got = await self.rd(o)
            exp = self.m.read_reg(o)
            assert got == exp, f"reg {o}: RTL {got:#x} model {exp:#x}"

    # ---------------- display
    async def check_display(self, count):
        n = PER * 4 * 3 + 7
        samples = []
        for _ in range(n):
            await self.tick()
            samples.append((val(self.dut.AN), [val(getattr(self.dut, c)) for c in CATH], val(self.dut.DP)))
        runs = []
        decode = {0xE: 0, 0xD: 1, 0xB: 2, 0x7: 3}
        for i, (an, cat, dp) in enumerate(samples):
            assert an >> 4 == 0xF and (an & 0xF) in decode and dp == 1, f"bad AN/DP {an:#x} {dp}"
            sel = decode[an & 0xF]
            if runs and runs[-1][0] == sel:
                runs[-1][2] += 1
            else:
                runs.append([sel, i, 1])
        inner = runs[1:-1]
        assert len(inner) >= 8, "too few digit periods"
        for r in inner:
            assert r[2] == PER, f"digit {r[0]} lit {r[2]} clocks, expected {PER}"
        assert {r[0] for r in runs} == {0, 1, 2, 3}, "not all four digits scanned"
        for sel, start, ln in runs:
            for i in range(start + 2, start + ln - 2):
                assert samples[i][1] == exp_cath(count, sel), \
                    f"count {count} digit {sel}: cathodes {samples[i][1]} expected {exp_cath(count, sel)}"


async def setup(dut):
    seed = int(getattr(cocotb, "RANDOM_SEED", 1) or 1)
    env = Env(dut, seed)
    await env.start()
    return env


# req: REQ-12, REQ-24, REQ-34, REQ-18, REQ-19, REQ-26
@cocotb.test()
async def test_reset_values(dut):
    env = await setup(dut)
    assert env.chk_led() == 0
    for o in (0, 1, 2):
        assert await env.rd(o) == 0, f"reset value of reg {o}"
    assert await env.rd(3) == 1
    await env.regs_check()


# req: REQ-17, REQ-16, REQ-03, REQ-26
@cocotb.test()
async def test_registers(dut):
    env = await setup(dut)
    assert await env.sh_read_abs(0x00) == DESIGN_ID, "design ID is not BCDU"
    for step in (1, 2, 5, 10):
        for noise in (0, 1, 0xFFF8, 0x5551 & ~6):
            env.drive(SW=sw_for(step, noise))
            await env.tick(6)
            assert await env.rd(3) == step, f"STEP for SW={env.cur['SW']:#x}"
    env.drive(SW=sw_for(5))
    await env.tick(6)
    await env.wr(0, 4321)
    # RO registers and unmapped offsets: writes ignored, reads 0
    for off, v in ((1, 0xFFFF), (3, 7), (4, 0x55), (0x10, 1), (0x7F, 0xFFFFFFFF)):
        st, _ = await env.txn(2, WIN + off, v)
        assert st == 0, f"write to window offset {off:#x} status {st}"
    assert await env.rd(0) == 4321
    assert await env.rd(1) == 0x4321
    assert await env.rd(3) == 5
    for off in (4, 5, 0x10, 0x7F):
        assert await env.rd(off) == 0, f"offset {off:#x} must read 0"
    assert await env.sh_read_abs(0x00) == DESIGN_ID


# req: REQ-13, REQ-25, REQ-14, REQ-28, REQ-05, REQ-11, REQ-26
@cocotb.test()
async def test_count_write_read(dut):
    env = await setup(dut)
    expected = 0
    for v in (1234, 9999, 0, 1000, 10, 9, 5050):
        await env.wr(0, v)
        expected = v
        assert await env.rd(0) == v
        assert await env.rd(1) == int(str(v), 16), "BCD digits"
        await env.tick(4)
        assert env.chk_led() == v
    for bad in (10000, 0x4000, 0xFFFFFFFF, 16383, 0x80000000, 10001):
        await env.wr(0, 777)
        await env.wr(0, bad)
        assert await env.rd(0) == 777, f"write of {bad:#x} must be ignored"
        await env.tick(4)
        assert env.chk_led() == 777
    await env.wr(0, 9999)
    await env.regs_check()


# req: REQ-01, REQ-02, REQ-03, REQ-32, REQ-05
@cocotb.test()
async def test_press_steps(dut):
    env = await setup(dut)
    await env.wr(0, 100)
    c = 100
    for step in (1, 2, 5, 10):
        for noise in (0, 0xFFF9):
            env.drive(SW=sw_for(step, noise))
            await env.tick(6)
            await env.press(["BTNU"])
            c += step
            assert env.chk_led() == c, f"up step {step}: {c}"
            await env.press(["BTND"])
            await env.press(["BTND"])
            c -= 2 * step
            assert env.chk_led() == c, f"down step {step}"
            await env.press(["BTNU"])
            c += step
    # holding a long time gives exactly one step (no repeat)
    env.drive(SW=sw_for(5))
    await env.tick(6)
    await env.press(["BTNU"], hold=20 * DEB)
    c += 5
    assert env.chk_led() == c, "holding must not repeat"
    await env.press(["BTND"], hold=30 * DEB)
    c -= 5
    assert env.chk_led() == c
    assert await env.rd(0) == c


# req: REQ-06, REQ-07, REQ-27, REQ-05
@cocotb.test()
async def test_wrap_cases(dut):
    env = await setup(dut)
    cases = [(9995, "u", 10), (3, "d", 10), (9999, "u", 1), (0, "d", 1), (9990, "u", 10),
             (10, "d", 10), (9989, "u", 10), (9998, "u", 2), (4, "d", 5), (9997, "u", 2)]
    wraps = 0
    for start, d, step in cases:
        await env.wr(0, start)
        env.drive(SW=sw_for(step))
        await env.tick(6)
        await env.press(["BTNU" if d == "u" else "BTND"])
        t = start + step if d == "u" else start - step
        w = 1 if (t >= 10000 or t < 0) else 0
        t %= 10000
        wraps += w
        assert env.chk_led() == t, f"{start} {d}{step}: expected {t}"
        got_w = await env.rd(2)
        assert got_w == wraps & 255, f"{start} {d}{step}: wraps {got_w} expected {wraps}"
        assert got_w == env.m.read_reg(2)
        assert await env.rd(0) == t


# req: REQ-22, REQ-07, REQ-27
@cocotb.test()
async def test_wraps_modulo_256(dut):
    env = await setup(dut)
    await env.wr(0, 9995)
    env.drive(SW=sw_for(10))
    await env.tick(6)
    checkpoints = (1, 2, 255, 256, 257)
    for i in range(1, 258):
        await env.press(["BTNU" if i % 2 else "BTND"])
        assert env.chk_led() == (5 if i % 2 else 9995), f"press {i}"
        if i in checkpoints:
            w = await env.rd(2)
            assert w == i & 255, f"after {i} wraps read {w}"
            assert w == env.m.read_reg(2)


# req: REQ-29, REQ-15, REQ-07
@cocotb.test()
async def test_wraps_clear(dut):
    env = await setup(dut)
    await env.wr(0, 9995)
    env.drive(SW=sw_for(10))
    await env.tick(6)
    for _ in range(3):
        await env.press(["BTNU"])
        await env.press(["BTND"])
    assert await env.rd(2) == 6
    # Reading chosen (spec assumption): a COUNT write does not change WRAPS.
    await env.wr(0, 42)
    assert await env.rd(2) == 6
    for v in (0, 0xFFFFFFFF, 5):
        await env.press(["BTND"])  # 42-10 no wrap
        await env.wr(2, v)
        assert await env.rd(2) == 0, f"write {v:#x} to WRAPS must clear it"
        await env.wr(0, 9995)
        await env.press(["BTNU"])
        assert await env.rd(2) == 1
        await env.wr(2, 1)
        assert await env.rd(2) == 0
        await env.wr(0, 42)


# req: REQ-04, REQ-21, REQ-32
@cocotb.test()
async def test_debounce_bounce(dut):
    env = await setup(dut)
    await env.wr(0, 500)
    env.drive(SW=sw_for(1))
    await env.tick(6)
    c = 500
    for btn, sign in (("BTNU", 1), ("BTND", -1), ("BTNU", 1)):
        # press bounce: runs shorter than DEBOUNCE_CYCLES, longer than that in total
        for _ in range(4):
            env.drive(**{btn: 1})
            await env.tick(3)
            env.drive(**{btn: 0})
            await env.tick(2)
        env.drive(**{btn: 1})
        await env.tick(DEB + 10)
        c += sign
        assert env.chk_led() == c, f"{btn} bounced press gave wrong count"
        # release bounce while pressed: low runs shorter than DEBOUNCE_CYCLES
        for _ in range(3):
            env.drive(**{btn: 0})
            await env.tick(3)
            env.drive(**{btn: 1})
            await env.tick(2)
        env.drive(**{btn: 0})
        await env.tick(DEB + 10)
        assert env.chk_led() == c, "release bounce must not step"
    # a pulse shorter than the debounce time is rejected
    for btn in ("BTNU", "BTND"):
        for w in (1, 2, DEB // 2):
            env.drive(**{btn: 1})
            await env.tick(w)
            env.drive(**{btn: 0})
            await env.tick(DEB + 10)
            assert env.chk_led() == c, f"{btn} pulse of {w} clocks must be rejected"
    # a low glitch of 1 clock in a held high does not release/re-press
    env.drive(BTNU=1)
    await env.tick(DEB + 10)
    c += 1
    assert env.chk_led() == c
    env.drive(BTNU=0)
    await env.tick(1)
    env.drive(BTNU=1)
    await env.tick(DEB + 10)
    assert env.chk_led() == c, "glitch must not re-trigger"
    env.drive(BTNU=0)
    await env.tick(DEB + 10)
    assert await env.rd(0) == c


# req: REQ-21, REQ-01, REQ-02
@cocotb.test()
async def test_debounce_latency(dut):
    env = await setup(dut)
    env.drive(SW=sw_for(1))
    for btn, sign in (("BTNU", 1), ("BTND", -1)):
        await env.wr(0, 100)
        await env.tick(6)
        env.drive(**{btn: 1})
        n = 0
        while val(env.dut.LED) == 100 and n < DEB + 40:
            await env.tick()
            n += 1
        # Reading: latency counted in clock edges from the input change to LED change;
        # spec: DEBOUNCE_CYCLES plus at most 4 clocks, LED one clock after count, one for the sampling read.
        assert DEB <= n <= DEB + 6, f"{btn}: count moved after {n} clocks, expected {DEB}..{DEB + 6}"
        await env.tick(4)
        assert env.chk_led() == 100 + sign
        env.drive(**{btn: 0})
        await env.tick(DEB + 10)


# req: REQ-30, REQ-31
@cocotb.test()
async def test_both_buttons(dut):
    env = await setup(dut)
    # Reading asserted: "at once" = both debounced presses accepted in the same clock
    # (both inputs rise in the same clock). Offsets of one or more clocks are not asserted.
    env.drive(SW=sw_for(10))
    await env.wr(0, 9995)
    await env.tick(6)
    await env.press(["BTNU"])  # 5, wraps 1
    assert await env.rd(2) == 1
    for start in (9995, 3, 1234):
        await env.wr(0, start)
        await env.tick(6)
        await env.press(["BTNU", "BTND"])
        assert env.chk_led() == start, "both pressed: count must not change"
        assert await env.rd(0) == start
        assert await env.rd(2) == 1, "both pressed: WRAPS must not change"
    await env.press(["BTNU", "BTND"], hold=10 * DEB)
    assert env.chk_led() == 1234
    assert await env.rd(2) == 1
    await env.press(["BTND"])
    assert env.chk_led() == 1224
    await env.press(["BTNU"])
    assert env.chk_led() == 1234


# req: REQ-12, REQ-24, REQ-34, REQ-35, REQ-36
@cocotb.test()
async def test_reset_midrun(dut):
    env = await setup(dut)
    env.drive(SW=sw_for(10))
    await env.wr(0, 9995)
    await env.tick(6)
    await env.press(["BTNU"])
    await env.wr(0, 1234)
    assert await env.rd(2) == 1
    # case A: reset in the middle of a debounce count, button released during reset
    env.drive(BTNU=1)
    await env.tick(3)
    await Timer(3, "ns")
    env.drive(CPU_RESETN=0)
    await env.tick(6)
    assert val(env.dut.LED) == 0, "LED must be 0 while reset is low"
    env.drive(BTNU=0)
    await env.tick(4)
    env.drive(CPU_RESETN=1)
    await env.tick(DEB + 12)
    assert env.chk_led() == 0, "count must be 0 after reset"
    assert await env.rd(0) == 0
    assert await env.rd(1) == 0
    assert await env.rd(2) == 0, "WRAPS must be 0 after reset"
    # design runs again without reprogramming
    await env.press(["BTNU"])
    assert env.chk_led() == 10
    await env.wr(0, 777)
    # case B: button held through reset; debounced level was reset, so one new press follows
    env.drive(BTND=1)
    await env.tick(DEB + 10)
    assert env.chk_led() == 767
    await Timer(4, "ns")
    env.drive(CPU_RESETN=0)
    await env.tick(6)
    assert val(env.dut.LED) == 0
    await env.tick(DEB + 5)
    assert val(env.dut.LED) == 0, "no step while reset is held low"
    env.drive(CPU_RESETN=1)
    await env.tick(DEB + 14)
    assert env.chk_led() == 9990, "button held across reset must register as a new press"
    env.drive(BTND=0)
    await env.tick(DEB + 10)
    assert await env.rd(0) == 9990
    assert await env.rd(2) == 1
    await env.regs_check()


# req: REQ-08, REQ-09, REQ-23, REQ-10, REQ-20
@cocotb.test()
async def test_display(dut):
    env = await setup(dut)
    for c in (0, 7, 10, 99, 100, 1005, 1234, 70, 9999, 5000, 1000):
        await env.wr(0, c)
        await env.tick(8)
        await env.check_display(c)


# req: REQ-11, REQ-05
@cocotb.test()
async def test_led(dut):
    env = await setup(dut)
    for c in (0, 1, 511, 8191, 4096, 9999, 5555):
        await env.wr(0, c)
        await env.tick(4)
        assert val(env.dut.LED) == c, f"LED {val(env.dut.LED)} != count {c}"
    env.drive(SW=sw_for(2))
    await env.tick(6)
    await env.press(["BTNU"])
    assert val(env.dut.LED) == 5557


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-14, REQ-15, REQ-16, REQ-25, REQ-27, REQ-28, REQ-29, REQ-30, REQ-31, REQ-32, REQ-26
@cocotb.test()
async def test_random_traffic(dut):
    env = await setup(dut)
    rng = env.rng
    for it in range(34):
        op = rng.choice(["press", "press", "press", "bounce", "wrcount", "wrcount_edge",
                         "wrwraps", "both", "badwrite"])
        env.drive(SW=(rng.randrange(0, 1 << 16) & ~6) | (rng.randrange(4) << 1))
        await env.tick(6)
        if op == "press":
            await env.press([rng.choice(["BTNU", "BTND"])], hold=rng.randrange(DEB + 3, 6 * DEB))
        elif op == "bounce":
            b = rng.choice(["BTNU", "BTND"])
            for _ in range(rng.randrange(1, 5)):
                env.drive(**{b: 1})
                await env.tick(rng.randrange(1, DEB - 2))
                env.drive(**{b: 0})
                await env.tick(rng.randrange(1, DEB - 2))
            env.drive(**{b: 1})
            await env.tick(DEB + 8)
            env.drive(**{b: 0})
            await env.tick(DEB + 10)
        elif op == "wrcount":
            await env.wr(0, rng.choice([0, 1, 9999, rng.randrange(10000)]))
        elif op == "wrcount_edge":
            await env.wr(0, rng.choice([rng.randrange(9985, 10000), rng.randrange(0, 12)]))
        elif op == "wrwraps":
            await env.wr(2, rng.choice([0, 1, 0xFFFFFFFF, rng.randrange(1 << 32)]))
        elif op == "both":
            await env.press(["BTNU", "BTND"], hold=rng.randrange(DEB + 3, 3 * DEB))
        elif op == "badwrite":
            await env.wr(0, rng.choice([10000, 0x4000, 0xFFFFFFFF, rng.randrange(10000, 1 << 32)]))
        await env.tick(4)
        env.chk_led(f"op {op} it {it}")
        if it % 4 == 3:
            await env.regs_check([rng.choice([0, 1, 2, 3])])
    await env.regs_check()
