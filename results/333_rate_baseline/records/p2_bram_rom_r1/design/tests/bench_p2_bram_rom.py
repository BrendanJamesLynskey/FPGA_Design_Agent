"""cocotb bench for p2_bram_rom_core: lockstep against model.Model (register port driven directly)."""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

DESIGN_DIR = Path(__file__).resolve().parents[1]
MASK = 0xFFFFFFFF

ID, BUILD, SCRATCH, MEM_ADDR, ROM_DATA, RAM_DATA, MEM_CTRL = 0x00, 0x04, 0x08, 0x10, 0x14, 0x18, 0x1C
MARCH_CTRL, MARCH_PASSES, MARCH_STATUS, MARCH_ERRS, MARCH_FIRST = 0x20, 0x24, 0x28, 0x2C, 0x30

_S = {}


def hex_rom():
    words = []
    for line in open(DESIGN_DIR / "data" / "rom_init.hex"):
        line = line.split("//")[0].strip()
        for tok in line.split():
            words.append(int(tok.replace("_", ""), 16) & MASK)
    return (words + [0] * 1024)[:1024]


class Bench:
    def __init__(self, dut, m):
        self.dut = dut
        self.m = m
        try:
            self.led = dut.led
        except AttributeError:
            self.led = None

    async def cyc(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        out = self.m.step({"h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata})
        await RisingEdge(d.clk)
        await Timer(1, "ns")
        return out

    async def idle(self, n):
        for _ in range(n):
            await self.cyc()

    async def write(self, addr, val):
        await self.cyc(we=1, addr=addr, wdata=val)

    async def read(self, addr, cmp=True):
        out = await self.cyc(re=1, addr=addr)
        await self.idle(2)
        got = int(self.dut.h_rdata.value)
        if cmp:
            exp = out["h_rdata"]
            assert got == exp, f"read 0x{addr:03x}: got 0x{got:08x} exp 0x{exp:08x}"
        await self.idle(1)
        assert int(self.dut.h_rdata.value) == got, f"h_rdata not held at 0x{addr:03x}"
        return got

    def check_led(self, busy, done):
        if self.led is not None:
            assert int(self.led.value) == (done << 1) | busy, f"led {int(self.led.value)} busy={busy} done={done}"

    async def wait_model_done(self, limit=400000):
        n = 0
        while self.m.busy and n < limit:
            await self.cyc()
            n += 1
        assert not self.m.busy, "model never finished"

    async def finish(self, margin=150):
        """Run lockstep until model done, then poll RTL until DONE."""
        await self.wait_model_done()
        await self.idle(margin)
        st = await self.read(MARCH_STATUS, cmp=False)
        assert st & 2 and not st & 1, f"RTL not done after model done: status 0x{st:08x}"

    async def ram_all(self, expect=None):
        """Walk all RAM words with AUTOINC (compared to the model, and to expect(i) if given)."""
        await self.write(MEM_CTRL, 1)
        await self.write(MEM_ADDR, 0)
        for i in range(1024):
            v = await self.read(RAM_DATA)
            if expect is not None:
                assert v == expect(i), f"RAM[{i}]=0x{v:08x} expected 0x{expect(i):08x}"
        assert await self.read(MEM_ADDR) == 0
        await self.write(MEM_CTRL, 0)


async def get_bench(dut):
    cocotb.start_soon(Clock(dut.clk, 40, "ns").start())
    first = "m" not in _S
    if first:
        dut.rst.value = 1
        dut.h_we.value = 0
        dut.h_re.value = 0
        dut.h_addr.value = 0
        dut.h_wdata.value = 0
        for _ in range(20):
            await RisingEdge(dut.clk)
        dut.rst.value = 0
        await Timer(1, "ns")
        _S["m"] = model.Model()
        _S["m"].reset()
    b = Bench(dut, _S["m"])
    if first:
        await b.idle(3)
    return b


# req: REQ-43, REQ-45, REQ-48, REQ-52, REQ-50, REQ-51, REQ-53
@cocotb.test()
async def test_reset_values(dut):
    b = await get_bench(dut)
    assert await b.read(ID) == 0x20920001
    b1 = await b.read(BUILD, cmp=False)
    assert await b.read(BUILD, cmp=False) == b1
    for a in (SCRATCH, MEM_ADDR, MEM_CTRL, MARCH_CTRL, MARCH_PASSES, MARCH_STATUS, MARCH_ERRS, MARCH_FIRST):
        await b.read(a)
    assert await b.read(SCRATCH) == 0
    assert await b.read(MARCH_PASSES) == 1
    assert await b.read(MARCH_FIRST) == MASK
    assert await b.read(MARCH_STATUS) == 0
    assert await b.read(ROM_DATA) == hex_rom()[0]
    assert await b.read(RAM_DATA) == 0xC0DE0000
    b.check_led(0, 0)
    try:
        sfp = dut.sfp_tx_disable
        assert int(sfp.value) == 1
    except AttributeError:
        dut._log.info("sfp_tx_disable is not a core port (top level only)")


# req: REQ-01, REQ-02, REQ-07, REQ-08, REQ-09
@cocotb.test()
async def test_rom_walk(dut):
    b = await get_bench(dut)
    rom = hex_rom()
    # AUTOINC=0: ROM read leaves MEM_ADDR unchanged
    await b.write(MEM_CTRL, 0)
    await b.write(MEM_ADDR, 3)
    assert await b.read(ROM_DATA) == rom[3]
    assert await b.read(ROM_DATA) == rom[3]
    assert await b.read(MEM_ADDR) == 3
    # AUTOINC=1: walk all words, wrap 1023 -> 0
    await b.write(MEM_CTRL, 1)
    await b.write(MEM_ADDR, 0)
    for i in range(1024):
        assert await b.read(ROM_DATA) == rom[i], f"ROM[{i}]"
        exp = (i + 1) % 1024
        got = await b.read(MEM_ADDR)
        assert got == exp, f"MEM_ADDR after ROM read at {i}: {got}"
    await b.write(MEM_CTRL, 0)
    # ROM is never written
    await b.write(MEM_ADDR, 9)
    await b.write(ROM_DATA, 0x12345678)
    assert await b.read(ROM_DATA) == rom[9]


# req: REQ-03, REQ-04, REQ-10, REQ-11, REQ-12, REQ-13
@cocotb.test()
async def test_ram_walk(dut):
    b = await get_bench(dut)
    # initial contents (before any march)
    await b.ram_all(lambda i: 0xC0DE0000 + i)
    # write all words with AUTOINC (wrap on the last write), read back
    pat = lambda i: (i * 0x9E3779B1 + 0x1234567) & MASK
    await b.write(MEM_CTRL, 1)
    await b.write(MEM_ADDR, 0)
    for i in range(1024):
        await b.write(RAM_DATA, pat(i))
    assert await b.read(MEM_ADDR) == 0
    await b.write(MEM_CTRL, 0)
    await b.ram_all(pat)
    # AUTOINC=0: no increment on read or write
    await b.write(MEM_ADDR, 1023)
    await b.write(RAM_DATA, 0xA5A5A5A5)
    assert await b.read(MEM_ADDR) == 1023
    assert await b.read(RAM_DATA) == 0xA5A5A5A5
    assert await b.read(MEM_ADDR) == 1023
    # AUTOINC=1 read at 1023 wraps to 0
    await b.write(MEM_CTRL, 1)
    assert await b.read(RAM_DATA) == 0xA5A5A5A5
    assert await b.read(MEM_ADDR) == 0
    await b.write(MEM_ADDR, 1023)
    await b.write(RAM_DATA, 0x5A5A5A5A)
    assert await b.read(MEM_ADDR) == 0
    await b.write(MEM_CTRL, 0)
    await b.write(MEM_ADDR, 1023)
    assert await b.read(RAM_DATA) == 0x5A5A5A5A


# req: REQ-05, REQ-06, REQ-14, REQ-07, REQ-09, REQ-12
@cocotb.test()
async def test_mem_addr(dut):
    b = await get_bench(dut)
    for v in (0, 1, 0x3FF, 0x400, 0xFFFFFFFF, 0x155, 0xFFFFFC00, 0x2AA, 0x80000001):
        await b.write(MEM_ADDR, v)
        got = await b.read(MEM_ADDR)
        assert got == v & 0x3FF, f"MEM_ADDR write 0x{v:x} read 0x{got:x}"
    assert await b.read(MEM_CTRL) == 0
    await b.write(MEM_CTRL, 1)
    assert await b.read(MEM_CTRL) == 1
    await b.write(MEM_CTRL, 0)
    assert await b.read(MEM_CTRL) == 0
    await b.write(MEM_ADDR, 100)
    await b.read(RAM_DATA)
    await b.read(ROM_DATA)
    assert await b.read(MEM_ADDR) == 100
    await b.write(MEM_CTRL, 1)
    await b.read(RAM_DATA)
    await b.read(ROM_DATA)
    assert await b.read(MEM_ADDR) == 102
    await b.write(MEM_CTRL, 0)
    await b.write(MEM_ADDR, 0)


# req: REQ-36, REQ-37, REQ-38, REQ-39, REQ-40, REQ-41, REQ-42, REQ-43, REQ-44, REQ-46, REQ-47
@cocotb.test()
async def test_register_port(dut):
    b = await get_bench(dut)
    # write effect: visible to a read in the very next clock
    for v in (0xFFFFFFFF, 0x80000001, 0x12345678, 0, 0xDEADBEEF):
        await b.cyc(we=1, addr=SCRATCH, wdata=v)
        out = await b.cyc(re=1, addr=SCRATCH)
        await b.idle(2)
        assert int(dut.h_rdata.value) == v, f"SCRATCH 0x{v:x}"
    # low address bits ignored
    await b.write(SCRATCH + 2, 0x0BADF00D)
    assert await b.read(SCRATCH + 3) == 0x0BADF00D
    assert await b.read(SCRATCH) == 0x0BADF00D
    # hold until next h_re, even with writes in between
    v1 = await b.read(SCRATCH)
    await b.write(SCRATCH, (~v1) & MASK)
    await b.idle(4)
    assert int(dut.h_rdata.value) == v1
    assert await b.read(SCRATCH) == (~v1) & MASK
    # RO registers ignore writes
    snap = {}
    for a in (ID, ROM_DATA, MARCH_STATUS, MARCH_ERRS, MARCH_FIRST, SCRATCH, MEM_ADDR, MEM_CTRL, MARCH_PASSES):
        snap[a] = await b.read(a)
    build = await b.read(BUILD, cmp=False)
    for a in (ID, BUILD, ROM_DATA, MARCH_STATUS, MARCH_ERRS, MARCH_FIRST):
        await b.write(a, 0xFFFFFFFF)
        await b.write(a, 0)
    assert await b.read(ID) == 0x20920001
    assert await b.read(BUILD, cmp=False) == build
    for a in snap:
        assert await b.read(a) == snap[a], f"0x{a:x} changed by RO write"
    # unmapped addresses: read 0, write ignored
    unmapped = [0x00C, 0x034, 0x038, 0x03C, 0x040, 0x07C, 0x080, 0x100, 0x400, 0x800, 0xFFC, 0xFF0]
    for a in unmapped:
        await b.write(a, 0xFFFFFFFF)
    for a in unmapped:
        assert await b.read(a) == 0, f"unmapped 0x{a:x}"
    for a in snap:
        assert await b.read(a) == snap[a], f"0x{a:x} changed by unmapped write"
    await b.read(MARCH_CTRL)
    # 32-bit registers on 4-byte steps: each mapped register distinct
    await b.write(SCRATCH, 0xCAFEF00D)
    await b.write(MEM_ADDR, 0x2A)
    assert await b.read(SCRATCH) == 0xCAFEF00D
    assert await b.read(MEM_ADDR) == 0x2A
    await b.write(MEM_ADDR, 0)
    await b.write(SCRATCH, 0)


# req: REQ-15, REQ-16, REQ-21, REQ-22, REQ-23, REQ-24, REQ-25, REQ-33, REQ-34, REQ-49, REQ-28, REQ-26, REQ-32
@cocotb.test()
async def test_march_single(dut):
    # reading: a START while BUSY is ignored (an ignored START would not extend the run)
    b = await get_bench(dut)
    await b.write(MEM_CTRL, 0)
    await b.write(MARCH_CTRL, 1)
    st = await b.read(MARCH_STATUS, cmp=False)
    assert st & 1 and not st & 2, f"status after START 0x{st:08x}"
    ctrl = await b.read(MARCH_CTRL, cmp=False)
    assert ctrl & 1 == 0, "START must self-clear"
    b.check_led(1, 0)
    await b.idle(5)
    zeros = 0
    for it in range(500):
        await b.idle(16)
        if it == 250:
            await b.write(MARCH_CTRL, 1)  # START while BUSY: ignored
        if it % 25 == 3:
            await b.write(MEM_ADDR, 7)
            assert await b.read(MEM_ADDR, cmp=False) == 7  # MEM_ADDR writable during BUSY
        await b.write(MEM_ADDR, 0)
        await b.write(RAM_DATA, 0xDEADBEEF)  # ignored while BUSY
        v = await b.read(RAM_DATA, cmp=False)
        assert v == 0, f"RAM_DATA read during BUSY returned 0x{v:08x}"
        zeros += 1
        if it % 100 == 0:
            st = await b.read(MARCH_STATUS, cmp=False)
            assert st & 1 and not st & 2
    await b.finish(margin=100)
    b.check_led(0, 1)
    assert await b.read(MARCH_STATUS) == (1 << 16) | 2
    assert await b.read(MARCH_ERRS) == 0
    assert await b.read(MARCH_FIRST) == MASK
    await b.ram_all(lambda i: 0)


# req: REQ-18, REQ-26, REQ-27, REQ-30, REQ-31, REQ-32, REQ-20, REQ-23, REQ-22
@cocotb.test()
async def test_march_fault(dut):
    b = await get_bench(dut)
    await b.write(MARCH_PASSES, 3)
    assert await b.read(MARCH_PASSES) == 3
    await b.write(MARCH_CTRL, 2)
    assert await b.read(MARCH_CTRL) == 2  # INJECT_FAULT reads back
    await b.write(MARCH_CTRL, 3)
    ctrl = await b.read(MARCH_CTRL, cmp=False)
    assert ctrl == 2, f"MARCH_CTRL after START+INJECT = 0x{ctrl:x}"
    # first pass done: FIRST_ERR is 5
    for _ in range(200):
        await b.idle(100)
        st = await b.read(MARCH_STATUS, cmp=False)
        if (st >> 16) >= 1:
            break
    assert (st >> 16) >= 1 and st & 1
    assert await b.read(MARCH_FIRST, cmp=False) == 5
    assert await b.read(MARCH_ERRS, cmp=False) >= 1
    await b.finish(margin=250)
    assert await b.read(MARCH_STATUS) == (3 << 16) | 2
    assert await b.read(MARCH_ERRS) == 3
    assert await b.read(MARCH_FIRST) == 5
    assert await b.read(MARCH_PASSES) == 3
    await b.ram_all(lambda i: 0)


# req: REQ-17, REQ-54, REQ-55, REQ-56, REQ-19, REQ-20, REQ-28, REQ-16
@cocotb.test()
async def test_march_restart(dut):
    b = await get_bench(dut)
    # previous run left ERRS=3, FIRST=5, DONE=1, passes=3
    assert await b.read(MARCH_ERRS) == 3
    await b.write(MARCH_PASSES, 0xABCD0000)  # 16-bit register, value 0 runs 1 pass
    assert await b.read(MARCH_PASSES) == 0
    await b.write(MARCH_CTRL, 1)  # INJECT_FAULT=0, START
    st = await b.read(MARCH_STATUS, cmp=False)
    assert st == 1, f"status right after START 0x{st:08x}"
    assert await b.read(MARCH_ERRS, cmp=False) == 0
    assert await b.read(MARCH_FIRST, cmp=False) == MASK
    assert await b.read(MARCH_CTRL, cmp=False) == 0
    await b.finish(margin=100)
    assert await b.read(MARCH_STATUS) == (1 << 16) | 2
    assert await b.read(MARCH_ERRS) == 0
    assert await b.read(MARCH_FIRST) == MASK
    assert await b.read(MARCH_PASSES) == 0
    await b.write(MARCH_PASSES, 0xFFFF)
    assert await b.read(MARCH_PASSES) == 0xFFFF
    await b.write(MARCH_PASSES, 1)


# req: REQ-20, REQ-29, REQ-23, REQ-26, REQ-28, REQ-32
@cocotb.test()
async def test_march_multi(dut):
    # the 200-pass run of REQ-29 is scaled to 5 passes here (200 passes = 2M clocks); hardware runs 200.
    b = await get_bench(dut)
    await b.write(MARCH_PASSES, 5)
    await b.write(MARCH_CTRL, 1)
    await b.finish(margin=400)
    assert await b.read(MARCH_STATUS) == (5 << 16) | 2
    assert await b.read(MARCH_ERRS) == 0
    assert await b.read(MARCH_FIRST) == MASK
    await b.write(MARCH_PASSES, 1)
    await b.ram_all(lambda i: 0)


# req: REQ-37, REQ-38, REQ-39, REQ-40, REQ-41, REQ-42, REQ-05, REQ-06, REQ-07, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-47, REQ-44, REQ-46
@cocotb.test()
async def test_random_traffic(dut):
    b = await get_bench(dut)
    rng = random.Random(cocotb.RANDOM_SEED)
    mapped = [ID, SCRATCH, MEM_ADDR, ROM_DATA, RAM_DATA, MEM_CTRL, MARCH_CTRL, MARCH_PASSES,
              MARCH_STATUS, MARCH_ERRS, MARCH_FIRST]
    unmapped = [0x00C, 0x034, 0x040, 0x100, 0x7FC, 0xFFC, 0x3C]

    def val():
        c = rng.choice(["zero", "one", "max", "rand", "rand"])
        return {"zero": 0, "one": 1, "max": MASK, "rand": rng.getrandbits(32)}[c]

    await b.write(MEM_CTRL, 0)
    for n in range(3000):
        r = rng.random()
        if r < 0.15:
            a = rng.choice(unmapped)
        else:
            a = rng.choice(mapped)
        a |= rng.choice([0, 0, 0, 1, 2, 3]) if a < 0x400 else 0
        if rng.random() < 0.5:
            v = val()
            if (a & ~3) == MARCH_CTRL:
                v &= 2  # never START in random traffic
            if (a & ~3) == MARCH_PASSES:
                v &= 0xF
            if (a & ~3) == MEM_ADDR and rng.random() < 0.5:
                v = rng.choice([0, 1, 1022, 1023, 1024])
            await b.write(a, v)
        else:
            await b.read(a)
        await b.idle(rng.choice([0, 0, 1, 2]))
    await b.write(MEM_CTRL, 0)
