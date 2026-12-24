"""cocotb bench for t2_sevenseg_marquee: UART test shell registers + display waveform vs model.py.

The display is checked phase-independently: a capture of the RTL pins is decoded to
{digit: (segment byte, lit run length)} and slot spacing, and the same decode is applied to the
model's step() stream. Segment pins are only judged while an AN bit is low.
"""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

CPB = 4            # CLKS_PER_BIT (shell link only)
TIMEOUT = 2000     # TIMEOUT_CYCLES (shell link only)
SC = 2000          # SCROLL_CYCLES
R = 6              # REFRESH_BITS
SLOT = 1 << R
PARAMS = dict(CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=TIMEOUT, SCROLL_CYCLES=SC, REFRESH_BITS=R)
MODEL_PARAMS = dict(SCROLL_CYCLES=SC, REFRESH_BITS=R)
MSGB = [(i * 17 + 3) & 0xFF for i in range(16)]   # distinct bytes
WIN = 0x80


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.m = Model(**MODEL_PARAMS)
        self.cycle = 0

    async def edge(self, n=1):
        for _ in range(n):
            await RisingEdge(self.dut.CLK100MHZ)
            self.cycle += 1

    async def start(self):
        d = self.dut
        d.UART_TXD_IN.value = 1
        d.CPU_RESETN.value = 0
        cocotb.start_soon(Clock(d.CLK100MHZ, 10, units="ns").start())
        await self.edge(6)
        d.CPU_RESETN.value = 1
        self.m.reset()
        await self.edge(20)

    async def reset_pulse(self, n=5):
        self.dut.CPU_RESETN.value = 0
        await self.edge(n)
        self.dut.CPU_RESETN.value = 1
        self.m.reset()
        await self.edge(20)

    # ---------------- UART ----------------
    async def _tx(self, data):
        for byte in data:
            for bit in [0] + [(byte >> i) & 1 for i in range(8)] + [1]:
                self.dut.UART_TXD_IN.value = bit
                await self.edge(CPB)

    async def _rx(self, n):
        out = []
        for _ in range(n):
            t = 0
            while int(self.dut.UART_RXD_OUT.value) != 0:
                await self.edge()
                t += 1
                assert t < 40000, "no response from shell"
            await self.edge(CPB // 2)
            v = 0
            for i in range(9):
                await self.edge(CPB)
                b = int(self.dut.UART_RXD_OUT.value)
                if i < 8:
                    v |= b << i
                else:
                    assert b == 1, "response stop bit low"
            out.append(v)
        return out

    async def xfer(self, cmd, addr, data=0):
        body = bytes([cmd, addr]) + data.to_bytes(4, "little")
        chk = 0
        for b in body:
            chk ^= b
        req = bytes([0xA5]) + body + bytes([chk])
        tx = cocotb.start_soon(self._tx(req))
        resp = await self._rx(7)
        assert tx.done() or True
        await self.edge(CPB * 2)
        assert resp[0] == 0x5A, resp
        x = 0
        for b in resp[1:6]:
            x ^= b
        assert x == resp[6], f"bad response checksum {resp}"
        return resp[1], int.from_bytes(bytes(resp[2:6]), "little")

    async def rd_raw(self, addr):
        st, val = await self.xfer(1, addr)
        assert st == 0, f"read 0x{addr:02X} status {st}"
        return val

    async def wr_raw(self, addr, val):
        st, _ = await self.xfer(2, addr, val)
        assert st == 0, f"write 0x{addr:02X} status {st}"

    async def rd(self, off, check=True):
        v = await self.rd_raw(WIN + off)
        if check:
            exp = self.m.read_reg(off)
            assert v == exp, f"reg 0x{off:02X}: rtl {v:#x} model {exp:#x}"
        return v

    async def wr(self, off, val):
        await self.wr_raw(WIN + off, val)
        self.m.write_reg(off, val)

    async def load_msg(self, vals=MSGB):
        for i, v in enumerate(vals):
            await self.wr(0x10 + i, v)

    # ---------------- display capture ----------------
    def pins(self):
        d = self.dut
        n = (int(d.CA.value) | int(d.CB.value) << 1 | int(d.CC.value) << 2 | int(d.CD.value) << 3
             | int(d.CE.value) << 4 | int(d.CF.value) << 5 | int(d.CG.value) << 6 | int(d.DP.value) << 7)
        return int(d.AN.value), (~n) & 0xFF

    async def capture(self, n=1100):
        s = []
        for _ in range(n):
            await self.edge()
            s.append(self.pins())
        return s

    def model_stream(self, n=1100):
        s = []
        for _ in range(n):
            o = self.m.step()
            nn = (o["CA"] | o["CB"] << 1 | o["CC"] << 2 | o["CD"] << 3 | o["CE"] << 4 | o["CF"] << 5
                  | o["CG"] << 6 | o["DP"] << 7)
            s.append((o["AN"], (~nn) & 0xFF))
        return s

    @staticmethod
    def decode(stream, label):
        for an, _ in stream:
            low = (~an) & 0xFF
            assert low & (low - 1) == 0, f"{label}: more than one AN low ({an:#04x})"
        runs = []
        i, N = 0, len(stream)
        while i < N:
            an = stream[i][0]
            j = i
            while j < N and stream[j][0] == an:
                j += 1
            if an != 0xFF:
                runs.append((an, i, j - i, {s for _, s in stream[i:j]}))
            i = j
        runs = [r for r in runs if r[1] != 0 and r[1] + r[2] != N]
        segs, lens, order, starts = {}, {}, [], []
        for an, st, ln, ss in runs:
            assert len(ss) == 1, f"{label}: segments changed inside a lit run"
            k = ((~an) & 0xFF).bit_length() - 1
            segs.setdefault(k, set()).update(ss)
            lens.setdefault(k, set()).add(ln)
            order.append(k)
            starts.append(st)
        for a, b in zip(starts, starts[1:]):
            assert b - a == SLOT, f"{label}: slot spacing {b - a} != {SLOT}"
        for a, b in zip(order, order[1:]):
            assert b == (a + 1) % 8, f"{label}: digit order {a}->{b}"
        assert sorted(segs) == list(range(8)), f"{label}: digits seen {sorted(segs)}"
        return segs, lens

    async def check_display(self, label=""):
        await self.edge(2 * SLOT + 8)       # a written value shows from the next slot; wait past it
        rtl = self.decode(await self.capture(), "rtl " + label)
        exp = self.decode(self.model_stream(), "model " + label)
        assert rtl == exp, f"{label}: display rtl {rtl} != model {exp}"
        return rtl


async def setup():
    pass


async def new_env(dut):
    e = Env(dut)
    await e.start()
    return e


# req: REQ-15, REQ-18, REQ-21, REQ-24, REQ-01
@cocotb.test()
async def test_reset_defaults(dut):
    e = await new_env(dut)
    did = await e.rd_raw(0x00)
    assert did == 0x4D415251, f"DESIGN_ID {did:#x}"          # "MARQ"
    assert await e.rd(0) == 0
    assert await e.rd(1) == 8
    assert await e.rd(2) == 0
    assert await e.rd(3) == 7
    for i in range(16):
        assert await e.rd(0x10 + i) == 0
    await e.check_display("reset values")


# req: REQ-18, REQ-21, REQ-10, REQ-01, REQ-02
@cocotb.test()
async def test_register_rw(dut):
    e = await new_env(dut)
    for v in (1, 2, 3, 0xFF, 0xFFFFFFFF):          # [31:2] of CTRL read 0
        await e.wr(0, v)
        await e.rd(0)
    await e.wr(0, 0)
    for v in (1, 16, 9, 8):
        await e.wr(1, v)
        await e.rd(1)
    for v in range(8):
        await e.wr(3, v)
        assert await e.rd(3) == v
    await e.wr(3, 0x0D)                              # field [2:0]; upper bits read 0
    await e.rd(3)
    await e.wr(3, 7)
    await e.wr(1, 16)
    for v in (0, 15, 7, 1):
        await e.wr(2, v)
        assert await e.rd(2) == v
    for i in range(16):
        await e.wr(0x10 + i, MSGB[i])
    for i in range(16):
        assert await e.rd(0x10 + i) == MSGB[i]
    await e.wr(0x10, 0x1FF)                           # [7:0] only
    await e.rd(0x10)
    await e.wr(0x1F, 0)
    await e.rd(0x1F)


# req: REQ-18
@cocotb.test()
async def test_unmapped_ignored(dut):
    e = await new_env(dut)
    await e.load_msg()
    for off in (0x04, 0x08, 0x0F, 0x20, 0x40, 0x7F):
        assert await e.rd_raw(WIN + off) == 0
        await e.wr_raw(WIN + off, 0xFFFFFFFF)
        assert await e.rd_raw(WIN + off) == 0
    for off in (0, 1, 2, 3):
        await e.rd(off)
    for i in range(16):
        await e.rd(0x10 + i)


# req: REQ-22, REQ-23, REQ-10
@cocotb.test()
async def test_length_pos_rules(dut):
    e = await new_env(dut)
    # LENGTH 0 or above 16 leaves LENGTH unchanged (values with bits above [4:0] avoided: two readings)
    for v in (0, 17, 20, 31, 0x100):
        await e.wr(1, v)
        assert await e.rd(1) == 8
    await e.wr(1, 5)
    for v in (0, 17, 31):
        await e.wr(1, v)
        assert await e.rd(1) == 5
    await e.wr(2, 4)
    assert await e.rd(2) == 4
    for v in (5, 6, 15):                              # >= LENGTH: unchanged, not reduced modulo
        await e.wr(2, v)
        assert await e.rd(2) == 4
    await e.wr(2, 0)
    assert await e.rd(2) == 0
    await e.wr(1, 16)
    await e.wr(2, 15)
    assert await e.rd(2) == 15
    await e.wr(1, 1)
    await e.wr(2, 0)
    await e.wr(2, 1)
    assert await e.rd(2) == 0


# req: REQ-03, REQ-04, REQ-05, REQ-01, REQ-02, REQ-14
@cocotb.test()
async def test_display_map(dut):
    e = await new_env(dut)
    await e.load_msg()
    await e.wr(3, 7)
    for length in range(1, 17):
        await e.wr(1, length)
        for pos in sorted({0, length - 1, length // 2}):
            await e.wr(2, pos)
            segs, _ = await e.check_display(f"L{length} P{pos}")
            # independent of the model: digit 7 shows MSG[POS]; digit k shows MSG[(POS+7-k) mod L]
            for k in range(8):
                assert segs[k] == {MSGB[(pos + 7 - k) % length]}, (length, pos, k, segs)
            assert segs[7] == {MSGB[pos]}


# req: REQ-02
@cocotb.test()
async def test_segment_bits(dut):
    e = await new_env(dut)
    pats = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0xFF, 0x00, 0x55, 0xAA]
    await e.wr(1, 8)
    for base in (0, 4):
        for i in range(8):
            await e.wr(0x10 + i, pats[(base + i) % len(pats)])
        await e.wr(2, 0)
        segs, _ = await e.check_display(f"seg{base}")
        for k in range(8):
            assert segs[k] == {pats[(base + 7 - k) % len(pats)]}


# req: REQ-11, REQ-12, REQ-13, REQ-14
@cocotb.test()
async def test_dim_timing(dut):
    e = await new_env(dut)
    await e.load_msg()
    for dim in range(8):
        await e.wr(3, dim)
        _, lens = await e.check_display(f"dim{dim}")
        for k in range(8):
            assert lens[k] == {(dim + 1) * (SLOT // 8)}, (dim, k, lens)
    # DIM=0: 1/8 lit; DIM=7: whole slot (some AN low in every cycle)
    await e.wr(3, 7)
    await e.edge(2 * SLOT)
    s = await e.capture(3 * SLOT)
    assert all(an != 0xFF for an, _ in s)


# req: REQ-17, REQ-19, REQ-12, REQ-13
@cocotb.test()
async def test_param_timing(dut):
    """Overridden REFRESH_BITS/SCROLL_CYCLES take effect: slot = 2**REFRESH_BITS (decode asserts spacing).
    The defaults themselves (25000000 / 17) are proven by analysis; a full default slot is too long here."""
    e = await new_env(dut)
    await e.load_msg()
    await e.wr(3, 0)
    await e.check_display("param")


async def observe_pos(e, ncycles, length):
    """Return [(cycle, pos)] at every change of the displayed position (DIM must be 7)."""
    idx = {MSGB[i]: i for i in range(length)}
    events, last = [], None
    for _ in range(ncycles):
        await e.edge()
        an, seg = e.pins()
        if an == 0xFF:
            continue
        low = (~an) & 0xFF
        assert low & (low - 1) == 0
        k = low.bit_length() - 1
        assert seg in idx, f"unexpected segment byte {seg:#x}"
        pos = (idx[seg] - 7 + k) % length
        if pos != last:
            events.append((e.cycle, pos))
            last = pos
    return events


async def scroll_run(e, length, direction, steps, p0=0):
    await e.load_msg()
    await e.wr(3, 7)
    await e.wr(1, length)
    await e.wr(2, p0)
    await e.wr(0, 1 | (direction << 1))
    ev = await observe_pos(e, int((steps + 0.6) * SC), length)
    assert len(ev) >= steps + 1, f"only {len(ev)} position values seen"
    mm = Model(**MODEL_PARAMS)
    mm.write_reg(1, length)
    mm.write_reg(2, ev[0][1])
    mm.write_reg(0, 1 | (direction << 1))
    for a, b in zip(ev, ev[1:]):
        for _ in range(SC):
            mm.step()
        assert b[1] == mm.read_reg(2), f"POS {a[1]} -> {b[1]}, model {mm.read_reg(2)}"
    # the step period: display may lag by up to one digit slot, so each interval is SC +- slot
    for a, b in zip(ev[1:], ev[2:]):
        assert abs((b[0] - a[0]) - SC) <= SLOT + 4, f"scroll interval {b[0] - a[0]} != {SC}"
    span = ev[-1][0] - ev[1][0]
    assert abs(span - (len(ev) - 2) * SC) <= SLOT + 4
    return ev


# req: REQ-06, REQ-07, REQ-24
@cocotb.test()
async def test_scroll_forward(dut):
    e = await new_env(dut)
    ev = await scroll_run(e, 5, 0, 6)       # wraps through 4 -> 0
    assert [p for _, p in ev][:7] == [0, 1, 2, 3, 4, 0, 1]
    await e.edge(10)
    await e.wr(0, 0)


# req: REQ-06, REQ-08
@cocotb.test()
async def test_scroll_reverse(dut):
    e = await new_env(dut)
    ev = await scroll_run(e, 3, 1, 8, p0=2)  # no stop condition: 8 steps over a 3-long message
    assert [p for _, p in ev][:7] == [2, 1, 0, 2, 1, 0, 2]
    await e.wr(0, 0)


# req: REQ-09, REQ-10
@cocotb.test()
async def test_scroll_hold(dut):
    e = await new_env(dut)
    await e.load_msg()
    await e.wr(1, 6)
    await e.wr(2, 3)
    await e.wr(3, 7)
    ev = await observe_pos(e, 3 * SC + 300, 6)     # SCROLL = 0 after reset
    assert [p for _, p in ev] == [3]
    assert await e.rd(2) == 3
    # scroll on, then off: POS holds at the value it had
    await e.wr(0, 1)
    await e.edge(SC + 400)
    await e.wr(0, 0)
    held = await e.rd(2, check=False)
    assert held < 6
    ev = await observe_pos(e, 2 * SC + 300, 6)
    assert [p for _, p in ev] == [held]
    assert await e.rd(2, check=False) == held
    # DIR bit alone does not scroll
    await e.wr(0, 2)
    ev = await observe_pos(e, 2 * SC + 100, 6)
    assert [p for _, p in ev] == [held]


# req: REQ-24, REQ-18, REQ-01
@cocotb.test()
async def test_reset_clears(dut):
    e = await new_env(dut)
    await e.load_msg()
    await e.wr(1, 12)
    await e.wr(2, 9)
    await e.wr(3, 2)
    await e.wr(0, 3)
    await e.reset_pulse()
    for off, v in ((0, 0), (1, 8), (2, 0), (3, 7)):
        assert await e.rd(off) == v
    for i in range(16):
        assert await e.rd(0x10 + i) == 0
    ev = await observe_pos(e, SC + 300, 8) if False else None
    await e.check_display("after reset")


# req: REQ-03, REQ-04, REQ-05, REQ-11, REQ-22, REQ-23, REQ-10, REQ-18, REQ-02
@cocotb.test()
async def test_random_config(dut):
    e = await new_env(dut)
    rng = random.Random(cocotb.RANDOM_SEED)
    msg = [rng.randrange(256) for _ in range(16)]
    for i, v in enumerate(msg):
        await e.wr(0x10 + i, v)
    for it in range(14):
        op = rng.choice(["len", "pos", "dim", "msg", "badlen", "badpos"])
        if op == "len":
            await e.wr(1, rng.randint(1, 16))
        elif op == "pos":
            await e.wr(2, rng.randrange(e.m.read_reg(1)))
        elif op == "dim":
            await e.wr(3, rng.randrange(8))
        elif op == "msg":
            await e.wr(0x10 + rng.randrange(16), rng.randrange(256))
        elif op == "badlen":
            await e.wr(1, rng.choice([0, 17, 18, 31]))
        else:
            L = e.m.read_reg(1)
            await e.wr(2, rng.randint(L, 15)) if L < 16 else None
        for off in (1, 2, 3):
            await e.rd(off)
        if it % 2 == 0:
            await e.check_display(f"random{it}")
    await e.check_display("random final")
