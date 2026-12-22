"""cocotb bench for t1_lfsr_dice: the RTL is driven through its pins and the UART test shell and checked
against model.py (lockstep model, one model.step per clock) and against small independent Python formulas.

Reading choices (spec silent / ambiguous):
 * a button level held for exactly DEBOUNCE_CYCLES clocks is "stable for DEBOUNCE_CYCLES" and counts (model reading);
 * a STEP write on the clock of a button press is unspecified: no test drives a press on that clock;
 * SEED reads back the raw last value written (a write of 0 reads 0), as the model does;
 * TAPS = 0 is unspecified by the zero-state rule, only a robustness test touches it.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

import model as model_mod  # noqa: E402

# the same values go to flow.cocotb_run.run(parameters=...) in the pytest entry
P = dict(CLKS_PER_BIT=16, TIMEOUT_CYCLES=2000, BUILD_STAMP=0, DEBOUNCE_CYCLES=3, REFRESH_BITS=4)
CPB = P["CLKS_PER_BIT"]
D = P["DEBOUNCE_CYCLES"]
R = P["REFRESH_BITS"]

STATE, SEED, TAPS, ROLL, HISTORY, STEP, ROLLS = range(7)
PINS = ("CPU_RESETN", "BTNC", "UART_TXD_IN")
# a..g, 1 = segment lit (independent of the model)
SEGTAB = {1: "0110000", 2: "1101101", 3: "1111001", 4: "0110011", 5: "1011011", 6: "1011111"}


class Env:
    pass


E = Env()


def lfsr_step(s, taps):
    lsb = s & 1
    s >>= 1
    if lsb:
        s ^= taps
    return (s & 0xFFFF) or 1


def lfsr_n(s, taps, n):
    for _ in range(n):
        s = lfsr_step(s, taps)
    return s


async def tick(n=1):
    dut = E.dut
    for _ in range(n):
        for k in PINS:
            if E.applied.get(k) != E.st[k]:
                getattr(dut, k).value = E.st[k]
                E.applied[k] = E.st[k]
        await RisingEdge(dut.CLK100MHZ)
        E.m.step(E.st)
        E.cyc += 1
        if E.watch:
            an = int(dut.AN.value)
            assert (an >> 1) == 0x7F, f"AN[7:1] not dark: {an:#04x}"
            assert int(dut.DP.value) == 1, "DP lit"


async def start(dut):
    try:
        clk = Clock(dut.CLK100MHZ, 10, unit="ns")
    except TypeError:
        clk = Clock(dut.CLK100MHZ, 10, units="ns")
    cocotb.start_soon(clk.start())
    E.dut = dut
    E.m = model_mod.Model(**P)
    E.st = {"CPU_RESETN": 0, "BTNC": 0, "UART_TXD_IN": 1}
    E.applied = {}
    E.cyc = 0
    E.watch = False
    await tick(6)
    E.st["CPU_RESETN"] = 1
    await tick(30)
    E.watch = True


async def do_reset(n=6):
    E.st["CPU_RESETN"] = 0
    await tick(n)
    E.st["CPU_RESETN"] = 1
    await tick(30)


# ---------------------------------------------------------------- UART shell
async def send_byte(b):
    for bit in [0] + [(b >> i) & 1 for i in range(8)] + [1]:
        E.st["UART_TXD_IN"] = bit
        await tick(CPB)


async def recv_byte(first):
    limit = 8000 if first else 3 * CPB
    n = 0
    while int(E.dut.UART_RXD_OUT.value) != 0:
        await tick(1)
        n += 1
        assert n < limit, "no UART response"
    t = E.cyc
    await tick(CPB + CPB // 2)
    v = 0
    for i in range(8):
        v |= int(E.dut.UART_RXD_OUT.value) << i
        await tick(CPB)
    assert int(E.dut.UART_RXD_OUT.value) == 1, "stop bit low"
    return v, t


async def xfer(cmd, addr, data=0):
    body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
    chk = 0
    for b in body:
        chk ^= b
    for b in bytes([0xA5]) + body + bytes([chk]):
        await send_byte(b)
    E.st["UART_TXD_IN"] = 1
    resp = []
    t0 = None
    for i in range(7):
        b, t = await recv_byte(i == 0)
        if i == 0:
            t0 = t
        resp.append(b)
    assert resp[0] == 0x5A, f"bad sync {resp[0]:#x}"
    x = 0
    for b in resp[1:6]:
        x ^= b
    assert x == resp[6], "response checksum"
    await tick(CPB)
    return resp[1], int.from_bytes(bytes(resp[2:6]), "little"), t0


async def rd(off):
    s, d, _ = await xfer(1, 0x80 + off)
    assert s == 0, f"read {off:#x} status {s}"
    return d


async def wr(off, val):
    s, d, _ = await xfer(2, 0x80 + off, val)
    assert s == 0, f"write {off:#x} status {s}"
    E.m.write_reg(off, val)
    return d


async def press(hold=D + 4, gap=D + 9):
    E.st["BTNC"] = 1
    await tick(hold)
    E.st["BTNC"] = 0
    await tick(gap)


async def settle():
    while E.m.left > 0:
        await tick(min(E.m.left, 4000) + 2)
    await tick(30)


async def check(regs=(STATE, ROLL, HISTORY, ROLLS), tag=""):
    out = {}
    for off in regs:
        got = await rd(off)
        want = E.m.read_reg(off)
        assert got == want, f"{tag} reg {off}: rtl {got:#x} model {want:#x}"
        out[off] = got
    if STATE in out:
        assert out[STATE] != 0, "state is 0"
    if ROLL in out:
        assert 0 <= out[ROLL] <= 6
    return out


async def watch_display(roll):
    n = 4 * 8 * (1 << R) + 16
    seq = []
    for _ in range(n):
        await tick(1)
        d = E.dut
        an = int(d.AN.value)
        seg = "".join(str(int(getattr(d, c).value)) for c in ("CA", "CB", "CC", "CD", "CE", "CF", "CG"))
        seq.append((an, seg))
    if roll == 0:
        assert all(a == 0xFF for a, _ in seq), "digit lit while ROLL is 0"
        return
    assert all(a in (0xFE, 0xFF) for a, _ in seq), "unexpected AN value"
    want = "".join("0" if c == "1" else "1" for c in SEGTAB[roll])
    for a, s in seq:
        if a == 0xFE:
            assert s == want, f"digit {roll}: cathodes {s} want {want}"
    runs = []
    for a, _ in seq:
        if runs and runs[-1][0] == a:
            runs[-1][1] += 1
        else:
            runs.append([a, 1])
    inner = runs[1:-1]
    lit = [r for r in inner if r[0] == 0xFE]
    assert len(lit) >= 2, "digit never lit"
    for a, ln in inner:
        if a == 0xFE:
            assert ln == (1 << R), f"lit for {ln} clocks, want {1 << R}"
        else:
            assert ln == 7 * (1 << R), f"dark for {ln} clocks, want {7 << R}"


# ---------------------------------------------------------------- tests
# req: REQ-08, REQ-18, REQ-19, REQ-20, REQ-21, REQ-25, REQ-27, REQ-23, REQ-31, REQ-32, REQ-33, REQ-34, REQ-35
@cocotb.test()
async def test_reset_values(dut):
    # the bench only runs if the top has the board port names and the five parameters
    await start(dut)
    want = {STATE: 0xACE1, SEED: 0xACE1, TAPS: 0xB400, ROLL: 0, HISTORY: 0, STEP: 0, ROLLS: 0}
    for off, v in want.items():
        got = await rd(off)
        assert got == v, f"reset value of reg {off}: {got:#x} want {v:#x}"
        assert got == E.m.read_reg(off)
    await watch_display(0)
    # display dark while reset is held
    E.st["CPU_RESETN"] = 0
    for _ in range(40):
        await tick(1)
        assert int(dut.AN.value) == 0xFF
    E.st["CPU_RESETN"] = 1
    await tick(30)


# req: REQ-30, REQ-23
@cocotb.test()
async def test_design_id(dut):
    await start(dut)
    s, d, _ = await xfer(1, 0x00)
    assert s == 0
    assert d.to_bytes(4, "big") == b"DICE", f"design id {d:#010x}"


# req: REQ-24, REQ-25, REQ-26, REQ-37, REQ-38, REQ-09
@cocotb.test()
async def test_register_access(dut):
    await start(dut)
    await wr(SEED, 0x1234)
    assert await rd(STATE) == 0x1234
    assert await rd(SEED) == 0x1234
    await wr(TAPS, 0xFFFFC0DE)
    assert await rd(TAPS) == 0xC0DE, "TAPS upper bits read 0"
    await wr(TAPS, 0xB400)
    # writes to RO registers are ignored (shell answers OK for window offsets)
    for off, v in ((STATE, 0xBEEF), (ROLL, 5), (HISTORY, 0xFFFF), (ROLLS, 0x1234)):
        await wr(off, v)
    # writes to unmapped offsets are ignored
    for off in (7, 8, 0x40, 0x7F):
        await wr(off, 0xFFFF)
    await check((STATE, SEED, TAPS, ROLL, HISTORY, STEP, ROLLS), "after ignored writes")
    for off in (7, 8, 0x10, 0x3F, 0x7F):
        assert await rd(off) == 0, f"offset {off:#x} reads nonzero"


# req: REQ-09, REQ-12, REQ-13
@cocotb.test()
async def test_seed_write(dut):
    await start(dut)
    for s in (0x1234, 0xFFFF, 0x0001, 0x8000, 0x0000, 0xACE1):
        await wr(SEED, s)
        assert await rd(STATE) == (s or 1), f"seed {s:#x}"
        assert await rd(SEED) == E.m.read_reg(SEED)
    await wr(SEED, 0xABCD0007)
    assert await rd(STATE) == 7, "only wdata[15:0] is loaded"
    await wr(SEED, 0)
    assert await rd(STATE) == 1, "seed 0 loads 0x0001"


# req: REQ-01, REQ-08, REQ-10, REQ-11
@cocotb.test()
async def test_lfsr_step_algorithm(dut):
    await start(dut)
    # default taps and seed straight after reset
    await wr(STEP, 1)
    await settle()
    s = lfsr_step(0xACE1, 0xB400)
    assert s == 0xE270
    assert await rd(STATE) == s
    cases = [(0x0001, 0xB400, 1), (0x0002, 0xB400, 1), (0x8001, 0xB400, 3),
             (0x1234, 0x0001, 4), (0xFFFF, 0xFFFF, 5), (0xACE1, 0xB400, 10)]
    for seed, taps, n in cases:
        await wr(SEED, seed)
        await wr(TAPS, taps)
        await wr(STEP, n)
        await settle()
        got = await rd(STATE)
        assert got == lfsr_n(seed, taps, n), f"seed {seed:#x} taps {taps:#x} n {n}: {got:#x}"
    await check((ROLL, HISTORY, ROLLS), "burst leaves roll data")


# req: REQ-14, REQ-12, REQ-04
@cocotb.test()
async def test_zero_state_rule(dut):
    await start(dut)
    # state 0x2469, taps 0x1234: (s>>1)^taps == 0 -> state becomes 1
    await wr(TAPS, 0x1234)
    await wr(SEED, 0x2469)
    await wr(STEP, 1)
    await settle()
    assert await rd(STATE) == 1
    await wr(STEP, 1)
    await settle()
    assert await rd(STATE) == 0x1234
    # same via a button press: new state 1, roll = 1 % 6 + 1 = 2
    await wr(SEED, 0x2469)
    await press()
    assert await rd(STATE) == 1
    assert await rd(ROLL) == 2
    await check((HISTORY, ROLLS), "zero-state roll")


# req: REQ-10, REQ-11, REQ-27
@cocotb.test()
async def test_step_burst(dut):
    await start(dut)
    await press()
    base = await check((STATE, ROLL, HISTORY, ROLLS), "after first roll")
    taps = 0xB400
    s = base[STATE]
    assert base[ROLLS] == 1 and 1 <= base[ROLL] <= 6
    await wr(STEP, 0)
    await settle()
    assert await rd(STATE) == s, "STEP 0 moves the state"
    for n in (1, 2, 100):
        await wr(STEP, n)
        await settle()
        s = lfsr_n(s, taps, n)
        assert await rd(STATE) == s
        assert await rd(STEP) == 0, "STEP reads 0 when idle"
    await wr(STEP, 0xABCD0003)
    await settle()
    s = lfsr_n(s, taps, 3)
    assert await rd(STATE) == s, "burst length is wdata[15:0]"
    after = await check((ROLL, HISTORY, ROLLS), "burst leaves roll data")
    assert (after[ROLL], after[HISTORY], after[ROLLS]) == (base[ROLL], base[HISTORY], base[ROLLS])


# req: REQ-10, REQ-27
@cocotb.test()
async def test_step_rate_and_readback(dut):
    await start(dut)
    n = 30000
    await wr(STEP, n)
    s1, v1, t1 = await xfer(1, 0x80 + STEP)
    s2, v2, t2 = await xfer(1, 0x80 + STEP)
    assert s1 == 0 and s2 == 0
    assert 0 < v2 < v1 < n, f"steps left {v1} then {v2}"
    assert abs((v1 - v2) - (t2 - t1)) <= 3, f"{v1 - v2} steps in {t2 - t1} clocks: not one per clock"
    await settle()
    assert await rd(STEP) == 0
    assert await rd(STATE) == lfsr_n(0xACE1, 0xB400, n)


# req: REQ-28, REQ-27, REQ-09
@cocotb.test()
async def test_seed_ends_burst(dut):
    await start(dut)
    await wr(STEP, 20000)
    await wr(SEED, 0x1357)
    assert await rd(STEP) == 0, "SEED write must end the burst"
    assert await rd(STATE) == 0x1357
    await tick(400)
    assert await rd(STATE) == 0x1357, "state kept moving after SEED"
    await settle()


# req: REQ-03, REQ-04, REQ-16, REQ-17, REQ-23, REQ-01
@cocotb.test()
async def test_button_roll(dut):
    await start(dut)
    s, hist, rolls = 0xACE1, 0, 0
    for i in range(5):
        await press(hold=D + 4 + i, gap=D + 9)
        s = lfsr_step(s, 0xB400)
        roll = s % 6 + 1
        hist = ((hist << 4) | roll) & 0xFFFF
        rolls += 1
        assert await rd(STATE) == s, f"press {i}: exactly one step"
        assert await rd(ROLL) == roll
        assert await rd(HISTORY) == hist
        assert await rd(ROLLS) == rolls
        assert 1 <= roll <= 6
    await check((STATE, ROLL, HISTORY, ROLLS), "model")
    # a level held for a long time is one press only
    E.st["BTNC"] = 1
    await tick(1500)
    E.st["BTNC"] = 0
    await tick(20)
    s = lfsr_step(s, 0xB400)
    assert await rd(STATE) == s
    assert await rd(ROLLS) == rolls + 1


# req: REQ-02, REQ-03
@cocotb.test()
async def test_button_debounce(dut):
    await start(dut)

    async def level(v, n):
        E.st["BTNC"] = v
        await tick(n)

    # pulses shorter than D, singly and as a bounce train: no roll
    await level(1, D - 1)
    await level(0, 20)
    await level(1, 1)
    await level(0, 20)
    for _ in range(12):
        await level(1, D - 1)
        await level(0, D - 1)
    await level(0, 30)
    assert await rd(ROLLS) == 0, "short pulse caused a roll"
    assert await rd(STATE) == 0xACE1
    # a press of exactly D clocks counts (stable for DEBOUNCE_CYCLES)
    await level(1, D)
    await level(0, D + 12)
    assert await rd(ROLLS) == 1, "press of exactly DEBOUNCE_CYCLES clocks"
    s = lfsr_step(0xACE1, 0xB400)
    assert await rd(STATE) == s
    # a short low glitch inside a held press does not release or re-press it
    await level(1, 8)
    await level(0, D - 1)
    await level(1, 8)
    await level(0, D + 12)
    assert await rd(ROLLS) == 2, "glitch inside a press"
    # short high glitch while released
    await level(1, D - 1)
    await level(0, 30)
    assert await rd(ROLLS) == 2
    s = lfsr_step(s, 0xB400)
    assert await rd(STATE) == s
    await check((ROLL, HISTORY), "model")


# req: REQ-05, REQ-06, REQ-07, REQ-04
@cocotb.test()
async def test_display_digits(dut):
    await start(dut)
    await watch_display(0)
    for r in range(1, 7):
        seed = next(s for s in range(1, 0x10000) if lfsr_step(s, 0xB400) % 6 == r - 1)
        await wr(SEED, seed)
        await press()
        await tick(20)
        await watch_display(r)
        if r in (1, 6):
            assert await rd(ROLL) == r
    await check((STATE, ROLL, HISTORY, ROLLS), "after digits")


# req: REQ-29, REQ-39, REQ-40, REQ-11
# A press on the very clock of a STEP write is unspecified (behaviour.dice[4]) and is not driven here.
@cocotb.test()
async def test_button_during_burst(dut):
    await start(dut)
    await press()
    base = await check((STATE, ROLL, HISTORY, ROLLS), "baseline")
    s = base[STATE]
    n = 6000
    # (a) press and release inside the burst
    await wr(STEP, n)
    await tick(800)
    await press(hold=D + 6, gap=D + 12)
    await tick(300)
    await press(hold=D + 6, gap=D + 12)
    await settle()
    s = lfsr_n(s, 0xB400, n)
    got = await check((STATE, ROLL, HISTORY, ROLLS), "after burst with presses")
    assert got[STATE] == s, "press during burst caused a step"
    assert got[ROLLS] == base[ROLLS], "press during burst caused a roll"
    assert (got[ROLL], got[HISTORY]) == (base[ROLL], base[HISTORY])
    # (b) button held from inside the burst until after it ended: lost, not held
    await wr(STEP, n)
    await tick(800)
    E.st["BTNC"] = 1
    while E.m.left > 0:
        await tick(100)
    await tick(400)
    E.st["BTNC"] = 0
    await tick(30)
    s = lfsr_n(s, 0xB400, n)
    got = await check((STATE, ROLL, HISTORY, ROLLS), "after held press")
    assert got[STATE] == s, "held press produced a step at burst end"
    assert got[ROLLS] == base[ROLLS], "held press produced a roll at burst end"
    # a press afterwards works again
    await press()
    s = lfsr_step(s, 0xB400)
    got = await check((STATE, ROLL, HISTORY, ROLLS), "press after burst")
    assert got[STATE] == s and got[ROLLS] == base[ROLLS] + 1


# req: REQ-18, REQ-19, REQ-20, REQ-21, REQ-22, REQ-08
@cocotb.test()
async def test_reset_during_burst(dut):
    await start(dut)
    await wr(SEED, 0x5555)
    await wr(TAPS, 0x1234)
    await press()
    await press()
    await wr(STEP, 30000)
    await tick(300)
    for _ in range(8 * (1 << R) + 8):
        if int(dut.AN.value) & 1 == 0:
            break
        await tick(1)
    else:
        assert False, "digit never lit after rolls"
    # asynchronous assertion: low in the middle of a clock period, display dark before the next edge
    await Timer(3, "ns")
    E.st["CPU_RESETN"] = 0
    dut.CPU_RESETN.value = 0
    E.applied["CPU_RESETN"] = 0
    await Timer(2, "ns")
    assert int(dut.AN.value) == 0xFF, "display not dark right after reset assertion"
    await tick(4)
    assert int(dut.AN.value) == 0xFF
    E.st["CPU_RESETN"] = 1
    await tick(30)
    want = {STATE: 0xACE1, SEED: 0xACE1, TAPS: 0xB400, ROLL: 0, HISTORY: 0, STEP: 0, ROLLS: 0}
    for off, v in want.items():
        assert await rd(off) == v, f"reg {off} after reset"
    await tick(500)
    assert await rd(STATE) == 0xACE1, "burst survived reset"
    assert await rd(STEP) == 0
    await watch_display(0)


# req: REQ-36, REQ-17
@cocotb.test()
async def test_rolls_wrap(dut):
    await start(dut)
    E.watch = False
    for _ in range(65535):
        E.st["BTNC"] = 1
        await tick(D)
        E.st["BTNC"] = 0
        await tick(D)
    await tick(30)
    E.watch = True
    assert await rd(ROLLS) == 65535
    await check((STATE, ROLL, HISTORY, ROLLS), "before wrap")
    await press()
    assert await rd(ROLLS) == 0, "ROLLS wraps to 0"
    await check((STATE, ROLL, HISTORY, ROLLS), "after wrap")


# req: REQ-15
# robustness: behaviour with TAPS = 0 is unspecified; only check that the shell stays alive and TAPS reads back
@cocotb.test()
async def test_taps_zero_robustness(dut):
    await start(dut)
    await wr(TAPS, 0)
    assert await rd(TAPS) == 0
    await wr(STEP, 3)
    await tick(200)
    await do_reset(4)
    assert await rd(TAPS) == 0xB400
    assert await rd(STATE) == 0xACE1


# req: REQ-02, REQ-03, REQ-04, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-16, REQ-17, REQ-18, REQ-19, REQ-20, REQ-28, REQ-29, REQ-39, REQ-40
@cocotb.test()
async def test_random_traffic(dut):
    rng = random.Random(getattr(cocotb, "RANDOM_SEED", 1))
    await start(dut)
    for it in range(14):
        op = rng.choice(["seed", "seed", "taps", "step", "step", "press", "press", "press", "glitch", "reset",
                         "zero"])
        if op == "seed":
            v = rng.choice([0, 1, 0xFFFF, rng.getrandbits(16), rng.getrandbits(16)])
            if rng.random() < 0.2:
                v |= rng.getrandbits(16) << 16
            await wr(SEED, v)
        elif op == "taps":
            await wr(TAPS, rng.getrandbits(16) or 0xB400)
        elif op == "step":
            await wr(STEP, rng.choice([0, 1, 2, 7, 40, rng.randint(0, 200)]))
            await settle()
        elif op == "press":
            await press(hold=rng.randint(D, D + 8), gap=rng.randint(D + 5, D + 12))
        elif op == "glitch":
            await press(hold=rng.randint(1, D - 1), gap=D + 8)
        elif op == "zero":
            t = rng.randint(1, 0x7FFF)
            await wr(SEED, (t << 1) | 1)
            await wr(TAPS, t)
            if rng.random() < 0.5:
                await wr(STEP, 1)
                await settle()
            else:
                await press()
        else:
            await do_reset(rng.randint(2, 8))
        if it % 2 == 1:
            await check((STATE, ROLL, HISTORY, ROLLS), f"it {it} {op}")
    await check((STATE, SEED, TAPS, ROLL, HISTORY, STEP, ROLLS), "final")
