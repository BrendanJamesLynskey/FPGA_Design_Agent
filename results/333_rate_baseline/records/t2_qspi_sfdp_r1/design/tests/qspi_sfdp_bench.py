"""cocotb bench for t2_qspi_sfdp_top (JEDEC ID + SFDP reader behind the UART test shell).

The DUT is driven only through its ports (reset, UART shell, QSPI_DQ1 from a behavioural flash).
SCK is not a top port (it leaves through STARTUPE2/USRCCLKO), so the bench finds the internal
USRCCLKO net in the hierarchy.  The reference model (model.py) is run against the same flash
behaviour to produce the expected registers and the expected bit stream on QSPI_DQ0.

Readings named where the spec is open:
 * CSN setup/hold around SCK (spec assumption only): the bench requires >= 1 clock, not HALF.
 * DQ0 during dummy and data clocks is unspecified: only command+address bits are compared.
 * Start request while the start-up SCK cycles still run is not driven (a UART frame is longer than
   the start-up), so that corner is left to hardware.
"""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import ClockCycles, RisingEdge, Timer  # noqa: E402

CPB = 8
H = int(os.environ.get("T2_HALF", "10"))
SU = 8
SIG = [0x53, 0x46, 0x44, 0x50]
SFDP_GOOD = SIG + [0x06, 0x01, 0x01, 0xFF, 0x00, 0x06, 0x01, 0x10, 0x80, 0x00, 0x00, 0xFF]
JEDEC_GOOD = [0x01, 0x20, 0x18]
WIN = 0x80


def rd(sig):
    try:
        return int(sig.value)
    except (ValueError, TypeError):
        return None


def words(sf):
    return [sf[4 * i] | (sf[4 * i + 1] << 8) | (sf[4 * i + 2] << 16) | (sf[4 * i + 3] << 24) for i in range(4)]


class Flash:
    """Behavioural SPI NOR: mode 0, answers 0x9F and 0x5A (3-byte address, 8 dummy clocks)."""

    def __init__(self, jedec, sfdp):
        self.jedec = list(jedec)
        self.sfdp = list(sfdp)
        self.reset()

    def reset(self):
        self.prev_csn = 1
        self.prev_sck = 0
        self.prev_dq0 = 0
        self.out = 0
        self.txns = []
        self.cur = None
        self.startup_rises = 0
        self.startup_cycles = []
        self.startup_at_txn = None
        self.edges = []
        self.errors = []

    def _next_out(self, bits):
        n = len(bits)
        if n < 8:
            return 0
        cmd = 0
        for x in bits[:8]:
            cmd = (cmd << 1) | x
        if cmd == 0x9F:
            d = n - 8
            if 0 <= d < 24:
                return (self.jedec[d // 8] >> (7 - d % 8)) & 1
        elif cmd == 0x5A:
            d = n - 40
            if 0 <= d < 128:
                return (self.sfdp[d // 8] >> (7 - d % 8)) & 1
        return 0

    def update(self, cyc, csn, sck, dq0):
        if csn is None or sck is None:
            return self.out
        dq0 = 0 if dq0 is None else dq0
        rise = sck == 1 and self.prev_sck == 0
        fall = sck == 0 and self.prev_sck == 1
        if rise or fall:
            self.edges.append((cyc, sck))
        if csn == 1:
            if self.cur is not None:
                self.cur["end"] = cyc
                self.txns.append(self.cur)
                self.cur = None
                if sck == 1:
                    self.errors.append("CSN rose while SCK high")
            if rise and not self.txns:
                self.startup_rises += 1
                self.startup_cycles.append(cyc)
            self.out = 0
        else:
            if self.prev_csn == 1:
                self.cur = {"bits": [], "rises": [], "falls": [], "start": cyc}
                if self.startup_at_txn is None:
                    self.startup_at_txn = self.startup_rises
                if sck == 1:
                    self.errors.append("CSN fell while SCK high")
            if rise:
                self.cur["bits"].append(dq0)
                self.cur["rises"].append(cyc)
            elif fall:
                self.cur["falls"].append(cyc)
                self.out = self._next_out(self.cur["bits"])
            if sck == 1 and self.prev_sck == 1 and dq0 != self.prev_dq0:
                self.errors.append("DQ0 changed while SCK high (not SPI mode 0)")
        self.prev_csn, self.prev_sck, self.prev_dq0 = csn, sck, dq0
        return self.out


_SNAP = {}


def model_snapshot(half, jedec, sfdp):
    """Run model.py against the same flash behaviour; the expected outcome of one run."""
    key = (half, tuple(jedec), tuple(sfdp))
    if key in _SNAP:
        return _SNAP[key]
    m = Model(HALF=half, CLKS_PER_BIT=CPB)
    m.reset()
    fl = Flash(jedec, sfdp)
    cyc = [0]

    def tick():
        cyc[0] += 1
        out = fl.update(cyc[0], m.csn, m.sck, m.mosi)
        m.step({"QSPI_DQ1": out})

    for _ in range(2 * half * (SU + 2)):
        tick()
    m.write_reg(0, 1)
    after_start = m.read_reg(1)
    m.write_reg(0, 1)  # ignored while busy
    for _ in range(800 * half):
        tick()
        if m.done:
            break
    assert m.done, "model never finished"
    for _ in range(4 * half):
        tick()
    snap = {
        "after_start": after_start,
        "status": m.read_reg(1),
        "id": m.read_reg(2),
        "sfdp": [m.read_reg(3 + i) for i in range(4)],
        "txns": fl.txns,
        "startup_rises": fl.startup_rises,
        "zero": [m.read_reg(o) for o in range(0, 0x80)],
    }
    _SNAP[key] = snap
    return snap


BAD_WORDS = ("cnt", "count", "div", "half", "num", "idx", "bit")


def is_sck_word(ln):
    return "sck" in ln.split("_")


def find_sck(dut):
    cands = []

    def walk(h, depth, path):
        try:
            kids = list(h)
        except Exception:
            return
        for c in kids:
            n = str(getattr(c, "_name", str(c))).split(".")[-1]
            cands.append((depth, path + n, n, c))
            if depth < 3 and "Hierarchy" in type(c).__name__:
                walk(c, depth + 1, path + n + ".")

    walk(dut, 0, "")

    def width_ok(c):
        try:
            return len(c) == 1
        except Exception:
            return True

    exact = {"sck", "qspi_sck", "spi_sck", "sck_o", "sck_int", "sck_w", "sck_q", "sck_r", "sck_out", "sck_reg"}
    for rank in range(3):
        pool = []
        for depth, path, n, c in cands:
            ln = n.lower()
            if "Hierarchy" in type(c).__name__:
                continue
            if rank == 0 and "usrcclko" in ln:
                pool.append((depth, path, c))
            elif rank == 1 and ln in exact:
                pool.append((depth, path, c))
            elif rank == 2 and is_sck_word(ln) and not any(w in ln for w in BAD_WORDS) and width_ok(c):
                pool.append((depth, path, c))
        if pool:
            pool.sort(key=lambda t: t[0])
            return pool[0][1], pool[0][2]
    names = [p for _, p, _, _ in cands][:200]
    raise AssertionError("cannot find the internal SCK (USRCCLKO) net; hierarchy: %s" % names)


class Bench:
    @classmethod
    async def create(cls, dut, jedec=None, sfdp=None, reset=True):
        b = cls()
        b.dut = dut
        b.clk = dut.CLK100MHZ
        b.half = H
        try:
            v = rd(dut.HALF)
            if v:
                b.half = v
        except Exception:
            pass
        try:
            ck = Clock(b.clk, 10, unit="ns")
        except TypeError:
            ck = Clock(b.clk, 10, units="ns")
        cocotb.start_soon(ck.start())
        dut.UART_TXD_IN.value = 1
        dut.QSPI_DQ1.value = 0
        dut.CPU_RESETN.value = 0
        b.flash = Flash(jedec or JEDEC_GOOD, sfdp or SFDP_GOOD)
        b.sck_path, b.sck = find_sck(dut)
        dut._log.info("SCK net: %s, HALF=%d" % (b.sck_path, b.half))
        b.cyc = 0
        b.rst_age = 0
        b.checking = False
        b.errors = []
        b.rxq = []
        b.rx_state = "idle"
        b.rx_cnt = 0
        b.rx_bits = 0
        b.rx_sh = 0
        b.release_cyc = 0
        b.last_dq1 = None
        b.async_view = None
        cocotb.start_soon(b._mon())
        if reset:
            await b.reset()
        return b

    def set_flash(self, jedec, sfdp):
        self.flash.jedec = list(jedec)
        self.flash.sfdp = list(sfdp)

    async def _mon(self):
        d = self.dut
        while True:
            await RisingEdge(self.clk)
            self.cyc += 1
            rstn = rd(d.CPU_RESETN)
            csn, sck, dq0 = rd(d.QSPI_CSN), rd(self.sck), rd(d.QSPI_DQ0)
            dq2, dq3 = rd(d.QSPI_DQ2), rd(d.QSPI_DQ3)
            if rstn == 0:
                self.rst_age += 1
                if self.rst_age >= 2:
                    self.checking = True
                    if csn != 1:
                        self.errors.append("cyc %d: CSN not high in reset (%r)" % (self.cyc, csn))
                    if sck != 0:
                        self.errors.append("cyc %d: SCK not low in reset (%r)" % (self.cyc, sck))
            else:
                self.rst_age = 0
            if self.checking:
                if dq2 != 0:
                    self.errors.append("cyc %d: QSPI_DQ2 = %r, expected 0" % (self.cyc, dq2))
                if dq3 != 1:
                    self.errors.append("cyc %d: QSPI_DQ3 = %r, expected 1" % (self.cyc, dq3))
            if rstn == 0:
                self.rx_state = "idle"
            else:
                self._uart_rx(rd(d.UART_RXD_OUT))
                out = self.flash.update(self.cyc, csn, sck, dq0)
                if out != self.last_dq1:
                    d.QSPI_DQ1.value = out
                    self.last_dq1 = out

    def _uart_rx(self, rxd):
        s = self.rx_state
        if s == "idle":
            if rxd == 0:
                self.rx_state, self.rx_cnt = "start", 0
        elif s == "start":
            self.rx_cnt += 1
            if self.rx_cnt == CPB // 2:
                if rxd == 0:
                    self.rx_state, self.rx_cnt, self.rx_bits, self.rx_sh = "data", 0, 0, 0
                else:
                    self.rx_state = "idle"
        elif s == "data":
            self.rx_cnt += 1
            if self.rx_cnt == CPB:
                self.rx_cnt = 0
                self.rx_sh |= (1 if rxd else 0) << self.rx_bits
                self.rx_bits += 1
                if self.rx_bits == 8:
                    self.rx_state, self.rx_cnt = "stop", 0
        elif s == "stop":
            self.rx_cnt += 1
            if self.rx_cnt == CPB:
                if rxd == 1:
                    self.rxq.append(self.rx_sh)
                else:
                    self.errors.append("UART framing error on response")
                self.rx_state = "idle"

    async def reset(self, hold=4, mid_cycle=True):
        if mid_cycle:
            await RisingEdge(self.clk)
            await Timer(3, "ns")
        self.dut.CPU_RESETN.value = 0
        self.flash.reset()
        self.last_dq1 = None
        self.rst_age = 0
        self.rxq.clear()
        self.rx_state = "idle"
        await Timer(2, "ns")
        # asynchronous effect: outputs are in their reset state before any clock edge
        self.async_view = (rd(self.dut.QSPI_CSN), rd(self.sck), rd(self.dut.QSPI_DQ2), rd(self.dut.QSPI_DQ3))
        await ClockCycles(self.clk, hold)
        await Timer(3, "ns")
        self.dut.CPU_RESETN.value = 1
        self.release_cyc = self.cyc
        await ClockCycles(self.clk, 1)

    async def idle(self, n):
        await ClockCycles(self.clk, n)

    async def uart_send(self, data):
        for byte in data:
            bits = [0] + [(byte >> i) & 1 for i in range(8)] + [1]
            for bit in bits:
                self.dut.UART_TXD_IN.value = bit
                await ClockCycles(self.clk, CPB)

    async def xfer(self, cmd, addr, data=0):
        body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
        chk = 0
        for x in body:
            chk ^= x
        self.rxq.clear()
        await self.uart_send(bytes([0xA5]) + body + bytes([chk]))
        n = 0
        while len(self.rxq) < 7:
            await ClockCycles(self.clk, 4)
            n += 1
            assert n < 60 * CPB, "no response from the shell"
        r = bytes(self.rxq[:7])
        assert r[0] == 0x5A, "response sync %02x" % r[0]
        x = 0
        for c in r[1:6]:
            x ^= c
        assert x == r[6], "response checksum"
        await ClockCycles(self.clk, CPB)
        return r[1], int.from_bytes(r[2:6], "little")

    async def rreg(self, off):
        st, val = await self.xfer(0x01, WIN + off)
        assert st == 0, "read offset %#x status %d" % (off, st)
        return val

    async def wreg(self, off, val):
        st, _ = await self.xfer(0x02, WIN + off, val)
        assert st == 0, "write offset %#x status %d" % (off, st)

    async def wait_done(self, base, n=2):
        for _ in range(900 * self.half // 4):
            if len(self.flash.txns) >= base + n and self.flash.cur is None:
                break
            await ClockCycles(self.clk, 4)
        else:
            assert False, "run did not finish: %d transactions" % (len(self.flash.txns) - base)
        await ClockCycles(self.clk, 20)

    async def start(self, value=1):
        await self.wreg(0, value)

    def assert_clean(self):
        errs = self.errors + self.flash.errors
        assert not errs, "monitor errors: %s" % errs[:8]

    def check_timing(self):
        """SCK half period == HALF, rises spaced 2*HALF, CSN framing (REQ-11, REQ-12)."""
        fl = self.flash
        ed = fl.edges
        assert ed, "SCK never toggled"
        for i in range(len(ed) - 1):
            (c0, v0), (c1, v1) = ed[i], ed[i + 1]
            if v0 == 1:
                assert c1 - c0 == self.half, "SCK high %d cycles, HALF=%d" % (c1 - c0, self.half)
            else:
                assert c1 - c0 >= self.half, "SCK low %d cycles, HALF=%d" % (c1 - c0, self.half)
        sc = fl.startup_cycles
        for i in range(len(sc) - 1):
            assert sc[i + 1] - sc[i] == 2 * self.half, "start-up SCK period"
        for t in fl.txns:
            r = t["rises"]
            for i in range(len(r) - 1):
                assert r[i + 1] - r[i] == 2 * self.half, "SCK period inside a transaction"
            assert t["rises"][0] > t["start"], "CSN must fall before the first SCK rise"
            assert t["end"] > t["falls"][-1], "CSN must rise after the last SCK fall"
        self.assert_clean()

    def check_run_trace(self, base, exp):
        """Frames on QSPI_DQ0/CSN of one run against the model's (REQ-03, REQ-04, REQ-10)."""
        tx = self.flash.txns[base:base + 2]
        assert len(tx) == 2, "expected 2 transactions, saw %d" % len(tx)
        assert len(tx[0]["bits"]) == 32, "JEDEC read is %d SCK periods" % len(tx[0]["bits"])
        assert len(tx[1]["bits"]) == 168, "SFDP read is %d SCK periods" % len(tx[1]["bits"])
        for t, e in zip(tx, exp["txns"]):
            assert t["bits"][:32] == e["bits"][:32], "command/address bits differ from model"
        cmds = []
        for t in tx:
            c = 0
            for x in t["bits"][:8]:
                c = (c << 1) | x
            cmds.append(c)
        assert cmds == [0x9F, 0x5A], "command bytes %s" % [hex(c) for c in cmds]
        assert tx[1]["bits"][8:32] == [0] * 24, "SFDP address not 0x000000"

    async def check_regs(self, jedec, sfdp, exp):
        wsf = words(sfdp)
        assert await self.rreg(1) == exp["status"]
        assert await self.rreg(2) == exp["id"] == (jedec[0] << 16) | (jedec[1] << 8) | jedec[2]
        for i in range(4):
            v = await self.rreg(3 + i)
            assert v == exp["sfdp"][i] == wsf[i], "SFDP%d %#x != %#x" % (i, v, wsf[i])

    async def full_run(self, jedec, sfdp, check_busy=True, extra_starts=0):
        """start, check BUSY, wait, compare everything with the model."""
        self.set_flash(jedec, sfdp)
        exp = model_snapshot(self.half, jedec, sfdp)
        base = len(self.flash.txns)
        await self.start()
        if check_busy:
            st = await self.rreg(1)
            assert len(self.flash.txns) < base + 2, "bench: run ended before BUSY was read"
            assert st == exp["after_start"] == 1, "STATUS after start %#x" % st
        for _ in range(extra_starts):
            await self.start()
        await self.wait_done(base)
        await self.check_regs(jedec, sfdp, exp)
        self.check_run_trace(base, exp)
        assert len(self.flash.txns) == base + 2, "extra transactions"
        return exp


# ---------------------------------------------------------------- tests

# req: REQ-06, REQ-07, REQ-08, REQ-20, REQ-24, REQ-25, REQ-18
@cocotb.test()
async def test_smoke_reset_values(dut):
    b = await Bench.create(dut)
    assert b.async_view == (1, 0, 0, 1), "reset view csn,sck,dq2,dq3 = %s" % (b.async_view,)
    await b.idle(30 * b.half)
    for off in range(0, 7):
        assert await b.rreg(off) == 0, "reset value of offset %d" % off
    assert not b.flash.txns and b.flash.cur is None
    assert rd(dut.QSPI_CSN) == 1
    b.assert_clean()


# req: REQ-13, REQ-14, REQ-15, REQ-16, REQ-29
@cocotb.test()
async def test_interface_names(dut):
    nm = str(getattr(dut, "_name", ""))
    assert nm.endswith("t2_qspi_sfdp_top"), nm
    for p in ["CLK100MHZ", "CPU_RESETN", "UART_RXD_OUT", "UART_TXD_IN", "QSPI_CSN",
              "QSPI_DQ0", "QSPI_DQ1", "QSPI_DQ2", "QSPI_DQ3"]:
        assert hasattr(dut, p), "missing port " + p
    b = await Bench.create(dut)
    for p, want in (("CLKS_PER_BIT", CPB), ("HALF", None)):
        try:
            v = int(getattr(dut, p).value)
            if want is not None:
                assert v == want, "parameter %s = %d" % (p, v)
        except AttributeError:
            dut._log.info("parameter %s not visible" % p)
    # shell identification: DESIGN_ID is a parameter, with no design register for it
    st, v = await b.xfer(0x01, 0x00)
    assert st == 0 and v == 0x53464450, "DESIGN_ID %#x" % v
    assert await b.rreg(0x18) == 0   # no CONTROL register at offset 0x18
    b.assert_clean()


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-08, REQ-09, REQ-10, REQ-17, REQ-19, REQ-27, REQ-26, REQ-32
@cocotb.test()
async def test_full_run_sfdp(dut):
    b = await Bench.create(dut)
    await b.idle(40 * b.half)
    fl = b.flash
    assert fl.startup_rises == SU, "start-up SCK cycles %d" % fl.startup_rises
    exp = await b.full_run(JEDEC_GOOD, SFDP_GOOD)
    assert exp["status"] == 0b110
    assert await b.rreg(1) == 0b110
    assert fl.startup_at_txn == SU and fl.startup_at_txn >= 3
    b.check_timing()


# req: REQ-04, REQ-05, REQ-11, REQ-12, REQ-03, REQ-10
@cocotb.test()
async def test_spi_signalling_timing(dut):
    b = await Bench.create(dut)
    assert not hasattr(dut, "QSPI_SCK"), "SCK must not be a top-level port"
    await b.full_run(JEDEC_GOOD, SFDP_GOOD, check_busy=False)
    b.check_timing()
    ed = b.flash.edges
    hi = [ed[i + 1][0] - ed[i][0] for i in range(len(ed) - 1) if ed[i][1] == 1]
    assert set(hi) == {b.half}, "SCK high durations %s" % sorted(set(hi))
    if b.half == 10:
        assert b.flash.startup_cycles[1] - b.flash.startup_cycles[0] == 20  # 5 MHz at default HALF
    # CSN is high and SCK low when no transaction is running
    assert rd(dut.QSPI_CSN) == 1 and rd(b.sck) == 0


# req: REQ-09, REQ-02, REQ-08
@cocotb.test()
async def test_sig_ok_variants(dut):
    b = await Bench.create(dut)
    await b.idle(40 * b.half)
    variants = []
    for k in range(4):                      # each signature byte wrong in turn
        s = list(SFDP_GOOD)
        s[k] ^= 0x01 << k
        variants.append(s)
    variants.append(list(SFDP_GOOD[4:8] + SFDP_GOOD[0:4] + SFDP_GOOD[8:]))   # signature in SFDP1
    variants.append([0x00] * 16)
    variants.append([0xFF] * 16)
    for s in variants:
        exp = await b.full_run([0xEF, 0x40, 0x18], s)
        assert exp["status"] == 0b010, "model: SIG_OK must be 0"
        assert (await b.rreg(1)) >> 2 == 0
    await b.full_run(JEDEC_GOOD, SFDP_GOOD)
    assert await b.rreg(1) == 0b110
    b.assert_clean()


# req: REQ-30, REQ-31, REQ-01, REQ-02, REQ-27, REQ-08
@cocotb.test()
async def test_repeat_start(dut):
    b = await Bench.create(dut)
    await b.idle(40 * b.half)
    await b.full_run(JEDEC_GOOD, SFDP_GOOD)
    assert await b.rreg(1) == 0b110
    # second start after done: DONE and SIG_OK clear (full_run checks STATUS==BUSY only), both reads again
    await b.full_run([0xC2, 0x20, 0x17], [0x11] * 16)
    assert await b.rreg(1) == 0b010
    await b.full_run(JEDEC_GOOD, SFDP_GOOD)
    assert await b.rreg(1) == 0b110
    assert len(b.flash.txns) == 6
    b.check_timing()


# req: REQ-28, REQ-27, REQ-20, REQ-01
@cocotb.test()
async def test_start_ignored_while_busy(dut):
    b = await Bench.create(dut)
    await b.idle(40 * b.half)
    # writes that must not start a run: bit 0 clear
    await b.wreg(0, 0)
    await b.wreg(0, 0xFFFFFFFE)
    await b.idle(5 * b.half)
    assert not b.flash.txns and b.flash.cur is None
    assert await b.rreg(1) == 0
    # a start followed by another start inside the run: exactly one pair of transactions
    await b.full_run(JEDEC_GOOD, SFDP_GOOD, extra_starts=1)
    await b.idle(60 * b.half)
    assert len(b.flash.txns) == 2, "ignored start produced a run"
    assert await b.rreg(1) == 0b110
    # restart after done with other bits set as well: bit 0 is the start bit
    await b.start(0xFFFFFFFF)
    await b.wait_done(2)
    assert len(b.flash.txns) == 4
    await b.idle(60 * b.half)
    assert len(b.flash.txns) == 4
    b.assert_clean()


# req: REQ-20, REQ-21, REQ-22, REQ-08, REQ-29, REQ-17, REQ-19
@cocotb.test()
async def test_register_access(dut):
    b = await Bench.create(dut)
    await b.idle(40 * b.half)
    assert await b.rreg(0) == 0
    for off in (1, 2, 3, 4, 5, 6):      # writes to RO registers are ignored
        await b.wreg(off, 0xFFFFFFFF)
    for off in (0x07, 0x08, 0x18, 0x40, 0x7F):   # unmapped writes ignored
        await b.wreg(off, 0xFFFFFFFF)
        await b.wreg(off, 1)
    for off in (1, 2, 3, 4, 5, 6, 7, 0x18, 0x7F):
        assert await b.rreg(off) == 0, "offset %#x" % off
    await b.idle(10 * b.half)
    assert not b.flash.txns and b.flash.cur is None, "a write other than CTRL bit0 started a run"
    jedec = [0xFF, 0xA5, 0x5A]
    sfdp = [0xFF - i for i in range(16)]
    await b.full_run(jedec, sfdp)
    assert await b.rreg(0) == 0                     # CTRL reads 0 even after a start
    snap = [await b.rreg(o) for o in range(0, 7)]
    for off in (1, 2, 3, 4, 5, 6):
        await b.wreg(off, 0x12345678)
        await b.wreg(off, 0)
    for off in (0x07, 0x18, 0x7F):
        await b.wreg(off, 1)
    snap2 = [await b.rreg(o) for o in range(0, 7)]
    assert snap == snap2, "RO register changed by a write"
    assert snap[1] & ~0x7 == 0 and snap[2] >> 24 == 0
    for off in (0x07, 0x08, 0x0F, 0x10, 0x18, 0x1F, 0x40, 0x7E, 0x7F):
        assert await b.rreg(off) == 0, "unmapped offset %#x" % off
    assert len(b.flash.txns) == 2, "unmapped/RO write started a run"
    b.assert_clean()


# req: REQ-23, REQ-24, REQ-25, REQ-26, REQ-32, REQ-01, REQ-02, REQ-27
@cocotb.test()
async def test_reset_behaviour(dut):
    b = await Bench.create(dut)
    fl = b.flash
    await b.idle(40 * b.half)
    assert fl.startup_rises == SU and not fl.txns
    assert all(fl.startup_cycles[i + 1] - fl.startup_cycles[i] == 2 * b.half for i in range(SU - 1))
    # (a) asynchronous reset in the middle of the first transaction
    b.set_flash(JEDEC_GOOD, SFDP_GOOD)
    await b.start()
    for _ in range(2000 * b.half):
        if fl.cur is not None and len(fl.cur["bits"]) >= 12:
            break
        await ClockCycles(b.clk, 1)
    else:
        assert False, "transaction never started"
    await b.reset(hold=3)
    assert b.async_view == (1, 0, 0, 1), "async reset view %s" % (b.async_view,)
    await b.idle(40 * b.half)
    assert fl.startup_rises == SU and not fl.txns and fl.cur is None, "start-up after reset or run restarted"
    for off in range(1, 7):
        assert await b.rreg(off) == 0, "register %d not reset" % off
    # (b) complete run, then reset with non-zero registers
    await b.full_run(JEDEC_GOOD, SFDP_GOOD)
    assert await b.rreg(3) == 0x50444653
    await b.reset(hold=2, mid_cycle=False)
    assert b.async_view[0] == 1 and b.async_view[1] == 0
    await b.idle(40 * b.half)
    for off in range(1, 7):
        assert await b.rreg(off) == 0, "register %d not reset after run" % off
    assert fl.startup_rises == SU
    # (c) reset during the second transaction, then a new complete run
    b.set_flash(JEDEC_GOOD, SFDP_GOOD)
    await b.start()
    for _ in range(3000 * b.half):
        if fl.txns and fl.cur is not None and len(fl.cur["bits"]) >= 60:
            break
        await ClockCycles(b.clk, 1)
    else:
        assert False, "second transaction never reached"
    await b.reset(hold=5)
    assert b.async_view == (1, 0, 0, 1)
    await b.idle(40 * b.half)
    assert await b.rreg(1) == 0 and await b.rreg(3) == 0 and await b.rreg(2) == 0
    await b.full_run(JEDEC_GOOD, SFDP_GOOD)
    assert fl.startup_at_txn == SU
    b.assert_clean()


# req: REQ-01, REQ-02, REQ-03, REQ-08, REQ-09, REQ-10, REQ-17, REQ-19, REQ-20, REQ-21, REQ-22, REQ-27, REQ-28, REQ-30, REQ-31
@cocotb.test()
async def test_random_traffic(dut):
    seed = int(getattr(cocotb, "RANDOM_SEED", 1) or 1)
    rnd = random.Random(seed)
    dut._log.info("random seed %d" % seed)
    b = await Bench.create(dut)
    await b.idle(40 * b.half)
    for it in range(6):
        jedec = [rnd.choice([0x00, 0x01, 0xEF, 0xFF, rnd.randrange(256)]) for _ in range(3)]
        cls = rnd.choice(["good", "good", "rand", "onebit"])
        if cls == "good":
            sfdp = SIG + [rnd.randrange(256) for _ in range(12)]
        elif cls == "rand":
            sfdp = [rnd.randrange(256) for _ in range(16)]
        else:
            sfdp = SIG + [rnd.randrange(256) for _ in range(12)]
            k = rnd.randrange(32)
            sfdp[k // 8] ^= 1 << (k % 8)
        b.set_flash(jedec, sfdp)
        exp = model_snapshot(b.half, jedec, sfdp)
        base = len(b.flash.txns)
        await b.start(rnd.choice([1, 3, 0xFFFFFFFF, 0x80000001, 0x101]))
        assert await b.rreg(1) == 1
        if rnd.random() < 0.7:                        # one operation while busy: ignored
            op = rnd.choice(["start", "ro", "unmapped", "read"])
            if op == "start":
                await b.start()
            elif op == "ro":
                await b.wreg(rnd.randrange(1, 7), rnd.getrandbits(32))
            elif op == "unmapped":
                await b.wreg(rnd.randrange(7, 0x80), rnd.getrandbits(32))
            else:
                await b.rreg(rnd.randrange(0, 0x80))
        await b.wait_done(base)
        assert len(b.flash.txns) == base + 2
        order = list(range(0, 0x10))
        rnd.shuffle(order)
        wsf = words(sfdp)
        for off in order:
            v = await b.rreg(off)
            if off == 1:
                assert v == exp["status"]
            elif off == 2:
                assert v == exp["id"]
            elif 3 <= off <= 6:
                assert v == exp["sfdp"][off - 3] == wsf[off - 3]
            else:
                assert v == 0, "offset %#x = %#x" % (off, v)
        b.check_run_trace(base, exp)
        await b.idle(rnd.randrange(0, 20 * b.half))
    b.check_timing()
