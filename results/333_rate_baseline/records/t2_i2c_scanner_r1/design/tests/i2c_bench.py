"""cocotb bench for the I2C scanner: RTL vs model.py, with a bus-level monitor and a Python I2C slave.

The DUT sits in tests/tb_i2c_top.sv (pull-ups plus two open-drain slave pull-down inputs). The bench host talks
to the design through the test shell over UART (window base 0x80), exactly like the board bring-up.

Readings named (no gap-report note in this request, so they are fixed here):
 * "each SCL period is 4*QUARTER clocks": the physical period of consecutive data clocks is asserted in
   [4Q, 4Q+SLACK]; the slack covers the two-flip-flop synchroniser latency of the clock-stretch wait.
 * "busy is set within 4 clocks of the start command": the shell cannot expose the pulse itself, so the bench
   reads STATUS right after the write response (long after 4 clocks) and requires BUSY=1, DONE=0.
"""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import model  # noqa: E402,F401
from model import Model  # noqa: E402
import i2c_params as IP  # noqa: E402

Q = IP.QUARTER
TO = IP.TIMEOUT_CYCLES
CPB = IP.CLKS_PER_BIT
SLACK = 10
FIRST, LAST = 0x08, 0x77


# --------------------------------------------------------------------------------------- helpers
def bit(sig):
    s = str(sig.value).lower()
    if s == "1":
        return 1
    if s == "0":
        return 0
    return None


def vec(sig):
    s = str(sig.value).lower()
    if s and set(s) <= {"0", "1"}:
        return int(s, 2)
    return None


def expected(acks):
    inr = sorted(a for a in acks if FIRST <= a <= LAST)
    return dict(map=sum(1 << a for a in inr), count=len(inr), lowest=inr[0] if inr else 0xFF)


class Slave:
    """Open-drain I2C slave set: acks the addresses in `acks` (write), optionally stretches SCL.

    stretch = {addr: (fall_index, cycles)}; fall_index counts SCL falls after the START fall
    (0 = just after START, k = after data bit k, 8 = after the 8th bit, 9 = after the ACK clock).
    The address of a probe is taken as FIRST + (number of STARTs seen since reset_scan) - 1.
    """

    def __init__(self, acks=(), stretch=None, first=FIRST):
        self.acks = set(acks)
        self.stretch = dict(stretch or {})
        self.first = first
        self.reset_scan()

    def reset_scan(self):
        self.nstart = 0
        self.in_xfer = False
        self.rises = 0
        self.falls = -1
        self.byte = 0
        self.pscl = 1
        self.psda = 1
        self.scl_low = 0
        self.sda_low = 0
        self.hold = 0

    def tick(self, scl, sda):
        hi = scl
        if hi and self.psda and not sda:  # START
            self.in_xfer = True
            self.nstart += 1
            self.rises = 0
            self.falls = -1
            self.byte = 0
            self.sda_low = 0
        elif hi and (not self.psda) and sda:  # STOP
            self.in_xfer = False
            self.sda_low = 0
        elif self.in_xfer:
            if scl and not self.pscl:
                self.rises += 1
                if self.rises <= 8:
                    self.byte = ((self.byte << 1) | sda) & 0xFF
            elif self.pscl and not scl:
                self.falls += 1
                addr = self.first + self.nstart - 1
                if self.falls == 8:
                    if (self.byte & 1) == 0 and (self.byte >> 1) in self.acks:
                        self.sda_low = 1
                elif self.falls == 9:
                    self.sda_low = 0
                st = self.stretch.get(addr)
                if st and st[0] == self.falls:
                    self.hold = st[1]
        if self.hold > 0:
            self.scl_low = 1
            self.hold -= 1
        else:
            self.scl_low = 0
        self.pscl, self.psda = scl, sda
        return self.scl_low, self.sda_low


class Probe:
    def __init__(self, cyc):
        self.start = cyc
        self.bits = []
        self.rises = []
        self.falls = []
        self.fell0 = False
        self.stop = None
        self.stop_rise = None
        self.restarted = False
        self.extra = 0

    @property
    def complete(self):
        return len(self.bits) == 9 and self.stop is not None and not self.restarted and self.extra == 0

    @property
    def addr(self):
        return sum(b << (6 - i) for i, b in enumerate(self.bits[:7])) if len(self.bits) >= 7 else None

    @property
    def rw(self):
        return self.bits[7] if len(self.bits) >= 8 else None

    @property
    def ack(self):
        return (self.bits[8] == 0) if len(self.bits) >= 9 else None


class Monitor:
    """Decodes START / bits / STOP from the resolved bus levels, one sample per clock."""

    def __init__(self):
        self.probes = []
        self.cur = None
        self.pscl = 1
        self.psda = 1
        self.viol = []

    def sample(self, cyc, scl, sda):
        if scl and self.psda and not sda:  # START (SDA falls while SCL high)
            if self.cur is not None:
                self.cur.restarted = True
                self.probes.append(self.cur)
            self.cur = Probe(cyc)
        elif scl and (not self.psda) and sda:  # STOP
            if self.cur is None:
                self.viol.append(f"STOP without START at cycle {cyc}")
            else:
                self.cur.stop = cyc
                self.probes.append(self.cur)
                self.cur = None
        else:
            c = self.cur
            if c is not None:
                if scl and not self.pscl:
                    if len(c.bits) >= 9:
                        c.stop_rise = cyc
                    else:
                        c.rises.append(cyc)
                elif self.pscl and not scl:
                    if not c.fell0:
                        c.fell0 = True
                    elif len(c.bits) >= 9:
                        c.extra += 1  # a clock after the ninth: a byte after the address byte
                    elif len(c.rises) > len(c.bits):
                        c.bits.append(self.psda)
                        c.falls.append(cyc)
        self.pscl, self.psda = scl, sda


def summary(mon):
    out = []
    for p in mon.probes:
        out.append((p.addr if p.complete else None, p.ack if p.complete else None, p.complete))
    return out


def run_model(acks, stretch=None, max_cycles=None):
    """Drive model.py against the same slave and monitor; returns results and the probe summary."""
    m = Model(**IP.PARAMS)
    sl = Slave(acks, stretch)
    mon = Monitor()
    scl = sda = 1
    for _ in range(20):
        m.step({"TMP_SCL": 1, "TMP_SDA": 1, "UART_TXD_IN": 1, "CPU_RESETN": 1})
    m.write_reg(0, 1)
    extra = sum(c for _, c in (stretch or {}).values())
    limit = max_cycles or (112 * 50 * Q + extra + 4000)
    for cyc in range(limit):
        out = m.step({"TMP_SCL": scl, "TMP_SDA": sda})
        scl = out["TMP_SCL"] & (0 if sl.scl_low else 1)
        sda = out["TMP_SDA"] & (0 if sl.sda_low else 1)
        mon.sample(cyc, scl, sda)
        sl.tick(scl, sda)
        if m.read_reg(1) & 2:
            break
    assert m.read_reg(1) == 2, "model did not finish"
    mp = sum(m.read_reg(4 + i) << (32 * i) for i in range(4))
    return dict(map=mp, count=m.read_reg(2), lowest=m.read_reg(3), led=m.step({})["LED"]), summary(mon)


# --------------------------------------------------------------------------------------- environment
class Env:
    def __init__(self, dut, slave):
        self.dut = dut
        self.clk = dut.CLK100MHZ
        self.slave = slave
        self.mon = Monitor()
        self.cyc = 0
        self.errors = []
        self.led_log = []
        self.last_led = None
        self.armed = False

    @classmethod
    async def create(cls, dut, slave=None):
        env = cls(dut, slave or Slave())
        dut.CPU_RESETN.value = 0
        dut.UART_TXD_IN.value = 1
        dut.slv_scl_low.value = 0
        dut.slv_sda_low.value = 0
        cocotb.start_soon(Clock(dut.CLK100MHZ, 10, "ns").start())
        cocotb.start_soon(env._bus())
        await ClockCycles(dut.CLK100MHZ, 12)
        dut.CPU_RESETN.value = 1
        await ClockCycles(dut.CLK100MHZ, 12)
        env.rearm()
        return env

    def rearm(self):
        self.armed = False
        scl, sda = bit(self.dut.scl_bus), bit(self.dut.sda_bus)
        self.mon = Monitor()
        self.mon.pscl, self.mon.psda = (1 if scl is None else scl), (1 if sda is None else sda)
        self.slave.reset_scan()
        self.slave.pscl, self.slave.psda = self.mon.pscl, self.mon.psda
        self.armed = True

    async def do_reset(self, n=6):
        self.armed = False
        self.dut.CPU_RESETN.value = 0
        self.slave.reset_scan()
        self.dut.slv_scl_low.value = 0
        self.dut.slv_sda_low.value = 0
        await ClockCycles(self.clk, n)
        self.dut.CPU_RESETN.value = 1
        await ClockCycles(self.clk, 12)
        self.rearm()

    async def _bus(self):
        dut = self.dut
        while True:
            await RisingEdge(dut.CLK100MHZ)
            self.cyc += 1
            if not self.armed:
                continue
            scl, sda = bit(dut.scl_bus), bit(dut.sda_bus)
            if scl is None or sda is None:
                if len(self.errors) < 10:
                    self.errors.append(f"bus X/Z at cycle {self.cyc}: scl={dut.scl_bus.value} sda={dut.sda_bus.value}")
                scl = self.mon.pscl if scl is None else scl
                sda = self.mon.psda if sda is None else sda
            led = vec(dut.LED)
            if led is None:
                if len(self.errors) < 10:
                    self.errors.append(f"LED unknown at cycle {self.cyc}")
                led = self.last_led or 0
            if led != self.last_led:
                self.led_log.append((self.cyc, led))
                self.last_led = led
            self.mon.sample(self.cyc, scl, sda)
            s_scl, s_sda = self.slave.tick(scl, sda)
            dut.slv_scl_low.value = s_scl
            dut.slv_sda_low.value = s_sda

    async def cycles(self, n):
        await ClockCycles(self.clk, n)

    def check(self):
        assert not self.errors, self.errors
        assert not self.mon.viol, self.mon.viol

    def led_between(self, t1, t2):
        vals, cur = set(), None
        for c, v in self.led_log:
            if c <= t1:
                cur = v
            elif c <= t2:
                vals.add(v)
        if cur is not None:
            vals.add(cur)
        return vals

    # ---- UART host (shell protocol 1.1)
    async def tx_byte(self, b):
        for v in [0] + [(b >> i) & 1 for i in range(8)] + [1]:
            self.dut.UART_TXD_IN.value = v
            await ClockCycles(self.clk, CPB)

    async def rx_byte(self, timeout=6000):
        n = 0
        while bit(self.dut.UART_RXD_OUT) != 0:
            await RisingEdge(self.clk)
            n += 1
            assert n < timeout, "no UART response"
        await ClockCycles(self.clk, CPB + CPB // 2)
        val = 0
        for i in range(8):
            b = bit(self.dut.UART_RXD_OUT)
            assert b is not None, "UART_RXD_OUT unknown"
            val |= b << i
            await ClockCycles(self.clk, CPB)
        assert bit(self.dut.UART_RXD_OUT) == 1, "UART stop bit low"
        return val

    async def xact(self, cmd, addr, data=0):
        body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
        chk = 0
        for b in body:
            chk ^= b
        for b in bytes([0xA5]) + body + bytes([chk]):
            await self.tx_byte(b)
        t1 = self.cyc
        resp = [await self.rx_byte() for _ in range(7)]
        t2 = self.cyc
        assert resp[0] == 0x5A, resp
        x = 0
        for b in resp[1:6]:
            x ^= b
        assert x == resp[6], f"response checksum {resp}"
        return resp[1], int.from_bytes(bytes(resp[2:6]), "little"), t1, t2

    async def shell_read(self, addr):
        st, val, _, _ = await self.xact(1, addr)
        assert st == 0, f"shell read 0x{addr:02X} status {st}"
        return val

    async def rd_t(self, off):
        st, val, t1, t2 = await self.xact(1, 0x80 + off)
        assert st == 0, f"read window {off} status {st}"
        return val, t1, t2

    async def rd(self, off):
        return (await self.rd_t(off))[0]

    async def wr(self, off, val):
        st, v, _, _ = await self.xact(2, 0x80 + off, val)
        assert st == 0, f"write window {off} status {st}"

    async def results(self):
        mp = 0
        for i in range(4):
            mp |= (await self.rd(4 + i)) << (32 * i)
        return dict(map=mp, count=await self.rd(2), lowest=await self.rd(3))


async def wait_done(env, budget):
    t_begin = env.cyc
    polls, counts = [], []
    while True:
        v, t1, t2 = await env.rd_t(1)
        polls.append((t1, t2, v))
        assert v in (1, 2), f"STATUS 0x{v:X}: busy/done must be exactly one of them during/after a scan"
        if v == 2:
            return polls
        c, t1, t2 = await env.rd_t(2)
        assert c in env.led_between(t1 - CPB, t2), f"COUNT {c} but LED saw {env.led_between(t1 - CPB, t2)}"
        assert not counts or c >= counts[-1], "COUNT decreased during a scan"
        counts.append(c)
        assert env.cyc - t_begin < budget, "scan did not finish"


def check_probes(env, acks, aborted=()):
    mon = env.mon
    assert mon.cur is None, "a probe is still open after the scan"
    pr = mon.probes
    assert len(pr) == 112, f"{len(pr)} probes, expected 112"
    for i, p in enumerate(pr):
        a = FIRST + i
        if a in aborted:
            assert not p.complete and len(p.bits) < 9, f"probe 0x{a:02X} should be aborted"
            continue
        assert p.complete, f"probe 0x{a:02X} incomplete: bits={p.bits} extra={p.extra} restarted={p.restarted}"
        assert p.addr == a, f"probe {i}: address 0x{p.addr:02X}, expected 0x{a:02X}"
        assert p.rw == 0, f"probe 0x{a:02X} R/W bit {p.rw}"
        assert p.ack == (a in acks), f"probe 0x{a:02X} ack seen on the line {p.ack}"
        assert p.stop_rise is not None
    seen = {p.addr for p in pr if p.complete}
    assert not (seen & (set(range(0, 8)) | set(range(0x78, 0x80))))


def check_timing(env, skip=()):
    pr = env.mon.probes
    nom_high = {}
    for i, p in enumerate(pr):
        a = FIRST + i
        if a in skip or not p.complete:
            continue
        for k in range(1, 9):
            per = p.rises[k] - p.rises[k - 1]
            assert 4 * Q <= per <= 4 * Q + SLACK, f"0x{a:02X}: SCL period {per}, want 4*{Q}"
        span = p.stop - p.start
        assert 36 * Q <= span <= 46 * Q + 16, f"0x{a:02X}: START-to-STOP {span}"
        for k in range(9):
            h = p.falls[k] - p.rises[k]
            nom_high[k] = min(nom_high.get(k, 10**9), h)
        nom_high["stop"] = min(nom_high.get("stop", 10**9), p.stop - p.stop_rise)
    return nom_high


async def one_scan(env, acks, stretch=None, start_value=1, budget=None, dup_after=None):
    """start, poll to done, read results; checks the flags against the monitor's view of the bus."""
    env.slave.reset_scan()
    env.mon = Monitor()
    env.mon.pscl, env.mon.psda = env.slave.pscl, env.slave.psda
    t_start = env.cyc
    await env.wr(0, start_value)
    first = await env.rd(1)
    assert first == 1, f"STATUS right after start = 0x{first:X}: expected BUSY=1, DONE=0"
    if dup_after is not None:
        while len(env.mon.probes) < dup_after:
            await env.cycles(50)
        await env.wr(0, 1)  # start while busy: ignored
    extra = sum(c for _, c in (stretch or {}).values())
    polls = await wait_done(env, budget or (112 * 50 * Q + extra + 30000))
    assert env.mon.probes, "no probes seen"
    last_stop = env.mon.probes[-1].stop
    assert last_stop is not None
    for t1, t2, v in polls:
        if t2 < last_stop:
            assert v == 1, "DONE seen before the probe of 0x77 ended"
        if t1 > last_stop + 12:
            assert v == 2, "BUSY still set after the probe of 0x77 ended"
    res = await env.results()
    return res, t_start


# --------------------------------------------------------------------------------------- tests
# req: REQ-17, REQ-17B, REQ-20, REQ-20C, REQ-21, REQ-21B, REQ-22, REQ-22B, REQ-23, REQ-23B, REQ-24, REQ-07, REQ-20B
@cocotb.test()
async def test_smoke_reset_regs(dut):
    env = await Env.create(dut, Slave(acks=[0x03, 0x10, 0x7A]))
    assert bit(dut.scl_bus) == 1 and bit(dut.sda_bus) == 1, "bus must idle high after reset"
    assert await env.shell_read(0x00) == 0x5343414E, "DESIGN_ID"
    assert await env.shell_read(0x01) == 0x00010001, "SHELL_VERSION"
    assert await env.shell_read(0x02) == IP.BUILD_STAMP, "BUILD_STAMP"
    for pat in (0x12345678, 0xFFFFFFFF):
        st, _, _, _ = await env.xact(2, 0x03, pat)
        assert st == 0
        assert await env.shell_read(0x03) == pat, "SCRATCH loopback through the shell"
    m = Model(**IP.PARAMS)
    # writes to read-only registers are ignored
    for off in range(1, 8):
        await env.wr(off, 0xFFFFFFFF)
    for off in (0, 1, 2, 3, 4, 5, 6, 7):
        v = await env.rd(off)
        assert v == m.read_reg(off), f"reset value of window register {off}: 0x{v:X} vs model 0x{m.read_reg(off):X}"
    for off in (8, 0x10, 0x7F):
        assert await env.rd(off) == 0, f"unmapped window offset {off:#x} must read 0"
    await env.wr(0x09, 0x1234)  # unmapped write ignored
    assert await env.rd(0x09) == 0
    # CTRL writes without bit 0 never start a scan
    for v in (0, 2, 0xFFFFFFFE):
        await env.wr(0, v)
    await env.cycles(600)
    assert await env.rd(1) == 0
    assert env.mon.probes == [] and env.mon.cur is None, "scan started without CTRL bit 0"
    assert vec(dut.LED) == 0
    assert bit(dut.scl_bus) == 1 and bit(dut.sda_bus) == 1
    env.check()


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-04B, REQ-05, REQ-05B, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-10B, REQ-12, REQ-12B, REQ-13, REQ-13B, REQ-15, REQ-20B, REQ-21B, REQ-22B, REQ-23B
@cocotb.test()
async def test_scan_results_vs_model(dut):
    # slaves also answer 0x03 and 0x7A, which must never be probed
    acks = {0x08, 0x13, 0x2A, 0x3F, 0x48, 0x77, 0x03, 0x7A}
    env = await Env.create(dut, Slave(acks))
    res, t0 = await one_scan(env, acks)
    exp = expected(acks)
    assert res == exp, f"RTL {res} vs expected {exp}"
    check_probes(env, acks)
    check_timing(env)
    mres, msum = run_model(acks)
    assert (mres["map"], mres["count"], mres["lowest"]) == (res["map"], res["count"], res["lowest"])
    assert msum == summary(env.mon), "probe sequence differs from the model"
    assert await env.rd(1) == 2
    assert vec(dut.LED) == res["count"] == mres["led"], "LED shows COUNT"
    steps = [v for _, v in env.led_log]
    assert steps == list(range(7)), f"LED steps {steps}"
    total = env.mon.probes[-1].stop - env.mon.probes[0].start
    assert 112 * 36 * Q < total < 112 * 48 * Q, f"scan duration {total}"
    env.check()


# req: REQ-10, REQ-10B, REQ-11, REQ-07, REQ-08, REQ-09, REQ-20B, REQ-24
@cocotb.test()
async def test_start_ignored_when_busy_and_restart(dut):
    acks_a = {0x08, 0x09, 0x30, 0x62}
    env = await Env.create(dut, Slave(acks_a))
    res, _ = await one_scan(env, acks_a, dup_after=20)
    assert res == expected(acks_a)
    check_probes(env, acks_a)  # exactly 112 ascending probes: the second start did not restart the scan
    mres, msum = run_model(acks_a)
    assert mres["map"] == res["map"] and msum == summary(env.mon)
    # second scan from the DONE state with different slaves: map, count, lowest cleared before the first probe
    acks_b = {0x58, 0x59, 0x77}
    env.slave.acks = set(acks_b)
    env.slave.reset_scan()
    env.mon = Monitor()
    env.mon.pscl, env.mon.psda = env.slave.pscl, env.slave.psda
    await env.wr(0, 1)
    st = await env.rd(1)
    assert st == 1, f"after a new start STATUS must be BUSY only (DONE cleared), got 0x{st:X}"
    assert await env.rd(2) == 0, "COUNT not cleared by start"
    assert await env.rd(3) == 255, "LOWEST not cleared by start"
    assert await env.rd(4) == 0 and await env.rd(5) == 0, "MAP not cleared by start"
    assert env.last_led == 0, "LED not cleared with COUNT"
    await wait_done(env, 112 * 50 * Q + 30000)
    res_b = await env.results()
    assert res_b == expected(acks_b)
    check_probes(env, acks_b)
    mres, msum = run_model(acks_b)
    assert mres["map"] == res_b["map"] and mres["lowest"] == res_b["lowest"] and msum == summary(env.mon)
    assert vec(dut.LED) == 3
    env.check()


# req: REQ-24, REQ-04B, REQ-08, REQ-09, REQ-12, REQ-10B
@cocotb.test()
async def test_empty_scan_lowest_ff(dut):
    env = await Env.create(dut, Slave(acks=[0x00, 0x05, 0x78, 0x7F]))
    env.slave.acks = set()
    res, _ = await one_scan(env, set())
    assert res == dict(map=0, count=0, lowest=0xFF), res
    check_probes(env, set())
    assert vec(dut.LED) == 0 and await env.rd(1) == 2
    assert all(p.ack is False for p in env.mon.probes)
    env.check()


# req: REQ-14, REQ-13, REQ-13B, REQ-15, REQ-03
@cocotb.test()
async def test_stretch_and_timeout(dut):
    acks = {0x20, 0x30, 0x40, 0x41, 0x50, 0x60}
    stretch = {
        0x20: (3, TO - 100),   # long but shorter than the timeout: completes, ACK recorded
        0x30: (8, 60),         # stretch while the slave also holds ACK
        0x40: (3, TO + 60),    # longer than TIMEOUT_CYCLES: probe aborted, no ACK recorded
        0x25: (5, TO + 60),    # aborted too
        0x50: (0, 80),         # stretch right after START
        0x60: (9, 50),         # stretch after the ACK clock, before STOP
    }
    aborted = {0x40, 0x25}
    eff = acks - aborted
    env = await Env.create(dut, Slave(acks, stretch))
    res, _ = await one_scan(env, acks, stretch)
    assert res == expected(eff), f"RTL {res} vs {expected(eff)}"
    assert not (res["map"] >> 0x40) & 1, "aborted probe must record no ACK"
    check_probes(env, acks, aborted=aborted)
    nom = check_timing(env, skip=set(stretch))
    pr = env.mon.probes
    for a, (f, n) in stretch.items():
        if a in aborted:
            continue
        p = pr[a - FIRST]
        if f <= 8:
            low = p.rises[f] - (p.falls[f - 1] if f >= 1 else p.start)
            assert low >= n - 3, f"0x{a:02X}: SCL low {low} < stretch {n}: master did not wait"
            high = p.falls[f] - p.rises[f]
            assert high >= nom[f] - 1, f"0x{a:02X}: SCL high {high} after stretch shorter than nominal {nom[f]}"
        else:
            high = p.stop - p.stop_rise
            assert high >= nom["stop"] - 1, f"0x{a:02X}: STOP high phase {high} < nominal {nom['stop']}"
    assert nom[1] >= Q
    mres, msum = run_model(acks, stretch)
    assert mres["map"] == res["map"] and mres["count"] == res["count"], (mres, res)
    assert msum == summary(env.mon), "probe sequence differs from the model"
    env.check()


# req: REQ-01, REQ-13, REQ-13B, REQ-10, REQ-11, REQ-21, REQ-22, REQ-23
@cocotb.test()
async def test_reset_mid_scan(dut):
    acks = {0x0A, 0x0B, 0x30}
    env = await Env.create(dut, Slave(acks))
    await env.wr(0, 1)
    while len(env.mon.probes) < 6:
        await env.cycles(50)
    # reset while the master is in the middle of a probe with SCL low
    while not (env.mon.cur is not None and len(env.mon.cur.bits) >= 2 and env.mon.pscl == 0):
        await env.cycles(1)
    assert vec(dut.LED) == 2
    await env.do_reset(6)
    assert bit(dut.scl_bus) == 1 and bit(dut.sda_bus) == 1, "reset must release both lines"
    assert vec(dut.LED) == 0
    await env.cycles(60 * Q)
    assert env.mon.probes == [] and env.mon.cur is None, "no scan may continue or start after reset"
    assert await env.rd(1) == 0 and await env.rd(2) == 0 and await env.rd(3) == 255
    for off in range(4, 8):
        assert await env.rd(off) == 0
    env.check()


# req: REQ-02, REQ-04, REQ-04B, REQ-05, REQ-05B, REQ-07, REQ-08, REQ-09, REQ-12, REQ-14, REQ-20B, REQ-03
@cocotb.test()
async def test_random_scan(dut):
    rnd = random.Random(getattr(cocotb, "RANDOM_SEED", 1))
    acks = set(rnd.sample(range(0, 128), rnd.randint(0, 24)))
    acks.add(rnd.choice([0x00, 0x05, 0x7C]))  # out-of-range answerer
    acks.add(rnd.randint(FIRST, LAST))
    stretch = {}
    for a in rnd.sample(range(FIRST, LAST + 1), 4):
        stretch[a] = (rnd.randint(0, 9), rnd.randint(20, TO - 120))
    env = await Env.create(dut, Slave(acks, stretch))
    for v in (rnd.getrandbits(32) & ~1 for _ in range(3)):
        await env.wr(0, v)
    await env.cycles(300)
    assert await env.rd(1) == 0 and not env.mon.probes, "even CTRL values must not start a scan"
    res, _ = await one_scan(env, acks, stretch, start_value=(rnd.getrandbits(32) | 1))
    assert res == expected(acks), f"RTL {res} vs {expected(acks)} (acks {sorted(acks)})"
    check_probes(env, acks)
    check_timing(env, skip=set(stretch))
    mres, msum = run_model(acks, stretch)
    assert mres["map"] == res["map"] and mres["count"] == res["count"] and mres["lowest"] == res["lowest"]
    assert msum == summary(env.mon)
    assert vec(dut.LED) == res["count"]
    env.check()
