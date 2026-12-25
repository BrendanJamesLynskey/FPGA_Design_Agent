"""cocotb bench for t2_i2c_scanner_top: RTL against the reference model (model.py).

Bus convention of the bench (same as the model's): the bench is the "external" side of the open-drain bus.
Every clock (falling edge) it reads the resolved bus level, runs a Python I2C slave on it and writes the
external level back (0 = slave pulls low, 1 = nobody pulls; the board pull-up gives the high level).
Registers are read and written through the test shell (UART), window base 0x80.
"""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402  (the blind reference model)

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import FallingEdge, RisingEdge, Timer  # noqa: E402

try:
    from cocotb.handle import Release
except ImportError:  # pragma: no cover
    Release = None

Q = int(os.environ.get("T2_QUARTER", "6"))
CLKS = int(os.environ.get("T2_CLKS_PER_BIT", "8"))
PROBE = 42 * Q          # clocks from one START to the next (idle quarter, START, 9 bits, STOP)
FIRST, LAST = 0x08, 0x77
ALL = list(range(FIRST, LAST + 1))


# --------------------------------------------------------------------------------------------- helpers
def lvl(handle):
    """Resolved level of a 1-bit pin: 0 if any 0, else 1 (Z reads as the pulled-up 1)."""
    s = str(handle.value).lower()
    return 0 if "0" in s else 1


def addr_of(txn):
    b = txn["bits"]
    if len(b) < 7:
        return None
    a = 0
    for x in b[:7]:
        a = (a << 1) | x
    return a


class Monitor:
    """Decodes START / bit / STOP from the bus samples, flags protocol violations."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.txns = []
        self.cur = None
        self.prev = None
        self.viol = []
        self.n = 0

    def sample(self, scl, sda):
        n = self.n
        self.n += 1
        p = self.prev
        self.prev = (scl, sda)
        if p is None:
            return
        pscl, psda = p
        if scl and pscl:
            if psda and not sda:
                if self.cur is not None:
                    self.viol.append((n, "START inside a transaction"))
                self.cur = {"start": n, "rises": [], "bits": [], "stop": None}
                self.txns.append(self.cur)
            elif sda and not psda:
                if self.cur is None:
                    self.viol.append((n, "STOP without START"))
                else:
                    if len(self.cur["bits"]) != 9:
                        self.viol.append((n, "STOP after %d clocks" % len(self.cur["bits"])))
                    self.cur["stop"] = n
                    self.cur = None
        elif scl and not pscl:
            if sda != psda:
                self.viol.append((n, "SDA changed together with the SCL rising edge"))
            if self.cur is None:
                self.viol.append((n, "SCL pulse outside a transaction"))
            else:
                self.cur["rises"].append(n)
                self.cur["bits"].append(sda)


class Slave:
    """Python I2C slave: ACKs the addresses of `responders`, optionally stretches SCL.

    stretch: {(txn_index, fall_index): extra_clocks}. fall_index 1 is the SCL fall after START, 2..10 the
    falls after each of the nine clocks. SCL is held low until 2*Q + extra clocks after the fall, i.e. the
    scanner has released SCL for `extra` clocks and must wait.
    stuck_sda: SDA held low for ever (no slave protocol).
    """

    def __init__(self, responders=(), stretch=None, stuck_sda=False):
        self.R = set(responders)
        self.stretch = dict(stretch or {})
        self.stuck = stuck_sda
        self.prev = None
        self.in_txn = False
        self.bits = []
        self.nfall = 0
        self.txn = -1
        self.ext_scl = 1
        self.ext_sda = 0 if stuck_sda else 1
        self.hold = 0
        self.age = 0
        self.win = 0
        self.hold_sda = set()
        self.hold_scl = set()
        self.holds = []

    def tick(self, scl, sda):
        p = self.prev
        self.prev = (scl, sda)
        if self.stuck:
            return 1, 0
        if self.hold > 0:
            self.age += 1
            if self.age >= self.win:
                self.hold_sda.add(sda)
                self.hold_scl.add(scl)
            self.hold -= 1
            if self.hold == 0:
                self.holds.append((set(self.hold_sda), set(self.hold_scl)))
                self.ext_scl = 1
            return self.ext_scl, self.ext_sda
        if p is not None:
            pscl, psda = p
            if scl and pscl and psda and not sda:
                self.in_txn = True
                self.txn += 1
                self.bits = []
                self.nfall = 0
                self.ext_sda = 1
            elif scl and pscl and not psda and sda:
                self.in_txn = False
                self.ext_sda = 1
            elif scl and not pscl:
                if self.in_txn:
                    self.bits.append(sda)
            elif pscl and not scl:
                if self.in_txn:
                    self.nfall += 1
                    n = len(self.bits)
                    if n == 8:
                        a = 0
                        for x in self.bits[:7]:
                            a = (a << 1) | x
                        if self.bits[7] == 0 and a in self.R:
                            self.ext_sda = 0
                    elif n >= 9:
                        self.ext_sda = 1
                    extra = self.stretch.get((self.txn, self.nfall))
                    if extra:
                        self.hold = 2 * Q + extra
                        self.age = 0
                        self.win = 2 * Q + 3
                        self.hold_sda = set()
                        self.hold_scl = set()
                        self.ext_scl = 0
        return self.ext_scl, self.ext_sda


def run_model(R, stuck=False):
    """Run the reference model through a whole scan against the same kind of slave."""
    m = model.Model(QUARTER=Q)
    m.reset()
    sl = Slave(R, stuck_sda=stuck)
    mon = Monitor()
    ext = (1, 0 if stuck else 1)
    m.step({"CPU_RESETN": 1, "TMP_SCL": 1, "TMP_SDA": 1})
    m.write_reg(0, 1)
    for _ in range(112 * 60 * Q + 2000):
        out = m.step({"TMP_SCL": ext[0], "TMP_SDA": ext[1]})
        if not stuck:
            mon.sample(out["TMP_SCL"], out["TMP_SDA"])
        ext = sl.tick(out["TMP_SCL"], out["TMP_SDA"])
        if m.read_reg(1) & 2:
            break
    assert m.read_reg(1) == 2, "model did not finish the scan"
    return m, mon


def check_txns(mon, R, label, timing=True):
    """Every probe in order, address byte with R/W 0, ACK matches the slave, one clock edge count, no extras."""
    assert not mon.viol, "%s: bus violations %s" % (label, mon.viol[:5])
    txns = mon.txns
    got = [addr_of(t) for t in txns]
    if got != ALL:
        bad = next((i for i, (g, e) in enumerate(zip(got, ALL)) if g != e), min(len(got), len(ALL)))
        raise AssertionError("%s: probed addresses differ from 0x08..0x77 (%d probes, first difference at index %d: %s)"
                             % (label, len(got), bad, [hex(x) if x is not None else None for x in got[bad:bad + 3]]))
    for a, t in zip(ALL, txns):
        assert t["stop"] is not None, "%s: probe 0x%02X has no STOP" % (label, a)
        assert len(t["bits"]) == 9 and len(t["rises"]) == 9, "%s: probe 0x%02X has %d clocks" % (label, a, len(t["bits"]))
        assert t["bits"][7] == 0, "%s: probe 0x%02X R/W bit is 1" % (label, a)
        want = 0 if a in R else 1
        assert t["bits"][8] == want, "%s: probe 0x%02X ACK bit %d, expected %d" % (label, a, t["bits"][8], want)
        if timing:
            d = [y - x for x, y in zip(t["rises"], t["rises"][1:])]
            assert all(x == 4 * Q for x in d), "%s: probe 0x%02X SCL period %s, expected %d" % (label, a, d, 4 * Q)
    if timing:
        sp = [y["start"] - x["start"] for x, y in zip(txns, txns[1:])]
        assert all(x == PROBE for x in sp), "%s: START spacing %s expected %d" % (label, sorted(set(sp)), PROBE)


def compare_traces(d, m, label):
    assert len(d.txns) == len(m.txns), "%s: %d probes against %d in the model" % (label, len(d.txns), len(m.txns))
    d0, m0 = d.txns[0]["start"], m.txns[0]["start"]
    for i, (a, c) in enumerate(zip(d.txns, m.txns)):
        assert a["bits"] == c["bits"], "%s: probe %d bits %s vs model %s" % (label, i, a["bits"], c["bits"])
        assert a["start"] - d0 == c["start"] - m0, "%s: probe %d start offset %d vs model %d" % (
            label, i, a["start"] - d0, c["start"] - m0)
        ra = [r - a["start"] for r in a["rises"]]
        rc = [r - c["start"] for r in c["rises"]]
        assert ra == rc, "%s: probe %d clock edges %s vs model %s" % (label, i, ra, rc)
        assert a["stop"] - a["start"] == c["stop"] - c["start"], "%s: probe %d STOP offset differs" % (label, i)


# --------------------------------------------------------------------------------------------- bench
class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.clk = dut.CLK100MHZ
        self.cycle = 0
        self.mon = Monitor()
        self.mon_on = True
        self.slave = Slave()
        self.ext_prev = (0, 0)
        self.tx_q = []
        self.tx_last = None
        self.rx_state = 0
        self.rx_cnt = 0
        self.rx_byte = 0
        self.rx_bytes = []
        self.scl = 1
        self.sda = 1
        self.low_ticks = 0
        self.stuck_age = 0
        self.stuck_viol = 0

    @classmethod
    async def create(cls, dut):
        b = cls(dut)
        dut.CPU_RESETN.value = 0
        dut.UART_TXD_IN.value = 1
        try:
            clk = Clock(dut.CLK100MHZ, 10, unit="ns")
        except TypeError:
            clk = Clock(dut.CLK100MHZ, 10, units="ns")
        cocotb.start_soon(clk.start())
        b.drive_ext(1, 1)
        await b.reset()
        return b

    @staticmethod
    def verilator():
        return "verilator" in str(getattr(cocotb, "SIM_NAME", "")).lower()

    def drive_ext(self, scl, sda):
        for sig, v, pv in ((self.dut.TMP_SCL, scl, self.ext_prev[0]), (self.dut.TMP_SDA, sda, self.ext_prev[1])):
            if self.verilator():
                sig.value = v
            elif v == 0:
                if pv != 0:
                    sig.value = 0
            elif pv == 0 and Release is not None:
                sig.value = Release()
        self.ext_prev = (scl, sda)

    def led_now(self):
        try:
            return int(self.dut.LED.value)
        except Exception:
            return -1

    def new_slave(self, responders=(), stretch=None, stuck=False):
        self.slave = Slave(responders, stretch, stuck)
        self.mon.reset()
        self.stuck_age = 0
        self.stuck_viol = 0
        self.mon_on = not stuck

    async def tick(self):
        await FallingEdge(self.clk)
        self.cycle += 1
        scl, sda = lvl(self.dut.TMP_SCL), lvl(self.dut.TMP_SDA)
        self.scl, self.sda = scl, sda
        if not scl or not sda:
            self.low_ticks += 1
        if self.mon_on:
            self.mon.sample(scl, sda)
        if self.slave.stuck:
            self.stuck_age += 1
            if self.stuck_age > 4 and sda == 1:
                self.stuck_viol += 1
        es, ed = self.slave.tick(scl, sda)
        self.drive_ext(es, ed)
        self._uart()

    async def cycles(self, n):
        for _ in range(n):
            await self.tick()

    def _uart(self):
        bit = self.tx_q.pop(0) if self.tx_q else 1
        if bit != self.tx_last:
            self.dut.UART_TXD_IN.value = bit
            self.tx_last = bit
        try:
            v = int(self.dut.UART_RXD_OUT.value)
        except Exception:
            v = 1
        if self.rx_state == 0:
            if v == 0:
                self.rx_state = 1
                self.rx_cnt = 0
                self.rx_byte = 0
        else:
            self.rx_cnt += 1
            half = CLKS // 2
            if self.rx_cnt >= half and (self.rx_cnt - half) % CLKS == 0:
                j = (self.rx_cnt - half) // CLKS
                if 1 <= j <= 8:
                    self.rx_byte |= v << (j - 1)
                elif j >= 9:
                    self.rx_bytes.append(self.rx_byte)
                    self.rx_state = 0

    async def reset(self, n=6):
        self.dut.CPU_RESETN.value = 0
        await self.cycles(n)
        self.dut.CPU_RESETN.value = 1
        await self.cycles(10)
        self.mon.reset()
        self.low_ticks = 0

    # ---- shell access
    async def xact(self, cmd, addr, data=0):
        body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
        chk = 0
        for x in body:
            chk ^= x
        frame = bytes([0xA5]) + body + bytes([chk])
        bits = []
        for byte in frame:
            bits += [0] * CLKS
            for k in range(8):
                bits += [(byte >> k) & 1] * CLKS
            bits += [1] * CLKS
        self.rx_bytes = []
        self.tx_q = bits
        limit = len(bits) + 7 * 10 * CLKS + 40 * CLKS + 3000
        n = 0
        while len(self.rx_bytes) < 7:
            await self.tick()
            n += 1
            assert n < limit, "no response from the shell to %s" % frame.hex()
        r = self.rx_bytes[:7]
        assert r[0] == 0x5A, "bad response sync %s" % r
        c = 0
        for x in r[1:6]:
            c ^= x
        assert c == r[6], "bad response checksum %s" % r
        return r[1], int.from_bytes(bytes(r[2:6]), "little")

    async def rd(self, off):
        st, v = await self.xact(1, 0x80 + off)
        assert st == 0, "read of window offset 0x%02X answered status %d" % (off, st)
        return v

    async def wr(self, off, val):
        st, _ = await self.xact(2, 0x80 + off, val)
        assert st == 0, "write of window offset 0x%02X answered status %d" % (off, st)

    async def wait_scan(self, extra=0):
        limit = 112 * PROBE + extra + 8000
        n = 0
        while not (len(self.mon.txns) >= 112 and self.mon.txns[-1]["stop"] is not None):
            await self.tick()
            n += 1
            assert n < limit, "scan did not finish: %d probes seen" % len(self.mon.txns)

    async def wait_done(self, polls=8):
        for _ in range(polls):
            st = await self.rd(1)
            if st & 2:
                return st
        raise AssertionError("DONE never set")


async def check_regs(b, m, label=""):
    for off in range(1, 8):
        v = await b.rd(off)
        assert v == m.read_reg(off), "%s register %d read 0x%08X, model 0x%08X" % (label, off, v, m.read_reg(off))
    assert await b.rd(0) == 0, "%s CTRL does not read 0" % label
    assert b.led_now() == m.read_reg(2), "%s LED %d, COUNT %d" % (label, b.led_now(), m.read_reg(2))


async def full_scan(b, R, label, stretch=None, strict=True, start_value=1, extra=0):
    """Start a scan from the host, wait for the end, compare everything with the model."""
    m, mmon = run_model(R)
    b.new_slave(R, stretch)
    await b.wr(0, start_value)
    await b.wait_scan(extra)
    await b.cycles(3 * Q)
    st = await b.wait_done()
    assert st == 2, "%s STATUS 0x%X after the scan, expected DONE only" % (label, st)
    await check_regs(b, m, label)
    check_txns(b.mon, R, label, timing=strict and not stretch)
    if strict and not stretch:
        compare_traces(b.mon, mmon, label)
    return m


# --------------------------------------------------------------------------------------------- tests
# req: REQ-10, REQ-16, REQ-17, REQ-20, REQ-20b, REQ-20c, REQ-20d, REQ-21, REQ-22, REQ-22b, REQ-15, REQ-01
@cocotb.test()
async def test_reset_values_and_design_id(dut):
    b = await Bench.create(dut)
    want = {0: 0, 1: 0, 2: 0, 3: 255, 4: 0, 5: 0, 6: 0, 7: 0}
    for off, w in want.items():
        v = await b.rd(off)
        assert v == w, "reset value of register %d is 0x%X, expected 0x%X" % (off, v, w)
    st, did = await b.xact(1, 0x00)
    # REQ-10 names both the string SCAN and the hex 0x53434E41, which disagree (ASCII "SCAN" is 0x5343414E).
    # Reading asserted: the explicit hex value 0x53434E41.
    assert st == 0 and did == 0x53434E41, "DESIGN_ID 0x%08X, expected 0x53434E41" % did
    assert b.led_now() == 0
    assert b.low_ticks == 0, "a line was driven low while idle (%d clocks)" % b.low_ticks
    assert not b.mon.txns and not b.mon.viol


# req: REQ-01, REQ-02, REQ-03, REQ-05, REQ-06, REQ-06b, REQ-08, REQ-13, REQ-15, REQ-16, REQ-24, REQ-26
@cocotb.test()
async def test_scan_sequence_model(dut):
    b = await Bench.create(dut)
    R = {0x08, 0x09, 0x1F, 0x20, 0x3C, 0x48, 0x50, 0x76, 0x77}
    m = await full_scan(b, R, "scan")
    assert m.read_reg(3) == 0x08 and m.read_reg(2) == len(R)
    assert await b.rd(3) == 0x08 and await b.rd(2) == 9
    assert b.led_now() == 9


# req: REQ-02, REQ-04, REQ-04b, REQ-05, REQ-13, REQ-23, REQ-15
@cocotb.test()
async def test_probe_range_only(dut):
    b = await Bench.create(dut)
    # slave answers only addresses the scanner must never probe
    R = {0x00, 0x01, 0x04, 0x07, 0x78, 0x7B, 0x7E, 0x7F}
    await full_scan(b, R, "outside")
    assert await b.rd(3) == 0xFF, "LOWEST must read 0xFF when nobody answered"
    assert await b.rd(2) == 0 and b.led_now() == 0
    for off in range(4, 8):
        assert await b.rd(off) == 0


# req: REQ-14, REQ-24, REQ-26, REQ-15, REQ-13, REQ-16, REQ-23
@cocotb.test()
async def test_rescan_clears_and_ctrl_bits(dut):
    b = await Bench.create(dut)
    # writes with bit 0 clear never start a scan
    b.new_slave(())
    for v in (0, 2, 0xFFFFFFFE):
        await b.wr(0, v)
    assert await b.rd(1) == 0
    assert b.low_ticks == 0, "a scan started from a CTRL write with bit 0 clear"
    # scan 1: every address answers; bit 0 set among other bits starts it
    R1 = set(range(128))
    m1 = await full_scan(b, R1, "scan1", start_value=0xF1)
    assert m1.read_reg(2) == 112 and m1.read_reg(3) == 8
    assert await b.rd(2) == 112 and b.led_now() == 112
    assert [await b.rd(o) for o in (4, 5, 6, 7)] == [0xFFFFFF00, 0xFFFFFFFF, 0xFFFFFFFF, 0x00FFFFFF]
    # scan 2 with DONE set and a full map: the start clears map, COUNT, DONE, LOWEST before the first probe
    R2 = {0x77}
    m2, mmon2 = run_model(R2)
    b.new_slave(R2)
    await b.wr(0, 1)
    assert await b.rd(1) == 1, "STATUS after start must be BUSY only (DONE cleared)"
    assert b.led_now() == 0, "LED must read 0 from the scan start"
    assert await b.rd(2) == 0
    assert await b.rd(3) == 0xFF
    for off in range(4, 8):
        assert await b.rd(off) == 0, "map not cleared at scan start"
    await b.wait_scan()
    await b.cycles(3 * Q)
    assert await b.wait_done() == 2
    await check_regs(b, m2, "scan2")
    check_txns(b.mon, R2, "scan2")
    compare_traces(b.mon, mmon2, "scan2")
    assert await b.rd(3) == 0x77 and await b.rd(2) == 1 and b.led_now() == 1


# req: REQ-06, REQ-06b, REQ-04, REQ-04b, REQ-13
@cocotb.test()
async def test_stuck_sda_low(dut):
    b = await Bench.create(dut)
    m, _ = run_model(set(), stuck=True)
    b.new_slave((), stuck=True)
    await b.wr(0, 1)
    await b.cycles(112 * PROBE - 2500)
    await b.wait_done(10)
    for off in range(1, 8):
        assert await b.rd(off) == m.read_reg(off), "register %d with SDA stuck low" % off
    assert m.read_reg(2) == 112 and m.read_reg(3) == 8
    assert [m.read_reg(o) for o in (4, 5, 6, 7)] == [0xFFFFFF00, 0xFFFFFFFF, 0xFFFFFFFF, 0x00FFFFFF]
    assert b.led_now() == 112
    assert b.stuck_viol == 0, "SDA read high %d times while held low: the scanner drove it high" % b.stuck_viol


# req: REQ-07, REQ-03, REQ-05, REQ-13, REQ-06
@cocotb.test()
async def test_clock_stretch_positions(dut):
    b = await Bench.create(dut)
    extras = [1, 2, 3, 5, 8, 13, 21, 34, 55, 89]
    plan = {(t, t + 1): extras[t] for t in range(10)}
    plan[(10, 9)] = 40
    plan[(40, 10)] = 25
    plan[(111, 10)] = 60     # the last STOP
    plan[(111, 1)] = 17
    R = {0x08, 0x0A, 0x0B, 0x11, 0x40, 0x77}
    await full_scan(b, R, "stretch", stretch=plan, extra=sum(plan.values()) + 20 * 2 * Q * 4)
    sl = b.slave
    assert len(sl.holds) == len(plan), "%d holds seen, %d planned" % (len(sl.holds), len(plan))
    for sdas, scls in sl.holds:
        assert len(sdas) <= 1, "SDA changed while the scanner waited for SCL"
        assert scls <= {0}, "SCL read high while the slave held it low"


# req: REQ-07
@cocotb.test()
async def test_stretch_unbounded(dut):
    b = await Bench.create(dut)
    N = 66000
    R = {0x08, 0x09, 0x77}
    m, _ = run_model(R)
    b.new_slave(R, {(0, 5): N, (3, 2): 3000})
    await b.wr(0, 1)
    await b.cycles(2 * PROBE)          # well inside the first, stretched probe
    assert b.mon.txns and len(b.mon.txns) == 1, "scanner advanced while SCL was held low"
    st = await b.rd(1)
    assert st == 1, "STATUS 0x%X during a long stretch, expected BUSY only" % st
    await b.cycles(N // 2)
    assert len(b.mon.txns) == 1 and len(b.mon.txns[0]["bits"]) <= 4, "scanner advanced during the stretch"
    await b.wait_scan(N + 3000 + 2000)
    await b.cycles(3 * Q)
    assert await b.wait_done() == 2
    await check_regs(b, m, "unbounded")
    check_txns(b.mon, R, "unbounded", timing=False)
    for sdas, scls in b.slave.holds:
        assert len(sdas) <= 1 and scls <= {0}


# req: REQ-25, REQ-16, REQ-18, REQ-02, REQ-15
@cocotb.test()
async def test_busy_ignores_ctrl(dut):
    b = await Bench.create(dut)
    R = {0x08, 0x2A, 0x2B, 0x50}
    m, mmon = run_model(R)
    b.new_slave(R)
    await b.wr(0, 1)
    while len(b.mon.txns) < 20:
        await b.tick()
    assert await b.rd(1) == 1
    await b.wr(0, 1)                     # ignored while BUSY: no restart
    assert await b.rd(1) == 1
    await b.wr(0, 0xFFFFFFFF)
    await b.wr(0, 0)
    assert await b.rd(0) == 0
    for off in (2, 3, 4, 5, 6, 7, 1):    # writes to RO registers mid scan
        await b.wr(off, 0xFFFFFFFF)
    lo = b.led_now()
    c = await b.rd(2)
    hi = b.led_now()
    assert lo <= c <= hi, "COUNT %d not between LED %d and %d" % (c, lo, hi)
    assert len(b.mon.txns) < 100
    await b.wait_scan()
    await b.cycles(3 * Q)
    assert await b.wait_done() == 2
    await check_regs(b, m, "busy")
    check_txns(b.mon, R, "busy")
    compare_traces(b.mon, mmon, "busy")
    # RO and unmapped writes after the scan leave everything alone, DONE stays
    for off in range(1, 8):
        await b.wr(off, 0xFFFFFFFF)
    for off in (8, 0x20, 0x7F):
        await b.wr(off, 0x12345678)
    assert await b.rd(1) == 2
    await check_regs(b, m, "busy-post")
    assert await b.rd(0x20) == 0


# req: REQ-17, REQ-17b, REQ-18, REQ-16
@cocotb.test()
async def test_idle_register_access(dut):
    b = await Bench.create(dut)
    for off in (8, 9, 0x0F, 0x10, 0x3F, 0x40, 0x7E, 0x7F):
        assert await b.rd(off) == 0, "offset 0x%02X must read 0" % off
        await b.wr(off, 0xDEADBEEF)
        assert await b.rd(off) == 0, "write to unmapped offset 0x%02X was kept" % off
    for off in range(1, 8):
        await b.wr(off, 0xFFFFFFFF)
        await b.wr(off, 0)
    want = {0: 0, 1: 0, 2: 0, 3: 255, 4: 0, 5: 0, 6: 0, 7: 0}
    for off, w in want.items():
        assert await b.rd(off) == w, "RO register %d changed by a write" % off
    assert b.low_ticks == 0, "register writes started a scan or drove a line"
    assert b.led_now() == 0


# req: REQ-19, REQ-20, REQ-20b, REQ-20c, REQ-20d, REQ-21, REQ-22, REQ-22b, REQ-24
@cocotb.test()
async def test_reset_midscan(dut):
    b = await Bench.create(dut)
    R = set(range(0x08, 0x30))
    b.new_slave(R)
    await b.wr(0, 1)
    n = 0
    while len(b.mon.txns) < 6:
        await b.tick()
        n += 1
        assert n < 20000
    assert b.led_now() >= 1
    b.new_slave(())                       # nobody else pulls a line low from now on
    b.mon_on = False
    await b.tick()
    # asserted between clock edges: the effect is immediate, no clock needed
    await RisingEdge(b.clk)
    await Timer(2, "ns")
    dut.CPU_RESETN.value = 0
    await Timer(1, "ns")
    assert b.led_now() == 0, "LED not cleared at once by the asynchronous reset"
    for i in range(40):
        await b.tick()
        assert b.led_now() == 0
        if i >= 2:
            assert b.scl == 1 and b.sda == 1, "a line is driven low while reset is asserted"
    # released between clock edges, synchronised inside
    await RisingEdge(b.clk)
    await Timer(3, "ns")
    dut.CPU_RESETN.value = 1
    await b.cycles(10)
    b.mon.reset()
    b.mon_on = True
    b.low_ticks = 0
    want = {0: 0, 1: 0, 2: 0, 3: 255, 4: 0, 5: 0, 6: 0, 7: 0}
    for off, w in want.items():
        assert await b.rd(off) == w, "register %d after reset" % off
    assert b.led_now() == 0
    assert b.low_ticks == 0 and not b.mon.txns, "scan activity after reset"
    # a new scan starts from the first address
    b.new_slave(R)
    await b.wr(0, 1)
    assert await b.rd(1) == 1
    while len(b.mon.txns) < 3:
        await b.tick()
    assert [addr_of(t) for t in b.mon.txns[:3]] == [0x08, 0x09, 0x0A], "scan after reset does not start at 0x08"


# req: REQ-02, REQ-03, REQ-13, REQ-15, REQ-25, REQ-18, REQ-17, REQ-17b, REQ-07, REQ-08, REQ-14, REQ-24, REQ-23
@cocotb.test()
async def test_random_traffic(dut):
    rng = random.Random(getattr(cocotb, "RANDOM_SEED", 1))
    b = await Bench.create(dut)
    for scen in range(2):
        k = rng.choice([0, 1, 3, 8, 20, 40])
        R = set(rng.sample(range(128), k))
        stretch = {}
        if scen == 1:
            for _ in range(5):
                stretch[(rng.randrange(0, 112), rng.randrange(1, 11))] = rng.randrange(1, 300)
        label = "random%d" % scen
        m, mmon = run_model(R)
        b.new_slave(R, stretch)
        s0 = await b.rd(1)
        await b.wr(0, rng.choice([0, 2, 0xFFFFFFFE, 0x80000000]))
        assert await b.rd(1) == s0, "CTRL write with bit 0 clear changed STATUS"
        assert not b.mon.txns, "a scan started from a CTRL write with bit 0 clear"
        await b.wr(0, (rng.getrandbits(32) | 1))
        while len(b.mon.txns) < 100:
            await b.cycles(rng.randrange(20, 1500))
            if len(b.mon.txns) >= 100:
                break
            op = rng.choice(["rd", "wr", "ctrl", "cnt"])
            if op == "rd":
                off = rng.randrange(0, 0x80)
                v = await b.rd(off)
                if off == 0 or off >= 8:
                    assert v == 0, "offset 0x%02X read 0x%X" % (off, v)
                elif off == 1:
                    assert v == 1, "STATUS 0x%X mid scan" % v
                elif off == 3:
                    assert v == 0xFF or v >= FIRST
            elif op == "wr":
                await b.wr(rng.randrange(1, 0x80), rng.getrandbits(32))
            elif op == "ctrl":
                await b.wr(0, rng.getrandbits(32))
            else:
                lo = b.led_now()
                c = await b.rd(2)
                hi = b.led_now()
                assert lo <= c <= hi, "COUNT %d outside LED %d..%d" % (c, lo, hi)
        await b.wait_scan(sum(stretch.values()) + 4 * 1000)
        await b.cycles(3 * Q)
        assert await b.wait_done() == 2
        await check_regs(b, m, label)
        check_txns(b.mon, R, label, timing=(scen == 0))
        if scen == 0:
            compare_traces(b.mon, mmon, label)
        else:
            for sdas, scls in b.slave.holds:
                assert len(sdas) <= 1 and scls <= {0}
        for _ in range(3):
            await b.wr(rng.randrange(1, 0x80), rng.getrandbits(32))
        await check_regs(b, m, label + "-post")


# req: REQ-11, REQ-12, REQ-09, REQ-01
@cocotb.test()
async def test_top_interface(dut):
    for name in ("TMP_SCL", "TMP_SDA", "LED", "UART_TXD_IN", "UART_RXD_OUT", "CLK100MHZ", "CPU_RESETN"):
        assert hasattr(dut, name), "top has no port %s" % name
    assert len(dut.LED) == 16
    for pname, want in (("QUARTER", Q), ("CLKS_PER_BIT", CLKS)):
        if hasattr(dut, pname):
            try:
                got = int(getattr(dut, pname).value)
            except Exception:
                continue
            assert got == want, "parameter %s is %d, bench set %d" % (pname, got, want)
    b = await Bench.create(dut)
    await b.cycles(20)
