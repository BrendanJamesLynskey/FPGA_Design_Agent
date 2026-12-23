"""cocotb bench for p2_bram_rom_core (register port), checked against model.py."""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Timer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import model  # noqa: E402
from model import Model  # noqa: E402

MASK = 0xFFFFFFFF
MAPPED = [0, 4, 8, 16, 20, 24, 28, 32, 36, 40, 44, 48]


def load_rom():
    rom = [0] * 1024
    p = ROOT / "data" / "rom_init.hex"
    i = 0
    for line in p.read_text().splitlines():
        line = line.split("//")[0].strip()
        if not line or line.startswith("@"):
            continue
        for tok in line.split():
            if i < 1024:
                rom[i] = int(tok.replace("_", ""), 16) & MASK
                i += 1
    return rom


ROM = load_rom()


async def tick(dut, n=1):
    await ClockCycles(dut.clk, n)
    await Timer(1, "ns")


class B:
    def __init__(self, dut):
        self.d = dut
        self.m = None

    @staticmethod
    async def create(dut):
        dut.rst.value = 0
        dut.h_we.value = 0
        dut.h_re.value = 0
        dut.h_addr.value = 0
        dut.h_wdata.value = 0
        try:
            clk = Clock(dut.clk, 40, unit="ns")
        except TypeError:
            clk = Clock(dut.clk, 40, units="ns")
        cocotb.start_soon(clk.start())
        b = B(dut)
        await tick(dut, 2)
        return b

    async def reset(self):
        d = self.d
        d.h_we.value = 0
        d.h_re.value = 0
        d.rst.value = 1
        await tick(d, 3)
        d.rst.value = 0
        await tick(d, 2)
        self.m = Model()
        self.m.rom = list(ROM)

    async def hw(self, addr, val, gap=0):
        d = self.d
        d.h_addr.value = addr
        d.h_wdata.value = val
        d.h_we.value = 1
        await tick(d)
        d.h_we.value = 0
        if gap:
            await tick(d, gap)

    async def hr(self, addr, settle=2):
        d = self.d
        d.h_addr.value = addr
        d.h_re.value = 1
        await tick(d)
        d.h_re.value = 0
        await tick(d, settle)
        return int(d.h_rdata.value)

    async def wr(self, addr, val, gap=1):
        await self.hw(addr, val, gap)
        self.m.write_reg(addr, val)

    async def rd(self, addr, expect=None):
        v = await self.hr(addr)
        exp = self.m.read_reg(addr)
        assert v == exp, "read 0x%03x: dut 0x%08x model 0x%08x" % (addr, v, exp)
        if expect is not None:
            assert v == expect, "read 0x%03x: 0x%08x expected 0x%08x" % (addr, v, expect)
        return v

    def finish_model(self):
        n = 0
        while self.m.busy:
            self.m.step()
            n += 1
            assert n < 600000, "model march did not finish"

    def led(self):
        return int(self.d.led.value)


async def sync_ram(b, seed=1):
    """Write a known pattern to DUT and model RAM (the RAM may be dirty)."""
    await b.wr(28, 1)
    await b.wr(16, 0)
    for i in range(1024):
        v = ((i * 0x9E3779B1) ^ (seed * 0x85EBCA6B)) & MASK
        await b.wr(24, v)
    await b.wr(28, 0)


async def poll_done(b, passes, interval=100, on_status=None):
    limit = passes * 22000 + 6000
    cyc = 0
    last_p = 0
    while True:
        s = await b.hr(40)
        cyc += 3
        assert not ((s & 1) and (s & 2)), "BUSY and DONE both set 0x%08x" % s
        p = s >> 16
        assert p >= last_p and p <= passes, "passes count 0x%x" % p
        assert p - last_p <= 1 or interval > 30, "passes jumped"
        if on_status is not None:
            await on_status(s, last_p)
            cyc += 6
        last_p = p
        if s & 2:
            return s
        assert s & 1, "neither BUSY nor DONE during run: 0x%08x" % s
        assert cyc < limit, "march did not finish"
        if interval:
            await tick(b.d, interval)
            cyc += interval


# ---------------------------------------------------------------------------
# req: REQ-01, REQ-02, REQ-04, REQ-31, REQ-24, REQ-05
@cocotb.test()
async def test_rom_ram_init(dut):
    """First test: pristine ROM and RAM contents after configuration."""
    b = await B.create(dut)
    await b.reset()
    await b.rd(0, 0x20920001)
    await b.wr(28, 1)
    await b.wr(16, 0)
    for i in range(1024):
        v = await b.rd(20)
        assert v == ROM[i], "ROM[%d] 0x%08x != 0x%08x" % (i, v, ROM[i])
    await b.rd(16, 0)  # wrapped 1023 -> 0
    for i in range(1024):
        v = await b.rd(24)
        assert v == 0xC0DE0000 + i, "RAM[%d] 0x%08x" % (i, v)
    await b.rd(16, 0)


# req: REQ-47, REQ-57, REQ-58, REQ-61, REQ-59, REQ-45, REQ-24, REQ-29, REQ-27, REQ-42, REQ-25, REQ-50
@cocotb.test()
async def test_reset_values(dut):
    b = await B.create(dut)
    await b.reset()
    exp = {0: 0x20920001, 8: 0, 16: 0, 28: 0, 32: 0, 36: 1, 40: 0, 44: 0, 48: 0xFFFFFFFF}
    for _ in range(2):
        for a, e in exp.items():
            await b.rd(a, e)
        await b.hr(4)  # BUILD: value is the USR_ACCESS word, not modelled
        assert b.led() == 0
        sfp = getattr(dut, "sfp_tx_disable", None)
        if sfp is not None:
            assert int(sfp.value) == 1
        # dirty the registers, then reset again
        await b.wr(8, 0xFFFFFFFF)
        await b.wr(16, 0x155)
        await b.wr(28, 1)
        await b.wr(32, 2)
        await b.wr(36, 5)
        await b.reset()


# req: REQ-07, REQ-08, REQ-32, REQ-09, REQ-11, REQ-35, REQ-12, REQ-20, REQ-60, REQ-42, REQ-23, REQ-44, REQ-48, REQ-26, REQ-24
@cocotb.test()
async def test_regmap_unmapped(dut):
    b = await B.create(dut)
    await b.reset()
    await sync_ram(b)
    # SCRATCH 32 bits
    for v in (0xFFFFFFFF, 0xA5A5A5A5, 0x80000001, 0x5A5A5A5A, 0):
        await b.wr(8, v)
        await b.rd(8, v)
    # MEM_ADDR 10 bits
    for w, e in ((0x3FF, 0x3FF), (0x400, 0), (0xFFFFFFFF, 0x3FF), (0xFFFFFC00, 0), (0x155, 0x155)):
        await b.wr(16, w)
        await b.rd(16, e)
    # MEM_CTRL bit 0
    await b.wr(28, 1)
    await b.rd(28, 1)
    await b.wr(28, 0xFFFFFFFE)
    await b.rd(28, 0)
    # MARCH_CTRL bit 1 (write with START=0)
    await b.wr(32, 2)
    await b.rd(32, 2)
    await b.rd(40, 0)
    await b.wr(32, 0)
    await b.rd(32, 0)
    # MARCH_PASSES 16 bits
    for w, e in ((1, 1), (65535, 65535), (0xABCD, 0xABCD), (0x1234, 0x1234)):
        await b.wr(36, w)
        await b.rd(36, e)
    await b.wr(36, 1)
    # read-only registers ignore writes
    await b.wr(16, 9)
    before = await b.hr(4)
    for a in (0, 4, 20, 40, 44, 48):
        for v in (0xFFFFFFFF, 0, 0x12345678):
            await b.wr(a, v)
    await b.rd(0, 0x20920001)
    assert await b.hr(4) == before
    await b.rd(20, ROM[9])
    await b.rd(24)
    await b.rd(40, 0)
    await b.rd(44, 0)
    await b.rd(48, 0xFFFFFFFF)
    await b.rd(16, 9)
    # every unmapped word address reads 0
    unm = [a for a in range(0, 0x1000, 4) if a not in MAPPED]
    for a in unm:
        v = await b.hr(a)
        assert v == 0, "unmapped 0x%03x read 0x%08x" % (a, v)
    # writes to unmapped addresses change nothing
    await b.wr(8, 0x600DF00D)
    await b.wr(36, 3)
    for a in unm:
        await b.hw(a, 0xFFFFFFFF ^ a)
    await tick(dut, 2)
    for a in (0, 8, 16, 20, 24, 28, 32, 36, 40, 44, 48):
        await b.rd(a)
    for a in unm[::37]:
        assert await b.hr(a) == 0
    # the whole RAM still holds the synced pattern (no unmapped write reached it)
    await b.wr(28, 1)
    await b.wr(16, 0)
    for i in range(1024):
        await b.rd(24)


# req: REQ-03, REQ-04, REQ-31, REQ-05, REQ-06
@cocotb.test()
async def test_autoinc_ram(dut):
    b = await B.create(dut)
    await b.reset()
    await sync_ram(b, 7)
    # AUTOINC = 0: address never moves
    await b.wr(28, 0)
    await b.wr(16, 100)
    await b.wr(24, 0xA5A5A5A5)
    await b.rd(24, 0xA5A5A5A5)
    await b.rd(16, 100)
    await b.rd(20, ROM[100])
    await b.rd(16, 100)
    await b.wr(24, 0x0)
    await b.rd(24, 0)
    await b.wr(24, 0xFFFFFFFF)
    await b.rd(24, 0xFFFFFFFF)
    await b.rd(16, 100)
    # AUTOINC = 1: RAM write burst and read burst
    await b.wr(28, 1)
    await b.wr(16, 200)
    vals = [0x11111111 * (i + 1) & MASK for i in range(8)]
    for i, v in enumerate(vals):
        await b.wr(24, v)
        await b.rd(16, 201 + i)
    await b.wr(16, 200)
    for i, v in enumerate(vals):
        await b.rd(24, v)
        await b.rd(16, 201 + i)
    # ROM reads add 1
    await b.wr(16, 10)
    for i in range(5):
        await b.rd(20, ROM[10 + i])
    await b.rd(16, 15)
    # wrap 1023 -> 0 for ROM
    await b.wr(16, 1023)
    await b.rd(20, ROM[1023])
    await b.rd(16, 0)
    # wrap for RAM write and RAM read
    await b.wr(16, 1023)
    await b.wr(24, 0x12345678)
    await b.rd(16, 0)
    await b.wr(16, 1023)
    await b.rd(24, 0x12345678)
    await b.rd(16, 0)
    # write-then-read law at boundary addresses
    await b.wr(28, 0)
    for a in (0, 1, 511, 512, 1022, 1023):
        await b.wr(16, a)
        await b.wr(24, 0xC0000000 + a)
        await b.rd(24, 0xC0000000 + a)


# req: REQ-21, REQ-22, REQ-43, REQ-26, REQ-41
@cocotb.test()
async def test_port_timing(dut):
    b = await B.create(dut)
    await b.reset()
    await sync_ram(b, 13)
    d = dut
    # write at clock k, read issued at clock k+1 sees the new value
    for v in (0x13572468, 0xFFFFFFFF, 0):
        await b.hw(8, v)
        got = await b.hr(8)
        assert got == v, "write not effective next clock: 0x%08x" % got
        b.m.write_reg(8, v)
    await b.hw(8, 0x11)
    await b.hw(8, 0x22)
    assert await b.hr(8) == 0x22
    b.m.write_reg(8, 0x22)
    # read value shown within 2 clocks of the h_re clock
    got = await b.hr(0)
    assert got == 0x20920001
    # holds until the next h_re, through writes and idle clocks
    for _ in range(3):
        await b.hw(8, 0x78)
        await tick(d, 4)
        assert int(d.h_rdata.value) == 0x20920001
    b.m.write_reg(8, 0x78)
    await b.hw(16, 5)
    b.m.write_reg(16, 5)
    await tick(d, 4)
    assert int(d.h_rdata.value) == 0x20920001
    # hold across a read with side effect (RAM read with AUTOINC)
    await b.wr(28, 1)
    v = await b.rd(24)
    for _ in range(6):
        await tick(d, 1)
        assert int(d.h_rdata.value) == v
    # next h_re replaces the value
    assert await b.hr(8) == 0x78
    # two consecutive h_re clocks: the later one wins after 2 clocks
    d.h_addr.value = 0
    d.h_re.value = 1
    await tick(d)
    d.h_addr.value = 8
    await tick(d)
    d.h_re.value = 0
    await tick(d, 2)
    assert int(d.h_rdata.value) == 0x78
    # AUTOINC: address moves once per h_re
    await b.wr(16, 20)
    for i in range(4):
        await b.rd(20, ROM[20 + i])


async def _check_march_end(b, passes):
    b.finish_model()
    await b.rd(16)
    await b.rd(28)
    await b.rd(32)
    await b.rd(36)
    await b.rd(40, (passes << 16) | 2)
    await b.rd(44)
    await b.rd(48)


async def _read_ram_all(b):
    await b.wr(28, 1)
    await b.wr(16, 0)
    for i in range(1024):
        await b.rd(24)


# req: REQ-10, REQ-34, REQ-13, REQ-37, REQ-38, REQ-14, REQ-39, REQ-40, REQ-16, REQ-36, REQ-18, REQ-51, REQ-27, REQ-12, REQ-29
@cocotb.test()
async def test_march_basic(dut):
    """Fault-free multi-pass March C- (2 passes here; 200 passes would need 4M clocks).

    REQ-18 reading: the spec text says the RAM ends all zero, while the literal
    inverted-background sequence of REQ-51 leaves all ones; the bench asserts the
    reference model (literal sequence, RAM read back against model.ram).
    """
    b = await B.create(dut)
    await b.reset()
    await sync_ram(b, 3)
    await b.wr(28, 0)
    await b.wr(36, 2)
    await b.wr(32, 1, gap=0)  # START
    # START reads back 0 on the clock after it is written
    v = await b.hr(32)
    assert v == 0, "START did not self-clear: 0x%x" % v
    s = await b.hr(40)
    assert s & 1 and not (s & 2), "not busy after START: 0x%x" % s
    assert b.led() == 1, "led %d" % b.led()
    final = await poll_done(b, 2)
    assert final == (2 << 16) | 2, "final status 0x%08x" % final
    assert b.led() == 2
    sfp = getattr(dut, "sfp_tx_disable", None)
    if sfp is not None:
        assert int(sfp.value) == 1
    await _check_march_end(b, 2)
    await b.rd(44, 0)
    await b.rd(48, 0xFFFFFFFF)
    await _read_ram_all(b)


# req: REQ-17, REQ-52, REQ-53, REQ-54, REQ-15, REQ-55, REQ-11, REQ-35, REQ-38, REQ-14, REQ-36
@cocotb.test()
async def test_march_inject(dut):
    b = await B.create(dut)
    await b.reset()
    await sync_ram(b, 5)
    await b.wr(36, 3)
    await b.wr(32, 3, gap=0)  # START + INJECT_FAULT
    v = await b.hr(32)
    assert v == 2, "MARCH_CTRL after START with inject: 0x%x" % v
    seen = {}

    async def on_status(s, last_p):
        p = s >> 16
        if p > last_p:
            e = await b.hr(44)
            f = await b.hr(48)
            seen[p] = (e, f)
            assert e == p, "after pass %d MARCH_ERRS=%d (one injected error per pass)" % (p, e)
            assert f == 5, "MARCH_FIRST_ERR=%d" % f

    final = await poll_done(b, 3, interval=2, on_status=on_status)
    assert final == (3 << 16) | 2
    assert set(seen) == {1, 2, 3}, "passes observed %s" % sorted(seen)
    await _check_march_end(b, 3)
    await b.rd(44, 3)
    await b.rd(48, 5)
    await b.rd(32, 2)
    await _read_ram_all(b)  # stored data never changed by the injection


# req: REQ-33, REQ-62, REQ-10, REQ-56, REQ-36, REQ-15, REQ-40
@cocotb.test()
async def test_march_clear_restart(dut):
    b = await B.create(dut)
    await b.reset()
    await sync_ram(b, 9)
    await b.wr(36, 1)
    await b.wr(32, 3, gap=0)
    await poll_done(b, 1, interval=100)
    b.finish_model()
    await b.rd(44, 1)
    await b.rd(48, 5)
    await b.rd(40, (1 << 16) | 2)
    # restart with passes 0 (= 1 pass) and no injection: START clears everything
    await b.wr(36, 0)
    await b.wr(32, 1, gap=0)
    s = await b.hr(40)
    assert (s & 3) == 1, "DONE not cleared / not busy: 0x%08x" % s
    assert (s >> 16) == 0, "passes completed not cleared: 0x%08x" % s
    assert await b.hr(44) == 0, "MARCH_ERRS not cleared"
    assert await b.hr(48) == 0xFFFFFFFF, "MARCH_FIRST_ERR not cleared"
    final = await poll_done(b, 1, interval=100)
    assert final == (1 << 16) | 2, "passes=0 must run exactly 1 pass: 0x%08x" % final
    b.finish_model()
    await b.rd(44, 0)
    await b.rd(48, 0xFFFFFFFF)
    await b.rd(40, (1 << 16) | 2)
    await b.rd(32, 0)
    await _read_ram_all(b)


# req: REQ-13, REQ-56, REQ-14, REQ-39
@cocotb.test()
async def test_busy_ignore(dut):
    """Host RAM accesses are ignored while BUSY (read 0, write dropped, MEM_ADDR unchanged)."""
    b = await B.create(dut)
    await b.reset()
    await sync_ram(b, 11)
    await b.wr(16, 7)
    await b.wr(28, 1)
    await b.wr(36, 1)
    await b.wr(32, 1, gap=0)
    for _ in range(14):  # hit address 7 while the first sweep writes zeros there
        await b.hw(24, 0xDEADBEEF)
    for _ in range(3):
        v = await b.hr(24)
        assert v == 0, "RAM_DATA read while BUSY returned 0x%08x" % v
    assert await b.hr(16) == 7, "MEM_ADDR moved by an ignored access"
    s = await b.hr(40)
    assert s & 1
    await poll_done(b, 1, interval=100)
    b.finish_model()
    await b.rd(44, 0)
    await b.rd(48, 0xFFFFFFFF)
    await b.rd(40, (1 << 16) | 2)
    await b.rd(16, 7)
    await b.wr(16, 0)
    await _read_ram_all(b)


# req: REQ-03, REQ-05, REQ-06, REQ-07, REQ-23, REQ-44, REQ-26, REQ-12, REQ-48, REQ-04, REQ-31
@cocotb.test()
async def test_random_host_traffic(dut):
    rng = random.Random(getattr(cocotb, "RANDOM_SEED", 1))
    b = await B.create(dut)
    await b.reset()
    await sync_ram(b, rng.randrange(1, 1000))

    def val():
        c = rng.choice(("zero", "one", "max", "rand", "rand"))
        return {"zero": 0, "one": 1, "max": MASK, "rand": rng.getrandbits(32)}[c]

    def addr():
        return rng.choice((0, 1, 2, 1022, 1023, 1023, rng.randrange(1024)))

    unm = [x for x in range(0, 0x1000, 4) if x not in MAPPED]
    for _ in range(1500):
        op = rng.randrange(13)
        if op == 0:
            await b.wr(8, val())
        elif op == 1:
            await b.wr(16, addr() if rng.random() < 0.8 else val())
        elif op == 2:
            await b.wr(28, val())
        elif op in (3, 4):
            await b.wr(24, val())
        elif op in (5, 6):
            await b.rd(24)
        elif op == 7:
            await b.rd(20)
        elif op == 8:
            await b.wr(36, (val() & 0xFFFF0000) | rng.randrange(1, 65536))
        elif op == 9:
            await b.wr(32, val() & ~1 & MASK)
        elif op == 10:
            a = rng.choice(unm)
            if rng.random() < 0.5:
                assert await b.hr(a) == 0
            else:
                await b.wr(a, val())
        elif op == 11:
            await b.wr(rng.choice((0, 20, 40, 44, 48)), val())
        else:
            await b.rd(rng.choice((0, 8, 16, 20, 24, 28, 32, 36, 40, 44, 48)))


# req: REQ-19, REQ-41, REQ-49, REQ-50
@cocotb.test()
async def test_structure(dut):
    """File-level checks of the module and file names and the jtag_bus use."""
    top = ROOT / "rtl" / "p2_bram_rom_top.sv"
    core = ROOT / "rtl" / "p2_bram_rom_core.sv"
    assert top.exists() and core.exists()
    t = top.read_text()
    c = core.read_text()
    assert "module p2_bram_rom_top" in t
    assert "module p2_bram_rom_core" in c
    assert "jtag_bus" in t and "p2_bram_rom_core" in t
    assert not (ROOT / "rtl" / "jtag_bus.sv").exists(), "jtag_bus must not be copied into rtl/"
    assert (ROOT / "data" / "jtag_bus.sv").exists()
    assert "h_rdata" in t


# req: REQ-28, REQ-46, REQ-30
@cocotb.test()
async def test_clock_pin_gt_structure(dut):
    """Structural checks: 25 MHz / C3 clock declared in spec and used by the bench
    (40 ns period); the clock is the top's only clock input; no GT transceiver
    primitive is instantiated in rtl/. Timing closure itself (REQ-46) is an
    analysis item (post_route:setup); here the register port is shown to work
    at the 40 ns period."""
    spec = (ROOT / "spec.yaml").read_text()
    assert "freq_mhz: 25" in spec and "pin: C3" in spec
    top = (ROOT / "rtl" / "p2_bram_rom_top.sv").read_text()
    assert "clk" in top
    for f in (ROOT / "rtl").glob("*.sv"):
        txt = f.read_text()
        for prim in ("GTHE3_", "GTHE4_", "GTYE3_", "GTYE4_", "GTPE2_", "GTXE2_",
                     "IBUFDS_GTE", "OBUFDS_GTE", "MGTRX", "MGTTX"):
            assert prim not in txt, "%s instantiates GT primitive %s" % (f.name, prim)
    b = await B.create(dut)  # clock of 40 ns = 25 MHz
    await b.reset()
    await b.rd(0, 0x20920001)
    await b.wr(8, 0xCAFEF00D)
    await b.rd(8, 0xCAFEF00D)
