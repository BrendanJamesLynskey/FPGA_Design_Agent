"""cocotb bench for p6_glitchfree_mux_core, checked against model.py (blind model).

Timing notes
- The model's switch latency (SWITCH_CYCLES = 3) is an assumption; the RTL's real handshake length differs.  So
  the model is compared on everything that does not depend on that latency (static registers, settled values,
  counts within tolerance).  Switch timing is checked against the spec text, not against the model.
- Where the model aborts a switch when SEL is written back (sel == active), the spec (REQ-40) says a switch in
  progress is never aborted; the bench asserts the spec reading in test_sel_queue_in_switch.
- Clock periods are scaled (A = 200 ns, B = 32 ns) so the ratio is exactly 156.25/25 = 6.25 on integer ns.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

SCRATCH, SEL, STATUS, BDIV, GATE, FCTRL, FSTAT, FCNT, ERRS, MCNT, SWCNT, SNAP = (
    0x08, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28, 0x2C, 0x30, 0x34, 0x38)
GATE_DEFAULT = 25000000
M32 = 0xFFFFFFFF


def hname(h):
    n = getattr(h, "_name", None) or getattr(h, "name", "")
    return str(n).split(".")[-1]


def has(dut, name):
    try:
        getattr(dut, name)
        return True
    except AttributeError:
        return False


def ival(sig, what=""):
    try:
        return int(sig.value)
    except ValueError:
        raise AssertionError(f"unknown (X/Z) value on {what or hname(sig)}")


def expect(what, got, exp):
    assert got == exp, f"{what}: got {got:#x}, expected {exp:#x}"


def near(what, got, exp, tol):
    assert abs(got - exp) <= tol, f"{what}: got {got}, expected {exp} +-{tol}"


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.ticks = 0
        self.addr = 0
        self.wdata = 0
        self.b_run = True
        self.led = dut.led if has(dut, "led") else None
        self.sfp = dut.sfp_tx_disable if has(dut, "sfp_tx_disable") else None
        self.led_last = None
        self.led_prev = None
        self.led_trans = 0
        self.m = model.Model()
        self._find_clkb()

    # ---- clock B discovery (the core's port name is not fixed by the spec) ----
    def _find_clkb(self):
        d = self.dut
        self.b_p = None
        self.b_n = None
        if has(d, "sfp_mgtrefclk0_p") and has(d, "sfp_mgtrefclk0_n"):
            self.b_p, self.b_n = d.sfp_mgtrefclk0_p, d.sfp_mgtrefclk0_n
            return
        for n in ("clk_b", "clk_b_ref", "clkb", "clk_b_in", "clk_ref_b", "gt_refclk", "refclk_b",
                  "clk_b_i", "clk_bref", "refclk", "mgtrefclk", "sfp_mgtrefclk0"):
            if has(d, n):
                self.b_p = getattr(d, n)
                return
        names = []
        try:
            names = [hname(h) for h in d]
        except Exception:
            pass
        cands = [n for n in names if "clk" in n.lower() and n != "clk" and not n.lower().endswith("_n")
                 and "mux" not in n.lower()]
        pn = [n for n in cands if n.lower().endswith("_p")]
        if pn and has(d, pn[0][:-2] + "_n"):
            self.b_p, self.b_n = getattr(d, pn[0]), getattr(d, pn[0][:-2] + "_n")
            return
        if cands:
            self.b_p = getattr(d, cands[0])
            return
        raise AssertionError("no clock-B input found on the core (tried clk_b, clk_b_ref, sfp_mgtrefclk0_p/n, ...)")

    async def _clk_a(self):
        while True:
            self.dut.clk.value = 1
            await Timer(100, "ns")
            self.dut.clk.value = 0
            await Timer(100, "ns")

    async def _clk_b(self):
        while True:
            if self.b_run:
                self.b_p.value = 1
                if self.b_n is not None:
                    self.b_n.value = 0
                await Timer(16, "ns")
            self.b_p.value = 0
            if self.b_n is not None:
                self.b_n.value = 1
            await Timer(16, "ns")

    # ---- cycle-level driver; the model is stepped with the same inputs on every edge ----
    async def tick(self, we=0, re=0, addr=None, wdata=None, rst=0):
        if addr is not None:
            self.addr = addr
        if wdata is not None:
            self.wdata = wdata & M32
        d = self.dut
        d.rst.value = rst
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = self.addr
        d.h_wdata.value = self.wdata
        await RisingEdge(d.clk)
        await Timer(10, "ns")
        o = self.m.step({"rst": rst, "h_we": we, "h_re": re, "h_addr": self.addr, "h_wdata": self.wdata})
        self.ticks += 1
        if self.sfp is not None:
            assert ival(self.sfp, "sfp_tx_disable") == 1, "sfp_tx_disable must be 1 at all times"
        if self.led is not None:
            try:
                l = int(self.led.value)
            except ValueError:
                l = None
            if l is not None:
                if self.led_prev is not None and ((l ^ self.led_prev) & 1):
                    self.led_trans += 1
                self.led_prev = l
                self.led_last = l
        return o

    async def idle(self, n):
        for _ in range(n):
            await self.tick()

    async def write(self, addr, val):
        await self.tick(we=1, addr=addr, wdata=val)

    async def read(self, addr):
        """h_re pulse, then sample h_rdata two clocks later. Returns (rtl value, model value)."""
        await self.tick(re=1, addr=addr)
        await self.tick()
        o = await self.tick()
        return ival(self.dut.h_rdata, "h_rdata"), o["h_rdata"]

    async def rd(self, addr):
        return (await self.read(addr))[0]

    async def reset(self, n=6):
        for _ in range(n):
            await self.tick(rst=1)
        await self.tick()
        await self.tick()

    async def start(self, settle=True):
        d = self.dut
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        d.clk.value = 0
        self.b_p.value = 0
        if self.b_n is not None:
            self.b_n.value = 1
        cocotb.start_soon(self._clk_a())
        cocotb.start_soon(self._clk_b())
        await self.reset(8)
        self.led_trans = 0
        if settle:
            await self.settle(0)

    async def settle(self, expect_active=None, timeout=4000):
        t0 = self.ticks
        ok = 0
        while self.ticks - t0 < timeout:
            st = await self.rd(STATUS)
            ok = ok + 1 if (st & 1) == 0 else 0
            if ok >= 2:
                if expect_active is not None:
                    assert (st >> 1) & 1 == expect_active, f"ACTIVE_SEL {st >> 1 & 1}, expected {expect_active}"
                return st
        raise AssertionError("SWITCHING did not return to 0")

    async def go(self, sel):
        await self.write(SEL, sel)
        await self.settle(sel)

    async def snapshot(self, wait=16):
        await self.write(SNAP, 0)
        t = self.ticks
        await self.idle(wait)
        return await self.rd(MCNT), t

    # ---- frequency gate ----
    async def start_gate(self, n=None):
        """Optionally write GATE_LEN, then START. Returns W, the tick count before the START edge."""
        if n is not None:
            await self.write(GATE, n)
        W = self.ticks
        await self.write(FCTRL, 1)
        return W

    async def poll_gate(self, W, n_eff):
        """rel = clocks after the START edge (the START edge is rel 0)."""
        last_busy = None
        first_idle = None
        while True:
            v, _ = await self.read(FSTAT)
            rel = self.ticks - (W + 1)
            busy, done = v & 1, (v >> 1) & 1
            assert not (busy and done), "BUSY and DONE both 1"
            if busy:
                last_busy = rel
                assert done == 0
            else:
                first_idle = rel
                assert done == 1, "gate ended but DONE is 0"
                break
            assert rel < n_eff + 300, "gate never ended"
        if n_eff >= 8:
            assert last_busy is not None, "BUSY never seen during the gate"
            assert last_busy <= n_eff + 3, f"BUSY lasted too long: {last_busy} > {n_eff}"
            assert first_idle >= n_eff - 1, f"gate ended early: idle at {first_idle} for gate {n_eff}"
            assert last_busy >= n_eff - 6, f"BUSY dropped early: {last_busy} for gate {n_eff}"
        cnt, mcnt = await self.read(FCNT)
        return cnt, mcnt


def b_tol(n):
    return 16


# req: REQ-22, REQ-23, REQ-31, REQ-32, REQ-34, REQ-51, REQ-56, REQ-01, REQ-36
@cocotb.test()
async def test_structure_ports(dut):
    # structural: the simulated toplevel is the core and it carries the register port, led, clk and rst
    assert "p6_glitchfree_mux_core" in hname(dut), hname(dut)
    for n in ("clk", "rst", "h_we", "h_re", "h_addr", "h_wdata", "h_rdata", "led"):
        assert has(dut, n), f"core lacks port {n}"
    b = Bench(dut)
    await b.start(settle=False)
    assert b.b_p is not None
    expect("led after reset", ival(dut.led, "led"), 0)


# req: REQ-02, REQ-53, REQ-04, REQ-12, REQ-28, REQ-29, REQ-30, REQ-50, REQ-33, REQ-37, REQ-35, REQ-24
@cocotb.test()
async def test_reset_values_smoke(dut):
    b = Bench(dut)
    await b.start(settle=False)
    expect("ID", await b.rd(0), 0x20960001)
    expect("SCRATCH", await b.rd(SCRATCH), 0)
    expect("SEL", await b.rd(SEL), 0)
    expect("STATUS", await b.rd(STATUS), 0)
    expect("B_DIV", await b.rd(BDIV), 1)
    expect("GATE_LEN", await b.rd(GATE), GATE_DEFAULT)
    expect("FREQ_CTRL", await b.rd(FCTRL), 0)
    expect("FREQ_STATUS", await b.rd(FSTAT), 0)
    expect("FREQ_COUNT", await b.rd(FCNT), 0)
    expect("MUX_ERRS", await b.rd(ERRS), 0)
    expect("MUX_COUNT", await b.rd(MCNT), 0)
    expect("SWITCH_COUNT", await b.rd(SWCNT), 0)
    expect("SNAPSHOT (WO) reads 0", await b.rd(SNAP), 0)
    bu1 = await b.rd(4)
    bu2 = await b.rd(4)
    expect("BUILD stable", bu1, bu2)
    for off in range(0, 0x40, 4):
        if off == 4:
            continue
        v, mv = await b.read(off)
        expect(f"reg {off:#x} vs model", v, mv)


# req: REQ-52, REQ-50, REQ-12, REQ-04
@cocotb.test()
async def test_reset_active_high_midrun(dut):
    b = Bench(dut)
    await b.start()
    await b.write(SCRATCH, 0xDEADBEEF)
    await b.write(GATE, 500)
    await b.write(FCTRL, 1)
    await b.idle(20)
    expect("busy before reset", (await b.rd(FSTAT)) & 1, 1)
    await b.reset(6)  # rst driven high (active high) for 6 clocks
    expect("SCRATCH after rst", await b.rd(SCRATCH), 0)
    expect("GATE_LEN after rst", await b.rd(GATE), GATE_DEFAULT)
    expect("SEL after rst", await b.rd(SEL), 0)
    expect("FREQ_STATUS after rst", await b.rd(FSTAT), 0)
    expect("SWITCH_COUNT after rst", await b.rd(SWCNT), 0)
    # writes while rst is high are not taken
    for _ in range(3):
        await b.tick(rst=1, we=1, addr=SCRATCH, wdata=0x1234)
    await b.tick()
    await b.tick()
    expect("SCRATCH write during rst ignored", await b.rd(SCRATCH), 0)


# req: REQ-30, REQ-04, REQ-12, REQ-24, REQ-27, REQ-49, REQ-35, REQ-23
@cocotb.test()
async def test_register_rw_ro_unmapped(dut):
    b = Bench(dut)
    await b.start()
    for v in (0, M32, 0x55AA55AA, 0xAA55AA55, 0x80000000, 1, 0x12345678):
        await b.write(SCRATCH, v)
        got, mv = await b.read(SCRATCH)
        expect("SCRATCH readback", got, v)
        expect("SCRATCH model", mv, v)
    for bit in range(32):
        await b.write(SCRATCH, 1 << bit)
        expect(f"SCRATCH walking {bit}", await b.rd(SCRATCH), 1 << bit)
    await b.write(SCRATCH, 0xA5A5A5A5)
    # RO registers ignore writes
    for off in (0x00, 0x04, 0x14, 0x18, 0x24, 0x28, 0x2C, 0x30, 0x34):
        before = await b.rd(off)
        await b.write(off, M32)
        await b.write(off, 0)
        after = await b.rd(off)
        expect(f"RO reg {off:#x} unchanged by write", after, before)
    expect("SCRATCH intact", await b.rd(SCRATCH), 0xA5A5A5A5)
    # GATE_LEN is 32 bits
    for v in (M32, 0x12345678, 1, 0x80000000, 7):
        await b.write(GATE, v)
        expect("GATE_LEN readback", await b.rd(GATE), v)
    await b.write(GATE, 0)
    expect("GATE_LEN 0 reads 1000", await b.rd(GATE), 1000)
    await b.write(GATE, 25000000)
    # SEL: bit 0 only
    await b.write(SEL, 0xFFFFFFFE)
    expect("SEL after 0xFFFFFFFE", await b.rd(SEL), 0)
    await b.idle(30)
    expect("no switch for SEL bit0=0", await b.rd(STATUS), 0)
    c0 = await b.rd(SWCNT)
    await b.write(SEL, M32)
    expect("SEL after 0xFFFFFFFF", await b.rd(SEL), 1)
    await b.settle(1)
    await b.write(SEL, 0xFFFFFFFE)
    expect("SEL back", await b.rd(SEL), 0)
    await b.settle(0)
    expect("SWITCH_COUNT +2", (await b.rd(SWCNT)) - c0, 2)
    # unmapped: read 0, write ignored, no aliasing of the low address bits
    snapshot_regs = {}
    for off in (0x08, 0x10, 0x14, 0x1C, 0x20, 0x24, 0x28, 0x2C, 0x30, 0x34):
        snapshot_regs[off] = await b.rd(off)
    unm = [0x00C, 0x03C, 0x040, 0x044, 0x07C, 0x080, 0x0FC, 0x100, 0x200, 0x400, 0x800, 0xFFC,
           0x108, 0x408, 0x808, 0x110, 0x41C, 0x838, 0x118, 0x820, 0x828, 0x930, 0xC38]
    for a in unm:
        expect(f"unmapped {a:#x} reads 0", await b.rd(a), 0)
    for a in unm:
        await b.write(a, M32)
    for a in unm:
        expect(f"unmapped {a:#x} reads 0 after write", await b.rd(a), 0)
    for off, v in snapshot_regs.items():
        expect(f"reg {off:#x} unaffected by unmapped writes", await b.rd(off), v)
    # full map vs model
    for off in range(0, 0x40, 4):
        if off in (4,):
            continue
        v, mv = await b.read(off)
        expect(f"reg {off:#x} vs model", v, mv)


# req: REQ-25, REQ-26, REQ-48, REQ-23
@cocotb.test()
async def test_bus_timing_hold(dut):
    b = Bench(dut)
    await b.start()
    # write at edge E is visible to a read at edge E+1
    for v in (0x11111111, 0x22222222, 0x0, M32):
        await b.write(SCRATCH, v)
        got, mv = await b.read(SCRATCH)
        expect("back-to-back write/read", got, v)
    # h_rdata holds after the h_re until the next h_re, even if the register or the address changes
    await b.write(SCRATCH, 0xCAFEF00D)
    got, _ = await b.read(SCRATCH)
    expect("read", got, 0xCAFEF00D)
    await b.write(SCRATCH, 0x0BADCAFE)
    for a in (0x00, 0x14, 0x1C, 0x40, 0x08):
        await b.tick(addr=a)
        expect("h_rdata held", ival(dut.h_rdata), 0xCAFEF00D)
    await b.idle(20)
    expect("h_rdata held 20 clocks", ival(dut.h_rdata), 0xCAFEF00D)
    expect("new read shows new value", await b.rd(SCRATCH), 0x0BADCAFE)
    # value within 2 clocks of h_re, and held afterwards
    await b.write(GATE, 0x77777777)
    await b.tick(re=1, addr=GATE)
    await b.tick()
    await b.tick()
    expect("h_rdata 2 clocks after h_re", ival(dut.h_rdata), 0x77777777)
    for _ in range(6):
        await b.tick()
        expect("held", ival(dut.h_rdata), 0x77777777)
    # reads of two registers in turn
    expect("ID", await b.rd(0), 0x20960001)
    expect("GATE", await b.rd(GATE), 0x77777777)
    # unmapped read after mapped read shows 0
    expect("unmapped", await b.rd(0x3C), 0)
    await b.write(GATE, GATE_DEFAULT)


# req: REQ-03, REQ-05, REQ-06, REQ-19, REQ-31
@cocotb.test()
async def test_sel_switch_basic(dut):
    b = Bench(dut)
    await b.start()
    c0 = await b.rd(SWCNT)
    for target in (1, 0, 1, 0):
        await b.write(SEL, target)
        trace = [b.led_last]
        for _ in range(400):
            await b.tick()
            trace.append(b.led_last)
        if b.led is not None:
            sw = [(l >> 1) & 1 for l in trace]
            assert any(sw[:3]), f"SWITCHING not raised right after SEL write: {sw[:6]}"
            fall = next(i for i, s in enumerate(sw) if i > 0 and s == 0)
            assert not any(sw[fall:]), "SWITCHING rose again after the switch ended"
            assert fall < 200, f"switch took {fall} clocks"
            assert (trace[-1] & 1) == target, "led[0] (ACTIVE_SEL) does not follow SEL"
            dut._log.info(f"switch to {target}: {fall} clocks")
        st = await b.rd(STATUS)
        expect("STATUS", st, target << 1)
        expect("SEL", await b.rd(SEL), target)
    expect("SWITCH_COUNT", (await b.rd(SWCNT)) - c0, 4)
    # a write of SEL equal to the selection does not count and does not raise SWITCHING
    c1 = await b.rd(SWCNT)
    await b.write(SEL, 0)
    for _ in range(30):
        await b.tick()
        if b.led is not None:
            assert (b.led_last >> 1) & 1 == 0, "SWITCHING raised by a same-value SEL write"
    expect("SWITCH_COUNT unchanged by same write", await b.rd(SWCNT), c1)
    await b.go(1)
    c2 = await b.rd(SWCNT)
    await b.write(SEL, 1)
    await b.idle(30)
    expect("SWITCH_COUNT unchanged (B)", await b.rd(SWCNT), c2)
    # settled values equal the model
    for off in (SEL, STATUS, SWCNT, ERRS):
        v, mv = await b.read(off)
        expect(f"reg {off:#x} vs model", v, mv)
    expect("MUX_ERRS", await b.rd(ERRS), 0)
    await b.go(0)


async def _burst(b, vals, gaps):
    pre_sw = []
    for i, v in enumerate(vals):
        pre_sw.append(((b.led_last or 0) >> 1) & 1)
        await b.write(SEL, v)
        if i < len(vals) - 1:
            await b.idle(gaps[i])
    return pre_sw


# req: REQ-38, REQ-39, REQ-40
@cocotb.test()
async def test_sel_queue_in_switch(dut):
    # Reading: a SEL write while SWITCHING=1 (SWITCHING is 1 from the clock after the SEL write that
    # differs from ACTIVE_SEL) is queued; the first switch always completes; the last value written wins
    # and is acted on when the switch ends.  So [f, not f] gives final = not f with SWITCH_COUNT +2.
    b = Bench(dut)
    await b.start()
    rng = random.Random(1234)
    cases = []
    for a0 in (0, 1):
        f = 1 - a0
        for k in range(0, 7):
            cases.append((a0, [f, a0], [k]))
        for gaps in ((0, 0), (1, 0), (0, 1), (2, 2), (1, 1)):
            cases.append((a0, [f, a0, f], list(gaps)))
        cases.append((a0, [f, a0, f, a0], [0, 0, 0]))
        cases.append((a0, [f, a0, f, a0], [1, 1, 1]))
        cases.append((a0, [f, f, f], [0, 0]))
        cases.append((a0, [f, a0, a0], [0, 0]))
        cases.append((a0, [f, a0, f, f, a0, f], [0, 1, 0, 2, 0]))
    for _ in range(30):
        a0 = rng.getrandbits(1)
        n = rng.randint(2, 6)
        vals = [1 - a0] + [rng.getrandbits(1) for _ in range(n - 1)]
        cases.append((a0, vals, [rng.randint(0, 2) for _ in range(n - 1)]))
    for a0, vals, gaps in cases:
        await b.go(a0)
        c0 = await b.rd(SWCNT)
        trans0 = b.led_trans
        pre = await _burst(b, vals, gaps)
        await b.settle(vals[-1])
        c = (await b.rd(SWCNT)) - c0
        tag = f"a0={a0} vals={vals} gaps={gaps}"
        expect(f"SEL reads last value [{tag}]", await b.rd(SEL), vals[-1])
        assert c % 2 == (1 if vals[-1] != a0 else 0), f"SWITCH_COUNT parity [{tag}] c={c}"
        assert 1 <= c <= len(vals), f"SWITCH_COUNT {c} out of range [{tag}]"
        if b.led is not None:
            expect(f"led transitions == SWITCH_COUNT delta [{tag}]", b.led_trans - trans0, c)
        if b.led is not None and all(pre[1:]):
            # every later write came while SWITCHING was 1: exactly the queue semantics
            exp_c = 1 + (1 if vals[-1] != vals[0] else 0)
            expect(f"queued semantics SWITCH_COUNT [{tag}]", c, exp_c)
        expect("MUX_ERRS", await b.rd(ERRS), 0)


# req: REQ-06, REQ-39, REQ-03
@cocotb.test()
async def test_clock_b_stopped(dut):
    # If the selected clock does not run SWITCHING stays 1 (no limit) until it produces edges.
    b = Bench(dut)
    await b.start()
    for second_write in (None, 0):
        await b.go(0)
        c0 = await b.rd(SWCNT)
        b.b_run = False
        await b.idle(4)
        await b.write(SEL, 1)
        await b.idle(2)
        if second_write is not None:
            await b.write(SEL, second_write)
        for _ in range(60):
            await b.idle(10)
            st = await b.rd(STATUS)
            expect("STATUS while B stopped (SWITCHING=1, ACTIVE=A)", st, 1)
            if b.led is not None:
                expect("led while B stopped", b.led_last, 2)
        expect("SWITCH_COUNT while stalled", (await b.rd(SWCNT)) - c0, 0)
        b.b_run = True
        exp_final = 0 if second_write is not None else 1
        await b.settle(exp_final, timeout=6000)
        expect("SWITCH_COUNT after B resumes", (await b.rd(SWCNT)) - c0, 2 if second_write is not None else 1)
    await b.go(0)


# req: REQ-11, REQ-13, REQ-14, REQ-15, REQ-16, REQ-45, REQ-01, REQ-36, REQ-03
@cocotb.test()
async def test_freq_gate(dut):
    b = Bench(dut)
    await b.start()
    # clock A: count == gate length
    for n in (1, 2, 5, 64, 200, 333):
        W = await b.start_gate(n)
        expect("FREQ_CTRL START reads back 0", await b.rd(FCTRL), 0)
        cnt, mcnt = await b.poll_gate(W, n)
        if n >= 5:
            near(f"FREQ_COUNT A gate {n}", cnt, n, 2)
        else:
            assert n - 1 <= cnt <= n + 2, f"FREQ_COUNT {cnt} for gate {n}"
        near(f"FREQ_COUNT vs model gate {n}", cnt, mcnt, 3)
        for _ in range(5):
            st = await b.rd(FSTAT)
            expect("DONE holds, BUSY 0", st, 2)
        expect("FREQ_COUNT holds", await b.rd(FCNT), cnt)
    # a new START clears DONE; START of other bit patterns
    await b.write(FCTRL, 2)
    await b.write(FCTRL, 0)
    expect("no start from bit1/0", await b.rd(FSTAT), 2)
    W = await b.start_gate(200)
    st = await b.rd(FSTAT)
    expect("BUSY=1 DONE=0 after START", st, 1)
    await b.poll_gate(W, 200)
    W = b.ticks
    await b.write(FCTRL, 3)  # bit0 set, bit1 set: starts
    st = await b.rd(FSTAT)
    expect("START with 0x3", st, 1)
    await b.poll_gate(W, 200)
    # clock B: 6.25x
    await b.go(1)
    for n in (160, 400):
        W = await b.start_gate(n)
        cnt, mcnt = await b.poll_gate(W, n)
        near(f"FREQ_COUNT B gate {n}", cnt, int(n * 6.25), b_tol(n))
        near(f"FREQ_COUNT B vs model gate {n}", cnt, mcnt, b_tol(n))
    await b.go(0)
    W = await b.start_gate(100)
    cnt, _ = await b.poll_gate(W, 100)
    near("FREQ_COUNT A again", cnt, 100, 2)
    expect("MUX_ERRS", await b.rd(ERRS), 0)


# req: REQ-43, REQ-44, REQ-55, REQ-12
@cocotb.test()
async def test_gate_len_zero(dut):
    b = Bench(dut)
    await b.start()
    await b.write(GATE, 0)
    expect("GATE_LEN 0 stored as 1000", await b.rd(GATE), 1000)
    W = await b.start_gate()
    await b.idle(5)
    expect("BUSY after 10 clocks (no immediate completion)", await b.rd(FSTAT), 1)
    await b.idle(300)
    expect("BUSY mid gate", await b.rd(FSTAT), 1)
    cnt, mcnt = await b.poll_gate(W, 1000)
    near("FREQ_COUNT for GATE_LEN 0", cnt, 1000, 2)
    near("FREQ_COUNT vs model", cnt, mcnt, 3)
    await b.write(GATE, 20)
    await b.write(GATE, 0)
    expect("GATE_LEN 0 -> 1000", await b.rd(GATE), 1000)


# req: REQ-46, REQ-13, REQ-14
@cocotb.test()
async def test_freq_start_while_busy(dut):
    b = Bench(dut)
    await b.start()
    n = 300
    for inj in (0, 1, 2, 3, 50, 150, 250):
        W = await b.start_gate(n)
        await b.idle(inj)
        await b.write(FCTRL, 1)  # START while BUSY: ignored
        await b.write(FCTRL, 1)
        cnt, _ = await b.poll_gate(W, n)
        near(f"FREQ_COUNT with START at {inj}", cnt, n, 2)
        expect("idle after gate", await b.rd(FSTAT), 2)


# req: REQ-17, REQ-18, REQ-07
@cocotb.test()
async def test_snapshot(dut):
    # SNAPSHOT latching is not given a latency in the spec: MUX_COUNT is read 16 clocks after the write.
    b = Bench(dut)
    await b.start()
    await b.idle(50)
    c1, t1 = await b.snapshot()
    assert c1 != 0, "counter not running"
    expect("MUX_COUNT holds until next snapshot", await b.rd(MCNT), c1)
    await b.idle(100)
    expect("MUX_COUNT holds (2)", await b.rd(MCNT), c1)
    for clk_sel, ratio, tol in ((0, 1.0, 3), (1, 6.25, 20)):
        await b.go(clk_sel)
        prev, tp = await b.snapshot()
        for gap in (10, 37, 100, 250, 3, 64, 500):
            await b.idle(gap)
            cur, tc = await b.snapshot()
            exp = int(round((tc - tp) * ratio))
            got = (cur - prev) & M32
            near(f"MUX_COUNT delta (clk {clk_sel}, gap {gap})", got, exp, tol)
            prev, tp = cur, tc
    # any value written to SNAPSHOT latches
    for v in (0, 1, M32, 0x12345678):
        before = await b.rd(MCNT)
        await b.idle(7)
        await b.write(SNAP, v)
        await b.idle(16)
        after = await b.rd(MCNT)
        assert after != before, f"SNAPSHOT write of {v:#x} did not latch"
    await b.go(0)
    expect("MUX_ERRS", await b.rd(ERRS), 0)


# req: REQ-07, REQ-08, REQ-09, REQ-10, REQ-41
@cocotb.test()
async def test_mux_errs_clean(dut):
    # no false error on the free-running counter / Gray twin, on A, on B and across switching
    b = Bench(dut)
    await b.start()
    await b.idle(1500)
    for _ in range(3):
        expect("MUX_ERRS on A", await b.rd(ERRS), 0)
    rng = random.Random(77)
    sel = 0
    for _ in range(60):
        sel = 1 - sel if rng.random() < 0.7 else sel
        await b.write(SEL, sel)
        await b.idle(rng.randint(0, 6))
    await b.settle(sel)
    expect("MUX_ERRS after rapid switching", await b.rd(ERRS), 0)
    await b.go(1)
    await b.idle(1500)
    expect("MUX_ERRS on B", await b.rd(ERRS), 0)
    await b.go(0)
    expect("MUX_ERRS end", await b.rd(ERRS), 0)


# req: REQ-30, REQ-27, REQ-49, REQ-12, REQ-24, REQ-26, REQ-25
@cocotb.test()
async def test_random_bus_traffic(dut):
    b = Bench(dut)
    await b.start()
    rng = random.Random(cocotb.RANDOM_SEED)

    def val32():
        c = rng.choice(("zero", "one", "max", "rand"))
        if c == "rand":
            return rng.getrandbits(32)
        return {"zero": 0, "one": 1, "max": M32}[c]

    static_reads = [0x00, 0x08, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x2C, 0x34]
    ro_writes = [0x00, 0x04, 0x14, 0x18, 0x24, 0x28, 0x2C, 0x30, 0x34]
    unm = list(range(0x3C, 0x1000, 4)) + [0x0C]
    for _ in range(1500):
        op = rng.randint(0, 6)
        if op == 0:
            await b.write(SCRATCH, val32())
        elif op == 1:
            await b.write(GATE, val32())
        elif op == 2:
            await b.write(rng.choice(ro_writes), val32())
        elif op == 3:
            await b.write(rng.choice(unm), val32())
        elif op == 4:
            await b.write(FCTRL, rng.choice((0, 2, 0xFFFFFFFE)))
            await b.write(SEL, rng.choice((0, 2, 0xFFFFFFFE)))
        elif op == 5:
            a = rng.choice(static_reads)
            v, mv = await b.read(a)
            expect(f"read {a:#x} vs model", v, mv)
        else:
            a = rng.choice(unm)
            expect(f"unmapped {a:#x}", await b.rd(a), 0)
        if rng.random() < 0.3:
            await b.idle(rng.randint(0, 3))
    for a in static_reads:
        v, mv = await b.read(a)
        expect(f"final {a:#x} vs model", v, mv)


# req: REQ-19, REQ-20, REQ-21, REQ-41, REQ-47, REQ-16, REQ-05, REQ-38, REQ-39, REQ-40
@cocotb.test()
async def test_random_switching_1000(dut):
    b = Bench(dut)
    await b.start()
    rng = random.Random(cocotb.RANDOM_SEED)
    base = await b.rd(SWCNT)
    trans_base = b.led_trans
    expected = base
    active = 0
    n_real = 0
    for i in range(1000):
        if rng.random() < 0.8:
            tgt = rng.getrandbits(1)
            await b.write(SEL, tgt)
            real = int(tgt != active)
            n_real += real
            expected += real
            if rng.random() < 0.5:
                await b.idle(rng.randint(0, 10))
            await b.settle(tgt)
            c = await b.rd(SWCNT)
            expect(f"SWITCH_COUNT iteration {i}", c, expected)
        else:
            first = rng.getrandbits(1)
            vals = [first] + [rng.getrandbits(1) for _ in range(rng.randint(1, 3))]
            await _burst(b, vals, [rng.randint(0, 2) for _ in vals[1:]])
            tgt = vals[-1]
            await b.settle(tgt)
            c = await b.rd(SWCNT)
            delta = c - expected
            assert delta % 2 == int(tgt != active), f"parity iteration {i}: {delta}"
            assert delta <= len(vals), f"too many switches {delta}"
            if first != active:
                assert delta >= 1, "queued/first switch lost"
            expected = c
            n_real += delta
        active = tgt
        expect(f"SEL iteration {i}", await b.rd(SEL), tgt)
        if rng.random() < 0.2:
            v = rng.getrandbits(32)
            await b.write(SCRATCH, v)
            expect("SCRATCH during traffic", await b.rd(SCRATCH), v)
        if i % 100 == 99:
            n = 200
            W = await b.start_gate(n)
            cnt, _ = await b.poll_gate(W, n)
            if active == 0:
                near(f"freq after switch {i + 1} (A)", cnt, n, 2)
            else:
                near(f"freq after switch {i + 1} (B)", cnt, int(n * 6.25), b_tol(n))
            expect("MUX_ERRS", await b.rd(ERRS), 0)
    expect("final SWITCH_COUNT", await b.rd(SWCNT), expected)
    if b.led is not None:
        expect("SWITCH_COUNT == led[0] transitions", expected - base, b.led_trans - trans_base)
    expect("MUX_ERRS after 1000 switches", await b.rd(ERRS), 0)
    dut._log.info(f"random switching: {n_real} real changes")


def _walk(h, depth=0, out=None):
    out = [] if out is None else out
    try:
        for c in h:
            out.append(c)
            if depth < 4:
                _walk(c, depth + 1, out)
    except Exception:
        pass
    return out


# req: REQ-42, REQ-54, REQ-08, REQ-09
@cocotb.test()
async def test_error_counter_saturation_probe(dut):
    # Best effort: the error counter can only be driven to its limit by depositing into the RTL's own
    # signals (names are not in the spec).  Every 32-bit signal with "err" in its name is set to 0xFFFFFFFF.
    # If MUX_ERRS then reads 0xFFFFFFFF the deposit took effect and it must stay there (no wrap to 0),
    # across idle clocks, a switch and a gate.  Otherwise the probe only logs that it could not reach the
    # counter (the saturation proof then rests on the RTL review / formal re-plan note in the testplan).
    # Kept last: a deposit could leave state that only a fresh simulation clears.
    b = Bench(dut)
    await b.start()
    hit = 0
    for h in _walk(dut):
        n = hname(h).lower()
        if "err" in n and "gate" not in n:
            try:
                if len(h.value.binstr) == 32:
                    h.value = M32
                    hit += 1
            except Exception:
                pass
    await b.idle(40)
    v = await b.rd(ERRS)
    dut._log.info(f"probe: {hit} candidate signals deposited, MUX_ERRS reads {v:#x}")
    if v == M32:
        await b.idle(500)
        expect("MUX_ERRS saturated holds", await b.rd(ERRS), M32)
        await b.go(1)
        await b.idle(300)
        expect("MUX_ERRS saturated holds across switch", await b.rd(ERRS), M32)
        await b.go(0)
        expect("MUX_ERRS saturated holds (2)", await b.rd(ERRS), M32)
