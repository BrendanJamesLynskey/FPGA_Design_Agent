"""cocotb bench for t2_spi_master_modes: RTL pins/registers against model.py.

The DUT is driven only through the test shell UART (shell/PROTOCOL.md) and the SPI pins.
The model is stepped in the bench; frames are compared on the pins aligned at the first SCLK
edge (the shell write latency is not part of the compared window), plus independent checks that
do not use the model (edge spacing, CS setup/hold, MOSI bit order and edge, RX contents).

Readings chosen where the spec leaves a choice (no gap report was requested):
- a TXDATA write while BUSY is ignored (spec assumption);
- the gap between two frames with CS_HOLD=1 is not checked (unspecified), only that JB1 stays low;
- CS_HOLD clear within 2 clocks is measured from the shell window write pulse when the hierarchy
  exposes it, else bounded by the start of the shell response.
- RXDATA is checked against the independently computed expected word (the slave's word); the
  model's RXDATA is resynchronised to it, because the bench slave seen by the model is only
  approximately aligned to the RTL's.
"""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer  # noqa: E402

import model as spimodel  # noqa: E402

CPB = int(os.environ.get("SPI_CPB", "12"))        # must equal the CLKS_PER_BIT override of the entry
TIMEOUT = int(os.environ.get("SPI_TIMEOUT", "2000"))

CPOL, CPHA, LSB, W16, HOLD, LOOP = 1, 2, 4, 8, 16, 32


def newmodel():
    return spimodel.Model(CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=TIMEOUT)


def val(sig):
    try:
        return int(sig.value)
    except ValueError:
        return -1


def cfg(c):
    return dict(cpol=c & 1, cpha=(c >> 1) & 1, lsb=(c >> 2) & 1, w16=(c >> 3) & 1,
                hold=(c >> 4) & 1, loop=(c >> 5) & 1)


class Slave:
    """SPI slave on JB3. Data bit n is valid only in the half period before its sampling edge
    and complemented in the other half, so a wrong sampling edge reads wrong data."""

    def __init__(self):
        self.word = None
        self.const = 0
        self.W = 8
        self.cpha = 0
        self.e = 0
        self.prev = None

    def bit(self, i):
        i = min(max(i, 0), self.W - 1)
        return (self.word >> (self.W - 1 - i)) & 1

    def step(self, cs, sclk):
        if self.word is None:
            return self.const
        if cs != 0:
            self.e = 0
            self.prev = sclk
        else:
            if self.prev is not None and sclk != self.prev:
                self.e += 1
            self.prev = sclk
            if self.e >= 2 * self.W:
                self.e = 0
        e = self.e
        if self.cpha == 0:
            return self.bit(e // 2) if e % 2 == 0 else 1 - self.bit(e // 2)
        return self.bit((e - 1) // 2) if e % 2 == 1 else 1 - self.bit(max(e - 2, 0) // 2)


def find_sig(h, name, depth=4):
    try:
        return getattr(h, name)
    except Exception:
        pass
    if depth == 0:
        return None
    try:
        kids = list(h)
    except Exception:
        return None
    for k in kids:
        r = find_sig(k, name, depth - 1)
        if r is not None:
            return r
    return None


def make_clock(sig):
    try:
        c = Clock(sig, 10, unit="ns")
    except TypeError:
        c = Clock(sig, 10, units="ns")
    return c.start()


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.clk = dut.CLK100MHZ
        self.m = newmodel()
        self.trace = []            # (JB1, JB2, JB4) after each clock edge
        self.slave_r = Slave()
        self.slave_m = Slave()
        self.mj3 = 0
        self.ctrl = 0
        self.div = 50
        self.jb3_const = 0
        self.wr_events = []
        self.resp_idx = None
        w = {n: find_sig(dut, n) for n in ("win_wr", "win_addr", "win_wdata")}
        self.win = w if all(v is not None for v in w.values()) else None

    # ---------------- clock / reset ----------------
    async def start(self):
        d = self.dut
        d.UART_TXD_IN.value = 1
        d.JB3.value = 0
        d.CPU_RESETN.value = 0
        cocotb.start_soon(make_clock(self.clk))
        cocotb.start_soon(self.monitor())
        await ClockCycles(self.clk, 5)
        await FallingEdge(self.clk)
        d.CPU_RESETN.value = 1
        await ClockCycles(self.clk, 10)
        self.model_reset()

    def model_reset(self):
        self.m.reset()
        self.ctrl = 0
        self.div = 50
        self.set_slave(None, 8, 0)
        self.set_const(0)
        self.slave_r.e = 0
        self.slave_m.e = 0
        self.mj3 = 0
        self.msteps(4)

    async def monitor(self):
        d = self.dut
        while True:
            await RisingEdge(self.clk)
            pins = (val(d.JB1), val(d.JB2), val(d.JB4))
            self.trace.append(pins)
            if self.win is not None:
                try:
                    if val(self.win["win_wr"]) == 1:
                        self.wr_events.append((len(self.trace) - 1, val(self.win["win_addr"]),
                                               val(self.win["win_wdata"])))
                except Exception:
                    pass
            d.JB3.value = self.slave_r.step(pins[0], pins[2])

    # ---------------- slave / model ----------------
    def set_slave(self, word, W, cpha):
        for s in (self.slave_r, self.slave_m):
            s.word, s.W, s.cpha = word, W, cpha

    def set_const(self, v):
        self.jb3_const = v
        self.slave_r.const = v
        self.slave_m.const = v

    def mstep(self):
        o = self.m.step({"JB3": self.mj3})
        cs, mosi, sclk = o["JB1"], o["JB2"], o["JB4"]
        self.mj3 = self.slave_m.step(cs, sclk)
        return (cs, mosi, sclk)

    def msteps(self, n):
        for _ in range(n):
            self.mstep()

    def model_frame(self, tx, mid=None):
        cs_before = self.m.cs
        self.m.write_reg(2, tx)
        M = []
        n = 0
        while True:
            M.append(self.mstep())
            n += 1
            if mid and n == 3:
                for off, v in mid:
                    self.m.write_reg(off, v)
            if n >= 2 and self.m.busy == 0:
                break
            assert n < 400000, "model frame never ends"
        for _ in range(4):
            M.append(self.mstep())
        return M, cs_before

    # ---------------- UART shell ----------------
    async def uart_send(self, bs):
        for b in bs:
            for bit in [0] + [(b >> i) & 1 for i in range(8)] + [1]:
                self.dut.UART_TXD_IN.value = bit
                await ClockCycles(self.clk, CPB)

    async def rx_byte(self, first=False):
        t = 0
        while val(self.dut.UART_RXD_OUT) != 0:
            await RisingEdge(self.clk)
            t += 1
            assert t < 40 * CPB * 10 + 5000, "no UART response"
        if first:
            self.resp_idx = len(self.trace)
        await ClockCycles(self.clk, CPB // 2)
        assert val(self.dut.UART_RXD_OUT) == 0, "start bit glitch"
        b = 0
        for i in range(8):
            await ClockCycles(self.clk, CPB)
            b |= (val(self.dut.UART_RXD_OUT) & 1) << i
        await ClockCycles(self.clk, CPB)
        assert val(self.dut.UART_RXD_OUT) == 1, "stop bit"
        return b

    async def xfer(self, cmd, addr, data=0):
        body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
        chk = 0
        for b in body:
            chk ^= b
        await self.uart_send(bytes([0xA5]) + body + bytes([chk]))
        resp = []
        for i in range(7):
            resp.append(await self.rx_byte(first=(i == 0)))
        assert resp[0] == 0x5A, "response sync %02x" % resp[0]
        c = 0
        for b in resp[1:6]:
            c ^= b
        assert c == resp[6], "response checksum"
        return resp[1], int.from_bytes(bytes(resp[2:6]), "little")

    async def shell_read(self, addr):
        st, d = await self.xfer(1, addr)
        assert st == 0, "read status %d" % st
        return d

    async def read(self, off):
        return await self.shell_read(0x80 + off)

    async def write(self, off, v):
        st, _ = await self.xfer(2, 0x80 + off, v)
        assert st == 0, "write status %d off %d" % (st, off)

    async def expect(self, off, exp, what=""):
        got = await self.read(off)
        assert got == exp, "%s reg %d: RTL %#x expected %#x" % (what, off, got, exp)

    async def cmp_model(self, offs, what=""):
        for off in offs:
            got = await self.read(off)
            exp = self.m.read_reg(off)
            assert got == exp, "%s reg %d: RTL %#x model %#x" % (what, off, got, exp)

    async def set_ctrl(self, v):
        await self.write(0, v)
        self.m.write_reg(0, v)
        self.ctrl = v & 0x3F
        self.msteps(4)

    async def set_div(self, v):
        await self.write(1, v)
        self.m.write_reg(1, v)
        if (v & 0xFFFF) >= 2:
            self.div = v & 0xFFFF
        self.msteps(4)

    async def clear_done(self):
        await self.write(4, 2)
        self.m.write_reg(4, 2)


async def setup(dut):
    env = Env(dut)
    await env.start()
    return env


# ---------------------------------------------------------------- frame runner
async def run_frame(env, tx, word=None, mid=None, mid_reads=(), extra_wait=0, readback=True,
                    check_tx=False):
    c = cfg(env.ctrl)
    W = 16 if c["w16"] else 8
    div = env.div
    cpol, cpha, lsb = c["cpol"], c["cpha"], c["lsb"]
    hold_end = c["hold"]
    if mid:
        for off, v in mid:
            if off == 0:
                hold_end = (v >> 4) & 1
    env.set_slave(word, W, cpha)
    env.msteps(4)
    i0 = len(env.trace)
    M, cs_before = env.model_frame(tx, mid)
    fell = cs_before == 1
    e_m = next(j for j, m in enumerate(M) if m[0] == 0 and m[2] != cpol)
    await env.write(2, tx)
    mid_done = None
    mres = []
    if mid:
        for off, v in mid:
            await env.write(off, v)
        mid_done = len(env.trace)
    for off in mid_reads:
        mres.append(await env.read(off))
    R = env.trace
    e_r = None
    for _ in range(100000):
        if e_r is None:
            e_r = next((i for i in range(i0, len(R)) if R[i][0] == 0 and R[i][2] != cpol), None)
        if e_r is not None and len(R) >= e_r + (len(M) - e_m) + 8 + extra_wait:
            break
        await ClockCycles(env.clk, 10)
    else:
        raise AssertionError("frame never completed in RTL")
    s = e_r - e_m
    # ---- model comparison on pins
    jstart = max(0, e_m - div) if fell else max(0, e_m - 1)
    for j in range(jstart, len(M)):
        r, mm = R[s + j], M[j]
        if j >= e_m - 1:
            assert r[1] == mm[1], "JB2 differs at j=%d (edge+%d): RTL %d model %d" % (j, j - e_m, r[1], mm[1])
            assert r[2] == mm[2], "JB4 differs at j=%d (edge+%d)" % (j, j - e_m)
        assert r[0] == mm[0], "JB1 differs at j=%d (edge+%d): RTL %d model %d" % (j, j - e_m, r[0], mm[0])
    # ---- independent checks
    end = len(R)
    edges = [i for i in range(max(e_r, 1), end) if R[i][2] != R[i - 1][2]]
    assert edges[0] == e_r
    assert len(edges) == 2 * W, "%d SCLK edges, expected %d" % (len(edges), 2 * W)
    for a, b in zip(edges, edges[1:]):
        assert b - a == div, "SCLK half period %d, DIV %d" % (b - a, div)
    f_r = None
    if fell:
        f_r = next(i for i in range(max(i0, 1), e_r + 1) if R[i][0] == 0)
        assert R[f_r - 1][0] == 1
        assert e_r - f_r == div, "CS setup %d, DIV %d" % (e_r - f_r, div)
        for i in range(f_r, e_r):
            assert R[i][2] == cpol, "SCLK not at idle level during CS setup"
    last = edges[-1]
    assert all(R[i][2] == cpol for i in range(last, end)), "SCLK not idle after frame"
    if not hold_end:
        r_i = next((i for i in range(last + 1, end) if R[i][0] == 1), None)
        assert r_i is not None, "JB1 never rose"
        assert r_i - last == div, "CS hold %d, DIV %d" % (r_i - last, div)
        assert all(R[i][0] == 0 for i in range(e_r, r_i)), "JB1 not low for whole frame"
    else:
        assert all(R[i][0] == 0 for i in range(e_r, end)), "JB1 released despite CS_HOLD"
    samp = edges[0::2] if cpha == 0 else edges[1::2]
    for n, i in enumerate(samp):
        exp = (tx >> (n if lsb else W - 1 - n)) & 1
        assert R[i][1] == exp, "MOSI bit %d at sampling edge: %d expected %d" % (n, R[i][1], exp)
    allowed = set(edges[1::2]) if cpha == 0 else set(edges[0::2])
    for i in range(edges[0], edges[-1] + 1):
        if R[i][1] != R[i - 1][1]:
            assert i in allowed, "MOSI changed on a non-shift edge (idx %d)" % i
    mask = (1 << W) - 1
    if c["loop"]:
        exp_rx = tx & mask
    elif word is not None:
        exp_rx = 0
        for n in range(W):
            exp_rx |= ((word >> (W - 1 - n)) & 1) << (n if lsb else W - 1 - n)
    else:
        exp_rx = mask if env.jb3_const else 0
    if mid_done is not None:
        assert mid_done < edges[-1], "mid-frame writes were not inside the frame"
    if mid:
        for off, v in mid:
            if off == 0:
                env.ctrl = v & 0x3F
            if off == 1 and (v & 0xFFFF) >= 2:
                env.div = v & 0xFFFF
    if readback:
        st = await env.read(4)
        rx = await env.read(3)
        assert st == env.m.read_reg(4), "STATUS RTL %#x model %#x" % (st, env.m.read_reg(4))
        assert rx == exp_rx, "RXDATA %#x expected %#x (model %#x)" % (rx, exp_rx, env.m.read_reg(3))
        # the bench slave is only approximately aligned for the model: resync its RXDATA
        env.m.rx = exp_rx
        if check_tx:
            await env.cmp_model([2], "TXDATA")
    return dict(e_r=e_r, edges=edges, f_r=f_r, mid_reads=mres, i0=i0, W=W, div=div, mid_done=mid_done)


async def release_check(env, newctrl):
    n0 = len(env.wr_events)
    idx0 = len(env.trace)
    assert env.trace[-1][0] == 0, "JB1 not low before CS_HOLD clear"
    await env.set_ctrl(newctrl)
    R = env.trace
    rise = next((i for i in range(idx0, len(R)) if R[i][0] == 1), None)
    assert rise is not None, "JB1 did not rise after CS_HOLD clear"
    ev = [e for e in env.wr_events[n0:] if e[1] == 0]
    if env.win is not None and ev:
        t = ev[0][0]
        assert rise <= t + 3, "JB1 rose %d clocks after CTRL write (limit 2)" % (rise - t - 1)
        assert rise >= t, "JB1 rose before the CTRL write"
    else:
        assert rise <= env.resp_idx + 1, "JB1 still low when the write response started"


# ---------------------------------------------------------------- tests
# structural: ports of the top level resolve; parameters are checked only when the simulator exposes them
# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05
@cocotb.test()
async def test_top_ports(dut):
    env = await setup(dut)
    for n in ("CLK100MHZ", "CPU_RESETN", "UART_TXD_IN", "UART_RXD_OUT", "JB1", "JB2", "JB3", "JB4"):
        assert hasattr(dut, n), "missing port " + n
    for n, v in (("CLKS_PER_BIT", CPB), ("TIMEOUT_CYCLES", TIMEOUT)):
        try:
            got = int(getattr(dut, n).value)
        except Exception:
            continue
        assert got == v, "parameter %s = %d, override %d" % (n, got, v)
    assert val(dut.JB1) == 1 and val(dut.UART_RXD_OUT) == 1
    assert (await env.shell_read(0)) == 0x5350494D


# req: REQ-23, REQ-41, REQ-42, REQ-43, REQ-44, REQ-56, REQ-48, REQ-06, REQ-49
@cocotb.test()
async def test_reset_values_and_map(dut):
    env = await setup(dut)
    assert (await env.shell_read(0)) == 0x5350494D, "DESIGN_ID SPIM"
    for off, exp in enumerate([0, 50, 0, 0, 0]):
        await env.expect(off, exp, "reset value")
    assert val(dut.JB1) == 1 and val(dut.JB2) == 0 and val(dut.JB4) == 0
    for off in (5, 6, 0x10, 0x3F, 0x7F):
        await env.expect(off, 0, "unmapped")
    for off in (5, 6, 0x10, 0x7F):
        await env.write(off, 0xFFFFFFFF)
    for off, exp in enumerate([0, 50, 0, 0, 0]):
        await env.expect(off, exp, "after unmapped writes")
    for off in (5, 0x7F):
        await env.expect(off, 0, "unmapped after write")
    assert val(dut.JB1) == 1, "unmapped write started a frame"
    # CTRL: six bits only; RXDATA is read-only
    await env.set_ctrl(0xFFFFFFFF)
    await env.expect(0, 0x3F, "CTRL mask")
    await env.set_ctrl(0x15)
    await env.expect(0, 0x15, "CTRL")
    await env.set_ctrl(0)
    await env.write(3, 0xFFFF)
    await env.expect(3, 0, "RXDATA read-only")
    await env.cmp_model([0, 1, 2, 3, 4])
    for _ in range(30):
        await RisingEdge(dut.CLK100MHZ)
    assert val(dut.JB1) == 1 and val(dut.JB4) == 0


# req: REQ-20, REQ-54, REQ-21, REQ-23, REQ-43
@cocotb.test()
async def test_div_register(dut):
    env = await setup(dut)
    await env.expect(1, 50, "DIV reset")
    await env.set_div(0)
    await env.expect(1, 50, "DIV after 0")
    await env.set_div(1)
    await env.expect(1, 50, "DIV after 1")
    await env.set_div(2)
    await env.expect(1, 2, "DIV after 2")
    await env.set_div(0)
    await env.expect(1, 2, "DIV 0 ignored with DIV=2")
    await env.set_div(1)
    await env.expect(1, 2, "DIV 1 ignored with DIV=2")
    await env.set_div(0x1F)
    await env.expect(1, 0x1F, "DIV")
    await env.set_div(1)
    await env.expect(1, 0x1F, "DIV 1 ignored")
    await env.set_div(3)
    await env.expect(1, 3, "DIV 3")
    # an ignored write must not change the frame timing either
    await env.set_div(1)
    await env.set_ctrl(LOOP)
    await run_frame(env, 0xA5)


async def modes_run(env, w16):
    await env.set_div(8)
    first = True
    for cpol in (0, 1):
        for cpha in (0, 1):
            for lsb in (0, 1):
                ctrl = cpol | (cpha << 1) | (lsb << 2) | (w16 << 3)
                await env.set_ctrl(ctrl)
                tx = 0xB3A5 if not w16 else 0x9C5A
                word = 0x6B96 if not w16 else 0xC3A5
                fr = await run_frame(env, tx, word=word, check_tx=first)
                first = False
                assert fr["W"] == (16 if w16 else 8)
                # RXDATA stays readable after the frame; CS_ACTIVE low again, DONE set
                await env.cmp_model([3], "RXDATA stable")
                st = await env.read(4)
                assert st == 2, "STATUS after frame %#x" % st
                await env.clear_done()


# req: REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-52, REQ-11, REQ-12, REQ-53, REQ-13, REQ-14, REQ-15, REQ-17, REQ-18, REQ-33, REQ-34, REQ-36, REQ-38, REQ-40
@cocotb.test()
async def test_modes_w8(dut):
    env = await setup(dut)
    await modes_run(env, 0)


# req: REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-52, REQ-11, REQ-12, REQ-53, REQ-13, REQ-14, REQ-16, REQ-33, REQ-34, REQ-36, REQ-40
@cocotb.test()
async def test_modes_w16(dut):
    env = await setup(dut)
    await modes_run(env, 1)


# req: REQ-19, REQ-22, REQ-24, REQ-28, REQ-29, REQ-25, REQ-39
@cocotb.test()
async def test_sclk_div_timing(dut):
    env = await setup(dut)
    await env.set_ctrl(LOOP)
    fr = await run_frame(env, 0xA5)      # DIV = 50 after reset: 1 MHz SCLK
    assert fr["div"] == 50
    e = fr["edges"]
    assert e[2] - e[0] == 100, "SCLK period at DIV=50"
    assert fr["edges"][0] - fr["f_r"] == 50
    for d in (2, 3, 5):
        await env.set_div(d)
        fr = await run_frame(env, 0x5A + d)
        e = fr["edges"]
        assert e[1] - e[0] == d and e[2] - e[0] == 2 * d
    await env.set_ctrl(LOOP | W16 | CPOL | CPHA)
    await env.set_div(2)
    await run_frame(env, 0xC3A5)
    await env.set_div(7)
    await run_frame(env, 0x3CA5)


# req: REQ-26, REQ-25, REQ-38, REQ-27, REQ-30
@cocotb.test()
async def test_cs_hold_chain(dut):
    env = await setup(dut)
    await env.set_div(8)
    await env.set_ctrl(LOOP)
    # setting CS_HOLD while idle does not by itself select the slave
    await env.set_ctrl(LOOP | HOLD)
    assert val(dut.JB1) == 1, "CS_HOLD alone must not pull JB1 low"
    fr1 = await run_frame(env, 0x11)
    assert (await env.read(4)) == 0b110
    await run_frame(env, 0x22)
    await run_frame(env, 0x33, extra_wait=300)
    R = env.trace
    assert all(R[i][0] == 0 for i in range(fr1["e_r"], len(R))), "JB1 rose between held frames"
    assert (await env.read(4)) == 0b110
    # release by clearing CS_HOLD while idle
    await release_check(env, LOOP)
    await env.cmp_model([4], "after release")
    # a normal frame afterwards selects and deselects again
    await run_frame(env, 0x44)


# req: REQ-27
@cocotb.test()
async def test_cs_hold_clear_idle(dut):
    env = await setup(dut)
    await env.set_div(8)
    await env.set_ctrl(LOOP | HOLD)
    await run_frame(env, 0x81)
    await ClockCycles(dut.CLK100MHZ, 50)
    assert val(dut.JB1) == 0
    await release_check(env, LOOP)
    assert (await env.read(4)) == 0b010
    # again with other CTRL bits changing in the same write
    await env.set_ctrl(LOOP | HOLD | CPOL)
    await run_frame(env, 0x42)
    await release_check(env, CPOL)


# req: REQ-30, REQ-26, REQ-25
@cocotb.test()
async def test_cs_hold_not_latched(dut):
    env = await setup(dut)
    await env.set_div(200)
    await env.set_ctrl(LOOP)
    # CS_HOLD set during a frame that started with it clear: JB1 stays low afterwards
    await run_frame(env, 0xA5, mid=[(0, LOOP | HOLD)], extra_wait=600)
    assert (await env.read(4)) == 0b110
    # CS_HOLD cleared during a frame that started with it set: JB1 rises DIV after the last edge
    await run_frame(env, 0x5A, mid=[(0, LOOP)], extra_wait=600)
    assert (await env.read(4)) == 0b010


# req: REQ-31, REQ-55, REQ-32, REQ-15, REQ-16
@cocotb.test()
async def test_config_latched_at_start(dut):
    env = await setup(dut)
    await env.set_div(400)
    await env.set_ctrl(LOOP)
    # frame A: 8 bit, mode 0, MSB first, loop; CTRL and DIV changed inside it
    await run_frame(env, 0xB6, mid=[(0, CPOL | CPHA | LSB | W16), (1, 9)], extra_wait=300)
    assert env.div == 9 and env.ctrl == (CPOL | CPHA | LSB | W16)
    await env.cmp_model([0, 1])
    # frame B uses the new configuration: 16 bit, mode 3, LSB first, DIV 9, MISO from JB3
    await run_frame(env, 0x3C5A, word=0xA55A)
    # frame C: change only the mode bits inside a frame, DIV unchanged
    await env.set_ctrl(LOOP)
    await env.set_div(300)
    await run_frame(env, 0x6D, mid=[(0, LOOP | CPHA | LSB)], extra_wait=300)
    await run_frame(env, 0x6D)


# req: REQ-35, REQ-36, REQ-37, REQ-38, REQ-33
@cocotb.test()
async def test_status_flags(dut):
    env = await setup(dut)
    # DIV 400: the frame (about 7200 clocks) outlasts the two shell transactions that
    # precede the mid-frame STATUS read (about 3600 clocks at the bench's UART rate).
    await env.set_div(400)
    await env.set_ctrl(LOOP)
    # status read inside the frame: BUSY and CS_ACTIVE set, DONE clear. A TXDATA write while
    # busy is ignored (spec assumption): no second frame, TXDATA/RXDATA keep the first frame.
    fr = await run_frame(env, 0x3C, mid=[(2, 0xC3)], mid_reads=[4], extra_wait=4000, check_tx=True)
    assert fr["mid_reads"] == [0b101], "STATUS in frame %s" % fr["mid_reads"]
    assert (await env.read(4)) == 0b010
    assert (await env.read(3)) == 0x3C
    # W1C behaviour
    await env.write(4, 0)
    assert (await env.read(4)) == 0b010, "writing 0 must leave DONE"
    await env.write(4, 0b101)
    assert (await env.read(4)) == 0b010, "writing 1 to BUSY/CS_ACTIVE must not clear DONE"
    await env.clear_done()
    assert (await env.read(4)) == 0, "writing 1 to DONE clears it"
    # DONE set again by the next frame, and sticky until cleared
    await env.set_div(8)
    await run_frame(env, 0x81)
    await run_frame(env, 0x18)
    assert (await env.read(4)) == 0b010
    await env.write(4, 0xFFFFFFFF)
    env.m.write_reg(4, 0xFFFFFFFF)
    assert (await env.read(4)) == 0
    # with CS_HOLD, CS_ACTIVE stays 1 after the frame
    await env.set_ctrl(LOOP | HOLD)
    await run_frame(env, 0x77)
    assert (await env.read(4)) == 0b110
    await env.set_ctrl(LOOP)
    assert (await env.read(4)) == 0b010


# req: REQ-08, REQ-39, REQ-40
@cocotb.test()
async def test_miso_and_loopback(dut):
    env = await setup(dut)
    await env.set_div(8)
    # LOOP=0: received bits come from JB3 (constant levels)
    env.set_const(1)
    await env.set_ctrl(0)
    await run_frame(env, 0x00)
    env.set_const(0)
    await run_frame(env, 0xFF)
    env.set_const(1)
    await env.set_ctrl(W16)
    await run_frame(env, 0x0000)
    # LOOP=1: JB3 is ignored (garbage levels and a conflicting slave)
    await env.set_ctrl(LOOP)
    await run_frame(env, 0x0F)
    env.set_const(0)
    await run_frame(env, 0xF0)
    await run_frame(env, 0x35, word=0xCA)
    await env.set_ctrl(LOOP | W16 | LSB | CPHA)
    await run_frame(env, 0x1234, word=0xEDCB)
    await env.set_ctrl(LOOP | W16)
    await run_frame(env, 0xBEEF, word=0x1234)


# req: REQ-46, REQ-47, REQ-48, REQ-49, REQ-50
@cocotb.test()
async def test_reset_async(dut):
    env = await setup(dut)
    clk = dut.CLK100MHZ
    await env.set_div(8)
    await env.set_ctrl(LOOP)
    await run_frame(env, 0xA5)
    assert (await env.read(3)) == 0xA5
    await env.set_div(300)
    await env.set_ctrl(CPOL | CPHA | LOOP | HOLD | LSB)
    i0 = len(env.trace)
    await env.write(2, 0xFF)
    for _ in range(2000):
        if sum(1 for i in range(i0 + 1, len(env.trace)) if env.trace[i][2] != env.trace[i - 1][2]) >= 3:
            break
        await ClockCycles(clk, 10)
    else:
        raise AssertionError("frame did not start")
    assert val(dut.JB1) == 0
    # assert reset away from any rising edge: effect must be visible before the next edge
    await FallingEdge(clk)
    dut.CPU_RESETN.value = 0
    await Timer(1, "ns")
    assert val(dut.JB1) == 1, "JB1 not high immediately on reset"
    assert val(dut.JB2) == 0, "JB2 not low immediately on reset"
    assert val(dut.JB4) == 0, "JB4 not low immediately on reset"
    await ClockCycles(clk, 4)
    # release between edges; the design must stay idle and in its reset state
    await FallingEdge(clk)
    dut.CPU_RESETN.value = 1
    j0 = len(env.trace)
    await ClockCycles(clk, 6)
    assert all(t == (1, 0, 0) for t in env.trace[j0:]), "pins moved after reset release"
    await ClockCycles(clk, 600)
    assert all(t == (1, 0, 0) for t in env.trace[j0:]), "frame continued after reset"
    env.model_reset()
    for off, exp in enumerate([0, 50, 0, 0, 0]):
        await env.expect(off, exp, "after reset")
    # a second reset with CS held low
    await env.set_div(8)
    await env.set_ctrl(LOOP | HOLD)
    await run_frame(env, 0x5C)
    assert val(dut.JB1) == 0
    await FallingEdge(clk)
    dut.CPU_RESETN.value = 0
    await Timer(1, "ns")
    assert val(dut.JB1) == 1 and val(dut.JB4) == 0 and val(dut.JB2) == 0
    await ClockCycles(clk, 3)
    await FallingEdge(clk)
    dut.CPU_RESETN.value = 1
    await ClockCycles(clk, 10)
    env.model_reset()
    await env.cmp_model([0, 1, 2, 3, 4], "after second reset")
    # normal operation resumes after reset
    await env.set_ctrl(LOOP)
    await env.set_div(5)
    await run_frame(env, 0x99)


# req: REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-52, REQ-12, REQ-53, REQ-13, REQ-14, REQ-15, REQ-16, REQ-19, REQ-25, REQ-26, REQ-29, REQ-28, REQ-31, REQ-34, REQ-36, REQ-39, REQ-40
@cocotb.test()
async def test_random_traffic(dut):
    env = await setup(dut)
    rng = random.Random(getattr(cocotb, "RANDOM_SEED", 1))
    prev_hold = 0
    prev_cpol = 0
    for k in range(9):
        loop = rng.random() < 0.3
        cpol, cpha, lsb, w16 = (rng.getrandbits(1) for _ in range(4))
        hold = 1 if rng.random() < 0.4 else 0
        if prev_hold and hold:
            cpol = prev_cpol
        ctrl = cpol | (cpha << 1) | (lsb << 2) | (w16 << 3) | (hold << 4) | ((1 if loop else 0) << 5)
        div = rng.choice([2, 3, 4, 5, 9] if loop else [8, 9, 12])
        await env.set_ctrl(ctrl)
        if div != env.div:
            await env.set_div(div)
        tx = rng.getrandbits(16)
        word = None if loop else rng.getrandbits(16)
        if not loop:
            env.set_const(rng.getrandbits(1))
        await run_frame(env, tx, word=word)
        prev_hold, prev_cpol = hold, cpol
    await env.set_ctrl(0)
