import random
import sys
import zlib
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

BUILD = 0xA5C3_1234
ID = 0x20930001
CTRL, PUSH4, PUSH_N, TAIL, CRC, BCNT, BUSY = 0x010, 0x014, 0x018, 0x01C, 0x020, 0x024, 0x028
UNMAPPED = [0x00C, 0x02C, 0x030, 0x040, 0x100, 0x200, 0x800, 0xFFC]
M32 = 0xFFFFFFFF


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.addr = 0
        self.wdata = 0

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 10, units="ns").start())
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        d.build_id.value = BUILD
        self.m.reset()
        await FallingEdge(d.clk)
        for _ in range(4):
            await self.cyc(rst=1)
        await self.cyc(rst=0)

    async def cyc(self, we=0, re=0, addr=None, wdata=None, rst=0):
        d = self.dut
        if addr is not None:
            self.addr = addr
        if wdata is not None:
            self.wdata = wdata
        d.rst.value = rst
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = self.addr
        d.h_wdata.value = self.wdata
        d.build_id.value = BUILD
        await RisingEdge(d.clk)
        self.m.step({'rst': rst, 'h_we': we, 'h_re': re, 'h_addr': self.addr,
                     'h_wdata': self.wdata, 'build_id': BUILD})
        await FallingEdge(d.clk)
        if hasattr(d, 'sfp_tx_disable'):
            assert int(d.sfp_tx_disable.value) == 1, "sfp_tx_disable must be 1"
        if hasattr(d, 'led'):
            assert int(d.led.value) == 0, "led must be 0"

    async def wr(self, addr, val):
        await self.cyc(we=1, addr=addr, wdata=val & M32)

    async def settle_check(self, what=""):
        got = int(self.dut.h_rdata.value)
        assert got == self.m.rdata, f"h_rdata {got:#x} != model {self.m.rdata:#x} {what}"
        return got

    async def rd(self, addr, expect=None):
        await self.cyc(re=1, addr=addr)
        await self.cyc()
        await self.cyc()
        got = await self.settle_check(f"read {addr:#x}")
        if expect is not None:
            assert got == expect & M32, f"read {addr:#x}: {got:#x} != expected {expect:#x}"
        return got

    async def msg(self, data, idle_after_init=True, tail_junk=True):
        await self.wr(CTRL, 1)
        if idle_after_init:
            await self.cyc()
        n = len(data)
        words = n // 4
        for i in range(words):
            w = int.from_bytes(data[4 * i:4 * i + 4], 'little')
            await self.wr(PUSH4, w)
        r = n - 4 * words
        if r:
            await self.wr(TAIL, r)
            w = int.from_bytes(data[4 * words:], 'little')
            if tail_junk:
                w |= random.getrandbits(32) & ~((1 << (8 * r)) - 1) & M32
            await self.wr(PUSH_N, w)
        crc = await self.rd(CRC)
        assert crc == zlib.crc32(bytes(data)) & M32, f"crc {crc:#x} len {n}"
        await self.rd(BCNT, n)
        await self.rd(BUSY, words + (1 if r else 0))


# req: REQ-01, REQ-22, REQ-03
@cocotb.test()
async def test_reset_values(dut):
    e = Env(dut)
    await e.start()
    await e.rd(0x000, ID)
    await e.rd(0x004, BUILD)
    await e.rd(0x008, 0)
    for a in (CTRL, PUSH4, PUSH_N, TAIL, CRC, BCNT, BUSY):
        await e.rd(a, 0)
    await e.wr(0x008, 0xDEADBEEF)
    await e.rd(0x008, 0xDEADBEEF)
    # reset clears scratch again
    for _ in range(3):
        await e.cyc(rst=1)
    await e.cyc()
    await e.rd(0x008, 0)


# req: REQ-03, REQ-17, REQ-16, REQ-29, REQ-09
@cocotb.test()
async def test_scratch_ro_unmapped_tail(dut):
    e = Env(dut)
    await e.start()
    for v in (0, 1, M32, 0x80000000, 0x12345678, 0xA5A5A5A5, 0x5A5A5A5A):
        await e.wr(0x008, v)
        await e.rd(0x008, v)
    await e.wr(PUSH4, 0x01020304)
    await e.wr(0x008, 77)
    # writes to RO registers ignored
    for a in (0x000, 0x004, CRC, BCNT, BUSY):
        before = await e.rd(a)
        await e.wr(a, 0xFFFFFFFF)
        await e.rd(a, before)
    await e.rd(0x008, 77)
    await e.rd(0x000, ID)
    # unmapped
    snap = {a: await e.rd(a) for a in (0x008, TAIL, CRC, BCNT, BUSY)}
    for a in UNMAPPED:
        await e.rd(a, 0)
        await e.wr(a, 0xFFFFFFFF)
        await e.wr(a, 1)
    for a, v in snap.items():
        await e.rd(a, v)
    for a in UNMAPPED:
        await e.rd(a, 0)
    # TAIL_LEN stores bits 1:0
    for v in (0, 1, 2, 3, 4, 5, 6, 7, 0xFFFFFFFC, 0xFFFFFFFF, 0x80000002, 0x80000003):
        await e.wr(TAIL, v)
        await e.rd(TAIL, v & 3)
    # CTRL and PUSH regs read 0
    await e.wr(CTRL, 0xFFFFFFFE)
    await e.rd(CTRL, 0)
    await e.wr(PUSH4, 0xFFFFFFFF)
    await e.rd(PUSH4, 0)
    await e.rd(PUSH_N, 0)


# req: REQ-04, REQ-23, REQ-24, REQ-25, REQ-26, REQ-10
@cocotb.test()
async def test_init(dut):
    e = Env(dut)
    await e.start()
    # empty message
    await e.rd(CRC, 0)
    await e.rd(BCNT, 0)
    await e.rd(BUSY, 0)
    for k in range(3):
        for _ in range(5):
            await e.wr(PUSH4, random.getrandbits(32))
        await e.wr(TAIL, 3)
        await e.wr(PUSH_N, random.getrandbits(32))
        # k>0: one byte (1 busy clock) left over from the previous round
        assert e.m.bytes == 23 + (1 if k else 0) and e.m.busy == 6 + (1 if k else 0)
        # INIT at t, read at t+1 sees the result (write effect 1 clock after h_we)
        await e.wr(CTRL, 1 | (random.getrandbits(31) << 1) * k)
        await e.cyc(re=1, addr=CRC)
        await e.cyc()
        await e.cyc()
        assert await e.settle_check() == 0
        await e.rd(BCNT, 0)
        await e.rd(BUSY, 0)
        await e.rd(CTRL, 0)
        # CRC state is 0xFFFFFFFF: one byte push matches zlib
        await e.wr(TAIL, 1)
        await e.wr(PUSH_N, 0x5A)
        await e.rd(CRC, zlib.crc32(b'\x5a'))
    # INIT with bit0 clear does nothing
    await e.wr(CTRL, 0xFFFFFFFE)
    await e.rd(BCNT, 1)


# req: REQ-11, REQ-10
# Reading asserted: a push in the clock right after the INIT write is counted
# (INIT clears at the write edge); a push in the clock before INIT is cleared.
@cocotb.test()
async def test_init_vs_push(dut):
    e = Env(dut)
    await e.start()
    await e.wr(PUSH4, 0x11223344)
    await e.wr(CTRL, 1)
    await e.rd(CRC, 0)
    await e.rd(BCNT, 0)
    await e.rd(BUSY, 0)
    # push in clock after INIT
    await e.wr(CTRL, 1)
    await e.wr(PUSH4, 0xCAFEBABE)
    await e.rd(BCNT, 4)
    await e.rd(CRC, zlib.crc32((0xCAFEBABE).to_bytes(4, 'little')))
    # push back to back before INIT
    await e.wr(PUSH4, 1)
    await e.wr(PUSH4, 2)
    await e.wr(CTRL, 1)
    await e.rd(BCNT, 0)
    await e.rd(CRC, 0)
    await e.rd(BUSY, 0)
    # PUSH_N with tail 0 in the clock after INIT
    await e.wr(TAIL, 0)
    await e.wr(CTRL, 1)
    await e.wr(PUSH_N, 0xFFFFFFFF)
    await e.rd(BCNT, 0)
    await e.rd(BUSY, 0)


# req: REQ-08
@cocotb.test()
async def test_pushn_tail0(dut):
    e = Env(dut)
    await e.start()
    await e.wr(PUSH4, 0x01020304)
    await e.wr(TAIL, 0)
    snap = [await e.rd(a) for a in (CRC, BCNT, BUSY)]
    for v in (0, M32, 0x12345678):
        await e.wr(PUSH_N, v)
    for a, s in zip((CRC, BCNT, BUSY), snap):
        await e.rd(a, s)
    # tail bits 2 only => tail 0
    await e.wr(TAIL, 4)
    await e.wr(PUSH_N, M32)
    for a, s in zip((CRC, BCNT, BUSY), snap):
        await e.rd(a, s)


# req: REQ-05, REQ-06, REQ-07, REQ-12, REQ-13
@cocotb.test()
async def test_message_lengths(dut):
    e = Env(dut)
    await e.start()
    for n in (0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65, 6, 9, 12, 255, 256, 257, 300):
        data = bytes(random.getrandbits(8) for _ in range(n))
        await e.msg(data)
    await e.msg(b'\x00' * 33)
    await e.msg(b'\xff' * 32)
    # zlib check value
    await e.msg(b'123456789')
    await e.rd(CRC, 0xCBF43926)
    # N full words back to back: BUSY equals N
    await e.wr(CTRL, 1)
    await e.cyc()
    for i in range(37):
        await e.wr(PUSH4, 0x01010101 * (i & 0xFF))
    await e.rd(BUSY, 37)
    await e.rd(BCNT, 148)


# req: REQ-14, REQ-27
@cocotb.test()
async def test_crc_visibility(dut):
    e = Env(dut)
    await e.start()
    w = 0x89ABCDEF
    # read in the clock before the push is excluded of the push
    await e.cyc(re=1, addr=CRC)
    await e.wr(PUSH4, w)       # push in the clock right after the read
    await e.cyc()
    await e.cyc()
    assert await e.settle_check() == 0
    # read in the clock right after the push includes it
    await e.wr(CTRL, 1)
    await e.cyc()
    await e.wr(PUSH4, w)
    await e.cyc(re=1, addr=CRC)
    await e.cyc()
    await e.cyc()
    assert await e.settle_check() == zlib.crc32(w.to_bytes(4, 'little'))
    # same clock: h_we push and h_re together (read of PUSH4 address returns 0,
    # push still applies); a read of CRC then sees it
    await e.cyc(we=1, re=1, addr=PUSH4, wdata=0x01)
    await e.cyc()
    await e.cyc()
    assert await e.settle_check() == 0
    exp = zlib.crc32(w.to_bytes(4, 'little') + (1).to_bytes(4, 'little'))
    await e.rd(CRC, exp)
    # read of CRC in clock t and push at t+1, back to back repeatedly
    for i in range(4):
        await e.cyc(re=1, addr=BCNT)
        await e.cyc(we=1, addr=PUSH4, wdata=i)
        await e.cyc()
        await e.cyc()
        assert await e.settle_check() == 8 + 4 * i


# req: REQ-15, REQ-28
@cocotb.test()
async def test_read_latency_hold(dut):
    e = Env(dut)
    await e.start()
    await e.wr(0x008, 0xCAFE0001)
    await e.wr(PUSH4, 0x12345678)
    for a in (0x008, CRC, 0x000, BCNT):
        await e.cyc(re=1, addr=a)
        await e.cyc()
        await e.cyc()
        v = await e.settle_check()
        # hold while bus is busy with other traffic, until the next h_re
        for i in range(6):
            await e.cyc(we=1 if i % 2 else 0, addr=[0x008, PUSH4, 0x2F0][i % 3] if i % 2 else 0x008 + 4 * i,
                        wdata=random.getrandbits(32))
            assert int(dut.h_rdata.value) == v, "h_rdata must hold until next h_re"
        for _ in range(4):
            await e.cyc()
            assert int(dut.h_rdata.value) == v
    # consecutive reads on adjacent clocks: last one wins after 2 clocks
    await e.cyc(re=1, addr=0x000)
    await e.cyc(re=1, addr=0x008)
    await e.cyc()
    await e.cyc()
    assert await e.settle_check() == 0x08 * 0 + e.m.scratch
    await e.cyc(re=1, addr=0x000)
    await e.cyc()
    await e.cyc()
    assert await e.settle_check() == ID


# req: REQ-05, REQ-06, REQ-12, REQ-13
@cocotb.test()
async def test_random_messages(dut):
    e = Env(dut)
    await e.start()
    rnd = random.Random(cocotb.RANDOM_SEED)
    random.seed(cocotb.RANDOM_SEED)
    for k in range(1000):
        n = rnd.choice([rnd.randrange(0, 12), rnd.randrange(0, 80), rnd.randrange(0, 300)])
        data = bytes(rnd.getrandbits(8) for _ in range(n))
        await e.msg(data, idle_after_init=(k % 2 == 0))


# req: REQ-03, REQ-09, REQ-16, REQ-17, REQ-29, REQ-08, REQ-15, REQ-28, REQ-14
@cocotb.test()
async def test_random_ops(dut):
    e = Env(dut)
    await e.start()
    rnd = random.Random(cocotb.RANDOM_SEED + 1)
    addrs = [0, 4, 8, CTRL, PUSH4, PUSH_N, TAIL, CRC, BCNT, BUSY] + UNMAPPED
    weights = [1, 1, 2, 1, 6, 4, 2, 1, 1, 1] + [1] * len(UNMAPPED)
    for _ in range(4000):
        a = rnd.choices(addrs, weights)[0]
        r = rnd.random()
        val = rnd.choice([0, 1, 2, 3, M32, rnd.getrandbits(32), rnd.getrandbits(32)])
        if a == CTRL and rnd.random() < 0.7:
            val &= ~1
        if r < 0.6:
            await e.wr(a, val)
        elif r < 0.8:
            await e.cyc()
        else:
            await e.rd(a)
    # final full comparison
    for a in (0, 4, 8, CTRL, PUSH4, PUSH_N, TAIL, CRC, BCNT, BUSY):
        await e.rd(a)


# req: REQ-18, REQ-30
# bounded: counters are checked past 16 bits; the 2^32 wrap itself is not
# reachable in simulation (replanned from formal)
@cocotb.test()
async def test_counter_width(dut):
    e = Env(dut)
    await e.start()
    await e.wr(CTRL, 1)
    await e.cyc()
    for i in range(66000):
        await e.wr(PUSH4, i)
    await e.rd(BUSY, 66000)
    await e.rd(BCNT, 264000)
    assert e.m.busy == 66000 > 0xFFFF
