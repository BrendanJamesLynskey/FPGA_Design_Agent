"""cocotb bench for t2_adt7420_alarm: a behavioural ADT7420 I2C slave on the open-drain lines, a UART
shell driver, and the reference model (model.py) running in lock step with its own slave copy.

Reading choices where the spec allows two (named here, as no gap-report note was given):
* First periodic read after a configure: the model starts it PERIOD_CYCLES after the configure ends; an
  RTL that starts it at once is also "after a completed configure". Timing tests accept 0..PERIOD+tol.
* A NACK inside the first or second configure transfer could abort the whole sequence (model) or only that
  transfer; the bench NACKs only the LAST configure transfer, where both readings behave the same.
* STATUS VALID/CONFIGURED/NACK while a configure is running, and VALID/CONFIGURED after a re-configure before
  the first new reading, are not fixed by the spec: the bench ignores those bits then.
* STATUS BUSY during a periodic read is not fixed by the spec: ignored then (BUSY is checked in configure).
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402,F401
from model import Model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer  # noqa: E402

PARAMS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=2000, BUILD_STAMP=0x5A5A1234, QUARTER=8, PERIOD_CYCLES=7000)
CPB = PARAMS["CLKS_PER_BIT"]
Q = PARAMS["QUARTER"]
PERIOD = PARAMS["PERIOD_CYCLES"]
WADDR = 0x96   # 0x4B << 1
RADDR = 0x97
CFG_BYTES = 11


def _bit(sig):
    try:
        return int(sig.value) & 1
    except (ValueError, TypeError):
        return None


def _val(sig):
    try:
        return int(sig.value)
    except (ValueError, TypeError):
        return None


def sgn(v):
    return v - 0x10000 if v & 0x8000 else v


# ---------------------------------------------------------------------------------------------
class Slave:
    """Behavioural ADT7420: tick(scl_bus, sda_bus, now) once per clock, returns (scl_level, sda_level)
    where 1 = released and 0 = pulling low."""
    ADDR = 0x4B

    def __init__(self, seq=(), nack_set=(), stretch=None):
        self.seq = list(seq)
        self.nack_set = set(nack_set)
        self.stretch = stretch        # (every k-th falling edge, hold clocks) or None
        self.full_reset()

    def full_reset(self):
        self.log = []
        self.times = []
        self.rises = []
        self.highs = []
        self.addr_times = []
        self.cfg_end = []
        self.good = []
        self.writes = []
        self.reads_done = 0
        self.nw = 0
        self.poll = 0
        self.fall_cnt = 0
        self.nacks = 0
        self.stretched = 0
        self.soft_reset()

    def soft_reset(self):
        self.t = 0
        self.scl_lvl = 1
        self.sda_lvl = 1
        self.p_scl = 1
        self.p_sda = 1
        self.mode = "idle"
        self.next_mode = "idle"
        self.n = 0
        self.shift = 0
        self.ptr = 0
        self.ack = False
        self.rw = 0
        self.txbyte = 0
        self.mack = False
        self.hold = 0
        self.extra = 0
        self.s_t = 0
        self.r_in = 0
        self.rvals = []
        self.txn_bytes = []
        self.txn_ack = []
        self.rise_t = None
        self.cur_temp = 0

    def set_seq(self, seq):
        self.seq = list(seq)
        self.poll = 0

    def _log(self, ev):
        self.log.append(ev)
        self.times.append(self.t)

    def tick(self, scl, sda, now):
        self.t = now
        if self.hold > 0:
            self.hold -= 1
            if self.hold == 0:
                self.scl_lvl = 1
        ps, pd = self.p_scl, self.p_sda
        if scl and ps and pd and not sda:
            self._start()
        elif scl and ps and (not pd) and sda:
            self._stop()
        if scl and not ps:
            self._rise(sda)
        elif (not scl) and ps:
            self._fall()
        self.p_scl, self.p_sda = scl, sda
        return self.scl_lvl, self.sda_lvl

    def _start(self):
        self._log(("S",))
        self.mode = "addr"
        self.n = 0
        self.shift = 0
        self.sda_lvl = 1
        self.s_t = self.t
        self.r_in = 0
        self.rvals = []
        self.txn_bytes = []
        self.txn_ack = []
        self.extra = 0

    def _stop(self):
        self._log(("P",))
        if self.r_in >= 2:
            self.good.append(((self.rvals[0] & 0xFF) << 8) | (self.rvals[1] & 0xFF))
            self.reads_done += 1
        if len(self.txn_bytes) == 4 and self.txn_bytes[1] == 0x06 and all(self.txn_ack):
            self.cfg_end.append(self.t)
        self.mode = "idle"
        self.sda_lvl = 1
        self.r_in = 0
        self.rvals = []
        self.txn_bytes = []
        self.txn_ack = []

    def _decide(self):
        b = self.shift
        idx = self.nw
        self.nw += 1
        ack = idx not in self.nack_set
        m = self.mode
        if m == "addr":
            self.rw = b & 1
            if (b >> 1) != self.ADDR:
                ack = False
            if self.rw == 0:
                self.addr_times.append(self.s_t)
        self.ack = ack
        self.txn_bytes.append(b)
        self.txn_ack.append(ack)
        self._log(("W", b, ack))
        if not ack:
            self.nacks += 1
            self.next_mode = "nacked"
            return
        if m == "addr":
            self.next_mode = "tx" if self.rw else "wptr"
        elif m == "wptr":
            self.ptr = b
            if b == 0:
                self.poll += 1
            self.next_mode = "wdata"
        else:
            self.writes.append((self.ptr, b))
            self.ptr = (self.ptr + 1) & 0xFF
            self.next_mode = "wdata"

    def _load(self):
        reg = self.ptr
        if reg == 0:
            idx = min(max(self.poll - 1, 0), len(self.seq) - 1)
            self.cur_temp = self.seq[idx] if self.seq else 0
            self.txbyte = (self.cur_temp >> 8) & 0xFF
        elif reg == 1:
            self.txbyte = self.cur_temp & 0xFF
        else:
            self.txbyte = 0

    def _rise(self, sda):
        self.rises.append(self.t)
        self.rise_t = self.t
        m = self.mode
        if m in ("addr", "wptr", "wdata"):
            if self.n < 8:
                self.shift = ((self.shift << 1) | sda) & 0xFF
                self.n += 1
                if self.n == 8:
                    self._decide()
            else:
                self.n = 9
        elif m == "tx":
            self.n += 1
            if self.n == 9:
                self.mack = (sda == 0)
                self._log(("R", self.txbyte, self.mack))
                self.rvals.append(self.txbyte)
                self.r_in += 1
        elif m == "nacked":
            self.extra += 1
            if self.extra > 1:
                self._log(("X",))

    def _fall(self):
        if self.rise_t is not None:
            self.highs.append(self.t - self.rise_t)
        m, n = self.mode, self.n
        if self.stretch and m != "idle":
            self.fall_cnt += 1
            if self.fall_cnt % self.stretch[0] == 0:
                self.hold = self.stretch[1]
                self.scl_lvl = 0
                self.stretched += 1
        if m in ("addr", "wptr", "wdata"):
            if n == 8:
                self.sda_lvl = 0 if self.ack else 1
            elif n == 9:
                self.sda_lvl = 1
                self.n = 0
                self.shift = 0
                self.mode = self.next_mode
                if self.mode == "tx":
                    self._load()
                    self.sda_lvl = (self.txbyte >> 7) & 1
                elif self.mode == "nacked":
                    self.extra = 0
        elif m == "tx":
            if 1 <= n <= 7:
                self.sda_lvl = (self.txbyte >> (7 - n)) & 1
            elif n == 8:
                self.sda_lvl = 1
            elif n == 9:
                self.n = 0
                if self.mack:
                    self.ptr = (self.ptr + 1) & 0xFF
                    self._load()
                    self.sda_lvl = (self.txbyte >> 7) & 1
                else:
                    self.mode = "idle"
                    self.sda_lvl = 1


def stream(sl):
    return [(e[0], e[1]) for e in sl.log if e[0] in ("W", "R")]


def exp_cfg(th, tl):
    return [("W", WADDR), ("W", 3), ("W", 0x90),
            ("W", WADDR), ("W", 4), ("W", th >> 8), ("W", th & 255),
            ("W", WADDR), ("W", 6), ("W", tl >> 8), ("W", tl & 255)]


def exp_poll(v):
    return [("W", WADDR), ("W", 0), ("W", RADDR), ("R", v >> 8), ("R", v & 255)]


def contains(stm, sub):
    n = len(sub)
    return any(stm[i:i + n] == sub for i in range(len(stm) - n + 1))


# ---------------------------------------------------------------------------------------------
class Env:
    def __init__(self, dut, seq=(), nack_set=(), stretch=None):
        self.dut = dut
        self.clk = dut.CLK100MHZ
        self.m = Model(**PARAMS)
        self.rs = Slave(seq, nack_set, stretch)   # slave on the RTL bus
        self.ms = Slave(seq, nack_set, stretch)   # slave on the model's bus
        self.int_lvl = 1
        self.int_stable = 0
        self.rst_n = 0
        self.rst_ticks = 0
        self.rcnt = 0
        self.cyc = 0
        self.expect_idle = False
        self.errors = []
        self.rxq = []
        self.cfg_count = 0
        self.cfg_seen_done = True
        self.cfg_end_seen = 0
        self.reconf = False
        self.good_base = 0
        self.ctrl_cyc = None
        self._last_int = 1

    # ---- clock, reset, background tasks ----------------------------------------------------
    async def start(self):
        d = self.dut
        d.CPU_RESETN.value = 0
        d.TMP_INT.value = 1
        d.scl_slave_lvl.value = 1
        d.sda_slave_lvl.value = 1
        d.UART_TXD_IN.value = 1
        cocotb.start_soon(Clock(self.clk, 10, "ns").start())
        cocotb.start_soon(self.ticker())
        cocotb.start_soon(self.uart_rx())
        await ClockCycles(self.clk, 8)
        await Timer(2, "ns")
        d.CPU_RESETN.value = 1      # released between clock edges (asynchronous to the clock)
        self.rst_n = 1
        await ClockCycles(self.clk, 20)

    def after_reset_state(self):
        self.cfg_count = 0
        self.cfg_seen_done = True
        self.cfg_end_seen = 0
        self.reconf = False
        self.good_base = 0

    def model_pulse_reset(self):
        """Reset that never reached a falling clock edge: reset the model and both slaves by hand."""
        self.m.step({"CPU_RESETN": 0})
        self.rs.full_reset()
        self.ms.full_reset()
        self.after_reset_state()
        self.rcnt = 0

    async def ticker(self):
        d = self.dut
        while True:
            await FallingEdge(self.clk)
            self.cyc += 1
            scl, sda = _bit(d.scl_bus), _bit(d.sda_bus)
            led = _val(d.LED)
            if not self.rst_n:
                self.rst_ticks += 1
                self.rcnt = 0
                self.rs.full_reset()
                self.ms.full_reset()
                self.after_reset_state()
                self.m.step({"TMP_SCL": 1, "TMP_SDA": 1, "TMP_INT": self.int_lvl, "CPU_RESETN": 0})
                d.scl_slave_lvl.value = 1
                d.sda_slave_lvl.value = 1
                if self.rst_ticks >= 3 and (scl != 1 or sda != 1):
                    self.errors.append(f"cycle {self.cyc}: I2C lines not released during reset ({scl},{sda})")
                continue
            self.rst_ticks = 0
            self.rcnt += 1
            if scl is None or sda is None:
                self.errors.append(f"cycle {self.cyc}: unresolved I2C bus ({scl},{sda}): contention or drive-high")
                scl = 1 if scl is None else scl
                sda = 1 if sda is None else sda
            if led is None:
                self.errors.append(f"cycle {self.cyc}: LED unresolved")
            else:
                if led >> 1:
                    self.errors.append(f"cycle {self.cyc}: LED[15:1] not zero: {led:#x}")
                self.int_stable = self.int_stable + 1 if self.int_lvl == self._last_int else 0
                if self.rcnt >= 12 and self.int_stable >= 6 and (led & 1) != (1 - self.int_lvl):
                    self.errors.append(f"cycle {self.cyc}: LED[0]={led & 1} but TMP_INT={self.int_lvl}")
            self._last_int = self.int_lvl
            if self.expect_idle and self.rcnt >= 4 and (scl != 1 or sda != 1):
                self.errors.append(f"cycle {self.cyc}: I2C traffic while none expected ({scl},{sda})")
            sl, sd = self.rs.tick(scl, sda, self.cyc)
            d.scl_slave_lvl.value = sl
            d.sda_slave_lvl.value = sd
            out = self.m.step({"TMP_SCL": self.ms.scl_lvl, "TMP_SDA": self.ms.sda_lvl,
                               "TMP_INT": self.int_lvl, "CPU_RESETN": 1})
            self.ms.tick(out["TMP_SCL"] & self.ms.scl_lvl, out["TMP_SDA"] & self.ms.sda_lvl, self.cyc)
            if len(self.ms.cfg_end) > self.cfg_end_seen:
                self.cfg_end_seen = len(self.ms.cfg_end)
                self.cfg_seen_done = True

    async def uart_rx(self):
        d = self.dut
        while True:
            await RisingEdge(self.clk)
            if _bit(d.UART_RXD_OUT) == 0:
                await ClockCycles(self.clk, CPB // 2)
                if _bit(d.UART_RXD_OUT) != 0:
                    continue
                v = 0
                for i in range(8):
                    await ClockCycles(self.clk, CPB)
                    v |= (_bit(d.UART_RXD_OUT) or 0) << i
                await ClockCycles(self.clk, CPB)
                self.rxq.append(v)

    # ---- helpers ---------------------------------------------------------------------------
    def fail_if_errors(self):
        if self.errors:
            raise AssertionError("bench check failed: " + "; ".join(self.errors[:5]))

    async def cycles(self, n):
        await ClockCycles(self.clk, n)
        self.fail_if_errors()

    async def wait_until(self, pred, limit, what="condition"):
        for _ in range(limit):
            self.fail_if_errors()
            if pred():
                return
            await RisingEdge(self.clk)
        raise AssertionError(f"timeout waiting for {what}")

    def busy_model(self):
        return self.m.read_reg(1) & 1

    async def wait_idle(self):
        await self.wait_until(lambda: self.rs.mode == "idle" and self.ms.mode == "idle"
                              and not self.busy_model(), 20000, "I2C idle")
        await ClockCycles(self.clk, 4)

    async def sync_after_poll(self):
        """Return just after a periodic read has finished: the next one is about PERIOD-1600 clocks away."""
        n, k = self.rs.reads_done, self.ms.reads_done
        await self.wait_until(lambda: self.rs.reads_done > n and self.ms.reads_done > k, 20000, "a reading")
        await self.wait_idle()

    # ---- UART shell ------------------------------------------------------------------------
    @staticmethod
    def frame(cmd, addr, data=0):
        body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
        chk = 0
        for b in body:
            chk ^= b
        return bytes([0xA5]) + body + bytes([chk])

    async def send(self, data, mid_cb=None):
        d = self.dut
        await RisingEdge(self.clk)
        for i, b in enumerate(data):
            for v in [0] + [(b >> k) & 1 for k in range(8)]:
                d.UART_TXD_IN.value = v
                await ClockCycles(self.clk, CPB)
            d.UART_TXD_IN.value = 1
            if i == len(data) - 1:
                first = CPB // 2 + 3
                await ClockCycles(self.clk, first)
                if mid_cb:
                    mid_cb()
                await ClockCycles(self.clk, max(CPB - first, 1))
            else:
                await ClockCycles(self.clk, CPB)

    async def xfer(self, cmd, addr, data=0, cb=None):
        self.rxq.clear()
        await self.send(self.frame(cmd, addr, data), cb)
        t = 0
        while len(self.rxq) < 7:
            await RisingEdge(self.clk)
            t += 1
            self.fail_if_errors()
            if t > 4000:
                raise AssertionError(f"no shell response to cmd {cmd:#x} addr {addr:#x}")
        r = bytes(self.rxq[:7])
        self.rxq.clear()
        chk = 0
        for b in r[1:6]:
            chk ^= b
        assert r[0] == 0x5A and chk == r[6], f"bad response frame {r.hex()}"
        await ClockCycles(self.clk, 4)
        return r[1], int.from_bytes(r[2:6], "little")

    def _ctrl(self):
        self.ctrl_cyc = self.cyc
        self.cfg_seen_done = False
        self.reconf = self.cfg_count > 0
        self.cfg_count += 1
        self.good_base = len(self.rs.good)

    async def write(self, off, val):
        def cb():
            if off == 0 and (val & 1):
                self._ctrl()
            self.m.write_reg(off, val)
        st, _ = await self.xfer(2, 0x80 + off, val, cb)
        assert st == 0, f"window write {off:#x} answered status {st}"

    def snap(self, off):
        busy = self.busy_model()
        kind = None
        if busy:
            kind = "cfg" if not self.cfg_seen_done else "rd"
        return self.m.read_reg(off), kind

    def check_reg(self, off, val, b, a):
        if self.reconf and self.m.read_reg(7) > 0:
            self.reconf = False
        kinds = {b[1], a[1]}
        if off == 1:
            ign = 0
            if "rd" in kinds:
                ign |= 0x01
            if "cfg" in kinds:
                ign |= 0x0E
            if self.reconf and self.m.read_reg(7) == 0:
                ign |= 0x06
            care = 0x1F & ~((b[0] ^ a[0]) | ign)
            assert val >> 5 == 0, f"STATUS upper bits set: {val:#x}"
            assert (val ^ a[0]) & care == 0, f"STATUS {val:#x} vs model {b[0]:#x}/{a[0]:#x} (ignored {ign:#x})"
        elif off in (5, 6, 7) and "cfg" in kinds:
            return          # clearing may happen at the start or the end of a configure
        else:
            assert val in (b[0], a[0]), f"reg {off:#x}: RTL {val:#x}, model {b[0]:#x}/{a[0]:#x}"

    async def read(self, off):
        b = self.snap(off)
        st, val = await self.xfer(1, 0x80 + off)
        a = self.snap(off)
        assert st == 0, f"window read {off:#x} answered status {st}"
        self.check_reg(off, val, b, a)
        return val

    # independent oracle from the readings the slave actually delivered since the last configure
    def exp_regs(self, k):
        g = self.rs.good[self.good_base:self.good_base + k]
        prev = self.rs.good[self.good_base - 1] if self.good_base > 0 else 0
        if k == 0:
            return {4: prev, 5: 0, 6: 0, 7: 0}
        return {4: g[-1], 5: max(g, key=sgn), 6: min(g, key=sgn), 7: k}

    async def read_o(self, off):
        kb = len(self.rs.good) - self.good_base
        val = await self.read(off)
        ka = len(self.rs.good) - self.good_base
        allowed = {self.exp_regs(k)[off] for k in range(kb, ka + 1)}
        assert val in allowed, f"reg {off:#x}: RTL {val:#x} not in oracle {sorted(allowed)} (k {kb}..{ka})"
        return val, kb, ka

    def set_seq(self, seq):
        self.rs.set_seq(seq)
        self.ms.set_seq(seq)

    async def configure(self, seq=None, wait=True):
        await self.wait_idle()
        if seq is not None:
            self.set_seq(seq)
        n = len(self.rs.cfg_end)
        await self.write(0, 1)
        if wait:
            await self.wait_until(lambda: len(self.rs.cfg_end) > n and len(self.ms.cfg_end) > n, 20000,
                                  "configure to finish")

    def compare_logs(self, min_events=1):
        a, b = self.rs.log, self.ms.log
        n = min(len(a), len(b))
        assert n >= min_events, f"only {n} I2C events compared"
        for i in range(n):
            assert a[i] == b[i], f"I2C event {i}: RTL {a[i]} vs model {b[i]} (context {a[max(0, i - 3):i + 2]})"
        assert abs(len(a) - len(b)) <= 14, f"I2C logs differ in length: RTL {len(a)} model {len(b)}"

    def check_stop_after_nack(self):
        log = self.rs.log
        for i, e in enumerate(log):
            if e[0] == "W" and not e[2]:
                assert i + 1 < len(log) and log[i + 1] == ("P",), f"no STOP right after NACKed byte at {i}: {log[i:i + 3]}"
        assert not any(e[0] == "X" for e in log), "master clocked on after a NACK"

    def check_scl_timing(self, sl, stretched=False):
        if not stretched:
            diffs = [b - a for a, b in zip(sl.rises, sl.rises[1:]) if b - a < 6 * Q]
            assert len(diffs) > 40, "too few SCL periods seen"
            good = [x for x in diffs if 4 * Q - 1 <= x <= 4 * Q + 4]
            assert len(good) >= 0.8 * len(diffs), f"SCL period not 4*QUARTER={4 * Q}: {sorted(set(diffs))}"
        assert sl.highs and min(sl.highs) >= 2 * Q - 2, f"SCL high time {min(sl.highs)} < 2*QUARTER"

    def finish(self):
        self.fail_if_errors()


async def setup(dut, seq=(), nack=(), stretch=None):
    env = Env(dut, seq, nack, stretch)
    await env.start()
    return env


# =============================================================================================
# req: REQ-23, REQ-27, REQ-28, REQ-30, REQ-32
@cocotb.test()
async def test_reset_defaults_and_id(dut):
    env = await setup(dut)
    env.expect_idle = True
    st, idv = await env.xfer(1, 0x00)
    assert st == 0 and idv == 0x54414C4D, f"DESIGN_ID {idv:#x}"
    expect = {0: 0, 1: 0, 2: 0x2000, 3: 0x0500, 4: 0, 5: 0, 6: 0, 7: 0}
    for off, e in expect.items():
        v = await env.read(off)
        assert v == e, f"reset value of offset {off}: {v:#x} != {e:#x}"
    await env.cycles(PERIOD + 500)
    assert env.rs.log == [] and env.ms.log == [], "I2C traffic after reset without configure"
    env.finish()


# req: REQ-27
@cocotb.test()
async def test_rw_registers_and_ctrl(dut):
    env = await setup(dut)
    env.expect_idle = True
    for off, wv, rv in [(2, 0xFFFF1234, 0x1234), (2, 0x0000FFFF, 0xFFFF),
                        (3, 0xABCD8000, 0x8000), (3, 0x00000000, 0x0000)]:
        await env.write(off, wv)
        v = await env.read(off)
        assert v == rv, f"offset {off}: wrote {wv:#x}, read {v:#x}, want {rv:#x}"
    await env.write(0, 0x2)           # bit 0 is 0: no configure
    await env.write(0, 0xFFFFFFFE)
    v = await env.read(0)
    assert v == 0, "CTRL reads return 0"
    await env.read(1)
    await env.cycles(PERIOD)
    assert env.rs.log == [], "a CTRL write without bit 0 started I2C traffic"
    env.finish()


# req: REQ-27, REQ-36, REQ-37, REQ-38
@cocotb.test()
async def test_unmapped_and_ro_writes(dut):
    env = await setup(dut)
    env.expect_idle = True
    for off in (0x08, 0x40, 0x7F):
        await env.write(off, 0xFFFFFFFF)          # ignored, never an error
    for off in (1, 4, 5, 6, 7):
        await env.write(off, 0xFFFFFFFF)          # read-only: ignored
    for off in (0x08, 0x40, 0x7F):
        v = await env.read(off)
        assert v == 0, f"offset {off:#x} read {v:#x}, want 0"
    expect = {1: 0, 2: 0x2000, 3: 0x0500, 4: 0, 5: 0, 6: 0, 7: 0}
    for off, e in expect.items():
        v = await env.read(off)
        assert v == e, f"offset {off} changed to {v:#x} by an ignored write"
    await env.cycles(200)
    assert env.rs.log == []
    env.finish()


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-09, REQ-10, REQ-19, REQ-20, REQ-22, REQ-27, REQ-40
@cocotb.test()
async def test_configure_sequence(dut):
    env = await setup(dut, [0x1234, 0x0ABC])
    TH, TL = 0x1A80, 0xF300
    await env.write(2, TH)
    await env.write(3, TL)
    await env.write(0, 1)                         # configure (CTRL bit 0)
    ctrl = env.ctrl_cyc
    st = await env.read(1)
    assert st & 1 == 1 and not (st & 2), f"STATUS during configure: {st:#x} (want BUSY=1, CONFIGURED=0)"
    await env.wait_until(lambda: len(env.rs.cfg_end) >= 1 and len(env.ms.cfg_end) >= 1, 20000, "configure end")
    # configure_to_busy proxy: the first START follows the CTRL write within a few SCL periods
    first_s = env.rs.times[env.rs.log.index(("S",))]
    assert 0 <= first_s - ctrl <= 100, f"first START {first_s - ctrl} clocks after CTRL write"
    await env.cycles(20)
    st = await env.read(1)
    assert st & 0x1F == 0x02, f"STATUS after configure {st:#x}, want CONFIGURED only"
    for off in (5, 6, 7):
        v = await env.read(off)
        assert v == 0, f"offset {off} after configure = {v:#x}, want 0"
    stm = stream(env.rs)
    assert stm[:CFG_BYTES] == exp_cfg(TH, TL), f"configure bytes {stm[:CFG_BYTES]}"
    assert all(e[2] for e in env.rs.log if e[0] == "W"), "a configure byte was not acknowledged"
    assert await env.read(2) == TH and await env.read(3) == TL, "configure modified THIGH/TLOW"
    await env.wait_until(lambda: env.rs.reads_done >= 2 and env.ms.reads_done >= 2, 30000, "two readings")
    stm = stream(env.rs)
    assert stm[CFG_BYTES:CFG_BYTES + 5] == exp_poll(0x1234), f"first poll bytes {stm[CFG_BYTES:CFG_BYTES + 5]}"
    assert stm[CFG_BYTES + 5:CFG_BYTES + 10] == exp_poll(0x0ABC)
    # first read: 0..PERIOD after the end of the configure (model: PERIOD); then PERIOD apart from read start
    starts = env.rs.addr_times[3:]
    gap = starts[0] - env.rs.cfg_end[0]
    assert 0 <= gap <= PERIOD + 6, f"first read {gap} clocks after configure end"
    assert abs((starts[1] - starts[0]) - PERIOD) <= 6, f"read spacing {starts[1] - starts[0]}"
    env.check_scl_timing(env.rs)
    env.check_scl_timing(env.ms)
    env.compare_logs(30)
    env.finish()


# req: REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-38
@cocotb.test()
async def test_periodic_reads_and_extremes(dut):
    A = [0xF000, 0x0100]               # signed order differs from unsigned order
    env = await setup(dut, A)
    await env.configure()
    await env.wait_until(lambda: env.rs.reads_done >= 1 and env.ms.reads_done >= 1, 20000, "first reading")
    await env.cycles(10)
    v, kb, ka = await env.read_o(5)
    if kb == ka == 1:
        assert v == 0xF000, f"first reading must set MAX to the reading, got {v:#x}"
    v, kb, ka = await env.read_o(6)
    if kb == ka == 1:
        assert v == 0xF000, f"first reading must set MIN to the reading, got {v:#x}"
    await env.read_o(4)
    await env.read_o(7)
    st = await env.read(1)
    assert st & 0x1E == 0x06, f"STATUS after a reading {st:#x}: want CONFIGURED, VALID"
    for off in (1, 4, 5, 6, 7):
        await env.write(off, 0xFFFFFFFF)          # RO: ignored
    await env.read_o(5)
    await env.read_o(7)
    await env.wait_until(lambda: env.rs.reads_done >= 2 and env.ms.reads_done >= 2, 30000, "second reading")
    await env.cycles(10)
    assert await env.read(4) == 0x0100
    assert await env.read(5) == 0x0100, "MAX is a signed maximum"
    assert await env.read(6) == 0xF000, "MIN is a signed minimum"
    await env.read_o(7)
    starts = env.rs.addr_times[3:]
    for a, b in zip(starts, starts[1:]):
        assert abs((b - a) - PERIOD) <= 6, f"read spacing {b - a}"
    # re-configure shortly after a reading has finished: MAX, MIN, SAMPLES cleared to 0 (not 0x8000/0x7FFF)
    await env.sync_after_poll()
    r0, m0 = env.rs.reads_done, env.ms.reads_done
    B = [0x0100, 0x8000, 0x7FFF]
    await env.write(2, 0x3000)
    await env.configure(seq=B)
    for off in (5, 6, 7):
        v = await env.read(off)
        assert v == 0, f"offset {off} after re-configure = {v:#x}, want 0"
    st = await env.read(1)
    assert st & 0x08 == 0, "NACK must be clear after configure"
    await env.wait_until(lambda: env.rs.reads_done - r0 >= 1 and env.ms.reads_done - m0 >= 1, 20000, "first B reading")
    await env.cycles(10)
    assert await env.read(5) == 0x0100, "first reading after configure sets MAX"
    v, kb, ka = await env.read_o(6)
    if kb == ka == 1:
        assert v == 0x0100, "first reading after configure sets MIN"
    await env.wait_until(lambda: env.rs.reads_done - r0 >= 3 and env.ms.reads_done - m0 >= 3, 30000, "three B readings")
    await env.cycles(10)
    assert await env.read(5) == 0x7FFF
    assert await env.read(6) == 0x8000
    assert await env.read(4) == 0x7FFF
    await env.read_o(7)
    assert contains(stream(env.rs), [("W", WADDR), ("W", 4), ("W", 0x30), ("W", 0x00)]), "THIGH not sent raw"
    env.compare_logs(60)
    env.finish()


# req: REQ-04, REQ-15, REQ-16, REQ-17, REQ-18, REQ-19, REQ-20
@cocotb.test()
async def test_nack_handling(dut):
    # byte indices: configure 0-10; poll0 11-13 ok; poll1 NACK at its address (14); poll2 ok (15-17);
    # poll3 NACK at the pointer byte (19); poll4 NACK at the read address (22); poll5 ok.
    env = await setup(dut, [0x1111, 0x2222, 0x3333, 0x4444], nack={14, 19, 22})
    await env.configure()
    await env.wait_until(lambda: env.rs.reads_done >= 1 and env.ms.reads_done >= 1, 20000, "poll 0")
    await env.cycles(10)
    st = await env.read(1)
    assert st & 0x0C == 0x04, f"before any NACK: STATUS {st:#x}"
    await env.wait_until(lambda: env.rs.nacks >= 1 and env.ms.nacks >= 1 and env.rs.mode == "idle", 20000, "NACK 1")
    await env.cycles(10)
    st = await env.read(1)
    assert st & 0x08, "NACK bit must be set after a missing acknowledge"
    want = {4: 0x1111, 5: 0x1111, 6: 0x1111, 7: 1}
    for off in (4, 5, 6, 7):
        v, kb, ka = await env.read_o(off)
        if kb == ka == 1:
            assert v == want[off], "NACKed reading changed a register"
    await env.wait_until(lambda: env.rs.reads_done >= 2 and env.ms.reads_done >= 2, 30000, "poll 2")
    await env.cycles(10)
    st = await env.read(1)
    assert st & 0x0C == 0x0C, f"NACK is sticky and VALID set after a later good reading: {st:#x}"
    await env.wait_until(lambda: env.rs.reads_done >= 3 and env.ms.reads_done >= 3 and env.rs.nacks >= 3
                         and env.rs.mode == "idle", 60000, "poll 5")
    await env.cycles(10)
    for off in (4, 5, 6, 7):
        await env.read_o(off)
    st = await env.read(1)
    assert st & 0x08, "NACK stays set"
    assert env.rs.good[:3] == [0x1111, 0x2222, 0x4444], f"delivered readings {env.rs.good}"
    env.check_stop_after_nack()
    starts = env.rs.addr_times[3:]
    assert len(starts) >= 6
    for a, b in zip(starts[:6], starts[1:6]):
        assert abs((b - a) - PERIOD) <= 6, f"polling spacing around NACKs {b - a}"
    env.compare_logs(50)
    env.finish()


# req: REQ-04, REQ-15, REQ-16
@cocotb.test()
async def test_config_nack(dut):
    # last configure transfer (bytes 7-10) is NACKed at its first data byte (index 9)
    env = await setup(dut, [0x0111, 0x0222], nack={9})
    await env.write(0, 1)
    await env.wait_until(lambda: env.rs.nacks >= 1 and env.ms.nacks >= 1 and env.rs.mode == "idle"
                         and not env.busy_model(), 20000, "configure NACK")
    await env.cycles(20)
    st = await env.read(1)
    assert st & 0x1F == 0x08, f"STATUS after NACKed configure {st:#x}: want NACK only"
    env.check_stop_after_nack()
    assert env.rs.log[-1] == ("P",)
    n = len(env.rs.log)
    await env.cycles(2 * PERIOD + 500)
    assert len(env.rs.log) == n, "periodic reads started after a failed configure"
    await env.configure()                           # no NACK this time: clears the sticky bit
    await env.cycles(20)
    st = await env.read(1)
    assert st & 0x1F == 0x02, f"STATUS after good re-configure {st:#x}"
    env.compare_logs(30)
    env.finish()


# req: REQ-19, REQ-20, REQ-21, REQ-22
@cocotb.test()
async def test_clock_stretch(dut):
    env = await setup(dut, [0x0123, 0x0456], stretch=(5, 30))
    await env.configure()
    await env.wait_until(lambda: env.rs.reads_done >= 2 and env.ms.reads_done >= 2, 40000, "two readings")
    await env.cycles(10)
    assert env.rs.stretched > 20, "slave did not stretch the clock"
    # high time counted from when SCL reads high, whatever the stretch (REQ-21)
    env.check_scl_timing(env.rs, stretched=True)
    assert env.rs.good[:2] == [0x0123, 0x0456], f"readings through stretched clock: {env.rs.good}"
    for off in (4, 5, 6, 7):
        await env.read_o(off)
    env.compare_logs(30)   # configure (17 events) + two readings (8 each) = 33
    env.finish()


# req: REQ-12, REQ-13, REQ-14
@cocotb.test()
async def test_alarm_led_status(dut):
    env = await setup(dut)
    env.expect_idle = True
    for lvl in (0, 1, 0, 1, 0):
        await FallingEdge(env.clk)
        env.int_lvl = lvl
        dut.TMP_INT.value = lvl
        want = 1 - lvl
        k = 0
        while True:
            await FallingEdge(env.clk)
            k += 1
            led = _val(dut.LED)
            if led is not None and (led & 1) == want:
                break
            assert k < 3, f"LED[0] did not follow TMP_INT within 3 clocks (level {lvl})"
        await env.cycles(8)
        assert _val(dut.LED) == want, f"LED {_val(dut.LED):#x}, want {want}"
        st = await env.read(1)
        assert (st >> 4) & 1 == want, f"STATUS ALARM {(st >> 4) & 1} with TMP_INT={lvl}"
        assert ((st >> 4) & 1) == (_val(dut.LED) & 1), "LED[0] != STATUS ALARM"
    env.finish()


# req: REQ-28, REQ-29, REQ-30, REQ-31, REQ-32, REQ-39
@cocotb.test()
async def test_reset_behaviour(dut):
    env = await setup(dut, [0x2222] * 10)
    await env.write(2, 0x1234)
    await env.write(3, 0x4321)
    await env.configure()
    await env.sync_after_poll()
    assert await env.read(4) == 0x2222

    async def mid_byte():
        for _ in range(8000):
            await FallingEdge(env.clk)
            if (_bit(dut.scl_bus) == 0 and _bit(dut.sda_bus) == 0 and env.rs.mode in ("addr", "wptr", "wdata")
                    and 0 < env.rs.n < 8 and env.rs.sda_lvl == 1):
                return
        raise AssertionError("never saw the master driving SCL and SDA low")

    reset_vals = {1: 0, 2: 0x2000, 3: 0x0500, 4: 0, 5: 0, 6: 0, 7: 0}

    async def check_reset_state():
        env.expect_idle = True
        for off, e in reset_vals.items():
            v = await env.read(off)
            assert v == e, f"after reset offset {off}: {v:#x} != {e:#x}"
        await env.cycles(500)
        assert env.rs.log == [], "I2C traffic after reset with no configure"
        env.expect_idle = False

    # (1) reset held for several clocks in the middle of a configure; released between clock edges
    await env.write(0, 1)
    await mid_byte()
    await Timer(2, "ns")
    env.rst_n = 0
    dut.CPU_RESETN.value = 0
    await Timer(1, "ns")
    assert _bit(dut.scl_bus) == 1 and _bit(dut.sda_bus) == 1, "lines not released at once on CPU_RESETN low"
    await ClockCycles(env.clk, 6)
    await Timer(2, "ns")
    dut.CPU_RESETN.value = 1
    env.rst_n = 1
    await env.cycles(20)
    await check_reset_state()

    # (2) a reset pulse that contains no clock edge must still reset everything (asynchronous assert)
    await env.write(2, 0x4444)
    await env.write(3, 0x5555)
    await env.write(0, 1)
    await mid_byte()
    await Timer(1, "ns")
    dut.CPU_RESETN.value = 0
    await Timer(1, "ns")
    assert _bit(dut.scl_bus) == 1 and _bit(dut.sda_bus) == 1, "lines not released by an asynchronous reset pulse"
    await Timer(1, "ns")
    dut.CPU_RESETN.value = 1
    env.model_pulse_reset()
    await env.cycles(20)
    await check_reset_state()

    # (3) the design is alive again after reset
    await env.configure(seq=[0x3333])
    st = await env.read(1)
    assert st & 0x1F == 0x02
    env.compare_logs(11)
    env.finish()


# req: REQ-05, REQ-06, REQ-07, REQ-08, REQ-14, REQ-15, REQ-17, REQ-18, REQ-27, REQ-36, REQ-37, REQ-38
@cocotb.test()
async def test_random_traffic(dut):
    rng = random.Random(getattr(cocotb, "RANDOM_SEED", 1) or 1)

    def rtemp():
        return rng.choice([0x0000, 0x0001, 0x7FFF, 0x8000, 0xFFFF, rng.getrandbits(16), rng.getrandbits(16)])

    plans = [[rng.choice([None, None, 0, 1, 2]) for _ in range(3)] for _ in range(2)]
    nack = set()
    base = 0
    for plan in plans:
        base += CFG_BYTES
        for f in plan:
            if f is None:
                base += 3
            else:
                nack.add(base + f)
                base += f + 1
    seqs = [[rtemp() for _ in range(5)] for _ in range(2)]
    env = await setup(dut, seqs[0], nack)
    await env.configure()
    lvl = {"v": 1}

    async def random_ops(target):
        for _ in range(60):
            if len(env.rs.addr_times) >= target:
                return
            kind = rng.choice(["read", "read", "read", "rw", "ro", "unmapped", "ctrl", "int"])
            if kind == "read":
                await env.read(rng.choice([1, 2, 3, 4, 5, 6, 7, 0, rng.randrange(8, 0x80)]))
            elif kind == "rw":
                await env.write(rng.choice([2, 3]), rng.getrandbits(32))
            elif kind == "ro":
                await env.write(rng.choice([1, 4, 5, 6, 7]), rng.getrandbits(32))
            elif kind == "unmapped":
                await env.write(rng.randrange(8, 0x80), rng.getrandbits(32))
            elif kind == "ctrl":
                await env.write(0, rng.getrandbits(32) & ~1)
            else:
                lvl["v"] = 1 - lvl["v"]
                await FallingEdge(env.clk)
                env.int_lvl = lvl["v"]
                dut.TMP_INT.value = lvl["v"]
                await env.cycles(8)
                await env.read(1)
        raise AssertionError("random phase did not reach its poll count")

    await random_ops(3 + len(plans[0]))
    await env.wait_idle()
    await env.configure(seq=seqs[1])
    await random_ops(6 + len(plans[0]) + len(plans[1]))
    await env.wait_idle()
    for off in range(8):
        await env.read(off)
    env.check_stop_after_nack()
    env.compare_logs(60)
    env.finish()


# req: REQ-24, REQ-25, REQ-26, REQ-33, REQ-34, REQ-35
# structural: the bench elaborates the top with QUARTER, PERIOD_CYCLES, TIMEOUT_CYCLES, CLKS_PER_BIT and
# BUILD_STAMP overridden (REQ-25, REQ-34) and drives only the listed ports (REQ-24); timing, default values
# and the unused CT pin (REQ-26, REQ-33, REQ-35) are proven by analysis, this test is their smoke run.
@cocotb.test()
async def test_params_override(dut):
    env = await setup(dut)
    env.expect_idle = True
    st, bs = await env.xfer(1, 0x02)
    assert st == 0 and bs == PARAMS["BUILD_STAMP"], f"BUILD_STAMP parameter not passed through: {bs:#x}"
    st, idv = await env.xfer(1, 0x00)
    assert idv == 0x54414C4D
    env.finish()
