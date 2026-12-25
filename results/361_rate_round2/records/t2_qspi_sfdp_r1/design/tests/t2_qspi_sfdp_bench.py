"""cocotb bench for t2_qspi_sfdp_top.

The design is driven only through the test shell's UART (window registers at 0x80+offset).  A flash model sits on
the QSPI pins: it follows SCK (found by name in the hierarchy, USRCCLKO of the STARTUPE2 path) and drives
QSPI_DQ1.  If SCK cannot be found in the hierarchy, an SCK is synthesised from the CSN fall (period 2*HALF),
and the exact-waveform checks are skipped (the rise count, command bytes and the register values still check).

Registers of the design keep their values across tests of one simulation (reset model: reprogram), so the bench
keeps a scoreboard (STATE) of what the registers must hold, and compares with the reference model as well.

Ambiguity named: "ID and SFDP registers keep old values until the new transaction finishes".  Reading A: ID changes
at the end of transaction 1.  Reading B: ID changes at the end of transaction 2.  The bench asserts only what both
allow: old value before the end of transaction 1, new value after the end of transaction 2, old or new between.
"""
import inspect
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import ClockCycles, FallingEdge, First, RisingEdge, Timer  # noqa: E402

HALF = int(os.environ.get("T2_HALF", "10"))
CPB = int(os.environ.get("T2_CPB", "16"))
SIG = 0x50444653

STATE = {"id": 0, "sfdp": [0, 0, 0, 0], "done": False, "model": None, "flows": 0}


def rd(sig):
    try:
        return int(sig.value)
    except Exception:
        return None


def bits_of(bs):
    return [(b >> (7 - i)) & 1 for b in bs for i in range(8)]


def exp_regs(idb, sf):
    idv = (idb[0] << 16) | (idb[1] << 8) | idb[2]
    words = [int.from_bytes(bytes(sf[4 * i:4 * i + 4]), "little") for i in range(4)]
    return idv, words, int(words[0] == SIG)


def expected_reg(off):
    if off == 1:
        return (2 | ((1 if STATE["sfdp"][0] == SIG else 0) << 2)) if STATE["done"] else 0
    if off == 2:
        return STATE["id"]
    if 3 <= off <= 6:
        return STATE["sfdp"][off - 3]
    return 0


def get_model():
    if STATE["model"] is None:
        STATE["model"] = Model(HALF=HALF)
        STATE["model"].reset()
    return STATE["model"]


def model_flow(idb, sf):
    """Run the reference model through one whole read with the same flash data; return its registers."""
    m = get_model()
    if not (hasattr(m, "rx") and hasattr(m, "txn")):
        return None
    sid, ssf = bits_of(idb), bits_of(sf)
    m.write_reg(0, 1)
    for _ in range(400000):
        s = sid if m.txn == 1 else ssf
        n = len(m.rx)
        m.step({"QSPI_DQ1": s[n] if n < len(s) else 0})
        if not (m.read_reg(1) & 1):
            break
    return {o: m.read_reg(o) for o in range(7)}


def start_clock(dut):
    c = Clock(dut.CLK100MHZ, 10, "ns")
    r = c.start()
    if inspect.iscoroutine(r):
        cocotb.start_soon(r)


def _kids(h):
    try:
        if hasattr(h, "values"):
            return list(h.values())
    except Exception:
        pass
    try:
        return list(h)
    except Exception:
        return []


def find_sck(dut):
    """Search the hierarchy for the SPI clock net (USRCCLKO of the STARTUPE2 path)."""
    level = [dut]
    found = {}
    count = 0
    for _depth in range(5):
        nxt = []
        for h in level:
            for c in _kids(h):
                count += 1
                if count > 4000:
                    break
                name = str(getattr(c, "_name", None) or getattr(c, "name", "")).split(".")[-1].lower()
                try:
                    int(c.value)
                    readable = True
                except Exception:
                    readable = False
                    nxt.append(c)
                if readable:
                    if "usrcclko" in name:
                        found.setdefault(0, c)
                    elif name in ("sck", "sclk", "spi_sck", "spi_clk", "qspi_sck"):
                        found.setdefault(1, c)
        level = nxt
    for k in (0, 1):
        if k in found:
            return found[k]
    return None


class Flash:
    def __init__(self, env):
        self.env = env
        self.id_bits = bits_of([0, 0, 0])
        self.sf_bits = bits_of([0] * 16)
        self.txns = []
        self.cur = None
        self.garbage = None

    def load(self, idb, sf):
        self.id_bits = bits_of(idb)
        self.sf_bits = bits_of(sf)

    def _drive_after_fall(self, rec):
        n = len(rec["rise"])
        v = 0
        if n >= 8 and all(b in (0, 1) for b in rec["mb"][:8]):
            cmd = int("".join(str(b) for b in rec["mb"][:8]), 2)
            ds = {0x9F: 8, 0x5A: 40}.get(cmd)
            if ds is not None and n >= ds:
                j = n - ds
                st = self.id_bits if cmd == 0x9F else self.sf_bits
                v = st[j] if j < len(st) else 0
        self.env.dut.QSPI_DQ1.value = v

    async def proc(self):
        env = self.env
        d = env.dut
        H = HALF
        prev_csn, prev_sck, e, hirun = 1, 0, 0, 0
        while True:
            await RisingEdge(env.clk)
            env.cycle += 1
            cyc = env.cycle
            csn = rd(d.QSPI_CSN)
            mosi = rd(d.QSPI_DQ0)
            if cyc > 6:
                if rd(d.QSPI_DQ2) != 0:
                    env.viol.append("QSPI_DQ2 not 0 at cycle %d" % cyc)
                if rd(d.QSPI_DQ3) != 1:
                    env.viol.append("QSPI_DQ3 not 1 at cycle %d" % cyc)
                if csn is None:
                    env.viol.append("QSPI_CSN unknown at cycle %d" % cyc)
            if csn is None:
                continue
            if csn == 0:
                if prev_csn == 1:
                    e = 0
                    self.cur = {"start": cyc, "rise": [], "fall": [], "mb": [], "m": [], "s": [], "end": None,
                                "sck0": rd(env.sck_sig) if env.sck_sig is not None else 0}
                    d.QSPI_DQ1.value = 0
                if env.sck_sig is not None:
                    sck = rd(env.sck_sig) or 0
                else:
                    sck = 1 if (e % (2 * H)) >= H else 0
                rec = self.cur
                rec["m"].append(mosi)
                rec["s"].append(sck)
                if sck == 1 and prev_sck == 0:
                    rec["rise"].append(cyc)
                    rec["mb"].append(mosi)
                elif sck == 0 and prev_sck == 1:
                    rec["fall"].append(cyc)
                    self._drive_after_fall(rec)
                hirun = 0
                e += 1
            else:
                sck = (rd(env.sck_sig) or 0) if env.sck_sig is not None else 0
                if prev_csn == 0 and self.cur is not None:
                    self.cur["end"] = cyc
                    self.txns.append(self.cur)
                    self.cur = None
                hirun += 1
                if hirun >= 3 and sck == 1:
                    env.viol.append("SCK high while CSN high at cycle %d" % cyc)
                d.QSPI_DQ1.value = self.garbage.getrandbits(1) if self.garbage is not None else 0
            prev_csn, prev_sck = csn, sck


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.clk = dut.CLK100MHZ
        self.cycle = 0
        self.viol = []
        self.sck_sig = None
        self.flash = Flash(self)

    def finish(self):
        assert not self.viol, "; ".join(self.viol[:5])

    async def send_byte(self, b):
        for v in [0] + [(b >> i) & 1 for i in range(8)] + [1]:
            self.dut.UART_TXD_IN.value = v
            await ClockCycles(self.clk, CPB)

    async def recv_frame(self):
        out = []
        for k in range(7):
            # the receiver task starts before the 8-byte request is sent (80 bit times), so the wait for the
            # first response byte must cover the request time plus the shell's reply latency
            wait = CPB * 10 * (200 if k == 0 else 20)
            await First(FallingEdge(self.dut.UART_RXD_OUT), Timer(wait, "ns"))
            assert rd(self.dut.UART_RXD_OUT) == 0, "no UART response byte %d" % k
            await ClockCycles(self.clk, CPB + CPB // 2)
            v = 0
            for i in range(8):
                b = rd(self.dut.UART_RXD_OUT)
                assert b in (0, 1), "UART_RXD_OUT unknown"
                v |= b << i
                await ClockCycles(self.clk, CPB)
            assert rd(self.dut.UART_RXD_OUT) == 1, "UART stop bit low"
            out.append(v)
        return out

    async def xfer(self, cmd, addr, data=0):
        body = bytes([cmd, addr]) + (data & 0xFFFFFFFF).to_bytes(4, "little")
        chk = 0
        for b in body:
            chk ^= b
        req = bytes([0xA5]) + body + bytes([chk])
        task = cocotb.start_soon(self.recv_frame())
        for b in req:
            await self.send_byte(b)
        te = self.cycle
        fr = await task
        assert fr[0] == 0x5A, "response sync %02x" % fr[0]
        x = 0
        for b in fr[1:6]:
            x ^= b
        assert x == fr[6], "response checksum"
        await ClockCycles(self.clk, 2 * CPB)
        return fr[1], int.from_bytes(bytes(fr[2:6]), "little"), te

    async def read(self, addr):
        st, d, te = await self.xfer(1, addr)
        assert st == 0, "read 0x%02x status %d" % (addr, st)
        return d, te

    async def write(self, addr, val):
        st, d, te = await self.xfer(2, addr, val)
        return st, d, te

    async def idle(self, n):
        await ClockCycles(self.clk, n)


async def setup(dut):
    dut.CPU_RESETN.value = 1
    dut.UART_TXD_IN.value = 1
    dut.QSPI_DQ1.value = 0
    start_clock(dut)
    env = Env(dut)
    env.sck_sig = find_sck(dut)
    cocotb.start_soon(env.flash.proc())
    await ClockCycles(dut.CLK100MHZ, 10)
    dut._log.info("SCK net %s; HALF=%d CPB=%d" % ("found" if env.sck_sig is not None else "NOT found (synthetic)",
                                                  HALF, CPB))
    return env


def check_log(env, te0):
    fl = env.flash
    H = HALF
    real = env.sck_sig is not None
    assert len(fl.txns) == 2, "expected 2 transactions, saw %d" % len(fl.txns)
    t1, t2 = fl.txns
    for t in (t1, t2):
        assert t["end"] is not None
        assert all(b in (0, 1) for b in t["mb"]), "MOSI unknown at a rising edge"
        assert t["sck0"] == 0, "SCK not low at CSN fall"
    cmd1 = int("".join(str(b) for b in t1["mb"][:8]), 2)
    cmd2 = int("".join(str(b) for b in t2["mb"][:8]), 2)
    assert cmd1 == 0x9F, "txn1 command %02x" % cmd1
    assert cmd2 == 0x5A, "txn2 command %02x" % cmd2
    assert len(t1["rise"]) == 32, "txn1 SCK rises %d" % len(t1["rise"])
    assert len(t2["rise"]) == 40 + 128, "txn2 SCK rises %d" % len(t2["rise"])
    assert t2["mb"][8:32] == [0] * 24, "address bits not zero"
    # start to CSN fall (busy within 2 cycles of the start; the SPI starts promptly)
    lat = t1["start"] - te0
    assert -CPB <= lat <= CPB + 4 * H + 40, "start to CSN fall %d cycles" % lat
    for t, n in ((t1, 32), (t2, 168)):
        w = t["end"] - t["start"]
        assert n * 2 * H <= w <= n * 2 * H + 4 * H + 10, "CSN low %d cycles for %d bits" % (w, n)
    gap = t2["start"] - t1["end"]
    assert 1 <= gap <= 8 * H + 60, "gap between transactions %d" % gap
    if real:
        for t in (t1, t2):
            r, f = t["rise"], t["fall"]
            for i in range(len(r) - 1):
                assert r[i + 1] - r[i] == 2 * H, "SCK period %d" % (r[i + 1] - r[i])
            for i in range(min(len(r), len(f))):
                assert f[i] - r[i] == H, "SCK high time %d" % (f[i] - r[i])
            for i in range(min(len(r) - 1, len(f))):
                assert r[i + 1] - f[i] == H, "SCK low time %d" % (r[i + 1] - f[i])
            assert 0 < r[0] - t["start"] <= 4 * H + 10
            assert t["end"] - f[-1] <= 2 * H + 10
            for c in r:
                i = c - t["start"]
                lo, hi = max(0, i - (H - 3)), min(len(t["m"]), i + H - 2)
                seg = t["m"][lo:hi]
                assert len(set(seg)) == 1, "MOSI not stable around a rising SCK edge"


async def run_flow(env, idb, sf, hook=None):
    fl = env.flash
    fl.load(idb, sf)
    fl.txns = []
    old_id, old_sf = STATE["id"], list(STATE["sfdp"])
    old_sig = int(old_sf[0] == SIG)
    eid, ew, esig = exp_regs(idb, sf)
    mexp = model_flow(idb, sf)
    st, _, te0 = await env.write(0x80, 1)
    assert st == 0
    if hook is not None:
        await hook(env)
    polls = []
    seq = [2, 1, 3, 1, 6, 1, 2, 1, 4, 1, 5, 1]
    i, done = 0, False
    while i < 90 and not done:
        off = seq[i] if i < len(seq) else 1
        v, te = await env.read(0x80 + off)
        polls.append((off, v, te))
        if off == 1 and (v & 3) == 2:
            done = True
        i += 1
    assert done, "DONE never seen"
    final = {}
    for off in (1, 2, 3, 4, 5, 6, 0):
        final[off], _ = await env.read(0x80 + off)
    await env.idle(200)
    check_log(env, te0)
    t1, t2 = env.flash.txns
    t1e, t2e = t1["end"], t2["end"]
    for off, v, te in polls:
        lo, hi = te - CPB - 2, te + 20
        if off == 1:
            assert v >> 3 == 0, "STATUS[31:3] = %x" % v
            busy, dn, sg = v & 1, (v >> 1) & 1, (v >> 2) & 1
            assert busy ^ dn == 1, "STATUS busy/done %x" % v
            if hi < t2e - 3:
                assert busy == 1 and dn == 0, "STATUS %x during the read" % v
                assert sg == old_sig, "SIG_OK changed early"
            elif lo > t2e + 10:
                assert busy == 0 and dn == 1 and sg == esig
            else:
                assert sg in (old_sig, esig)
        elif off == 2:
            assert v >> 24 == 0
            if hi < t1e - 3:
                assert v == old_id, "ID changed early %x" % v
            elif lo > t2e + 10:
                assert v == eid
            else:
                assert v in (old_id, eid)
        else:
            k = off - 3
            if hi < t2e - 3:
                assert v == old_sf[k], "SFDP%d changed early" % k
            elif lo > t2e + 10:
                assert v == ew[k]
            else:
                assert v in (old_sf[k], ew[k])
    assert final[1] == 2 | (esig << 2), "STATUS %x" % final[1]
    assert final[2] == eid, "ID %x != %x" % (final[2], eid)
    for k in range(4):
        assert final[3 + k] == ew[k], "SFDP%d %x != %x" % (k, final[3 + k], ew[k])
    assert final[0] == 0, "CTRL read %x" % final[0]
    if mexp is not None:
        assert mexp[1] == 2 | (esig << 2) and mexp[2] == eid and [mexp[3 + k] for k in range(4)] == ew, \
            "reference model disagrees with the spec oracle"
        for o in range(7):
            assert final[o] == mexp[o] or o == 0, "reg %d RTL %x model %x" % (o, final[o], mexp[o])
    STATE["id"], STATE["sfdp"], STATE["done"] = eid, ew, True
    STATE["flows"] += 1
    return {"te0": te0, "esig": esig}


def rand_data(rng, valid):
    idb = [rng.getrandbits(8) for _ in range(3)]
    sf = [rng.getrandbits(8) for _ in range(16)]
    if valid:
        sf[0:4] = [0x53, 0x46, 0x44, 0x50]
    elif sf[0:4] == [0x53, 0x46, 0x44, 0x50]:
        sf[0] ^= 1
    return idb, sf


def drng(salt=0):
    return random.Random((getattr(cocotb, "RANDOM_SEED", 1) or 1) * 7919 + salt)


# req: REQ-15, REQ-19, REQ-21, REQ-22, REQ-24, REQ-25, REQ-27, REQ-28, REQ-30, REQ-31, REQ-32, REQ-33
@cocotb.test()
async def test_reset_values(dut):
    env = await setup(dut)
    did, _ = await env.read(0x00)
    assert did == 0x53464450, "DESIGN_ID %08x" % did
    for off in range(0, 7):
        v, _ = await env.read(0x80 + off)
        assert v == expected_reg(off), "reg %d reset value %x" % (off, v)
    for off in (7, 8, 0x20, 0x7F):
        v, _ = await env.read(0x80 + off)
        assert v == 0
    assert rd(dut.QSPI_CSN) == 1
    await env.idle(2000)
    assert env.flash.txns == [] and env.flash.cur is None, "SPI activity without a start"
    assert rd(dut.QSPI_CSN) == 1
    env.finish()


# req: REQ-03, REQ-16, REQ-17, REQ-18
@cocotb.test()
async def test_top_interface(dut):
    env = await setup(dut)
    for n in ("CLK100MHZ", "CPU_RESETN", "UART_TXD_IN", "UART_RXD_OUT", "QSPI_CSN", "QSPI_DQ0", "QSPI_DQ1",
              "QSPI_DQ2", "QSPI_DQ3"):
        assert getattr(dut, n, None) is not None, "top port %s missing" % n
    try:
        assert int(dut.HALF.value) == HALF
    except AttributeError:
        pass
    if env.sck_sig is not None:
        assert rd(env.sck_sig) == 0, "SPI clock not idle low"
    await env.idle(50)
    env.finish()


# req: REQ-01, REQ-02, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-13, REQ-14, REQ-20, REQ-23, REQ-24, REQ-26, REQ-27
# req: REQ-29, REQ-36, REQ-37, REQ-38, REQ-28, REQ-30, REQ-31, REQ-32, REQ-11
@cocotb.test()
async def test_jedec_sfdp_sequence(dut):
    env = await setup(dut)
    # fixed vectors: a plausible flash with a valid SFDP header
    idb = [0xEF, 0x40, 0x18]
    sf = [0x53, 0x46, 0x44, 0x50, 0x06, 0x01, 0x01, 0xFF, 0x00, 0x06, 0x01, 0x10, 0x80, 0x00, 0x00, 0xFF]
    info = await run_flow(env, idb, sf)
    assert info["esig"] == 1
    v, _ = await env.read(0x83)
    assert v == 0x50444653
    env.finish()


# req: REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-20, REQ-26, REQ-29
@cocotb.test()
async def test_restart_keeps_old_values(dut):
    env = await setup(dut)
    rng = drng(1)
    a = rand_data(rng, True)
    b = rand_data(rng, False)
    await run_flow(env, *a)
    await run_flow(env, *b)  # polls check old values until finished, DONE cleared at start
    await run_flow(env, *a)
    env.finish()


# req: REQ-09, REQ-20
@cocotb.test()
async def test_start_while_busy_ignored(dut):
    env = await setup(dut)
    rng = drng(2)

    async def again(e):
        st, _, _ = await e.write(0x80, 1)
        assert st == 0

    await run_flow(env, *rand_data(rng, True), hook=again)
    await env.idle(3000)
    assert len(env.flash.txns) == 2 and env.flash.cur is None, "start while busy was not ignored"
    env.finish()


# req: REQ-19, REQ-20
@cocotb.test()
async def test_write_zero_no_start(dut):
    env = await setup(dut)
    for val in (0, 2, 0xFFFFFFFE, 0x80000000):
        st, _, _ = await env.write(0x80, val)
        assert st == 0
    await env.idle(3000)
    assert env.flash.txns == [] and env.flash.cur is None, "CTRL write without bit 0 started a read"
    v, _ = await env.read(0x81)
    assert v == expected_reg(1)
    v, _ = await env.read(0x80)
    assert v == 0
    env.finish()


# req: REQ-11, REQ-23, REQ-29
@cocotb.test()
async def test_sig_ok_variants(dut):
    env = await setup(dut)
    rng = drng(3)
    sig = [0x53, 0x46, 0x44, 0x50]
    cases = []
    for pos in (0, 3):
        idb, sf = rand_data(rng, True)
        sf[pos] ^= 1 << rng.randrange(8)
        cases.append((idb, sf))
    idb, sf = rand_data(rng, False)
    sf[0:4] = [0, 0, 0, 0]
    sf[4:8] = sig
    cases.append((idb, sf))
    idb, sf = rand_data(rng, True)
    cases.append((idb, sf))
    for idb, sf in cases:
        info = await run_flow(env, idb, sf)
        assert info["esig"] == int(sf[0:4] == sig)
    env.finish()


# req: REQ-12
@cocotb.test()
async def test_only_read_commands(dut):
    env = await setup(dut)
    rng = drng(4)
    await run_flow(env, *rand_data(rng, True))
    await env.idle(3000)
    for t in env.flash.txns:
        cmd = int("".join(str(b) for b in t["mb"][:8]), 2)
        assert cmd in (0x9F, 0x5A), "command byte %02x" % cmd
    assert [int("".join(str(b) for b in t["mb"][:8]), 2) for t in env.flash.txns] == [0x9F, 0x5A]
    assert env.flash.cur is None
    env.finish()


# req: REQ-21, REQ-22, REQ-25, REQ-28, REQ-30, REQ-31, REQ-32, REQ-33, REQ-34, REQ-35
@cocotb.test()
async def test_readonly_and_unmapped_writes(dut):
    env = await setup(dut)
    rng = drng(5)
    await run_flow(env, *rand_data(rng, True))
    n0 = len(env.flash.txns)
    for off in (1, 2, 3, 4, 5, 6, 7, 0x10, 0x7F):
        val = rng.choice([0xFFFFFFFF, 0, rng.getrandbits(32), 1])
        st, _, _ = await env.write(0x80 + off, val)
        assert st == 0
    for off in (1, 2, 3, 4, 5, 6, 7, 0x10, 0x7F, 0):
        v, _ = await env.read(0x80 + off)
        assert v == expected_reg(off), "reg %d changed by a write: %x" % (off, v)
    await env.idle(2000)
    assert len(env.flash.txns) == n0 and env.flash.cur is None
    env.finish()


# req: REQ-01, REQ-17
@cocotb.test()
async def test_cpu_resetn_unused(dut):
    env = await setup(dut)
    rng = drng(6)

    async def pulse(e):
        dut.CPU_RESETN.value = 0
        await ClockCycles(e.clk, 300)
        dut.CPU_RESETN.value = 1

    await run_flow(env, *rand_data(rng, True), hook=pulse)
    env.finish()


# req: REQ-04, REQ-05
@cocotb.test()
async def test_dq2_dq3_constant(dut):
    env = await setup(dut)
    rng = drng(7)
    env.flash.garbage = rng
    await run_flow(env, *rand_data(rng, False))
    await env.idle(500)
    assert rd(dut.QSPI_DQ2) == 0 and rd(dut.QSPI_DQ3) == 1
    env.finish()


async def idle_accesses(env, rng, n):
    for _ in range(n):
        off = rng.choice([0, 1, 2, 3, 4, 5, 6, 7, 8, 0x10, 0x3F, 0x40, 0x7F, rng.randrange(7, 128)])
        val = rng.choice([0, 1, 0xFFFFFFFF, rng.getrandbits(32)])
        if rng.random() < 0.5:
            if off == 0:
                val &= ~1
            st, _, _ = await env.write(0x80 + off, val)
            assert st == 0
        else:
            v, _ = await env.read(0x80 + off)
            assert v == expected_reg(off), "reg %d read %x expected %x" % (off, v, expected_reg(off))
    assert env.flash.cur is None


# req: REQ-01, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-20, REQ-24, REQ-27, REQ-33, REQ-34, REQ-35
@cocotb.test()
async def test_random_traffic(dut):
    env = await setup(dut)
    rng = drng(8)
    env.flash.garbage = rng
    for _ in range(3):
        idb, sf = rand_data(rng, rng.random() < 0.5)

        async def hook(e, rng=rng):
            off = rng.choice([0, 1, 2, 3, 6, 7, 0x20, 0x7F])
            val = rng.getrandbits(32) | (1 if off == 0 else 0)
            st, _, _ = await e.write(0x80 + off, val)  # CTRL start while busy and RO writes are ignored
            assert st == 0

        n_before = len(env.flash.txns)
        await idle_accesses(env, rng, 3)
        assert len(env.flash.txns) == n_before
        await run_flow(env, idb, sf, hook=hook)
    await idle_accesses(env, rng, 3)
    env.finish()
