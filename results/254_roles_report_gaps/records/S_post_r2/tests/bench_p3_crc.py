"""cocotb bench for p3_crc_engine_core: every cycle is compared with model.Model.

Single write port: INIT and a push can never be in the same clock through the
register port, so REQ-08 is checked on adjacent clocks (INIT then push, push then
INIT) -- the reading is: a push written in the clock right after INIT is accepted,
a push written right before INIT is cleared.
BUILD (offset 4) is not read: its input port is driven only on the board.
Only word-aligned byte addresses are used.
"""
import random
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import FallingEdge, RisingEdge  # noqa: E402

ID, SCRATCH, CTRL, PUSH4, PUSH_N, TAIL, CRC, BCNT, BUSY = 0, 8, 16, 20, 24, 28, 32, 36, 40
MAPPED = {0, 4, 8, 16, 20, 24, 28, 32, 36, 40}
M32 = 0xFFFFFFFF


class Bench:
    def __init__(self, dut, seed=1):
        self.dut = dut
        self.m = model.Model()
        self.rng = random.Random(seed)
        self.checking = False
        self.cycles = 0

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 10000, "ps").start())
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        await FallingEdge(d.clk)
        await self.cyc(rst=1)
        self.checking = True
        for _ in range(2):
            await self.cyc(rst=1)
        await self.cyc()

    async def cyc(self, we=0, re=0, addr=0, wdata=0, rst=0):
        d = self.dut
        assert not (we and re)
        d.rst.value = rst
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        await RisingEdge(d.clk)
        await FallingEdge(d.clk)
        out = self.m.step({'rst': rst, 'h_we': we, 'h_re': re, 'h_addr': addr, 'h_wdata': wdata})
        self.cycles += 1
        if self.checking:
            got = d.h_rdata.value
            assert got.is_resolvable, "h_rdata unresolved"
            assert int(got) == out['h_rdata'], \
                f"h_rdata {int(got):#x} != model {out['h_rdata']:#x} (we={we} re={re} addr={addr:#x} rst={rst})"
            if hasattr(d, 'sfp_tx_disable'):
                assert int(d.sfp_tx_disable.value) == 1, "sfp_tx_disable not 1"
        return out

    async def write(self, addr, val):
        await self.cyc(we=1, addr=addr, wdata=val & M32)

    async def read(self, addr):
        await self.cyc(re=1, addr=addr)
        return int(self.dut.h_rdata.value)

    async def idle(self, n=1):
        for _ in range(n):
            await self.cyc()

    async def send(self, data, tail_pad=True):
        """INIT + PUSH4 words back to back + tail via TAIL_LEN/PUSH_N."""
        await self.write(CTRL, 1)
        n4 = len(data) // 4
        for i in range(n4):
            w = int.from_bytes(data[4 * i:4 * i + 4], 'little')
            await self.write(PUSH4, w)
        r = len(data) % 4
        if r:
            await self.write(TAIL, r)
            w = int.from_bytes(data[4 * n4:], 'little')
            if tail_pad:
                w |= self.rng.getrandbits(8 * (4 - r)) << (8 * r)
            await self.write(PUSH_N, w)
        return n4 + (1 if r else 0)

    async def check_msg(self, data):
        busy = await self.send(data)
        crc = await self.read(CRC)
        assert crc == zlib.crc32(data), f"CRC {crc:#x} != zlib {zlib.crc32(data):#x} len {len(data)}"
        assert await self.read(BCNT) == len(data)
        assert await self.read(BUSY) == busy


async def mk(dut, seed=None):
    if seed is None:
        seed = int(cocotb.RANDOM_SEED) if hasattr(cocotb, 'RANDOM_SEED') else 1
    b = Bench(dut, seed)
    await b.start()
    return b


# req: REQ-02, REQ-11, REQ-13, REQ-20, REQ-16
@cocotb.test()
async def test_smoke_reset_values(dut):
    b = await mk(dut)
    assert await b.read(ID) == 0x20930001
    assert await b.read(CRC) == 0
    assert await b.read(BCNT) == 0
    assert await b.read(BUSY) == 0
    assert await b.read(SCRATCH) == 0
    assert await b.read(TAIL) == 0
    assert await b.read(CTRL) == 0
    assert await b.read(PUSH4) == 0
    assert await b.read(PUSH_N) == 0
    await b.idle(3)


# req: REQ-02, REQ-13, REQ-24
@cocotb.test()
async def test_reset_midrun(dut):
    b = await mk(dut)
    await b.write(SCRATCH, 0xDEADBEEF)
    await b.write(TAIL, 3)
    await b.write(PUSH4, 0x12345678)
    await b.write(PUSH4, 0x9ABCDEF0)
    assert await b.read(CRC) != 0
    await b.cyc(rst=1)
    await b.cyc(rst=1)
    await b.cyc()
    for a in (CRC, BCNT, BUSY, SCRATCH, TAIL):
        assert await b.read(a) == 0, a
    assert await b.read(ID) == 0x20930001


# req: REQ-20
@cocotb.test()
async def test_sfp_tx_disable(dut):
    b = await mk(dut)
    if not hasattr(dut, 'sfp_tx_disable'):
        dut._log.info("core has no sfp_tx_disable port; checked at top level only")
    for i in range(50):
        await b.cyc(we=1, addr=PUSH4, wdata=b.rng.getrandbits(32))
        assert not hasattr(dut, 'sfp_tx_disable') or int(dut.sfp_tx_disable.value) == 1


# req: REQ-01, REQ-03, REQ-04, REQ-06, REQ-09, REQ-18
@cocotb.test()
async def test_crc_messages(dut):
    b = await mk(dut)
    # known vector
    await b.check_msg(b"123456789")
    assert zlib.crc32(b"123456789") == 0xCBF43926
    await b.check_msg(b"")
    for n in list(range(0, 13)) + [63, 64, 65, 255, 256, 257, 300, 511]:
        await b.check_msg(bytes(b.rng.getrandbits(8) for _ in range(n)))
    await b.check_msg(bytes([0xFF] * 40))
    await b.check_msg(bytes(40))
    # CRC visible from the clock after the push: read in the very next cycle
    await b.write(CTRL, 1)
    await b.write(PUSH4, 0x04030201)
    assert await b.read(CRC) == zlib.crc32(bytes([1, 2, 3, 4]))
    # long back-to-back run, no gaps, 4 bytes per clock
    data = bytes(b.rng.getrandbits(8) for _ in range(1024))
    await b.write(CTRL, 1)
    for i in range(0, 1024, 4):
        await b.cyc(we=1, addr=PUSH4, wdata=int.from_bytes(data[i:i + 4], 'little'))
    assert await b.read(CRC) == zlib.crc32(data)
    assert await b.read(BCNT) == 1024
    assert await b.read(BUSY) == 256


# req: REQ-06, REQ-05, REQ-10, REQ-25
@cocotb.test()
async def test_tail_len_push_n(dut):
    b = await mk(dut)
    # TAIL_LEN stores bits 1:0 only
    for v in (0, 1, 2, 3, 4, 5, 6, 7, 0xFFFFFFFC, 0xFFFFFFFD, 0xFFFFFFFE, 0xFFFFFFFF, 0x80000002, 0x12345679):
        await b.write(TAIL, v)
        r = await b.read(TAIL)
        assert r == v & 3, (hex(v), r)
    # PUSH_N consumes exactly N low bytes
    for n in range(4):
        for _ in range(8):
            w = b.rng.getrandbits(32)
            await b.write(CTRL, 1)
            await b.write(TAIL, n)
            await b.write(PUSH_N, w)
            assert await b.read(CRC) == zlib.crc32(w.to_bytes(4, 'little')[:n])
            assert await b.read(BCNT) == n
            assert await b.read(BUSY) == (1 if n else 0)
    # tail 0 changes nothing, after a non-trivial history
    await b.write(CTRL, 1)
    await b.write(PUSH4, 0xCAFEBABE)
    before = [await b.read(a) for a in (CRC, BCNT, BUSY)]
    await b.write(TAIL, 0)
    await b.write(PUSH_N, 0xFFFFFFFF)
    await b.write(PUSH_N, 0x0)
    await b.write(TAIL, 4)  # stores 0
    await b.write(PUSH_N, 0x12345678)
    after = [await b.read(a) for a in (CRC, BCNT, BUSY)]
    assert before == after
    # TAIL_LEN is not touched by INIT
    await b.write(TAIL, 2)
    await b.write(CTRL, 1)
    assert await b.read(TAIL) == 2


# req: REQ-07, REQ-08, REQ-24, REQ-09
@cocotb.test()
async def test_init(dut):
    b = await mk(dut)
    await b.write(TAIL, 3)
    await b.write(PUSH4, 0x11223344)
    await b.write(PUSH_N, 0x55667788)
    assert await b.read(BCNT) == 7
    # INIT, read in the very next clock
    await b.write(CTRL, 1)
    assert await b.read(CRC) == 0
    assert await b.read(BCNT) == 0
    assert await b.read(BUSY) == 0
    assert await b.read(CTRL) == 0  # self-clearing
    # INIT with no bytes pushed after an INIT already done
    await b.write(CTRL, 1)
    assert await b.read(CRC) == 0
    # push in the clock right after INIT is accepted (INIT does not linger)
    await b.write(CTRL, 1)
    await b.write(PUSH4, 0xA1B2C3D4)
    await b.write(PUSH4, 0x01020304)
    d = (0xA1B2C3D4).to_bytes(4, 'little') + (0x01020304).to_bytes(4, 'little')
    assert await b.read(CRC) == zlib.crc32(d)
    assert await b.read(BUSY) == 2
    # push in the clock right before INIT is dropped by INIT
    await b.write(PUSH4, 0xFFFFFFFF)
    await b.write(CTRL, 1)
    assert await b.read(CRC) == 0
    assert await b.read(BCNT) == 0
    # INIT in the clock right before a read of the counters, with no gap pushes
    await b.cyc(we=1, addr=PUSH4, wdata=0x55AA55AA)
    await b.cyc(we=1, addr=CTRL, wdata=1)
    await b.cyc(we=1, addr=PUSH4, wdata=0x01010101)
    assert await b.read(BCNT) == 4
    assert await b.read(BUSY) == 1
    assert await b.read(CRC) == zlib.crc32(b"\x01\x01\x01\x01")
    # only bit 0 triggers INIT
    for v in (0, 2, 0xFFFFFFFE, 0x80000000):
        await b.write(CTRL, v)
        assert await b.read(BCNT) == 4
    for v in (1, 3, 0xFFFFFFFF, 0x80000001):
        await b.write(PUSH4, 5)
        await b.write(CTRL, v)
        assert await b.read(BCNT) == 0
        assert await b.read(CRC) == 0
        assert await b.read(CTRL) == 0


# req: REQ-11, REQ-13, REQ-27, REQ-15, REQ-14, REQ-28, REQ-29, REQ-16, REQ-17
@cocotb.test()
async def test_registers(dut):
    b = await mk(dut)
    # SCRATCH full 32-bit
    for v in (0, 0xFFFFFFFF, 0x80000000, 1, 0xA5A5A5A5, 0x5A5A5A5A, 0x12345678):
        await b.write(SCRATCH, v)
        assert await b.read(SCRATCH) == v
    # write takes effect the clock after h_we: read in the very next clock
    await b.cyc(we=1, addr=SCRATCH, wdata=0xCAFE0001)
    await b.cyc(re=1, addr=SCRATCH)
    assert int(dut.h_rdata.value) == 0xCAFE0001
    # state to protect
    await b.write(TAIL, 3)
    await b.write(PUSH4, 0x01020304)
    await b.write(PUSH_N, 0x00A0B0C0)
    snap = {a: await b.read(a) for a in (ID, SCRATCH, TAIL, CRC, BCNT, BUSY, CTRL)}
    # writes to RO registers ignored
    for a in (ID, CRC, BCNT, BUSY, 4):
        for v in (0xFFFFFFFF, 0, 0x12345678):
            await b.write(a, v)
    for a, v in snap.items():
        assert await b.read(a) == v, a
    # unmapped addresses read 0 (all word addresses)
    for a in range(0, 0x1000, 4):
        if a in MAPPED:
            continue
        assert await b.read(a) == 0, hex(a)
    # writes to unmapped addresses change nothing (aliases of mapped ones included)
    for a in range(0, 0x1000, 4):
        if a in MAPPED:
            continue
        await b.write(a, 0xFFFFFFFF if a & 4 else 0x00000001)
    for a, v in snap.items():
        assert await b.read(a) == v, a
    for a in range(0, 0x1000, 4):
        if a in MAPPED:
            continue
        assert await b.read(a) == 0, hex(a)
    # h_rdata holds until the next h_re, through writes and idle
    assert await b.read(ID) == 0x20930001
    for i in range(10):
        await b.cyc(we=1, addr=PUSH4, wdata=b.rng.getrandbits(32))
        assert int(dut.h_rdata.value) == 0x20930001
    await b.idle(5)
    assert int(dut.h_rdata.value) == 0x20930001
    # consecutive reads
    await b.cyc(re=1, addr=SCRATCH)
    await b.cyc(re=1, addr=ID)
    await b.cyc(re=1, addr=TAIL)
    await b.idle(2)


# req: REQ-01, REQ-03, REQ-04, REQ-06, REQ-09, REQ-10, REQ-14, REQ-15, REQ-16, REQ-17, REQ-23, REQ-25, REQ-27, REQ-28, REQ-29, REQ-30
@cocotb.test()
async def test_random_traffic(dut):
    b = await mk(dut)
    rng = b.rng
    acc = bytearray()
    tail = 0
    ncyc = 0
    for _ in range(12000):
        op = rng.choices(
            ['p4', 'pn', 'tail', 'init', 'scr', 'rd', 'rdun', 'wrun', 'wrro', 'idle', 'msg'],
            [30, 15, 6, 3, 3, 14, 4, 3, 3, 8, 1])[0]
        cls = rng.choice(['zero', 'one', 'max', 'rand', 'rand'])
        w = {'zero': 0, 'one': 1, 'max': M32, 'rand': rng.getrandbits(32)}[cls]
        if op == 'p4':
            await b.write(PUSH4, w)
            acc += w.to_bytes(4, 'little')
        elif op == 'pn':
            await b.write(PUSH_N, w)
            acc += w.to_bytes(4, 'little')[:tail]
        elif op == 'tail':
            await b.write(TAIL, w)
            tail = w & 3
        elif op == 'init':
            await b.write(CTRL, w | 1 if rng.random() < .8 else w & ~1)
            # recompute from the model instead of tracking: re-sync below
            if (await b.read(BCNT)) == 0:
                acc = bytearray()
        elif op == 'scr':
            await b.write(SCRATCH, w)
            assert await b.read(SCRATCH) == w
        elif op == 'rd':
            a = rng.choice([ID, SCRATCH, CTRL, PUSH4, PUSH_N, TAIL, CRC, BCNT, BUSY])
            v = await b.read(a)
            if a == CRC:
                assert v == zlib.crc32(bytes(acc))
            if a == BCNT:
                assert v == len(acc) & M32
            if a == TAIL:
                assert v == tail
        elif op == 'rdun':
            a = rng.choice([12, 44, 48, 0x30, 0x100, 0x110, 0x120, 0x124, 0x800, 0xFFC, 0x1C0, 0x208])
            assert await b.read(a) == 0
        elif op == 'wrun':
            a = rng.choice([12, 44, 48, 0x30, 0x100, 0x110, 0x120, 0x124, 0x800, 0xFFC, 0x1C0, 0x208])
            await b.write(a, w)
        elif op == 'wrro':
            await b.write(rng.choice([ID, CRC, BCNT, BUSY]), w)
        elif op == 'idle':
            await b.idle(rng.randint(1, 4))
        elif op == 'msg':
            data = bytes(rng.getrandbits(8) for _ in range(rng.randint(0, 100)))
            await b.check_msg(data)
            acc = bytearray(data)
            tail = (len(data) % 4) or tail
    assert await b.read(CRC) == zlib.crc32(bytes(acc))
    # many small random messages over the register port
    for _ in range(150):
        await b.check_msg(bytes(rng.getrandbits(8) for _ in range(rng.randint(0, 64))))
