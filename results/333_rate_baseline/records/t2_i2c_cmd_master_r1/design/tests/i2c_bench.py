"""cocotb bench for t2_i2c_cmd_master: the design is driven only through the UART test shell
(window registers 0x80..0x83), the I2C bus is observed on the pins and a scripted I2C slave
(ACK/NACK, read data, clock stretching) runs on the open-drain bus of tb_i2c_wrap.

Every command's bus waveform is compared edge by edge (tolerance TOL clocks) with the reference model,
which is fed with the observed bus levels; registers are compared with the model after each command.
"""
import copy
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer  # noqa: E402

CPB = 8
Q = 64
TMO = 1000
TOL = 5
OP_START, OP_WRITE, OP_READ, OP_STOP = 1, 2, 3, 4
ID_I2CM = 0x4932434D


def _bit(sig):
    try:
        return int(sig.value)
    except ValueError:
        return None


def edges_of(trace, prev):
    """[(index, line, new_value)] for the bus samples of a trace (tuples scl, sda, ...)."""
    out = []
    p = prev
    for i, t in enumerate(trace):
        if t[0] != p[0]:
            out.append((i, "scl", t[0]))
        if t[1] != p[1]:
            out.append((i, "sda", t[1]))
        p = (t[0], t[1])
    return out


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.clk = dut.CLK100MHZ
        self.m = model.Model(CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=TMO, BUILD_STAMP=0, QUARTER=Q)
        self.cyc = 0
        self.rec = None
        self.rec_base = 0
        self.xerr = []
        self.armed = False
        self.rxq = []
        self.last_bus = (1, 1)
        self.polls = []
        self.hog_sda = False
        self.hog_scl = False
        self.reset_slave()

    # ---------------- scripted slave ----------------
    def reset_slave(self):
        self.slv_scl = 0
        self.slv_sda = 0
        self.p_scl, self.p_sda = 1, 1
        self.in_frame = False
        self.count = 0
        self.idx = 0
        self.script = []
        self.stretch_H = 0
        self.stretch_n = 0
        self.stretch_left = 0

    def _set_sda(self):
        fr = self.script[self.idx] if self.idx < len(self.script) else ("w", True)
        c = self.count + 1
        self.slv_sda = 0
        if fr[0] == "r" and 1 <= c <= 8:
            self.slv_sda = 1 if ((fr[1] >> (8 - c)) & 1) == 0 else 0
        elif fr[0] == "w" and c == 9:
            self.slv_sda = 1 if fr[1] else 0

    def push_read(self, data):
        """Next byte frame is a slave-to-master byte; present its first bit before the READ starts."""
        self.script.append(("r", data))
        if self.in_frame and self.count == 0:
            self._set_sda()

    def _slave(self, scl, sda):
        ps, pd = self.p_scl, self.p_sda
        self.p_scl, self.p_sda = scl, sda
        if self.stretch_left > 0:
            self.stretch_left -= 1
            if self.stretch_left == 0:
                self.slv_scl = 0
        if ps == 1 and scl == 0 and not self.slv_scl and self.stretch_H and self.stretch_n > 0:
            self.slv_scl = 1
            self.stretch_left = self.stretch_H
            self.stretch_n -= 1
        if ps == 1 and scl == 1:
            if pd == 1 and sda == 0:  # START
                self.in_frame = True
                self.count = 0
                self.slv_sda = 0
            elif pd == 0 and sda == 1:  # STOP
                self.in_frame = False
                self.slv_sda = 0
        elif ps == 0 and scl == 1:
            if self.in_frame:
                self.count += 1
        elif ps == 1 and scl == 0 and self.in_frame:
            if self.count >= 9:
                self.idx += 1
                self.count = 0
            self._set_sda()

    async def _bus_task(self):
        d = self.dut
        while True:
            await RisingEdge(self.clk)
            self.cyc += 1
            scl = _bit(d.bus_scl)
            sda = _bit(d.bus_sda)
            if scl is None or sda is None:
                if self.armed:
                    self.xerr.append(self.cyc)
                scl = 1 if scl is None else scl
                sda = 1 if sda is None else sda
            e_scl = 1 if (self.slv_scl or self.hog_scl) else 0
            e_sda = 1 if (self.slv_sda or self.hog_sda) else 0
            if self.rec is not None:
                self.rec.append((scl, sda, e_scl, e_sda))
            self._slave(scl, sda)
            e_scl = 1 if (self.slv_scl or self.hog_scl) else 0
            e_sda = 1 if (self.slv_sda or self.hog_sda) else 0
            d.slv_scl_low.value = e_scl
            d.slv_sda_low.value = e_sda

    # ---------------- UART ----------------
    async def _uart_rx_task(self):
        d = self.dut
        while True:
            await FallingEdge(d.UART_RXD_OUT)
            await ClockCycles(self.clk, CPB + CPB // 2)
            v = 0
            for i in range(8):
                b = _bit(d.UART_RXD_OUT)
                v |= (1 if b else 0) << i
                await ClockCycles(self.clk, CPB)
            self.rxq.append(v)

    async def uart_tx_byte(self, b):
        bits = [0] + [(b >> i) & 1 for i in range(8)] + [1]
        for v in bits:
            self.dut.UART_TXD_IN.value = v
            await ClockCycles(self.clk, CPB)

    async def transact(self, cmd, addr, data=0):
        body = bytes([cmd, addr]) + data.to_bytes(4, "little")
        chk = 0
        for b in body:
            chk ^= b
        req = bytes([0xA5]) + body + bytes([chk])
        self.rxq.clear()
        for b in req:
            await self.uart_tx_byte(b)
        self.t_req_end = self.cyc
        for _ in range(4000):
            if len(self.rxq) >= 7:
                break
            await ClockCycles(self.clk, 1)
        assert len(self.rxq) >= 7, "no UART response"
        r = bytes(self.rxq[:7])
        self.rxq.clear()
        assert r[0] == 0x5A, f"bad response sync {r.hex()}"
        x = 0
        for b in r[1:6]:
            x ^= b
        assert x == r[6], f"bad response checksum {r.hex()}"
        assert r[1] == 0, f"shell status {r[1]} for cmd {cmd} addr {addr:#x}"
        await ClockCycles(self.clk, 2 * CPB)
        return int.from_bytes(r[2:6], "little")

    async def reg_read(self, off):
        return await self.transact(1, 0x80 + off)

    async def reg_write(self, off, val):
        await self.transact(2, 0x80 + off, val)

    async def shell_read(self, addr):
        return await self.transact(1, addr)

    async def poll(self):
        v = await self.reg_read(1)
        self.polls.append((v, self.t_req_end - self.rec_base - 1))
        return v

    # ---------------- start / reset ----------------
    async def start(self):
        d = self.dut
        d.CPU_RESETN.value = 0
        d.UART_TXD_IN.value = 1
        d.slv_scl_low.value = 0
        d.slv_sda_low.value = 0
        cocotb.start_soon(Clock(self.clk, 10, "ns").start())
        await ClockCycles(self.clk, 4)
        cocotb.start_soon(self._bus_task())
        await ClockCycles(self.clk, 4)
        await FallingEdge(self.clk)
        d.CPU_RESETN.value = 1
        await ClockCycles(self.clk, 6)
        cocotb.start_soon(self._uart_rx_task())
        await ClockCycles(self.clk, 6)
        self.armed = True
        self.last_bus = (1, 1)

    async def hard_reset(self):
        """Pulse CPU_RESETN and bring the bench slave and the model back to their reset state."""
        d = self.dut
        self.hog_sda = False
        self.hog_scl = False
        await FallingEdge(self.clk)
        d.CPU_RESETN.value = 0
        await ClockCycles(self.clk, 4)
        self.reset_slave()
        self.m.reset()
        await FallingEdge(self.clk)
        d.CPU_RESETN.value = 1
        await ClockCycles(self.clk, 10)
        self.last_bus = (1, 1)

    def check_clean(self):
        assert not self.xerr, f"bus resolved to X (a line was driven high) at cycles {self.xerr[:5]}"

    # ---------------- commands ----------------
    async def begin(self, val):
        # let a slave bit presented just before the command (READ data) reach the bus, then take
        # the actual bus levels as the baseline for the edge comparison
        await ClockCycles(self.clk, 3)
        b = (_bit(self.dut.bus_scl), _bit(self.dut.bus_sda))
        if b[0] is not None and b[1] is not None:
            self.last_bus = b
        self.polls = []
        self.rec = []
        self.rec_base = self.cyc
        self.cmd_val = val
        await self.reg_write(0, val)

    async def finish(self, check_rx=False):
        for _ in range(80):
            if self.polls and not (self.polls[-1][0] & 1):
                break
            await self.poll()
        assert not (self.polls[-1][0] & 1), "BUSY never cleared"
        await ClockCycles(self.clk, 10)
        trace = self.rec
        self.rec = None
        info = self.replay(self.cmd_val, trace, self.last_bus)
        self.last_bus = (trace[-1][0], trace[-1][1])
        m = self.m
        assert self.polls[-1][0] == m.read_reg(1), \
            f"STATUS {self.polls[-1][0]:#x} != model {m.read_reg(1):#x} after cmd {self.cmd_val:#x}"
        op = self.cmd_val & 7
        if check_rx or op == OP_READ:
            rx = await self.reg_read(2)
            assert rx == m.read_reg(2), f"RXDATA {rx:#x} != model {m.read_reg(2):#x}"
        info["trace"] = trace
        info["polls"] = list(self.polls)
        return info

    async def cmd(self, op, data=0, nack=0, check_rx=False):
        val = (op & 7) | ((data & 0xFF) << 8) | ((nack & 1) << 16)
        await self.begin(val)
        return await self.finish(check_rx)

    async def write_byte(self, data, ack=True, **kw):
        self.script.append(("w", ack))
        return await self.cmd(OP_WRITE, data, **kw)

    async def read_byte(self, data, nack=0, **kw):
        self.push_read(data)
        return await self.cmd(OP_READ, 0, nack, **kw)

    # ---------------- model comparison ----------------
    def replay(self, val, trace, prev):
        N = len(trace)
        ed = edges_of(trace, prev)
        assert ed, f"no bus activity for command {val:#x}"
        i1 = ed[0][0]
        # nominal run of the model (no slave) to find when its first bus transition happens
        m1 = copy.deepcopy(self.m)
        base = (m1.scl_rel, m1.sda_rel)
        m1.write_reg(0, val)
        sc, sd = m1.scl_rel, m1.sda_rel
        j1 = None
        for j in range(60000):
            out = m1.step({"TMP_SCL": sc, "TMP_SDA": sd})
            sc, sd = out["TMP_SCL"], out["TMP_SDA"]
            if (sc, sd) != base:
                j1 = j
                break
            if not m1.busy:
                break
        assert j1 is not None, "model shows no bus activity"
        s = i1 - j1
        m = self.m
        m.write_reg(0, val)
        mb = {}
        for j in range(0, N - s):
            k = s + j
            if k < 0:
                inp = {"TMP_SCL": prev[0], "TMP_SDA": prev[1]}
                sl = sdl = 0
            else:
                inp = {"TMP_SCL": trace[k][0], "TMP_SDA": trace[k][1]}
                sl, sdl = trace[k][2], trace[k][3]
            out = m.step(inp)
            if k >= 0:
                mb[k] = (out["TMP_SCL"] & (1 - sl), out["TMP_SDA"] & (1 - sdl))
        assert not m.busy, f"model still busy at the end of the trace (cmd {val:#x})"
        k0 = max(s, 0)
        medges = []
        pm = prev
        for k in range(k0, N):
            a, b = mb[k]
            if a != pm[0]:
                medges.append((k, "scl", a))
            if b != pm[1]:
                medges.append((k, "sda", b))
            pm = (a, b)
        for line in ("scl", "sda"):
            r = [(k, v) for (k, l, v) in ed if l == line]
            mm = [(k, v) for (k, l, v) in medges if l == line]
            assert len(r) == len(mm), \
                f"cmd {val:#x}: {line} edge count RTL {len(r)} vs model {len(mm)}: rtl {r[:12]} model {mm[:12]}"
            for (kr, vr), (km, vm) in zip(r, mm):
                assert vr == vm and abs(kr - km) <= TOL, \
                    f"cmd {val:#x}: {line} edge RTL ({kr},{vr}) vs model ({km},{vm})"
        # BUSY polls against the observed activity
        last_edge = ed[-1][0]
        for (v, t) in self.polls:
            if t < last_edge - 30:
                assert v & 1, f"BUSY 0 at {t} while the command runs until {last_edge}"
            elif t > last_edge + Q + 30:
                assert not (v & 1), f"BUSY 1 at {t} after the command ended at {last_edge}"
        return {"edges": ed, "i1": i1}


# ---------------- bus-level protocol helpers ----------------
def line_edges(info, line, val):
    return [i for (i, l, v) in info["edges"] if l == line and v == val]


def sda_at(trace, i):
    return trace[min(i, len(trace) - 1)][1]


def check_byte_bits(info, data, ack_expected_low):
    tr = info["trace"]
    rises = line_edges(info, "scl", 1)
    assert len(rises) == 9, f"{len(rises)} SCL rises in a byte, expected 9"
    byte = 0
    for i in range(8):
        byte = (byte << 1) | sda_at(tr, rises[i] + Q)
    assert byte == data, f"SDA carried {byte:#x}, expected {data:#x} (MSB first)"
    ninth = sda_at(tr, rises[8] + Q)
    assert ninth == (0 if ack_expected_low else 1), f"SDA on ninth clock is {ninth}"
    return rises


async def setup(dut):
    env = Env(dut)
    await env.start()
    return env


# =============================================================================
# req: REQ-17, REQ-19, REQ-20, REQ-21, REQ-22, REQ-25, REQ-27, REQ-35, REQ-36, REQ-13
@cocotb.test()
async def test_reset_values_and_id(dut):
    env = await setup(dut)
    assert await env.shell_read(0x00) == ID_I2CM, "DESIGN_ID"
    assert await env.reg_read(0) == 0, "CMD reads 0"
    assert await env.reg_read(1) == 0, "STATUS reset 0"
    assert await env.reg_read(2) == 0, "RXDATA reset 0"
    assert await env.reg_read(3) == Q, "INFO = QUARTER"
    assert env.m.read_reg(3) == Q
    assert _bit(dut.bus_scl) == 1 and _bit(dut.bus_sda) == 1, "bus idle after reset"
    env.check_clean()


# req: REQ-23, REQ-37, REQ-38, REQ-19, REQ-35, REQ-01
@cocotb.test()
async def test_ro_and_unmapped_registers(dut):
    env = await setup(dut)
    env.rec = []
    env.rec_base = env.cyc
    for off, val in [(1, 0xFFFFFFFF), (2, 0xFFFFFFFF), (3, 0x1234), (3, 0), (4, 0xFFFFFFFF), (5, 0x5A5A5A5A),
                     (0x10, 0xFFFFFFFF), (0x7F, 0xFFFFFFFF)]:
        await env.reg_write(off, val)
    await env.reg_write(0, 0)  # OP 0 is no command
    assert await env.reg_read(0) == 0
    assert await env.reg_read(1) == 0
    assert await env.reg_read(2) == 0
    assert await env.reg_read(3) == Q
    for off in (4, 5, 6, 0x10, 0x20, 0x40, 0x7F):
        assert await env.reg_read(off) == 0, f"offset {off:#x} reads 0"
    tr = env.rec
    env.rec = None
    assert not edges_of(tr, (1, 1)), "writes to RO/unmapped registers caused bus activity"
    env.check_clean()


# req: REQ-02, REQ-01, REQ-32, REQ-07, REQ-20, REQ-27, REQ-12
@cocotb.test()
async def test_start_stop(dut):
    env = await setup(dut)
    info = await env.cmd(OP_START)
    ed = info["edges"]
    sda_f = [i for (i, l, v) in ed if l == "sda" and v == 0]
    assert len(sda_f) == 1 and ed[0][1] == "sda", "START: first and only SDA edge is the fall"
    assert info["trace"][sda_f[0]][0] == 1, "SDA falls while SCL is high"
    assert await env.reg_read(1) == 4, "OWNED set after START"
    assert env.m.read_reg(1) == 4
    info = await env.cmd(OP_STOP)
    ed = info["edges"]
    sda_r = [i for (i, l, v) in ed if l == "sda" and v == 1]
    assert len(sda_r) == 1 and sda_r[0] == ed[-1][0], "STOP ends with the SDA rise"
    assert info["trace"][sda_r[0]][0] == 1, "SDA rises while SCL is high"
    tr = info["trace"]
    assert (tr[-1][0], tr[-1][1]) == (1, 1), "STOP releases the bus"
    assert await env.reg_read(1) == 0, "OWNED clear after STOP"
    env.check_clean()


# req: REQ-04, REQ-08, REQ-02, REQ-32, REQ-33, REQ-01, REQ-07, REQ-12, REQ-20
@cocotb.test()
async def test_write_ack_nack(dut):
    env = await setup(dut)
    await env.cmd(OP_START)
    for data, ack in [(0xA5, True), (0x3C, False), (0xFF, True), (0x00, False), (0x01, True), (0x80, False)]:
        info = await env.write_byte(data, ack)
        check_byte_bits(info, data, ack)
        st = await env.reg_read(1)
        assert st == (4 | (0 if ack else 2)), f"STATUS {st:#x} after write ack={ack}"
    await env.cmd(OP_STOP)
    env.check_clean()


# req: REQ-05, REQ-06, REQ-09, REQ-21, REQ-34, REQ-32, REQ-01, REQ-12, REQ-36
@cocotb.test()
async def test_read_ack_nack_rxdata(dut):
    env = await setup(dut)
    await env.cmd(OP_START)
    await env.write_byte(0x91, True)
    last = 0
    for data, nack in [(0x96, 0), (0x3C, 1), (0x00, 0), (0xFF, 1), (0x80, 0), (0x01, 1)]:
        info = await env.read_byte(data, nack)
        rises = line_edges(info, "scl", 1)
        assert len(rises) == 9
        tr = info["trace"]
        got = 0
        for i in range(8):
            got = (got << 1) | sda_at(tr, rises[i] + Q)
        assert got == data, f"slave byte seen on the bus {got:#x}"
        ninth = sda_at(tr, rises[8] + Q)
        assert ninth == (1 if nack else 0), f"ninth clock SDA {ninth} for nack={nack}"
        assert await env.reg_read(2) == data, "RXDATA holds the byte read"
        last = data
    await env.write_byte(0x12, True)
    assert await env.reg_read(2) == last, "RXDATA holds the last byte read"
    st = await env.reg_read(1)
    assert st & 0xFFFFFFF8 == 0, "STATUS[31:3] read 0"
    await env.cmd(OP_STOP)
    env.check_clean()


# req: REQ-03, REQ-01, REQ-02
@cocotb.test()
async def test_repeated_start(dut):
    env = await setup(dut)
    await env.cmd(OP_START)
    await env.write_byte(0xA0, True)
    info = await env.cmd(OP_START)
    ed = info["edges"]
    tr = info["trace"]
    # the bus is (SCL low, SDA released) before: the repeated START shows SCL released, then SDA falling
    # while SCL is high, then SCL pulled low
    seq = [(l, v) for (_, l, v) in ed]
    assert seq == [("scl", 1), ("sda", 0), ("scl", 0)], f"repeated START edge order {seq}"
    assert tr[ed[0][0]][1] == 1, "SDA is released high when SCL is released"
    assert tr[ed[1][0]][0] == 1, "SDA falls while SCL is high"
    assert await env.reg_read(1) & 4, "still owned after repeated START"
    await env.write_byte(0xA1, True)
    await env.read_byte(0x5B, 1)
    # repeated START straight after a READ
    await env.cmd(OP_START)
    await env.write_byte(0xA0, True)
    await env.cmd(OP_STOP)
    assert await env.reg_read(1) == 0
    env.check_clean()


# req: REQ-12, REQ-13
@cocotb.test()
async def test_scl_timing(dut):
    env = await setup(dut)
    await env.cmd(OP_START)
    for kind in ("w", "r"):
        if kind == "w":
            info = await env.write_byte(0xA5, True)
        else:
            info = await env.read_byte(0x5A, 0)
        rises = line_edges(info, "scl", 1)
        falls = line_edges(info, "scl", 0)
        assert len(rises) == 9
        for a, b in zip(rises, rises[1:]):
            assert abs((b - a) - 4 * Q) <= 3, f"SCL period {b - a}, expected {4 * Q}"
        for r in rises:
            f = [x for x in falls if x > r][0]
            assert abs((f - r) - 2 * Q) <= 3, f"SCL high {f - r}, expected {2 * Q}"
        for f in falls[:-1]:
            r = [x for x in rises if x > f]
            if r:
                assert abs((r[0] - f) - 2 * Q) <= 3, f"SCL low {r[0] - f}, expected {2 * Q}"
        assert abs((falls[-1] - rises[0]) - (8 * 4 * Q + 2 * Q)) <= 8, "byte = 9 SCL periods"
    await env.cmd(OP_STOP)
    env.check_clean()


# req: REQ-11, REQ-12, REQ-10
@cocotb.test()
async def test_clock_stretch(dut):
    env = await setup(dut)
    # every low phase is stretched to 2Q+700 clocks (more than the TIMEOUT_CYCLES parameter: no timeout)
    env.stretch_H = 2 * Q + 700
    env.stretch_n = 10000
    await env.cmd(OP_START)
    await env.write_byte(0xA5, True)
    info = await env.write_byte(0x3C, False)
    rises = line_edges(info, "scl", 1)
    falls = line_edges(info, "scl", 0)
    assert len(rises) == 9
    for r in rises:
        f = [x for x in falls if x > r][0]
        assert 2 * Q - 3 <= (f - r) <= 2 * Q + 8, \
            f"SCL high count {f - r} after the stretched release (must restart at the rise: {2 * Q})"
    for f in falls[:-1]:
        r = [x for x in rises if x > f][0]
        assert r - f >= 2 * Q + 700 - 4, f"slave stretch not honoured: low {r - f}"
    info = await env.read_byte(0xC3, 0)
    rises = line_edges(info, "scl", 1)
    falls = line_edges(info, "scl", 0)
    for r in rises:
        f = [x for x in falls if x > r][0]
        assert 2 * Q - 3 <= (f - r) <= 2 * Q + 8, f"read: SCL high {f - r}"
    assert await env.reg_read(2) == 0xC3
    env.stretch_H = 0
    await env.cmd(OP_STOP)
    env.check_clean()


# req: REQ-30, REQ-31, REQ-07, REQ-11, REQ-01, REQ-09, REQ-08, REQ-20
@cocotb.test()
async def test_cmd_ignored_while_busy(dut):
    env = await setup(dut)
    await env.cmd(OP_START)
    await env.write_byte(0x42, True)
    await env.read_byte(0x3C, 0)
    await env.write_byte(0x81, False)  # NACK -> NACK=1, OWNED=1, RXDATA=0x3C
    assert await env.reg_read(1) == 6
    # a long write: the slave holds SCL low for 9000 clocks after the first falling edge
    env.script.append(("w", True))
    env.stretch_H = 9000
    env.stretch_n = 1
    val = OP_WRITE | (0xA5 << 8)
    await env.begin(val)
    st = await env.poll()
    assert st & 1, "BUSY reads 1 while the command executes"
    ignored = [OP_STOP, OP_START, OP_READ | (1 << 16)]
    for k, ig in enumerate(ignored):
        await env.reg_write(0, ig)
        st = await env.poll()
        assert st & 1, "still BUSY after an ignored write"
        assert st & 6 == 6, f"STATUS NACK/OWNED changed by an ignored CMD write: {st:#x}"
    assert await env.reg_read(2) == 0x3C, "RXDATA changed by an ignored CMD write"
    info = await env.finish(check_rx=True)  # the whole waveform must equal a single WRITE
    check_byte_bits(info, 0xA5, True)
    assert await env.reg_read(1) == 4, "NACK cleared by the acknowledged write; still owned"
    assert await env.reg_read(2) == 0x3C
    env.stretch_H = 0
    await env.cmd(OP_STOP)
    env.check_clean()


# req: REQ-10, REQ-18, REQ-26
@cocotb.test()
async def test_open_drain_lines(dut):
    env = await setup(dut)
    d = dut
    await ClockCycles(env.clk, 4)
    assert _bit(d.bus_scl) == 1 and _bit(d.bus_sda) == 1
    # idle master drives nothing: a slave pulling the lines low gives a clean 0 (no contention)
    env.hog_scl = True
    env.hog_sda = True
    await ClockCycles(env.clk, 10)
    assert _bit(d.bus_scl) == 0 and _bit(d.bus_sda) == 0, "idle master drives nothing"
    env.hog_scl = False
    env.hog_sda = False
    await ClockCycles(env.clk, 4)
    assert _bit(d.bus_scl) == 1 and _bit(d.bus_sda) == 1
    # SDA held low by the slave during a transfer of ones: the master may only release, never drive 1
    await env.cmd(OP_START)
    env.hog_sda = True
    env.rec = []
    env.rec_base = env.cyc
    await env.reg_write(0, OP_WRITE | (0xFF << 8))
    for _ in range(12):
        await env.poll()
        if not (env.polls[-1][0] & 1):
            break
    env.rec = None
    env.check_clean()
    # back to a known state (the raw transfer above was not replayed in the model)
    await env.hard_reset()
    await env.cmd(OP_START)
    # SCL held low by the slave across the master's release edges
    env.stretch_H = 3 * Q + 500
    env.stretch_n = 20
    await env.write_byte(0xFF, True)
    await env.read_byte(0xFF, 1)
    env.stretch_H = 0
    await env.cmd(OP_STOP)
    env.check_clean()


# req: REQ-24, REQ-25, REQ-26, REQ-27, REQ-10, REQ-18, REQ-08, REQ-09
@cocotb.test()
async def test_reset_mid_command(dut):
    env = await setup(dut)
    await env.cmd(OP_START)
    await env.write_byte(0x55, False)
    await env.read_byte(0xA5, 1)
    assert await env.reg_read(1) == 6
    assert await env.reg_read(2) == 0xA5
    env.script.append(("w", True))
    await env.begin(OP_WRITE | (0x00 << 8))
    for _ in range(400):
        await RisingEdge(env.clk)
        if _bit(dut.bus_scl) == 0 and _bit(dut.bus_sda) == 0:
            break
    else:
        assert False, "master never held a line low"
    await Timer(3, "ns")
    dut.CPU_RESETN.value = 0
    await Timer(2, "ns")
    assert _bit(dut.bus_scl) == 1 and _bit(dut.bus_sda) == 1, "reset releases TMP_SCL and TMP_SDA at once"
    env.rec = None
    await ClockCycles(env.clk, 5)
    assert _bit(dut.bus_scl) == 1 and _bit(dut.bus_sda) == 1
    # release at an arbitrary time between clock edges (the design synchronises the release)
    await Timer(4, "ns")
    dut.CPU_RESETN.value = 1
    env.reset_slave()
    env.m.reset()
    env.last_bus = (1, 1)
    await ClockCycles(env.clk, 10)
    assert await env.reg_read(1) == 0, "STATUS reset value (BUSY, NACK, OWNED all 0)"
    assert await env.reg_read(2) == 0, "RXDATA reset value"
    assert await env.reg_read(0) == 0
    assert await env.reg_read(3) == Q
    await env.cmd(OP_START)
    assert await env.reg_read(1) == 4
    await env.cmd(OP_STOP)
    env.check_clean()


# req: REQ-32, REQ-33, REQ-34, REQ-02, REQ-04, REQ-05, REQ-06, REQ-01
@cocotb.test()
async def test_cmd_fields(dut):
    env = await setup(dut)
    # START with junk in the data field and bit 16: only OP matters
    await env.cmd(OP_START, data=0xFF, nack=1)
    # WRITE with bit 16 set still sends the data of bits [15:8]
    info = await env.write_byte(0x5A, True, nack=1)
    check_byte_bits(info, 0x5A, True)
    # READ with a data field set: the field is ignored, bit 16 selects NACK
    env.push_read(0x77)
    info = await env.cmd(OP_READ, data=0xFF, nack=1)
    rises = line_edges(info, "scl", 1)
    assert sda_at(info["trace"], rises[8] + Q) == 1
    assert await env.reg_read(2) == 0x77
    env.push_read(0x88)
    info = await env.cmd(OP_READ, data=0x00, nack=0)
    rises = line_edges(info, "scl", 1)
    assert sda_at(info["trace"], rises[8] + Q) == 0
    await env.cmd(OP_STOP, data=0xAA, nack=1)
    assert await env.reg_read(0) == 0, "CMD reads 0"
    assert await env.reg_read(1) == 0
    env.check_clean()


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-11, REQ-12, REQ-20, REQ-21
@cocotb.test()
async def test_random_traffic(dut):
    env = await setup(dut)
    rnd = random.Random(cocotb.RANDOM_SEED)
    owned = False
    for n in range(12):
        if not owned:
            op = OP_START
        else:
            op = rnd.choices([OP_START, OP_WRITE, OP_READ, OP_STOP], [1, 4, 4, 2])[0]
        data = rnd.choice([0x00, 0xFF, 0x80, 0x01, rnd.randrange(256)])
        nack = rnd.randrange(2)
        if rnd.random() < 0.3:
            env.stretch_H = 2 * Q + rnd.randrange(0, 600)
            env.stretch_n = rnd.randrange(1, 12)
        else:
            env.stretch_H = 0
        if op == OP_WRITE:
            await env.write_byte(data, rnd.random() < 0.7)
        elif op == OP_READ:
            await env.read_byte(data, nack)
        else:
            await env.cmd(op)
        if op == OP_START:
            owned = True
        elif op == OP_STOP:
            owned = False
        env.stretch_n = 0
        dut._log.info(f"random cmd {n}: op {op} data {data:#x} nack {nack}")
    if owned:
        env.stretch_H = 0
        await env.cmd(OP_STOP)
    assert await env.reg_read(1) == env.m.read_reg(1)
    assert await env.reg_read(2) == env.m.read_reg(2)
    env.check_clean()
