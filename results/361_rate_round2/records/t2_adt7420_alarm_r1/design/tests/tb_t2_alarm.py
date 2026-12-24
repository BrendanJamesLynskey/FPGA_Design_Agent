"""cocotb bench for t2_adt7420_alarm: RTL against model.py, with a Python ADT7420 sensor.

The sensor (class Slave) is a bit-level I2C slave driven from the resolved bus levels.  Every scenario
runs twice with the same sensor behaviour: once through the RTL (over the UART test shell) and once
through model.py; the registers and the sensor-side register file must agree.  Timing of the bus
(SCL period, read period, stretching) is checked against the spec numbers.
"""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

# Must equal the parameters of the pytest entry.
CPB = 8
TMO = 20000
Q = 6
P = 16000
ADDR = 0x4B

WIN = 0x80
DESIGN_ID_TALM = 0x54414C4D


# --------------------------------------------------------------------------- sensor
class Slave:
    """Bit-level ADT7420 stand-in. step(scl, sda, t) -> (sda_low, scl_low)."""

    def __init__(self, temps=(0x1A00,), nack_fn=None, stretch_fn=None):
        self.temps = list(temps)
        self.nack_fn = nack_fn
        self.stretch_fn = stretch_fn
        self.regs = {}
        self.ptr = 0
        self.nreads = 0
        self.log = []
        self.violations = []
        self.scl_prev = 1
        self.sda_prev = 1
        self.state = "idle"
        self.phase = "bits"
        self.nbits = 0
        self.sh = 0
        self.sda_low = 0
        self.hold_until = -1
        self.nfall = 0
        self.ntxn = 0
        self.nwr_addr = 0
        self.nrd_addr = 0
        self.byte_idx = 0
        self.first_byte = True
        self.ptr_pending = False
        self.ack_now = False
        self.next_tx = False
        self.txbyte = 0
        self.txi = 0
        self.master_nack = 1
        self.rise_seen = False
        self.cur_temp = 0
        self.last_stop_t = None
        self.last_start_t = None
        self.rd_addr_times = []
        self.stretch_events = []
        self.addr_bytes = []

    def cfg_done(self):
        return all(k in self.regs for k in (3, 4, 5, 6, 7))

    def step(self, scl, sda, t):
        scl_prev, sda_prev = self.scl_prev, self.sda_prev
        self.scl_prev, self.sda_prev = scl, sda
        start = scl and scl_prev and sda_prev and not sda
        stop = scl and scl_prev and (not sda_prev) and sda
        rise = scl and not scl_prev
        fall = scl_prev and not scl
        if start:
            self._start(t)
        elif stop:
            self._stop(t)
        else:
            if rise:
                self._rise(sda, t)
            if fall:
                self._fall(t)
        return self.sda_low, (1 if t < self.hold_until else 0)

    def _start(self, t):
        if self.state == "nacked_wait":
            self.violations.append("repeated START after a NACK at t=%d" % t)
        self.log.append((t, "S"))
        self.state = "rx"
        self.phase = "bits"
        self.nbits = 0
        self.sh = 0
        self.ntxn += 1
        self.byte_idx = 0
        self.first_byte = True
        self.sda_low = 0
        self.last_start_t = t

    def _stop(self, t):
        self.log.append((t, "P"))
        self.last_stop_t = t
        self.state = "idle"
        self.phase = "bits"
        self.sda_low = 0

    def _rise(self, sda, t):
        if self.state == "rx" and self.phase == "bits" and self.nbits < 8:
            self.sh = ((self.sh << 1) | sda) & 0xFFFF
            self.nbits += 1
            if self.nbits == 8:
                self._byte_done(t)
        elif self.state == "tx" and self.phase == "mack":
            self.master_nack = sda
        elif self.state == "nacked_wait":
            self.rise_seen = True

    def _fall(self, t):
        self.nfall += 1
        if self.stretch_fn:
            h = self.stretch_fn(self.nfall)
            if h:
                self.hold_until = t + h
                self.stretch_events.append((t, t + h))
        if self.state == "rx":
            if self.phase == "bits" and self.nbits == 8:
                self.phase = "ack"
                self.sda_low = 1 if self.ack_now else 0
            elif self.phase == "ack":
                self.sda_low = 0
                self.phase = "bits"
                self.nbits = 0
                self.sh = 0
                if not self.ack_now:
                    self.state = "nacked_wait"
                    self.rise_seen = False
                elif self.next_tx:
                    self.state = "tx"
                    self._load_tx()
                    self.txi = 1
                    self.sda_low = 0 if (self.txbyte >> 7) & 1 else 1
        elif self.state == "tx":
            if self.phase == "bits":
                if self.txi < 8:
                    self.sda_low = 0 if (self.txbyte >> (7 - self.txi)) & 1 else 1
                    self.txi += 1
                else:
                    self.sda_low = 0
                    self.phase = "mack"
            elif self.phase == "mack":
                if self.master_nack == 0:
                    self._load_tx()
                    self.txi = 1
                    self.phase = "bits"
                    self.sda_low = 0 if (self.txbyte >> 7) & 1 else 1
                else:
                    self.sda_low = 0
                    self.state = "idle_wait"
        elif self.state == "nacked_wait":
            if self.rise_seen:
                self.violations.append("SCL clocked again after a NACK at t=%d" % t)
                self.rise_seen = False

    def _load_tx(self):
        p = self.ptr
        if p == 0:
            b = (self.cur_temp >> 8) & 0xFF
        elif p == 1:
            b = self.cur_temp & 0xFF
        else:
            b = self.regs.get(p, 0)
        self.ptr = (self.ptr + 1) & 0xFF
        self.txbyte = b
        self.log.append((None, "R", b))

    def _byte_done(self, t):
        b = self.sh & 0xFF
        if self.first_byte:
            self.first_byte = False
            addr, rw = b >> 1, b & 1
            if rw:
                self.nrd_addr += 1
            else:
                self.nwr_addr += 1
            ev = dict(kind="addr", rw=rw, ntxn=self.ntxn, reg=None, is_ptr=False, cfg_done=self.cfg_done(),
                      nwr_addr=self.nwr_addr, nrd_addr=self.nrd_addr)
            nack = bool(self.nack_fn(ev)) if self.nack_fn else False
            ack = (addr == ADDR) and not nack
            self.addr_bytes.append(addr)
            self.log.append((t, "A", b, ack))
            self.ptr_pending = (rw == 0)
            self.next_tx = bool(ack and rw)
            if ack and rw:
                self.nreads += 1
                self.cur_temp = self.temps[(self.nreads - 1) % len(self.temps)]
                self.rd_addr_times.append(t)
            self.byte_idx = 1
        else:
            is_ptr = self.ptr_pending
            ev = dict(kind="data", rw=0, ntxn=self.ntxn, reg=(None if is_ptr else self.ptr), is_ptr=is_ptr,
                      cfg_done=self.cfg_done(), nwr_addr=self.nwr_addr, nrd_addr=self.nrd_addr)
            nack = bool(self.nack_fn(ev)) if self.nack_fn else False
            ack = not nack
            if ack:
                if is_ptr:
                    self.ptr = b
                    self.ptr_pending = False
                else:
                    self.regs[self.ptr] = b
                    self.ptr = (self.ptr + 1) & 0xFF
            self.log.append((t, "W", b, ack))
            self.byte_idx += 1
            self.next_tx = False
        self.ack_now = ack


def make_policy(name):
    fired = {"v": False}

    def once(cond):
        if cond and not fired["v"]:
            fired["v"] = True
            return True
        return False

    if name in (None, "none"):
        return None
    if name == "cfg_addr":      # first address byte of the first transaction is not acknowledged
        return lambda ev: ev["kind"] == "addr" and ev["ntxn"] == 1
    if name == "cfg_reg3":      # the configuration byte is not acknowledged
        return lambda ev: ev["kind"] == "data" and ev["reg"] == 3
    if name == "cfg_reg6":      # the low-limit MSB is not acknowledged (late failure)
        return lambda ev: ev["kind"] == "data" and ev["reg"] == 6
    if name == "read_addr":     # first read address byte is not acknowledged
        return lambda ev: once(ev["kind"] == "addr" and ev["rw"] == 1)
    if name == "read_ptr":      # first address byte of the first reading cycle
        return lambda ev: once(ev["kind"] == "addr" and ev["rw"] == 0 and ev["cfg_done"])
    if name == "read_ptrbyte":  # pointer byte of the first reading cycle
        return lambda ev: once(ev["kind"] == "data" and ev["is_ptr"] and ev["cfg_done"])
    raise ValueError(name)


def make_stretch(name):
    if name in (None, "none"):
        return None
    if name == "periodic":
        return lambda nf: (3 * Q + 20 + (nf * 7) % 37) if nf % 9 == 4 else 0
    if name == "long":
        return lambda nf: 3000 if nf == 12 else 0
    if name == "every":
        return lambda nf: 3 * Q + 20
    raise ValueError(name)


def make_slave(scn):
    return Slave(temps=scn.get("temps", [0x1A00]), nack_fn=make_policy(scn.get("policy")),
                 stretch_fn=make_stretch(scn.get("stretch")))


def margin_of(scn):
    # clocks after the n-th reading period before the snapshot: the reading itself must be over
    return 5000 if scn.get("stretch") == "every" else 2300


# --------------------------------------------------------------------------- model run
def model_run(scn):
    """Run model.py with the same sensor behaviour; return the registers a snapshot reads."""
    m = Model(CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=TMO, QUARTER=Q, PERIOD_CYCLES=P)
    sl = make_slave(scn)
    st = {"t": 0, "scl": 1, "sda": 1, "sl_scl": 0, "sl_sda": 0}

    def tick():
        st["t"] += 1
        l_scl = st["scl"] & (0 if st["sl_scl"] else 1)
        l_sda = st["sda"] & (0 if st["sl_sda"] else 1)
        sd, sc = sl.step(l_scl, l_sda, st["t"])
        st["sl_sda"], st["sl_scl"] = sd, sc
        out = m.step({"CPU_RESETN": 1, "TMP_INT": 1, "TMP_SCL": 0 if sc else 1, "TMP_SDA": 0 if sd else 1})
        st["scl"], st["sda"] = out["TMP_SCL"], out["TMP_SDA"]

    for _ in range(3):
        tick()
    if scn.get("thigh") is not None:
        m.write_reg(2, scn["thigh"])
    if scn.get("tlow") is not None:
        m.write_reg(3, scn["tlow"])
    tick()
    m.write_reg(0, 1)
    tick()
    guard = 0
    while m.busy():
        tick()
        guard += 1
        assert guard < 600000, "model configure never finished"
    t_done = sl.last_stop_t
    configured = bool(m.read_reg(1) & 2)
    n_eff = scn["n"] if configured else 0
    target = t_done + n_eff * P + margin_of(scn)
    while st["t"] < target:
        tick()
    regs = {off: m.read_reg(off) for off in (1, 4, 5, 6, 7)}
    return dict(regs=regs, slave_regs=dict(sl.regs), nreads=sl.nreads, n_eff=n_eff, configured=configured)


# --------------------------------------------------------------------------- environment
class Env:
    def __init__(self, dut):
        self.dut = dut
        self.clk = dut.CLK100MHZ
        self.t = 0
        self.armed = False
        self.in_reset = True
        self.rst_t = 0
        self.int_val = 1
        self._u_state = "idle"
        self._u_cnt = 0
        self._u_bits = []
        self._hist = []
        self._last_low = (0, 0)
        self.clear()
        dut.CPU_RESETN.value = 0
        dut.UART_TXD_IN.value = 1
        dut.TMP_INT.value = 1
        dut.SENS_SCL_LOW.value = 0
        dut.SENS_SDA_LOW.value = 0
        try:
            clock = Clock(dut.CLK100MHZ, 10, unit="ns")
        except TypeError:
            clock = Clock(dut.CLK100MHZ, 10, units="ns")
        cocotb.start_soon(clock.start())
        cocotb.start_soon(self._run())

    def clear(self):
        """Forget the statistics of an earlier scenario (the tasks keep running)."""
        self.slave = Slave()
        self.contention = 0
        self.led_hi_viol = 0
        self.led_follow_viol = 0
        self.scl_rise_t = []
        self.scl_fall_t = []
        self.sda_chg = []
        self.rx_q = []
        return self

    @staticmethod
    def _bit(h):
        try:
            return int(h.value)
        except ValueError:
            return None

    async def _run(self):
        d = self.dut
        scl_prev = sda_prev = 1
        while True:
            await RisingEdge(d.CLK100MHZ)
            self.t += 1
            t = self.t
            scl = self._bit(d.SCL_LINE)
            sda = self._bit(d.SDA_LINE)
            if scl is None or sda is None:
                if self.armed:
                    self.contention += 1  # an unresolved bus level: contention or an undriven line
                scl = 1 if scl is None else scl
                sda = 1 if sda is None else sda
            if scl and not scl_prev:
                self.scl_rise_t.append(t)
            if scl_prev and not scl:
                self.scl_fall_t.append(t)
            if sda != sda_prev:
                self.sda_chg.append(t)
            scl_prev, sda_prev = scl, sda
            # UART receive monitor
            rx = self._bit(d.UART_RXD_OUT)
            if rx is None:
                rx = 1
            if self._u_state == "idle":
                if rx == 0:
                    self._u_state = "bits"
                    self._u_cnt = CPB + CPB // 2
                    self._u_bits = []
            else:
                self._u_cnt -= 1
                if self._u_cnt <= 0:
                    self._u_cnt = CPB
                    if len(self._u_bits) < 8:
                        self._u_bits.append(rx)
                    else:
                        if rx == 1:
                            v = 0
                            for i, bit in enumerate(self._u_bits):
                                v |= bit << i
                            self.rx_q.append(v)
                        self._u_state = "idle"
            # LED checks
            led = self._bit(d.LED)
            self._hist.append(self.int_val)
            if len(self._hist) > 6:
                self._hist.pop(0)
            if self.armed and led is not None:
                if led >> 1:
                    self.led_hi_viol += 1
                if (not self.in_reset) and t - self.rst_t > 10 and len(self._hist) >= 5 \
                        and len(set(self._hist[-5:])) == 1:
                    if (led & 1) != (1 - self._hist[-1]):
                        self.led_follow_viol += 1
            # sensor
            sd, sc = self.slave.step(scl, sda, t)
            if (sc, sd) != self._last_low:
                d.SENS_SCL_LOW.value = sc
                d.SENS_SDA_LOW.value = sd
                self._last_low = (sc, sd)

    # -- control
    def set_int(self, v):
        self.int_val = v
        self.dut.TMP_INT.value = v

    def set_slave(self, slave):
        self.slave = slave

    async def reset(self, hold=8):
        d = self.dut
        d.CPU_RESETN.value = 0
        self.in_reset = True
        self.rst_t = self.t
        await ClockCycles(self.clk, hold)
        d.CPU_RESETN.value = 1
        self.in_reset = False
        self.rst_t = self.t
        await ClockCycles(self.clk, 12)
        self.armed = True

    async def until(self, t):
        while self.t < t:
            await RisingEdge(self.clk)

    async def wait_cond(self, pred, timeout):
        n = 0
        while not pred():
            await RisingEdge(self.clk)
            n += 1
            assert n < timeout, "condition not reached in %d clocks" % timeout

    # -- UART / shell
    async def uart_send(self, b):
        bits = [0] + [(b >> i) & 1 for i in range(8)] + [1]
        for bit in bits:
            self.dut.UART_TXD_IN.value = bit
            await ClockCycles(self.clk, CPB)

    async def transact(self, cmd, addr, data=0):
        body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
        chk = 0
        for b in body:
            chk ^= b
        frame = bytes([0xA5]) + body + bytes([chk])
        self.rx_q.clear()
        for b in frame:
            await self.uart_send(b)
        n = 0
        while len(self.rx_q) < 7:
            await RisingEdge(self.clk)
            n += 1
            assert n < 400 * CPB, "no shell response to cmd=%d addr=0x%02X" % (cmd, addr)
        resp = list(self.rx_q[:7])
        self.rx_q.clear()
        assert resp[0] == 0x5A, "bad response sync %r" % (resp,)
        x = 0
        for b in resp[1:6]:
            x ^= b
        assert x == resp[6], "bad response checksum %r" % (resp,)
        return resp[1], int.from_bytes(bytes(resp[2:6]), "little")

    async def sh_rd(self, addr):
        st, v = await self.transact(0x01, addr)
        assert st == 0, "shell read 0x%02X status %d" % (addr, st)
        return v

    async def sh_wr(self, addr, v):
        st, _ = await self.transact(0x02, addr, v)
        assert st == 0, "shell write 0x%02X status %d" % (addr, st)

    async def reg_rd(self, off):
        v = await self.sh_rd(WIN + off)
        if off == 1:
            assert v & ~0x1F == 0, "STATUS bits 31:5 not zero: 0x%08X" % v
        return v

    async def reg_wr(self, off, v):
        await self.sh_wr(WIN + off, v)

    # -- end of test
    def finish(self):
        assert self.contention == 0, "unresolved/contended bus level seen %d times" % self.contention
        assert self.led_hi_viol == 0, "LED[15:1] not 0 (%d clocks)" % self.led_hi_viol
        assert self.led_follow_viol == 0, "LED[0] did not follow TMP_INT (%d clocks)" % self.led_follow_viol
        assert not self.slave.violations, self.slave.violations
        for a in self.slave.addr_bytes:
            assert a == ADDR, "I2C address 0x%02X used, expected 0x%02X" % (a, ADDR)


def check_stretch(env):
    """Master waits while SCL is held low and keeps SCL high for at least a quarter afterwards."""
    sl = env.slave
    for tf, tr in sl.stretch_events:
        lo = tf + 2 * Q + 6
        if tr <= lo + 2:
            continue
        bad = [x for x in env.sda_chg if lo < x <= tr]
        assert not bad, "SDA changed at %r while the sensor held SCL low (%d..%d)" % (bad[:3], tf, tr)
        falls = [x for x in env.scl_fall_t if x > tr]
        rises = [x for x in env.scl_rise_t if x >= tr]
        if falls and rises and falls[0] > rises[0]:
            assert falls[0] - rises[0] >= Q, "SCL high only %d clocks after a stretch" % (falls[0] - rises[0])


def check_scl_period(env):
    r = env.scl_rise_t
    deltas = [b - a for a, b in zip(r, r[1:]) if b - a <= 5 * Q]
    assert len(deltas) >= 40, "too few SCL periods seen (%d)" % len(deltas)
    bad = [x for x in deltas if x != 4 * Q]
    assert not bad, "SCL period not 4 x QUARTER = %d: %r" % (4 * Q, sorted(set(bad)))


# --------------------------------------------------------------------------- scenario
async def run_rtl_scenario(env, scn):
    """Reset, write limits, configure, wait n reading periods, snapshot; compare with model.py."""
    exp = model_run(scn)
    await env.reset()
    env.set_slave(make_slave(scn))
    if scn.get("thigh") is not None:
        await env.reg_wr(2, scn["thigh"])
    if scn.get("tlow") is not None:
        await env.reg_wr(3, scn["tlow"])
    await env.reg_wr(0, 1)
    first = None
    for i in range(80):
        st = await env.reg_rd(1)
        if i == 0:
            first = (st, env.t)
        if not st & 1:
            break
    else:
        assert False, "BUSY never cleared after configure"
    sl = env.slave
    t_done = sl.last_stop_t
    assert t_done is not None, "configure produced no I2C STOP"
    if (first[0] & 1) == 0 and t_done > first[1] + 2:
        assert False, "BUSY was 0 while the configure transaction was still running"
    n_eff = exp["n_eff"]
    await env.until(t_done + n_eff * P + margin_of(scn))
    got = {}
    for off in (1, 4, 5, 6, 7):
        got[off] = await env.reg_rd(off)
    assert got == exp["regs"], "registers differ from the model: rtl=%r model=%r" % (
        {k: hex(v) for k, v in got.items()}, {k: hex(v) for k, v in exp["regs"].items()})
    assert dict(sl.regs) == exp["slave_regs"], "sensor register file: rtl=%r model=%r" % (sl.regs, exp["slave_regs"])
    assert sl.nreads == exp["nreads"], "readings taken: rtl=%d model=%d" % (sl.nreads, exp["nreads"])
    if scn.get("check_period") and n_eff >= 2:
        ts = sl.rd_addr_times
        assert len(ts) >= n_eff
        for a, b in zip(ts, ts[1:]):
            assert abs((b - a) - P) <= 8, "reading interval %d, expected %d" % (b - a, P)
        assert P - 3500 <= ts[0] - t_done <= P + 300, "first reading %d clocks after configure" % (ts[0] - t_done)
    return dict(exp=exp, got=got, t_done=t_done)


def rnd_temp(r):
    k = r.choice(["zero", "max", "small", "rand", "rand", "pos"])
    if k == "zero":
        return 0
    if k == "max":
        return 0xFFFF
    if k == "small":
        return r.randint(1, 255)
    if k == "pos":
        return r.randint(0, 0x7FFF)
    return r.randint(0, 0xFFFF)


async def wait_busy_clear(env):
    for _ in range(80):
        st = await env.reg_rd(1)
        if not st & 1:
            return st
    assert False, "BUSY never cleared"


# --------------------------------------------------------------------------- tests
# req: REQ-14, REQ-16, REQ-21, REQ-25
@cocotb.test()
async def test_smoke_ids_reset_values(dut):
    env = Env(dut)
    await env.reset()
    assert await env.sh_rd(0x00) == DESIGN_ID_TALM, "DESIGN_ID is not TALM"
    assert await env.sh_rd(0x01) == 0x00010001
    mdl = Model(CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=TMO, QUARTER=Q, PERIOD_CYCLES=P)
    for off in range(8):
        v = await env.reg_rd(off)
        assert v == mdl.read_reg(off), "reset value of offset %d: 0x%X, model 0x%X" % (off, v, mdl.read_reg(off))
    assert await env.reg_rd(2) == 8192
    assert await env.reg_rd(3) == 1280
    assert await env.reg_rd(1) == 0
    assert env.slave.log == [], "I2C traffic after reset"
    env.finish()


# req: REQ-16, REQ-17, REQ-18, REQ-18b, REQ-22, REQ-25
@cocotb.test()
async def test_register_map(dut):
    env = Env(dut)
    await env.reset()
    mdl = Model(CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=TMO, QUARTER=Q, PERIOD_CYCLES=P)
    for off, val in ((2, 0xFFFFFFFF), (3, 0xFFFFFFFF), (2, 0x12345678), (3, 0x0000A5C3), (2, 0), (3, 0x8000), (2, 0x2000)):
        await env.reg_wr(off, val)
        mdl.write_reg(off, val)
        assert await env.reg_rd(off) == mdl.read_reg(off) == (val & 0xFFFF)
    await env.reg_wr(2, 0x1234)
    await env.reg_wr(3, 0x5678)
    assert await env.reg_rd(2) == 0x1234 and await env.reg_rd(3) == 0x5678
    # RO registers ignore writes
    for off in (1, 4, 5, 6, 7):
        before = await env.reg_rd(off)
        await env.reg_wr(off, 0xFFFFFFFF)
        assert await env.reg_rd(off) == before, "write to RO offset %d changed it" % off
    # CTRL: reads 0, a write without bit 0 does not configure
    await env.reg_wr(0, 0xFFFFFFFE)
    assert await env.reg_rd(0) == 0
    # unmapped offsets read 0 and ignore writes (also aliases of mapped offsets)
    for off in (0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x10, 0x22, 0x42, 0x43, 0x7F):
        assert await env.reg_rd(off) == 0, "offset 0x%02X not 0" % off
    for off in (0x08, 0x0A, 0x0B, 0x42, 0x43, 0x7F):
        await env.reg_wr(off, 0xFFFFFFFF)
    assert await env.reg_rd(2) == 0x1234 and await env.reg_rd(3) == 0x5678
    for off in (0x08, 0x0A, 0x0B, 0x42, 0x43, 0x7F):
        assert await env.reg_rd(off) == 0
    assert await env.reg_rd(1) == 0
    await env.until(env.t + 3000)
    assert env.slave.log == [], "I2C traffic without a configure command"
    env.finish()


# req: REQ-01, REQ-02, REQ-03, REQ-24, REQ-11, REQ-11b
@cocotb.test()
async def test_configure_sequence(dut):
    env = Env(dut)
    r = await run_rtl_scenario(env, dict(thigh=0x1C80, tlow=0xF300, temps=[0x1A00], n=0))
    assert env.slave.regs == {3: 0x90, 4: 0x1C, 5: 0x80, 6: 0xF3, 7: 0x00}, env.slave.regs
    assert r["got"][1] == 0x02, "STATUS after configure: 0x%X" % r["got"][1]
    assert r["got"][5] == 0 and r["got"][6] == 0 and r["got"][7] == 0
    env.finish()
    # without limit writes the sensor gets the reset values (0x2000, 0x0500)
    env.clear()
    r = await run_rtl_scenario(env, dict(thigh=None, tlow=None, temps=[0x1A00], n=0))
    assert env.slave.regs == {3: 0x90, 4: 0x20, 5: 0x00, 6: 0x05, 7: 0x00}, env.slave.regs
    env.finish()


# req: REQ-04, REQ-05, REQ-06, REQ-07, REQ-24, REQ-29, REQ-30
@cocotb.test()
async def test_readings(dut):
    env = Env(dut)
    # reading period taken start to start: the interval between read-address bytes is PERIOD_CYCLES
    r = await run_rtl_scenario(env, dict(thigh=0x2000, tlow=0x0500, temps=[0x1A00, 0x2345, 0x0F81, 0x1A07], n=3,
                                         check_period=True))
    got = r["got"]
    assert got[7] == 3 and (got[7] >> 16) == 0, "SAMPLES 0x%X" % got[7]
    assert got[4] == 0x0F81, "TEMP"
    assert got[5] == 0x2345 and got[6] == 0x0F81, "MAX/MIN"
    assert got[1] == 0x06, "STATUS CONFIGURED|VALID expected, got 0x%X" % got[1]
    # a configure clears MAX, MIN and SAMPLES
    await env.reg_wr(0, 1)
    await wait_busy_clear(env)
    assert await env.reg_rd(5) == 0 and await env.reg_rd(6) == 0 and await env.reg_rd(7) == 0
    st = await env.reg_rd(1)
    assert st & 0x02 and not st & 0x08
    env.finish()


# req: REQ-06, REQ-05
@cocotb.test()
async def test_minmax_raw_order(dut):
    # Reading taken: "highest/lowest raw readings" compare the raw 16-bit values as unsigned numbers
    # (model.py's reading); 0xFF80 (a negative temperature) is therefore the highest.
    env = Env(dut)
    r = await run_rtl_scenario(env, dict(thigh=0x2000, tlow=0x0500, temps=[0x1A00, 0xFF80, 0x0200], n=3))
    assert r["got"][5] == 0xFF80 and r["got"][6] == 0x0200 and r["got"][4] == 0x0200
    env.finish()


# req: REQ-08, REQ-09, REQ-09b, REQ-24, REQ-25
@cocotb.test()
async def test_alarm_led(dut):
    env = Env(dut)
    await env.reset()
    assert (await env.reg_rd(1)) & 0x10 == 0
    assert int(dut.LED.value) == 0
    for level_low in (True, False, True, False):
        env.set_int(0 if level_low else 1)
        seen = None
        for k in range(1, 8):
            await RisingEdge(dut.CLK100MHZ)
            if (int(dut.LED.value) & 1) == (1 if level_low else 0):
                seen = k
                break
        assert seen is not None and seen <= 4, "LED[0] followed TMP_INT after %r clocks" % seen
        await ClockCycles(dut.CLK100MHZ, 6)
        assert int(dut.LED.value) == (1 if level_low else 0)
        st = await env.reg_rd(1)
        assert (st >> 4) & 1 == (1 if level_low else 0), "STATUS ALARM 0x%X" % st
        assert st & ~0x10 == 0
    env.set_int(0)
    await ClockCycles(dut.CLK100MHZ, 10)
    assert int(dut.LED.value) == 1
    env.set_int(1)
    await ClockCycles(dut.CLK100MHZ, 10)
    assert int(dut.LED.value) == 0
    env.finish()


# req: REQ-10, REQ-26, REQ-27, REQ-28, REQ-24
@cocotb.test()
async def test_nack_configure(dut):
    env = Env(dut)
    for pol in ("cfg_addr", "cfg_reg3", "cfg_reg6"):
        env.clear()
        r = await run_rtl_scenario(env, dict(thigh=0x2800, tlow=0x0400, temps=[0x1A00], n=1, policy=pol))
        got = r["got"]
        assert got[1] & 0x08, "NACK not set (%s)" % pol
        assert not got[1] & 0x02, "CONFIGURED set after a NACKed configure (%s)" % pol
        assert got[7] == 0 and got[4] == 0
        # STOP follows the NACKed byte: the next log entry after the refused byte is P
        log = env.slave.log
        idx = [i for i, e in enumerate(log) if e[1] in ("A", "W") and e[3] is False]
        assert idx, "no refused byte seen"
        assert log[idx[0] + 1][1] == "P", "no STOP right after the NACKed byte (%s): %r" % (pol, log[idx[0]:idx[0] + 3])
        # NACK stays set: wait through a reading period, no further traffic, still set
        n0 = len(log)
        await env.until(env.t + P + 2000)
        assert len(env.slave.log) == n0, "I2C traffic after a failed configure"
        assert (await env.reg_rd(1)) & 0x08
        env.finish()


# req: REQ-10, REQ-26, REQ-27, REQ-28, REQ-24, REQ-07, REQ-05
@cocotb.test()
async def test_nack_reading(dut):
    env = Env(dut)
    for pol in ("read_addr", "read_ptr", "read_ptrbyte"):
        env.clear()
        # Reading taken: a failed reading is not retried before the next period (model.py); n=2 periods
        r = await run_rtl_scenario(env, dict(thigh=0x2000, tlow=0x0500, temps=[0x1111, 0x2222, 0x3333], n=2,
                                             policy=pol))
        got = r["got"]
        assert got[1] & 0x08 and got[1] & 0x02, "NACK and CONFIGURED expected (%s): 0x%X" % (pol, got[1])
        log = env.slave.log
        idx = [i for i, e in enumerate(log) if e[1] in ("A", "W") and e[3] is False]
        assert idx and log[idx[0] + 1][1] == "P", "no STOP right after the NACKed byte (%s)" % pol
        env.finish()


# req: REQ-12, REQ-13
@cocotb.test()
async def test_clock_stretch(dut):
    env = Env(dut)
    for name in ("periodic", "long", "every"):
        env.clear()
        await run_rtl_scenario(env, dict(thigh=0x3000, tlow=0x0100, temps=[0x1234, 0x4321], n=1, stretch=name))
        assert env.slave.stretch_events, "no stretch happened (%s)" % name
        if name == "long":
            assert any(b - a >= 3000 for a, b in env.slave.stretch_events)
        check_stretch(env)
        env.finish()


# req: REQ-13, REQ-01
@cocotb.test()
async def test_scl_period(dut):
    env = Env(dut)
    await run_rtl_scenario(env, dict(thigh=0x2000, tlow=0x0500, temps=[0x1A00], n=1))
    check_scl_period(env)
    env.finish()


# req: REQ-11, REQ-11b, REQ-23, REQ-23b, REQ-22
@cocotb.test()
async def test_open_drain_idle_bus(dut):
    env = Env(dut)
    await env.reset()
    dut.CPU_RESETN.value = 0
    env.in_reset = True
    env.rst_t = env.t
    await ClockCycles(dut.CLK100MHZ, 6)
    assert int(dut.SCL_LINE.value) == 1 and int(dut.SDA_LINE.value) == 1, "line low during reset"
    dut.CPU_RESETN.value = 1
    env.in_reset = False
    env.rst_t = env.t
    await ClockCycles(dut.CLK100MHZ, 12)
    for _ in range(200):
        await RisingEdge(dut.CLK100MHZ)
        assert int(dut.SCL_LINE.value) == 1 and int(dut.SDA_LINE.value) == 1
    await env.reg_wr(2, 0x1111)
    await env.reg_wr(3, 0x0222)
    await env.until(env.t + 2500)
    assert env.slave.log == [] and int(dut.SCL_LINE.value) == 1 and int(dut.SDA_LINE.value) == 1
    env.finish()


# req: REQ-19, REQ-20, REQ-20b, REQ-21, REQ-22, REQ-23, REQ-23b
@cocotb.test()
async def test_reset_async(dut):
    env = Env(dut)
    clk = dut.CLK100MHZ
    # A: after a configured reading, reset returns every register to its reset value, no further traffic
    await run_rtl_scenario(env, dict(thigh=0x1111, tlow=0x2222, temps=[0x1357], n=1))
    assert await env.reg_rd(7) == 1
    await RisingEdge(clk)
    await Timer(3, "ns")  # between clock edges
    dut.CPU_RESETN.value = 0
    env.in_reset = True
    env.rst_t = env.t
    await Timer(1, "ns")
    assert int(dut.SCL_LINE.value) == 1 and int(dut.SDA_LINE.value) == 1
    await ClockCycles(clk, 6)
    await RisingEdge(clk)
    await Timer(4, "ns")  # release off the clock edge
    dut.CPU_RESETN.value = 1
    env.in_reset = False
    env.rst_t = env.t
    await ClockCycles(clk, 12)
    env.set_slave(Slave(temps=[0x1357]))
    mdl = Model(CLKS_PER_BIT=CPB, TIMEOUT_CYCLES=TMO, QUARTER=Q, PERIOD_CYCLES=P)
    for off in range(8):
        v = await env.reg_rd(off)
        assert v == mdl.read_reg(off), "after reset offset %d reads 0x%X" % (off, v)
    await env.until(env.t + P + 3000)
    assert env.slave.log == [], "I2C traffic after reset without configure"
    # B: a very short reset pulse between clock edges still resets (asserts at once)
    await env.reg_wr(2, 0x0F0F)
    assert await env.reg_rd(2) == 0x0F0F
    await RisingEdge(clk)
    await Timer(3, "ns")
    dut.CPU_RESETN.value = 0
    await Timer(2, "ns")
    dut.CPU_RESETN.value = 1
    await ClockCycles(clk, 12)
    assert await env.reg_rd(2) == 0x2000, "async reset pulse did not reset THIGH"
    # C: reset in the middle of a transaction releases both lines at once and ends the traffic
    await env.reg_wr(2, 0x1234)
    await env.reg_wr(0, 1)
    await env.wait_cond(lambda: len([x for x in env.scl_rise_t if x > env.t - 400]) >= 12
                        and env.slave.state != "idle", 4000)
    await RisingEdge(clk)
    await Timer(3, "ns")
    fresh = Slave(temps=[0x1357])
    dut.CPU_RESETN.value = 0
    env.in_reset = True
    env.rst_t = env.t
    env.slave = fresh
    dut.SENS_SCL_LOW.value = 0
    dut.SENS_SDA_LOW.value = 0
    env._last_low = (0, 0)
    await Timer(1, "ns")
    assert int(dut.SCL_LINE.value) == 1, "SCL not released at once by reset"
    assert int(dut.SDA_LINE.value) == 1, "SDA not released at once by reset"
    for _ in range(20):
        await RisingEdge(clk)
        assert int(dut.SCL_LINE.value) == 1 and int(dut.SDA_LINE.value) == 1
    await Timer(5, "ns")
    dut.CPU_RESETN.value = 1
    env.in_reset = False
    env.rst_t = env.t
    await env.until(env.t + 4000)
    assert fresh.log == [], "I2C traffic after reset: %r" % fresh.log[:4]
    assert await env.reg_rd(2) == 0x2000
    assert await env.reg_rd(1) == 0
    # D: releases at different phases of the clock all give a working design
    for off_ns in (1, 4, 7, 9):
        await RisingEdge(clk)
        dut.CPU_RESETN.value = 0
        await ClockCycles(clk, 4)
        await RisingEdge(clk)
        await Timer(off_ns, "ns")
        dut.CPU_RESETN.value = 1
        await ClockCycles(clk, 12)
        await env.reg_wr(3, 0x0100 + off_ns)
        assert await env.reg_rd(3) == 0x0100 + off_ns
    env.finish()


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-10, REQ-12, REQ-26, REQ-27, REQ-28, REQ-30
@cocotb.test()
async def test_random_scenarios(dut):
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    rng = random.Random(seed)
    dut._log.info("random seed %r", seed)
    policies = [None, None, "cfg_addr", "cfg_reg3", "cfg_reg6", "read_addr", "read_ptr", "read_ptrbyte"]
    stretches = [None, None, "periodic", "every"]
    env = Env(dut)
    for i in range(3):
        env.clear()
        n = rng.choice([1, 2])
        scn = dict(thigh=rng.choice([None, rng.randint(0, 0xFFFF)]),
                   tlow=rng.choice([None, rng.randint(0, 0xFFFF)]),
                   temps=[rnd_temp(rng) for _ in range(3)],
                   n=n, policy=rng.choice(policies), stretch=rng.choice(stretches))
        dut._log.info("scenario %d: %r", i, scn)
        await run_rtl_scenario(env, scn)
        check_stretch(env)
        env.finish()
