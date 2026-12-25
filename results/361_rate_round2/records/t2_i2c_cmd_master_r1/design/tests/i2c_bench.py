"""cocotb bench for t2_i2c_cmd_master_top.

The DUT is driven only through the test shell (UART frames, window offset 0x80+reg).  A bench slave model
(open drain, ACK/NACK, read data, clock stretching) sits on TMP_SCL/TMP_SDA.  Before every bus operation the
reference model (model.py) is run against a copy of the same slave; the bus events (START, STOP, nine bits of
a byte) and the STATUS / RXDATA registers of the RTL are compared with it.  The bench compares events, not
clock-exact edges, because the model and the RTL may place the edges of an operation differently.

Open drain in simulation: the slave pulls a line low (Force 0) or releases it.  With a four-state simulator a
released line reads 'z'; the bench then plays the board pull-up by depositing 1.  With a two-state simulator
(Verilator) the bench writes the line level every clock (0 or 1) and the master's low drive overrides it.
"""
import copy
import os
import random
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model as model_mod  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.handle import Force, Release  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

CPB = int(os.environ.get("I2C_CPB", "10"))
TMO = int(os.environ.get("I2C_TMO", "4000"))
VERI = "verilator" in str(getattr(cocotb, "SIM_NAME", "")).lower()


def cmd(op, data=0, nk=0):
    return (op & 7) | ((data & 0xFF) << 8) | ((nk & 1) << 16)


def xor8(bs):
    r = 0
    for b in bs:
        r ^= b
    return r


class Dec:
    """Bus decoder: START / STOP events and one ('b', sda) per SCL rise (sampled one clock later)."""

    def __init__(s, scl=1, sda=1):
        s.ps, s.pd, s.t = scl, sda, 0
        s.ev, s.rises, s.falls = [], [], []
        s.pend, s.nedge = False, 0

    def feed(s, scl, sda):
        if s.pend:
            s.ev.append(("b", sda))
            s.pend = False
        if s.ps and scl and s.pd and not sda:
            s.ev.append("S")
        if s.ps and scl and (not s.pd) and sda:
            s.ev.append("P")
        if (not s.ps) and scl:
            s.rises.append(s.t)
            s.pend = True
        if s.ps and not scl:
            s.falls.append(s.t)
        if scl != s.ps or sda != s.pd:
            s.nedge += 1
        s.ps, s.pd = scl, sda
        s.t += 1


class Slave:
    """Open-drain slave; tick(bus) returns (scl_drive, sda_drive), 1 = released."""

    def __init__(s):
        s.pscl, s.psda = 1, 1
        s.mode, s.n, s.ack, s.rbyte = None, 0, 1, 0
        s.sda_bit = 1
        s.stretch_n, s.stretch_len, s.hold, s.fired = None, 0, 0, False
        s.force_sda, s.force_scl = 0, 0

    def scl_out(s):
        return 0 if (s.hold > 0 or s.force_scl) else 1

    def sda_out(s):
        return 0 if (s.force_sda or s.sda_bit == 0) else 1

    def idle(s):
        s.mode, s.sda_bit = None, 1

    def apply(s, script, bus_scl):
        if script[0] == "w":
            s.mode, s.ack = "w", script[1]
            s.n = 0 if bus_scl == 0 else -1
        else:
            s.mode, s.rbyte = "r", script[1]
            if bus_scl == 0:
                s.n = 0
                s.sda_bit = (s.rbyte >> 7) & 1
            else:
                s.n = -1

    def tick(s, scl, sda):
        if s.hold > 0:
            s.hold -= 1
        if s.pscl == 1 and scl == 0:
            s.n += 1
            was = s.mode
            if s.mode == "w":
                if s.n == 8:
                    s.sda_bit = 0 if s.ack else 1
                elif s.n >= 9:
                    s.sda_bit = 1
                    s.mode = None
            elif s.mode == "r":
                if 0 <= s.n < 8:
                    s.sda_bit = (s.rbyte >> (7 - s.n)) & 1
                else:
                    s.sda_bit = 1
                    if s.n >= 9:
                        s.mode = None
            if was and s.stretch_n is not None and s.n == s.stretch_n:
                s.hold = s.stretch_len
                s.fired = True
        s.pscl, s.psda = scl, sda
        return s.scl_out(), s.sda_out()


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.clk = dut.CLK100MHZ
        self.dec = Dec()
        self.slave = Slave()
        self.cur = {"scl": 1, "sda": 1}
        self.armed = False
        self.zseen = {"scl": False, "sda": False}
        self.pull = {"scl": False, "sda": False}
        self.conflicts = 0
        self.viol = 0
        self.txbits = deque()
        self.txcnt = 0
        self.txcur = 1
        self.rxq = []
        self.rxst = None
        self.rxc = 0
        self.rxb = []
        self.m = None
        self.Q = None

    # ---- pins
    @staticmethod
    def raw(sig):
        return str(sig.value).lower()

    def level(self, name, sig):
        r = self.raw(sig)
        if r in ("0", "1", "z"):
            if self.armed and not VERI:
                if r == "z":
                    self.zseen[name] = True
                    if self.cur[name] == 1:
                        self.pull[name] = True
                        sig.value = 1  # board pull-up
                elif r == "0":
                    self.pull[name] = False
                elif r == "1" and self.zseen[name] and self.cur[name] == 1 and not self.pull[name]:
                    self.viol += 1  # master drove a 1 on an open-drain line
            return 0 if r == "0" else 1
        if self.armed:
            self.conflicts += 1
        return 0

    def drive(self, name, sig, val):
        if VERI:
            self.cur[name] = val
            sig.value = val
            return
        if self.cur[name] != val:
            self.cur[name] = val
            if val == 0:
                try:
                    sig.value = Force(0)
                except Exception:
                    sig.value = 0
            else:
                try:
                    sig.value = Release()
                except Exception:
                    sig.value = 1

    # ---- engine
    async def engine(self):
        dut = self.dut
        while True:
            await RisingEdge(self.clk)
            scl = self.level("scl", dut.TMP_SCL)
            sda = self.level("sda", dut.TMP_SDA)
            self.dec.feed(scl, sda)
            if self.armed:
                ds, dd = self.slave.tick(scl, sda)
                self.drive("scl", dut.TMP_SCL, ds)
                self.drive("sda", dut.TMP_SDA, dd)
            # uart tx
            if self.txcnt == 0:
                if self.txbits:
                    self.txcur = self.txbits.popleft()
                    self.txcnt = CPB
                else:
                    self.txcur = 1
                dut.UART_TXD_IN.value = self.txcur
            if self.txcnt > 0:
                self.txcnt -= 1
            # uart rx
            try:
                r = int(dut.UART_RXD_OUT.value)
            except ValueError:
                r = 1
            if self.rxst is None:
                if r == 0:
                    self.rxst, self.rxc = 0, CPB // 2
            else:
                self.rxc -= 1
                if self.rxc == 0:
                    self.rxc = CPB
                    if self.rxst == 0:
                        self.rxst, self.rxb = 1, []
                    elif self.rxst <= 8:
                        self.rxb.append(r)
                        self.rxst += 1
                    else:
                        if r == 1:
                            self.rxq.append(sum(b << i for i, b in enumerate(self.rxb)))
                        self.rxst = None

    async def cycles(self, n):
        for _ in range(n):
            await RisingEdge(self.clk)

    async def start(self):
        dut = self.dut
        dut.UART_TXD_IN.value = 1
        dut.CPU_RESETN.value = 0
        if VERI:
            dut.TMP_SCL.value = 1
            dut.TMP_SDA.value = 1
        else:
            for sig in (dut.TMP_SCL, dut.TMP_SDA):
                try:
                    sig.value = Release()
                except Exception:
                    pass
        try:
            ck = Clock(self.clk, 10, unit="ns")
        except TypeError:
            ck = Clock(self.clk, 10, units="ns")
        cocotb.start_soon(ck.start())
        cocotb.start_soon(self.engine())
        await self.cycles(5)
        await Timer(3, "ns")
        dut.CPU_RESETN.value = 1
        await self.cycles(6)
        self.armed = True
        await self.cycles(4)
        q = await self.rd(3)
        self.Q = q
        eq = os.environ.get("I2C_QUARTER")
        if eq:
            assert q == int(eq), f"INFO {q} != QUARTER {eq}"
        self.m = model_mod.Model(CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=TMO, BUILD_STAMP=0, QUARTER=q)
        self.m.in_rst = 1

    # ---- shell access
    async def xact(self, c, addr, data=0):
        body = bytes([c, addr]) + data.to_bytes(4, "little")
        frame = bytes([0xA5]) + body + bytes([xor8(body)])
        self.rxq.clear()
        for byte in frame:
            self.txbits.append(0)
            for i in range(8):
                self.txbits.append((byte >> i) & 1)
            self.txbits.append(1)
        for _ in range(500 * CPB):
            if len(self.rxq) >= 7:
                break
            await RisingEdge(self.clk)
        assert len(self.rxq) >= 7, "no shell response"
        fr = self.rxq[:7]
        assert fr[0] == 0x5A, f"bad sync {fr}"
        assert xor8(fr[1:6]) == fr[6], f"bad response checksum {fr}"
        await self.cycles(CPB)
        return fr[1], int.from_bytes(bytes(fr[2:6]), "little")

    async def wr(self, off, val):
        st, _ = await self.xact(2, 0x80 + off, val)
        assert st == 0, f"write window 0x{off:02x} status {st}"

    async def rd(self, off):
        st, d = await self.xact(1, 0x80 + off)
        assert st == 0, f"read window 0x{off:02x} status {st}"
        return d

    async def rd_shell(self, addr):
        st, d = await self.xact(1, addr)
        assert st == 0
        return d

    async def wait_idle(self, limit=120):
        for _ in range(limit):
            st = await self.rd(1)
            if not st & 1:
                return st
        raise AssertionError("BUSY never dropped")

    async def wait_fired(self, limit=200000):
        n = 0
        while not self.slave.fired:
            await self.cycles(5)
            n += 5
            assert n < limit, "stretch point never reached"

    # ---- one bus operation, checked against the model
    async def op(self, c, script=None, stretch=None, pre_hold=0, busy_check=False, during=()):
        sl, m = self.slave, self.m
        msl = copy.deepcopy(sl)
        for s_ in (sl, msl):
            s_.fired = False
            if stretch:
                s_.stretch_n, s_.stretch_len = stretch
            if pre_hold:
                s_.hold = pre_hold
                s_.fired = True
        m.in_scl, m.in_sda = msl.scl_out(), msl.sda_out()
        bus0 = (m.in_scl & m.scl_o, m.in_sda & m.sda_o)
        msl.pscl, msl.psda = bus0
        m.write_reg(0, c)
        accepted = bool(m.busy)
        if accepted and script:
            msl.apply(script, bus0[0])
        mdec = Dec(*bus0)
        if accepted:
            sx, sd = msl.scl_out(), msl.sda_out()
            for _ in range(400000):
                out = m.step({"TMP_SCL": sx, "TMP_SDA": sd})
                bs, bd = sx & out["TMP_SCL"], sd & out["TMP_SDA"]
                mdec.feed(bs, bd)
                sx, sd = msl.tick(bs, bd)
                if not m.busy:
                    break
            else:
                raise AssertionError("model never finished")
            mdec.feed(bs, bd)
            mdec.feed(bs, bd)

        dec = self.dec
        ev0, ed0, r0, f0 = len(dec.ev), dec.nedge, len(dec.rises), len(dec.falls)
        if accepted and script:
            sl.apply(script, dec.ps)
        await self.wr(0, c)
        if busy_check:
            await self.wait_fired()
            for c2 in list(during):
                st = await self.rd(1)
                assert st & 1, "BUSY must be 1 while the operation runs"
                await self.wr(0, c2)  # ignored: BUSY
            st = await self.rd(1)
            assert st & 1, "BUSY must be 1 while the operation runs"
            sl.hold = 0
        st = await self.wait_idle()
        ev = dec.ev[ev0:]
        sl.stretch_n, sl.hold, sl.fired = None, 0, False
        sp = [e for e in ev if isinstance(e, str)]
        bits = [e for e in ev if isinstance(e, tuple)]
        k = c & 7
        info = {"accepted": accepted, "status": st, "ev": ev,
                "rises": dec.rises[r0:], "falls": dec.falls[f0:]}
        if not accepted:
            assert ev == [] and dec.nedge == ed0, f"bus activity for an ignored command 0x{c:x}: {ev}"
        elif k == 1:
            assert sp == ["S"], f"START events {ev}"
            assert [e for e in mdec.ev if isinstance(e, str)] == ["S"]
        elif k == 4:
            assert sp == ["P"], f"STOP events {ev}"
            assert [e for e in mdec.ev if isinstance(e, str)] == ["P"]
        else:
            assert sp == [], f"START/STOP inside a byte operation {ev}"
            mbits = [e for e in mdec.ev if isinstance(e, tuple)]
            assert len(bits) == 9, f"expected 9 bit events, got {ev}"
            # The model's bit events are compared for WRITE only.  For READ the bench does not decode the
            # eight data bits off the bus (the decoder's sampling instant is a bench artefact); the byte
            # the master received is checked exactly through RXDATA below, and the ninth bit here.
            if k == 2:
                assert bits == mbits, f"bits {bits} != model {mbits}"
            if k == 2:
                d = (c >> 8) & 0xFF
                assert [b[1] for b in bits[:8]] == [(d >> (7 - i)) & 1 for i in range(8)], "WRITE data MSB first"
                assert bits[8][1] == (0 if script[1] else 1)
            else:
                assert bits[8][1] == ((c >> 16) & 1), "READ ninth bit: 0 = ACK driven, 1 = released"
        exp = m.read_reg(1)
        assert st == exp, f"STATUS {st:#x} != model {exp:#x} after cmd {c:#x}"
        if accepted and k == 3:
            rx = await self.rd(2)
            assert rx == script[1] == m.read_reg(2), f"RXDATA {rx:#x}"
        return info

    async def START(self, **kw):
        return await self.op(cmd(1), **kw)

    async def WRITE(self, data, ack=1, **kw):
        return await self.op(cmd(2, data), script=("w", ack), **kw)

    async def READ(self, byte, nk=0, **kw):
        return await self.op(cmd(3, 0, nk), script=("r", byte), **kw)

    async def STOP(self, **kw):
        return await self.op(cmd(4), **kw)

    async def async_reset(self, hold=3, phase=3):
        """Assert CPU_RESETN between clock edges; return the raw pin values 1 ns later (no clock edge yet)."""
        await RisingEdge(self.clk)
        await Timer(phase, "ns")
        self.dut.CPU_RESETN.value = 0
        await Timer(1, "ns")
        imm = (self.raw(self.dut.TMP_SCL), self.raw(self.dut.TMP_SDA))
        await self.cycles(hold)
        await Timer(phase, "ns")
        self.dut.CPU_RESETN.value = 1
        await self.cycles(6)
        self.m.reset()
        self.m.in_rst = 1
        self.slave.idle()
        return imm

    def final(self):
        assert self.conflicts == 0, "bus conflict (x) seen: the master drove a level against the slave"
        assert self.viol == 0, "the master drove a 1 on an open-drain pin"


async def setup(dut):
    b = Bench(dut)
    await b.start()
    return b


def halves(rises, falls):
    """(high, low) durations from rise/fall timestamps."""
    hi, lo = [], []
    for i, r in enumerate(rises):
        nf = [f for f in falls if f > r]
        if not nf:
            break
        hi.append(nf[0] - r)
        if i + 1 < len(rises):
            lo.append(rises[i + 1] - nf[0])
    return hi, lo


# req: REQ-14, REQ-15, REQ-16, REQ-20, REQ-23, REQ-25, REQ-26, REQ-18
@cocotb.test()
async def test_reset_values(dut):
    b = await setup(dut)
    assert await b.rd(1) == 0
    assert await b.rd(2) == 0
    assert await b.rd(0) == 0, "CMD reads 0"
    assert await b.rd(3) == b.Q == b.m.read_reg(3)
    assert b.raw(dut.TMP_SCL) in ("1", "z") and b.raw(dut.TMP_SDA) in ("1", "z")
    b.final()


# req: REQ-17
@cocotb.test()
async def test_design_id(dut):
    b = await setup(dut)
    v = await b.rd_shell(0)
    assert v == 0x4932434D, hex(v)
    assert v.to_bytes(4, "big") == b"I2CM"
    b.final()


# req: REQ-18, REQ-19, REQ-32, REQ-33, REQ-13
@cocotb.test()
async def test_register_map(dut):
    b = await setup(dut)
    await b.START()
    await b.WRITE(0x3C, ack=0)  # NACK -> STATUS 0b110
    await b.READ(0x9A, nk=1)
    st, rx, info = await b.rd(1), await b.rd(2), await b.rd(3)
    assert st == 0b110 and rx == 0x9A and info == b.Q
    for off in (4, 5, 6, 7, 0x10, 0x3F, 0x40, 0x41, 0x7E, 0x7F):
        assert await b.rd(off) == 0, f"offset {off:#x} must read 0"
    ed0 = b.dec.nedge
    for off in (4, 5, 8, 0x20, 0x40, 0x7F):
        await b.wr(off, 0x0001_0201)  # looks like a START/WRITE command: must change nothing
    for off in (1, 2, 3):
        await b.wr(off, 0xFFFF_FFFF)
        await b.wr(off, 0)
    assert b.dec.nedge == ed0, "bus activity from writes to unmapped / RO offsets"
    assert (await b.rd(1), await b.rd(2), await b.rd(3)) == (st, rx, info)
    assert await b.rd(0) == 0
    await b.STOP()
    b.final()


# req: REQ-01, REQ-02, REQ-27, REQ-25
@cocotb.test()
async def test_start_stop_ops(dut):
    b = await setup(dut)
    r = await b.START()
    assert r["status"] & 4, "OWNED after START"
    r = await b.START()  # repeated START
    assert r["status"] & 4 and r["ev"].count("S") == 1
    await b.WRITE(0xA0, ack=1)
    r = await b.START()  # repeated START after a byte
    assert r["ev"].count("S") == 1 and r["status"] & 4
    r = await b.STOP()
    assert r["status"] & 4 == 0, "OWNED cleared by STOP"
    r = await b.START()
    assert r["status"] & 4
    await b.STOP()
    b.final()


# req: REQ-03, REQ-04, REQ-29, REQ-01
@cocotb.test()
async def test_write_ack_nack(dut):
    b = await setup(dut)
    await b.START()
    for data, ack in ((0xA5, 1), (0x5A, 0), (0xFF, 1), (0x00, 0), (0x80, 1), (0x01, 0), (0x00, 1), (0xC3, 0), (0x3C, 1)):
        r = await b.WRITE(data, ack=ack)
        assert (r["status"] >> 1) & 1 == (0 if ack else 1), "NACK bit"
    await b.STOP()
    b.final()


# req: REQ-05, REQ-06, REQ-08
@cocotb.test()
async def test_read_ack_nack(dut):
    b = await setup(dut)
    await b.START()
    await b.WRITE(0x91, ack=1)
    for byte, nk in ((0xA5, 0), (0x5A, 1), (0x00, 0), (0xFF, 1), (0x80, 0), (0x01, 1), (0x3C, 0)):
        r = await b.READ(byte, nk=nk)
        assert r["ev"][-1] == ("b", nk)
    await b.STOP()
    b.final()


# req: REQ-07, REQ-30, REQ-01, REQ-28
@cocotb.test()
async def test_busy_and_busy_writes(dut):
    b = await setup(dut)
    await b.START()
    junk = [cmd(1), cmd(2, 0xFF, 1), cmd(3, 0, 1), cmd(4), cmd(0, 0xAA, 1), cmd(5, 0x55), cmd(2, 0x00), cmd(6), cmd(7, 0xFF, 1)]
    r = await b.WRITE(0xA5, ack=1, stretch=(3, 60000), busy_check=True, during=junk)
    assert r["status"] & 1 == 0
    r = await b.READ(0x77, nk=0, stretch=(5, 60000), busy_check=True, during=junk)
    assert (r["status"] >> 1) & 1 == 0
    await b.WRITE(0x11, ack=0, stretch=(8, 60000), busy_check=True, during=[cmd(3, 0, 0), cmd(1)])
    # a stretched repeated START and a stretched STOP: the master waits for SCL high, BUSY stays 1
    await b.START(pre_hold=40000, busy_check=True, during=[cmd(2, 0x55)])
    await b.STOP(pre_hold=40000, busy_check=True, during=[cmd(1), cmd(4)])
    b.final()


# req: REQ-28, REQ-31, REQ-27
@cocotb.test()
async def test_ignored_commands(dut):
    b = await setup(dut)
    # not owned: WRITE, READ, STOP ignored (any data, any CMD[16])
    for c in (cmd(2, 0xA5), cmd(3, 0, 0), cmd(3, 0, 1), cmd(4), cmd(2, 0xFF, 1), cmd(4, 0xFF, 1)):
        r = await b.op(c)
        assert not r["accepted"] and r["status"] == 0
    for op in (0, 5, 6, 7):
        r = await b.op(cmd(op, 0xA5, 1))
        assert not r["accepted"]
    await b.START()
    await b.WRITE(0x42, ack=0)
    await b.READ(0x24, nk=0)
    before = (await b.rd(1), await b.rd(2))
    for op in (0, 5, 6, 7):
        for data, nk in ((0, 0), (0xFF, 1), (0x5A, 0)):
            r = await b.op(cmd(op, data, nk))
            assert not r["accepted"] and (r["status"], await b.rd(2)) == before
    await b.STOP()
    # after STOP the bus is not owned again
    for c in (cmd(2, 0x12), cmd(3), cmd(4)):
        r = await b.op(c)
        assert not r["accepted"] and r["status"] & 4 == 0
    b.final()


# req: REQ-12, REQ-13
@cocotb.test()
async def test_scl_timing(dut):
    b = await setup(dut)
    Q = b.Q
    await b.START()
    for r in (await b.WRITE(0xA5, ack=1), await b.READ(0x3C, nk=0)):
        rises, falls = r["rises"], r["falls"]
        assert len(rises) == 9, f"{len(rises)} SCL periods for a byte operation"
        hi, lo = halves(rises, falls)
        assert len(hi) >= 8
        for h in hi:
            assert abs(h - 2 * Q) <= 2, f"SCL high {h}, expected {2 * Q}"
        for lw in lo:
            assert abs(lw - 2 * Q) <= 2, f"SCL low {lw}, expected {2 * Q}"
        for i in range(len(rises) - 1):
            assert abs(rises[i + 1] - rises[i] - 4 * Q) <= 2
    assert await b.rd(3) == Q
    b.final()


# req: REQ-11
@cocotb.test()
async def test_clock_stretch(dut):
    b = await setup(dut)
    Q = b.Q
    await b.START()
    for n, extra in ((1, 3 * Q + 5), (4, 6 * Q), (8, 2 * Q + 11)):
        r = await b.WRITE(0x69, ack=1, stretch=(n, 2 * Q + extra))
        hi, lo = halves(r["rises"], r["falls"])
        assert max(lo) >= 2 * Q + extra - 2, "SCL was not stretched"
        for h in hi:  # the master times the high half only after SCL reads high
            assert 2 * Q - 2 <= h <= 2 * Q + 8, f"high half {h} after stretch (Q={Q})"
        r = await b.READ(0xC5, nk=1, stretch=(n, 2 * Q + extra))
        hi, lo = halves(r["rises"], r["falls"])
        assert max(lo) >= 2 * Q + extra - 2
        for h in hi:
            assert 2 * Q - 2 <= h <= 2 * Q + 8, f"high half {h} after stretch"
    # stretch before a repeated START and before a STOP
    await b.START(pre_hold=6 * Q + 20)
    await b.STOP(pre_hold=6 * Q + 20)
    b.final()


# req: REQ-09, REQ-10, REQ-24
@cocotb.test()
async def test_open_drain(dut):
    b = await setup(dut)
    sl = b.slave
    # the slave holds SDA low through whole operations while the master "sends" 1s: no contention seen
    await b.START()
    sl.force_sda = 1
    await b.wr(0, cmd(2, 0xFF))
    st = await b.wait_idle()
    assert st & 2 == 0, "slave holding SDA low is read as ACK"
    await b.wr(0, cmd(3, 0, 1))
    await b.wait_idle()
    assert await b.rd(2) == 0x00, "a held-low SDA reads as 0x00"
    sl.force_sda = 0
    await b.wr(0, cmd(2, 0xFF))
    await b.wait_idle()
    assert await b.rd(1) & 2 == 2, "released SDA pulled high reads as NACK"
    # the slave holds SCL low in random windows
    rng = random.Random(7)
    await b.wr(0, cmd(2, 0xA6))
    for _ in range(12):
        sl.force_scl = 1
        await b.cycles(rng.randint(1, 6 * b.Q))
        sl.force_scl = 0
        await b.cycles(rng.randint(1, 3 * b.Q))
    sl.force_scl = 0
    await b.wait_idle()
    await b.wr(0, cmd(4))
    await b.wait_idle()
    await b.cycles(4)
    assert (b.dec.ps, b.dec.pd) == (1, 1), "bus idle high after STOP: lines released"
    b.final()


# req: REQ-20, REQ-21, REQ-22, REQ-23, REQ-24, REQ-25, REQ-26
@cocotb.test()
async def test_reset_async(dut):
    b = await setup(dut)
    sl = b.slave
    # A: registers reset (a runt reset pulse with no clock edge inside it still resets)
    await b.START()
    await b.WRITE(0x3C, ack=0)
    await b.READ(0xA7, nk=0)
    assert await b.rd(1) == 0b110 and await b.rd(2) == 0xA7
    await RisingEdge(b.clk)
    await Timer(2, "ns")
    dut.CPU_RESETN.value = 0
    await Timer(2, "ns")
    dut.CPU_RESETN.value = 1
    await b.cycles(8)
    b.m.reset()
    sl.idle()
    assert await b.rd(1) == 0 and await b.rd(2) == 0, "STATUS and RXDATA 0 after reset"
    await b.op(cmd(2, 0x33))  # not owned after reset: ignored
    # B: both lines released at once, without a clock edge
    await b.START()
    assert b.raw(dut.TMP_SDA) == "0", "master holds SDA low after START"
    imm = await b.async_reset(hold=3, phase=3)
    assert imm[1] in ("1", "z") and imm[0] in ("1", "z"), f"lines {imm} not released at once"
    assert await b.rd(1) == 0
    await b.op(cmd(3, 0, 0))
    await b.op(cmd(4))
    # C: reset in the middle of a stretched operation
    await b.START()
    sl.apply(("w", 1), b.dec.ps)
    sl.stretch_n, sl.stretch_len, sl.fired = 3, 30000, False
    await b.wr(0, cmd(2, 0x96))
    await b.wait_fired()
    assert await b.rd(1) & 1 == 1
    imm = await b.async_reset(hold=2, phase=3)
    assert imm[1] in ("1", "z")
    assert await b.rd(1) == 0, "BUSY, OWNED and NACK cleared by reset"
    ev0 = len(b.dec.ev)
    sl.hold, sl.stretch_n = 0, None
    await b.cycles(20 * b.Q + 50)
    assert [e for e in b.dec.ev[ev0:] if isinstance(e, str)] == [], "no bus activity after reset"
    assert (b.dec.ps, b.dec.pd) == (1, 1)
    # D: release at different clock phases, then normal operation
    for ph in (1, 4, 7, 9):
        await b.async_reset(hold=2, phase=ph)
        await b.START()
        await b.WRITE(0x40 + ph, ack=ph & 1)
        await b.STOP()
    b.final()


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-11, REQ-27, REQ-28, REQ-29, REQ-30, REQ-31
@cocotb.test()
async def test_random_traffic(dut):
    b = await setup(dut)
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    rng = random.Random(int(seed) if seed is not None else 1)
    Q = b.Q
    n = 45 if Q <= 20 else 14
    for _ in range(n):
        owned = b.m.owned
        r = rng.random()
        data, nk = rng.randrange(256), rng.randrange(2)
        if not owned:
            kind = "start" if r < 0.4 else ("ign" if r < 0.8 else "junk")
        else:
            kind = ("start" if r < 0.15 else "write" if r < 0.5 else "read" if r < 0.8 else "stop" if r < 0.9 else "junk")
        if kind == "start":
            await b.op(cmd(1, data, nk))
        elif kind == "stop":
            await b.op(cmd(4, data, nk))
        elif kind == "ign":
            await b.op(cmd(rng.choice((2, 3, 4)), data, nk))
        elif kind == "junk":
            await b.op(cmd(rng.choice((0, 5, 6, 7)), data, nk))
        else:
            st = (rng.randint(1, 8), rng.randint(2 * Q + 1, 8 * Q)) if rng.random() < 0.25 else None
            if kind == "write":
                await b.op(cmd(2, data, nk), script=("w", rng.randrange(2)), stretch=st)
            else:
                await b.op(cmd(3, 0, nk), script=("r", data), stretch=st)
    if b.m.owned:
        await b.STOP()
    b.final()
