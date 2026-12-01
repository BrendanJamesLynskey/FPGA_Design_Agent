"""cocotb bench for p3_crc_engine_core: drives the h_* port, compares with model.py and zlib."""
import random
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import FallingEdge, RisingEdge  # noqa: E402

ID, BUILD, SCRATCH, CTRL, PUSH4, PUSHN, TAIL, CRC, BCNT, BUSY = (
    0x000, 0x004, 0x008, 0x010, 0x014, 0x018, 0x01C, 0x020, 0x024, 0x028)
M32 = 0xFFFFFFFF


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.last = {}
        self.usr = 0

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 6400, units="ps").start())
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        d.usr_access.value = 0
        await FallingEdge(d.clk)
        for _ in range(4):
            await self.tick(rst=1)
        self.m.reset()
        await self.tick()

    async def tick(self, we=0, re=0, addr=0, wdata=0, rst=0):
        d = self.dut
        d.rst.value = rst
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        d.usr_access.value = self.usr
        self.last = self.m.step({"rst": rst, "h_we": we, "h_re": re, "h_addr": addr,
                                 "h_wdata": wdata, "usr_access": self.usr})
        await RisingEdge(d.clk)
        await FallingEdge(d.clk)

    async def write(self, addr, data, idle=0):
        await self.tick(we=1, addr=addr, wdata=data)
        for _ in range(idle):
            await self.tick()

    async def read(self, addr, expect=None):
        """h_re pulse, then idle; value must be valid 2 clocks after the h_re clock and hold."""
        await self.tick(re=1, addr=addr)
        await self.tick()
        await self.tick()
        v2 = int(self.dut.h_rdata.value)
        await self.tick()
        v3 = int(self.dut.h_rdata.value)
        assert v2 == v3, f"h_rdata not stable at 2 clocks: {v2:#x} then {v3:#x} (addr {addr:#x})"
        mv = self.last["h_rdata"]
        assert v3 == mv, f"read {addr:#x}: dut {v3:#x} model {mv:#x}"
        if expect is not None:
            assert v3 == expect & M32, f"read {addr:#x}: dut {v3:#x} expected {expect:#x}"
        return v3

    async def init(self, idle=2):
        await self.write(CTRL, 1, idle=idle)

    async def push_msg(self, data, rnd=None, gap=0):
        n = len(data)
        i = 0
        while n - i >= 4:
            w = int.from_bytes(data[i:i + 4], "little")
            await self.tick(we=1, addr=PUSH4, wdata=w)
            i += 4
            for _ in range(gap if rnd is None else rnd.randint(0, gap)):
                await self.tick()
        r = n - i
        if r:
            w = int.from_bytes(data[i:], "little")
            if rnd is not None:
                w |= rnd.getrandbits(32) & (M32 << (8 * r)) & M32
            tv = r | (0 if rnd is None else (rnd.getrandbits(30) << 2))
            await self.tick(we=1, addr=TAIL, wdata=tv & M32)
            await self.tick(we=1, addr=PUSHN, wdata=w)   # TAIL_LEN written one clock before
        for _ in range(3):
            await self.tick()

    async def check_msg(self, data, rnd=None, gap=0):
        await self.init()
        await self.push_msg(data, rnd, gap)
        crc = await self.read(CRC, zlib.crc32(bytes(data)))
        bc = await self.read(BCNT, len(data))
        bu = await self.read(BUSY, len(data) // 4 + (1 if len(data) % 4 else 0))
        return crc, bc, bu


async def setup(dut):
    b = Bench(dut)
    await b.start()
    return b


# req: REQ-01, REQ-03, REQ-05, REQ-28
@cocotb.test()
async def test_smoke_reset_values(dut):
    b = await setup(dut)
    await b.read(ID, 0x20930001)
    await b.read(SCRATCH, 0)
    await b.read(CRC, 0)
    await b.read(BCNT, 0)
    await b.read(BUSY, 0)
    await b.read(CTRL, 0)
    await b.read(TAIL, 0)


# req: REQ-01, REQ-03, REQ-20, REQ-28
@cocotb.test()
async def test_common_registers_and_reset(dut):
    b = await setup(dut)
    for v in (0xFFFFFFFF, 0x12345678, 0x80000001, 0, 0xA5A5A5A5):
        await b.write(SCRATCH, v, idle=1)
        await b.read(SCRATCH, v)
    await b.write(SCRATCH, 0xDEADBEEF, idle=1)
    await b.write(TAIL, 3, idle=1)
    await b.push_msg(b"abcd")
    # reset clears everything
    await b.tick(rst=1)
    await b.tick(rst=1)
    await b.tick()
    await b.read(SCRATCH, 0)
    await b.read(CRC, 0)
    await b.read(BCNT, 0)
    await b.read(BUSY, 0)
    await b.read(TAIL, 0)
    await b.read(ID, 0x20930001)


# req: REQ-02
@cocotb.test()
async def test_build_register(dut):
    b = await setup(dut)
    for v in (0, 0xCAFEF00D, 0x12345678):
        b.usr = v
        await b.tick()
        await b.tick()
        await b.read(BUILD, v)
    b.usr = 0


# req: REQ-04, REQ-05, REQ-07, REQ-08
@cocotb.test()
async def test_crc_vectors(dut):
    b = await setup(dut)
    for msg in (b"", b"123456789", b"a", b"ab", b"abc", b"abcd", b"abcde",
                bytes(range(64)), bytes([0xFF] * 9), bytes(300)):
        await b.check_msg(msg)
    # known value
    await b.check_msg(b"123456789")
    await b.read(CRC, 0xCBF43926)


# req: REQ-07
@cocotb.test()
async def test_push4_byte_order(dut):
    b = await setup(dut)
    await b.init()
    await b.tick(we=1, addr=PUSH4, wdata=0x04030201)
    await b.tick()
    await b.tick()
    await b.read(CRC, zlib.crc32(bytes([1, 2, 3, 4])))
    await b.init()
    await b.tick(we=1, addr=PUSH4, wdata=0x01020304)
    await b.tick()
    await b.tick()
    await b.read(CRC, zlib.crc32(bytes([4, 3, 2, 1])))


# req: REQ-08, REQ-10, REQ-09, REQ-12
@cocotb.test()
async def test_pushn_and_tail_len(dut):
    b = await setup(dut)
    w = 0xA1B2C3D4
    for n in range(4):
        await b.init()
        await b.write(TAIL, n, idle=1)
        await b.read(TAIL, n)
        await b.write(PUSHN, w, idle=2)
        exp = w.to_bytes(4, "little")[:n]
        await b.read(CRC, zlib.crc32(exp))
        await b.read(BCNT, n)
        await b.read(BUSY, 1 if n else 0)
    # TAIL_LEN 0: nothing changes even after earlier data
    await b.init()
    await b.push_msg(b"hello world!")
    c0 = await b.read(CRC)
    k0 = await b.read(BCNT)
    u0 = await b.read(BUSY)
    await b.write(TAIL, 0, idle=1)
    for _ in range(3):
        await b.write(PUSHN, 0x55AA55AA, idle=1)
    assert await b.read(CRC) == c0
    assert await b.read(BCNT) == k0
    assert await b.read(BUSY) == u0
    # only bits 1:0 stored
    for v in (0x4, 0x5, 0x6, 0x7, 0xFFFFFFFC, 0xFFFFFFFF, 0x80000002):
        await b.write(TAIL, v, idle=1)
        await b.read(TAIL, v & 3)
    await b.init()
    await b.write(TAIL, 0xFFFFFFFD, idle=1)   # stored as 1
    await b.write(PUSHN, 0x11223344, idle=2)
    await b.read(CRC, zlib.crc32(b"\x44"))
    await b.read(BCNT, 1)


# req: REQ-06, REQ-11, REQ-12, REQ-23
@cocotb.test()
async def test_counters(dut):
    b = await setup(dut)
    for words in (1, 2, 5, 17):
        await b.init()
        await b.push_msg(bytes(range(4 * words)))
        await b.read(BCNT, 4 * words)
        await b.read(BUSY, words)
    # PUSH_N with N=0 amid pushes does not count
    await b.init()
    await b.write(TAIL, 0, idle=1)
    await b.write(PUSH4, 1, idle=0)
    await b.write(PUSHN, 2, idle=0)
    await b.write(PUSH4, 3, idle=2)
    await b.read(BUSY, 2)
    await b.read(BCNT, 8)


# req: REQ-13, REQ-23
@cocotb.test()
async def test_back_to_back_pushes(dut):
    b = await setup(dut)
    rnd = random.Random(7)
    await b.init()
    data = bytes(rnd.getrandbits(8) for _ in range(4 * 64))
    for i in range(0, len(data), 4):
        await b.tick(we=1, addr=PUSH4, wdata=int.from_bytes(data[i:i + 4], "little"))
    await b.tick()
    await b.tick()
    await b.read(CRC, zlib.crc32(data))
    await b.read(BCNT, len(data))
    await b.read(BUSY, 64)
    # mixed PUSH4 / PUSH_N back to back with TAIL_LEN set up front
    await b.init()
    await b.write(TAIL, 3, idle=1)
    seq = []
    for k in range(20):
        w = rnd.getrandbits(32)
        if k % 2:
            await b.tick(we=1, addr=PUSHN, wdata=w)
            seq.append(w.to_bytes(4, "little")[:3])
        else:
            await b.tick(we=1, addr=PUSH4, wdata=w)
            seq.append(w.to_bytes(4, "little"))
    await b.tick()
    await b.tick()
    ref = b"".join(seq)
    await b.read(CRC, zlib.crc32(ref))
    await b.read(BCNT, len(ref))
    await b.read(BUSY, 20)


# req: REQ-14, REQ-15, REQ-16, REQ-31, REQ-32
# Reading for "push in the same clock as INIT": the h_* port has one write per clock, so
# the push that meets INIT is the one written in the clock right after the INIT write
# (model.py: it takes effect after INIT). A push written one clock BEFORE INIT is wiped.
@cocotb.test()
async def test_init(dut):
    b = await setup(dut)
    await b.push_msg(b"some bytes!!")
    await b.read(CRC)
    await b.write(CTRL, 1, idle=0)
    await b.tick()
    await b.tick()
    await b.read(CRC, 0)
    await b.read(BCNT, 0)
    await b.read(BUSY, 0)
    await b.read(CTRL, 0)
    # push in the clock before INIT is wiped
    await b.write(PUSH4, 0x12345678, idle=0)
    await b.write(CTRL, 1, idle=3)
    await b.read(CRC, 0)
    await b.read(BCNT, 0)
    await b.read(BUSY, 0)
    # push right after INIT (adjacent clocks): follows the model
    await b.write(CTRL, 1, idle=0)
    await b.write(PUSH4, 0x12345678, idle=3)
    await b.read(CRC)
    await b.read(BCNT)
    await b.read(BUSY)
    # INIT with other bits set; reserved bits read 0
    await b.write(CTRL, 0xFFFFFFFF, idle=3)
    await b.read(CTRL, 0)
    await b.read(CRC, 0)
    await b.read(BCNT, 0)
    # CTRL write without bit 0 does not init
    await b.write(PUSH4, 0x01020304, idle=2)
    c = await b.read(CRC)
    await b.write(CTRL, 0xFFFFFFFE, idle=3)
    assert await b.read(CRC) == c
    await b.read(CTRL, 0)
    # INIT repeated, and a message after INIT is right
    await b.check_msg(b"after init")
    await b.write(CTRL, 1)
    await b.write(CTRL, 1, idle=3)
    await b.read(CRC, 0)


# req: REQ-17
@cocotb.test()
async def test_crc_read_visibility(dut):
    b = await setup(dut)
    await b.init()
    await b.write(PUSH4, 0x04030201, idle=3)
    old = await b.read(CRC)
    # push in clock t, CRC read in clock t+1: shows the push
    await b.tick(we=1, addr=PUSH4, wdata=0x08070605)
    await b.tick(re=1, addr=CRC)
    for _ in range(3):
        await b.tick()
    assert int(dut.h_rdata.value) == zlib.crc32(bytes(range(1, 9)))
    assert int(dut.h_rdata.value) == b.last["h_rdata"]
    # CRC read in clock t, push in clock t+1: read shows the state before the push
    await b.tick(re=1, addr=CRC)
    await b.tick(we=1, addr=PUSH4, wdata=0x0C0B0A09)
    for _ in range(3):
        await b.tick()
    assert int(dut.h_rdata.value) == zlib.crc32(bytes(range(1, 9)))
    assert old != zlib.crc32(bytes(range(1, 9)))
    await b.read(CRC, zlib.crc32(bytes(range(1, 13))))


# req: REQ-18, REQ-29
@cocotb.test()
async def test_read_latency_and_hold(dut):
    b = await setup(dut)
    await b.write(SCRATCH, 0xCAFE0001, idle=2)
    await b.tick(re=1, addr=SCRATCH)
    await b.tick()
    await b.tick()
    assert int(dut.h_rdata.value) == 0xCAFE0001      # 2 clocks after the h_re clock
    # hold while the design changes
    await b.write(SCRATCH, 0x11111111)
    await b.write(PUSH4, 0xFFFFFFFF)
    for _ in range(6):
        await b.tick()
        assert int(dut.h_rdata.value) == 0xCAFE0001
    # read of CRC, then more pushes: value held
    await b.tick(re=1, addr=CRC)
    await b.tick()
    await b.tick()
    held = int(dut.h_rdata.value)
    assert held == b.last["h_rdata"]
    for k in range(5):
        await b.tick(we=1, addr=PUSH4, wdata=k)
        assert int(dut.h_rdata.value) == held
    # back-to-back reads of different registers
    await b.tick(re=1, addr=ID)
    await b.tick(re=1, addr=SCRATCH)
    await b.tick()
    await b.tick()
    await b.tick()
    assert int(dut.h_rdata.value) == 0x11111111


# req: REQ-19, REQ-30, REQ-20
@cocotb.test()
async def test_unmapped_and_readonly(dut):
    b = await setup(dut)
    await b.write(SCRATCH, 0x5A5A5A5A, idle=1)
    await b.write(TAIL, 2, idle=1)
    await b.init()
    await b.push_msg(b"xyzw12")
    snap = {}
    for r in (SCRATCH, TAIL, CRC, BCNT, BUSY, CTRL, ID):
        snap[r] = await b.read(r)
    for a in (0x00C, 0x02C, 0x030, 0x040, 0x0FC, 0x100, 0x200, 0x800, 0xFFC, 0x3F0):
        await b.write(a, 0xFFFFFFFF, idle=1)
        await b.read(a, 0)
    for a in (0x00C, 0x02C, 0xFFC, 0x014, 0x018):   # unmapped and write-only reads
        await b.read(a, 0)
    for r in snap:
        assert await b.read(r) == snap[r], f"register {r:#x} changed by unmapped write"
    # writes to RO registers ignored
    for r in (ID, BUILD, CRC, BCNT, BUSY):
        await b.write(r, 0xFFFFFFFF, idle=1)
        await b.write(r, 0, idle=1)
    for r in snap:
        assert await b.read(r) == snap[r], f"RO write changed {r:#x}"


# req: REQ-24
@cocotb.test()
async def test_sfp_tx_disable(dut):
    b = await setup(dut)
    have = hasattr(dut, "sfp_tx_disable")
    for k in range(30):
        await b.tick(we=1, addr=PUSH4, wdata=k)
        if have:
            assert int(dut.sfp_tx_disable.value) == 1
        assert b.last["sfp_tx_disable"] == 1
    if have:
        await b.tick(rst=1)
        assert int(dut.sfp_tx_disable.value) == 1


# req: REQ-04, REQ-06, REQ-11, REQ-27, REQ-33
@cocotb.test()
async def test_random_messages(dut):
    b = await setup(dut)
    rnd = random.Random(cocotb.RANDOM_SEED)
    lens = [0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65, 300, 301, 256]
    while len(lens) < 1000:
        lens.append(rnd.randint(0, 70))
    rnd.shuffle(lens)
    for L in lens:
        data = bytes(rnd.getrandbits(8) for _ in range(L))
        await b.check_msg(data, rnd=rnd, gap=rnd.choice([0, 0, 0, 1]))
        if rnd.random() < 0.05:
            await b.write(SCRATCH, rnd.getrandbits(32), idle=1)
