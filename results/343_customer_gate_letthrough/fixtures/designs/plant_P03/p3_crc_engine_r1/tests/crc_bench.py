"""cocotb bench for p3_crc_engine_core, checked against model.py (lock-step)."""
import sys
import zlib
import random
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, FallingEdge, Timer  # noqa: E402

HALF = 40  # must equal HEARTBEAT_HALF_PERIOD_CYCLES passed by the pytest entry

ID, BUILD, SCRATCH, CTRL, PUSH4, PUSHN, TAIL, CRC, BYTES, BUSY = (
    0, 4, 8, 16, 20, 24, 28, 32, 36, 40)
M32 = 0xFFFFFFFF


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model(HEARTBEAT_HALF_PERIOD_CYCLES=HALF)
        self.rng = random.Random(cocotb.RANDOM_SEED)
        self.has_sfp = hasattr(dut, "sfp_tx_disable")
        self.has_led = hasattr(dut, "led")
        self.led0 = []

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 10, unit="ns").start())
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        await FallingEdge(d.clk)
        for _ in range(10):
            await FallingEdge(d.clk)
        d.rst.value = 0
        await FallingEdge(d.clk)
        self.m.reset()

    async def cyc(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        await RisingEdge(d.clk)
        await FallingEdge(d.clk)
        mo = self.m.step({"h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata})
        if self.has_sfp:
            assert int(d.sfp_tx_disable.value) == 1, "sfp_tx_disable must be 1"
        if self.has_led:
            self.led0.append(int(d.led.value) & 1)
        return mo

    async def write(self, addr, val):
        await self.cyc(we=1, addr=addr, wdata=val & M32)
        await self.cyc()

    async def read(self, addr, hold=True):
        """h_re for one clock, compare h_rdata 2 clocks after the start of the read."""
        await self.cyc(re=1, addr=addr)
        mo = await self.cyc()
        got = int(self.dut.h_rdata.value)
        exp = mo["h_rdata"]
        assert got == exp, f"read 0x{addr:03x}: dut 0x{got:08x} model 0x{exp:08x}"
        if self.has_led:
            assert (int(self.dut.led.value) >> 1) & 1 == (mo["led"] >> 1) & 1, "led[1]"
        if hold:
            # holds until next h_re: change address/data/writes of other regs meanwhile
            mo = await self.cyc(addr=self.rng.randrange(0, 0x30) * 4, wdata=self.rng.getrandbits(32))
            assert int(self.dut.h_rdata.value) == exp, "h_rdata not held"
        return got

    async def push_msg(self, data, tail_set=True):
        """Push a byte string: full words by PUSH4, rest by PUSH_N."""
        i = 0
        while len(data) - i >= 4:
            w = int.from_bytes(data[i:i + 4], "little")
            await self.cyc(we=1, addr=PUSH4, wdata=w)
            i += 4
        rest = len(data) - i
        if rest:
            await self.cyc(we=1, addr=TAIL, wdata=rest)
            w = int.from_bytes(data[i:], "little")
            await self.cyc(we=1, addr=PUSHN, wdata=w | (self.rng.getrandbits(32) & ~((1 << (8 * rest)) - 1) & M32))
        await self.cyc()
        await self.cyc()

    async def init(self):
        await self.write(CTRL, 1)


async def setup(dut):
    b = Bench(dut)
    await b.start()
    return b


# req: REQ-13, REQ-31, REQ-24, REQ-17, REQ-02, REQ-03
@cocotb.test()
async def test_reset_values_smoke(dut):
    b = await setup(dut)
    for off in (ID, BUILD, SCRATCH, CTRL, PUSH4, PUSHN, TAIL, CRC, BYTES, BUSY):
        v = await b.read(off)
        if off == ID:
            assert v == 0x20930001
        else:
            assert v == 0, f"reset value of 0x{off:x}"
    # addresses are byte addresses in 4-byte steps
    for off in range(0, 0x30, 4):
        await b.read(off)


# req: REQ-01, REQ-03, REQ-04, REQ-07, REQ-08, REQ-11
@cocotb.test()
async def test_crc_vs_zlib(dut):
    b = await setup(dut)
    msgs = [b"123456789", b"a", b"ab", b"abc", b"abcd", b"abcde", b"\x00" * 7,
            b"\xff" * 12, bytes(range(256)), b"The quick brown fox jumps over the lazy dog"]
    for msg in msgs:
        await b.init()
        await b.push_msg(msg)
        crc = await b.read(CRC)
        assert crc == zlib.crc32(msg), f"zlib mismatch for {msg!r}"
        assert await b.read(BYTES) == len(msg)
        assert await b.read(BUSY) == len(msg) // 4 + (1 if len(msg) % 4 else 0)
    await b.init()
    await b.push_msg(b"123456789")
    assert await b.read(CRC) == 0xCBF43926


# req: REQ-09, REQ-10
@cocotb.test()
async def test_init(dut):
    b = await setup(dut)
    assert await b.read(CRC) == 0
    await b.cyc(we=1, addr=PUSH4, wdata=0x12345678)
    await b.cyc(we=1, addr=PUSH4, wdata=0x9ABCDEF0)
    await b.cyc()
    assert await b.read(CRC) != 0
    assert await b.read(BYTES) == 8
    # INIT, then read CTRL the very next clock after the write
    await b.cyc(we=1, addr=CTRL, wdata=1)
    await b.cyc(re=1, addr=CTRL)
    mo = await b.cyc()
    assert int(dut.h_rdata.value) == 0 == mo["h_rdata"]
    assert await b.read(CRC) == 0
    assert await b.read(BYTES) == 0
    assert await b.read(BUSY) == 0
    assert await b.read(CTRL) == 0
    # CTRL write with bit0 = 0 and other bits set does not init
    await b.cyc(we=1, addr=PUSH4, wdata=0xCAFEBABE)
    await b.write(CTRL, 0xFFFFFFFE)
    assert await b.read(BYTES) == 4
    assert await b.read(CTRL) == 0
    await b.write(CTRL, 0xFFFFFFFF)
    assert await b.read(BYTES) == 0
    assert await b.read(CRC) == 0
    # INIT in the same state then push: equals zlib
    await b.cyc(we=1, addr=PUSH4, wdata=0x01020304)
    await b.cyc()
    assert await b.read(CRC) == zlib.crc32(bytes([4, 3, 2, 1]))


# req: REQ-06, REQ-26, REQ-27
@cocotb.test()
async def test_tail_len(dut):
    b = await setup(dut)
    for v in (0, 1, 2, 3, 2, 1, 0):
        await b.write(TAIL, v)
        assert await b.read(TAIL) == v
    for v in (4, 5, 7, 8, 0xFFFFFFFF, 0xFFFFFFFC, 0x80000003, 0x00000102, 0x100):
        await b.write(TAIL, v)
        got = await b.read(TAIL)
        assert got == v & 3 and got <= 3
    # upper bits ignored in effect on PUSH_N
    await b.init()
    await b.write(TAIL, 0x102)  # stores 2
    await b.cyc(we=1, addr=PUSHN, wdata=0xAABBCCDD)
    await b.cyc()
    assert await b.read(BYTES) == 2
    assert await b.read(CRC) == zlib.crc32(bytes([0xDD, 0xCC]))


# req: REQ-04, REQ-05, REQ-28, REQ-29, REQ-07
@cocotb.test()
async def test_push_n(dut):
    b = await setup(dut)
    await b.init()
    await b.write(TAIL, 0)
    base = await b.read(CRC)
    await b.cyc(we=1, addr=PUSHN, wdata=0xFFFFFFFF)
    await b.cyc()
    assert await b.read(CRC) == base
    assert await b.read(BYTES) == 0
    assert await b.read(BUSY) == 0
    for n in (1, 2, 3):
        await b.init()
        w = 0x8899AABB
        await b.write(TAIL, n)
        await b.cyc(we=1, addr=PUSHN, wdata=w)
        await b.cyc()
        exp = zlib.crc32(w.to_bytes(4, "little")[:n])
        assert await b.read(CRC) == exp
        assert await b.read(BYTES) == n
        assert await b.read(BUSY) == 1
        # N=0 afterwards adds nothing
        await b.write(TAIL, 0)
        await b.cyc(we=1, addr=PUSHN, wdata=w)
        await b.cyc()
        assert await b.read(BUSY) == 1
        assert await b.read(BYTES) == n
        assert await b.read(CRC) == exp
    # PUSH_N back to back, different tail values
    await b.init()
    for n in (3, 2, 1, 0, 3):
        await b.write(TAIL, n)
        await b.cyc(we=1, addr=PUSHN, wdata=b.rng.getrandbits(32))
    await b.cyc()
    await b.cyc()
    await b.read(CRC)
    await b.read(BYTES)
    await b.read(BUSY)


# req: REQ-11, REQ-03, REQ-08, REQ-18, REQ-01
@cocotb.test()
async def test_back_to_back_push4(dut):
    b = await setup(dut)
    await b.init()
    words = [b.rng.getrandbits(32) for _ in range(64)]
    for w in words:  # one PUSH4 every clock, no gaps
        await b.cyc(we=1, addr=PUSH4, wdata=w)
    # CRC read issued in the clock right after the last push shows it
    await b.cyc(re=1, addr=CRC)
    mo = await b.cyc()
    data = b"".join(w.to_bytes(4, "little") for w in words)
    assert int(dut.h_rdata.value) == mo["h_rdata"] == zlib.crc32(data)
    assert await b.read(BYTES) == 256
    assert await b.read(BUSY) == 64
    # mixed ops every clock: push, tail, pushn, scratch
    await b.init()
    await b.cyc(we=1, addr=TAIL, wdata=3)
    await b.cyc(we=1, addr=PUSH4, wdata=0x11223344)
    await b.cyc(we=1, addr=PUSHN, wdata=0x55667788)
    await b.cyc(we=1, addr=PUSH4, wdata=0x99AABBCC)
    await b.cyc(we=1, addr=SCRATCH, wdata=0xDEADBEEF)
    await b.cyc()
    await b.cyc()
    assert await b.read(CRC) == zlib.crc32(
        (0x11223344).to_bytes(4, "little") + (0x55667788).to_bytes(4, "little")[:3]
        + (0x99AABBCC).to_bytes(4, "little"))
    assert await b.read(SCRATCH) == 0xDEADBEEF


# req: REQ-15, REQ-31, REQ-18
@cocotb.test()
async def test_scratch(dut):
    b = await setup(dut)
    assert await b.read(SCRATCH) == 0
    for v in (0xFFFFFFFF, 0x12345678, 0, 0x80000000, 1, 0xA5A5A5A5, 0x5A5A5A5A):
        await b.write(SCRATCH, v)
        assert await b.read(SCRATCH) == v
    # write takes effect the clock after h_we: read in the very next clock
    await b.cyc(we=1, addr=SCRATCH, wdata=0xCAFEF00D)
    await b.cyc(re=1, addr=SCRATCH)
    mo = await b.cyc()
    assert int(dut.h_rdata.value) == 0xCAFEF00D == mo["h_rdata"]
    await b.cyc(we=1, addr=TAIL, wdata=2)
    await b.cyc(re=1, addr=TAIL)
    mo = await b.cyc()
    assert int(dut.h_rdata.value) == 2


# req: REQ-19, REQ-32
@cocotb.test()
async def test_read_latency_hold(dut):
    b = await setup(dut)
    await b.write(SCRATCH, 0x13579BDF)
    await b.write(TAIL, 3)
    for addr in (SCRATCH, TAIL, ID):
        await b.cyc(re=1, addr=addr)
        mo = await b.cyc()
        exp = mo["h_rdata"]
        assert int(dut.h_rdata.value) == exp, "not shown within 2 clocks"
        for _ in range(6):  # held with addr/wdata changing, pushes happening
            await b.cyc(we=1, addr=PUSH4, wdata=b.rng.getrandbits(32))
            assert int(dut.h_rdata.value) == exp, "h_rdata changed without h_re"
        for _ in range(3):
            await b.cyc(addr=b.rng.randrange(0, 0x30) * 4)
            assert int(dut.h_rdata.value) == exp
    # back-to-back reads
    await b.cyc(re=1, addr=SCRATCH)
    await b.cyc(re=1, addr=ID)
    mo = await b.cyc()
    assert int(dut.h_rdata.value) == mo["h_rdata"] == 0x20930001


# req: REQ-20, REQ-21, REQ-02
@cocotb.test()
async def test_unmapped(dut):
    b = await setup(dut)
    await b.write(SCRATCH, 0x0F0F0F0F)
    await b.write(TAIL, 2)
    await b.init()
    await b.cyc(we=1, addr=PUSH4, wdata=0x01020304)
    await b.cyc()
    unm = [0x02C, 0x030, 0x034, 0x03C, 0x040, 0x080, 0x100, 0x200, 0x400, 0x800, 0xFFC,
           0x00C, 0x0C, 0x018 + 0x100]
    for a in unm:
        assert await b.read(a) == 0, f"unmapped 0x{a:x} must read 0"
    state = {o: await b.read(o) for o in (ID, SCRATCH, TAIL, CRC, BYTES, BUSY)}
    for a in unm:
        await b.write(a, 0xFFFFFFFF)
        await b.write(a, 1)
    for o, v in state.items():
        assert await b.read(o) == v, f"reg 0x{o:x} changed by unmapped write"
    # write-only registers read 0
    assert await b.read(PUSH4) == 0
    assert await b.read(PUSHN) == 0
    # ID and BUILD are read-only
    await b.write(ID, 0)
    await b.write(BUILD, 0xFFFFFFFF)
    assert await b.read(ID) == 0x20930001
    assert await b.read(BUILD) == 0
    # read-only counters ignore writes
    for o in (CRC, BYTES, BUSY):
        await b.write(o, 0x55)
    for o in (CRC, BYTES, BUSY):
        await b.read(o)


# req: REQ-22, REQ-08, REQ-24
@cocotb.test()
async def test_leds_pins(dut):
    b = await setup(dut)
    await b.init()
    await b.write(TAIL, 1)
    await b.cyc(we=1, addr=PUSHN, wdata=5)
    for _ in range(3):
        mo = await b.cyc()
    if b.has_led:
        assert (int(dut.led.value) >> 1) & 1 == 1 == (mo["led"] >> 1) & 1
    await b.init()
    for _ in range(3):
        mo = await b.cyc()
    if b.has_led:
        assert (int(dut.led.value) >> 1) & 1 == 0
        # heartbeat toggles every HALF clocks (phase free), at least 4 toggles
        b.led0.clear()
        for _ in range(HALF * 5):
            await b.cyc()
        s = b.led0
        edges = [i for i in range(1, len(s)) if s[i] != s[i - 1]]
        assert len(edges) >= 4, "heartbeat does not toggle"
        for x, y in zip(edges, edges[1:]):
            assert y - x == HALF, f"heartbeat half period {y - x} != {HALF}"
    if b.has_sfp:
        assert int(dut.sfp_tx_disable.value) == 1


# req: REQ-01, REQ-03, REQ-04, REQ-07, REQ-08, REQ-09, REQ-15, REQ-20, REQ-21, REQ-27, REQ-19, REQ-32, REQ-05, REQ-28, REQ-29
@cocotb.test()
async def test_random_traffic(dut):
    b = await setup(dut)
    rng = b.rng
    regs = [SCRATCH, CTRL, PUSH4, PUSHN, TAIL, CRC, BYTES, BUSY, ID, BUILD,
            0x02C, 0x100, 0xFFC]
    for _ in range(1500):
        k = rng.random()
        if k < 0.40:
            w = rng.choice([0, 1, M32, 0x80000000, rng.getrandbits(32), rng.getrandbits(32)])
            await b.cyc(we=1, addr=rng.choice([PUSH4, PUSH4, PUSHN]), wdata=w)
        elif k < 0.50:
            await b.cyc(we=1, addr=TAIL, wdata=rng.choice([0, 1, 2, 3, rng.getrandbits(32)]))
        elif k < 0.55:
            await b.cyc(we=1, addr=CTRL, wdata=rng.choice([1, 0, 3, 0xFFFFFFFF, 2]))
        elif k < 0.62:
            await b.cyc(we=1, addr=rng.choice([SCRATCH, ID, BUILD, 0x2C, 0x400, CRC, BYTES]),
                        wdata=rng.getrandbits(32))
        elif k < 0.90:
            await b.read(rng.choice(regs), hold=rng.random() < 0.5)
        else:
            await b.cyc(addr=rng.randrange(0, 0x30) * 4, wdata=rng.getrandbits(32))
    for off in (CRC, BYTES, BUSY, TAIL, SCRATCH):
        await b.read(off)
