"""cocotb bench for p3_crc_engine_core, checked against model.py and zlib."""
import random
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import FallingEdge, RisingEdge  # noqa: E402

M32 = 0xFFFFFFFF
CTRL, PUSH4, PUSHN, TAIL, CRC, BCNT, BUSY = 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28
ID_VAL = 0x20930001


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.out = {}
        self.build = 0

    async def start(self):
        cocotb.start_soon(Clock(self.dut.clk, 10, "ns").start())
        d = self.dut
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        d.build_word.value = 0
        await FallingEdge(d.clk)
        await self.reset(3)

    async def tick(self, we=0, re=0, addr=0, wdata=0, rst=0):
        d = self.dut
        d.rst.value = rst
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        d.build_word.value = self.build
        await RisingEdge(d.clk)
        self.out = self.m.step({'rst': rst, 'h_we': we, 'h_re': re, 'h_addr': addr,
                                'h_wdata': wdata, 'build_word': self.build})
        await FallingEdge(d.clk)
        if hasattr(d, 'sfp_tx_disable'):
            assert int(d.sfp_tx_disable.value) == 1

    async def reset(self, n=3):
        for _ in range(n):
            await self.tick(rst=1)
        await self.tick()

    async def write(self, addr, val):
        await self.tick(we=1, addr=addr, wdata=val & M32)

    def check_rdata(self, what=""):
        got = int(self.dut.h_rdata.value)
        exp = self.out['h_rdata']
        assert got == exp, f"h_rdata {what}: got {got:#x} expected {exp:#x}"
        return got

    async def read(self, addr):
        """h_re pulse, one idle clock (2 clocks in total), then compare."""
        await self.tick(re=1, addr=addr)
        await self.tick()
        return self.check_rdata(f"addr {addr:#x}")

    async def expect(self, addr, val):
        got = await self.read(addr)
        assert got == val & M32, f"read {addr:#x}: got {got:#x} expected {val & M32:#x}"
        assert self.m.read_reg(addr) == val & M32
        return got

    async def message(self, msg):
        await self.write(CTRL, 1)
        for i in range(len(msg) // 4):
            await self.write(PUSH4, int.from_bytes(msg[4 * i:4 * i + 4], 'little'))
        n = len(msg) % 4
        if n:
            await self.write(TAIL, n)
            junk = random.getrandbits(32) & ~((1 << (8 * n)) - 1)
            await self.write(PUSHN, int.from_bytes(msg[-n:], 'little') | junk)


def seed_random():
    random.seed(cocotb.RANDOM_SEED)


async def setup(dut):
    seed_random()
    b = Bench(dut)
    await b.start()
    return b


# req: REQ-11, REQ-12, REQ-13, REQ-23, REQ-02, REQ-17, REQ-19, REQ-20, REQ-26
@cocotb.test()
async def test_reset_and_registers(dut):
    b = await setup(dut)
    b.build = 0xA5C3_1234
    await b.expect(0x000, ID_VAL)
    await b.expect(0x004, 0xA5C31234)
    b.build = 0x0BADF00D
    await b.expect(0x004, 0x0BADF00D)
    for a in (0x008, CTRL, PUSH4, PUSHN, TAIL, CRC, BCNT, BUSY):
        await b.expect(a, 0)
    for v in (0, 1, M32, 0x80000000, 0xDEADBEEF, 0x12345678):
        await b.write(0x008, v)
        await b.expect(0x008, v)
    # state in every register, then reset
    await b.write(0x008, 0x55AA55AA)
    await b.write(TAIL, 3)
    await b.write(PUSH4, 0x01020304)
    await b.reset(2)
    for a in (0x008, TAIL, CRC, BCNT, BUSY):
        await b.expect(a, 0)
    await b.expect(0x000, ID_VAL)


# req: REQ-01, REQ-03, REQ-06, REQ-02
@cocotb.test()
async def test_crc_zlib_1000_messages(dut):
    b = await setup(dut)
    for k in range(1000):
        ln = random.choice([0, 1, 2, 3, 4, 5, 7, 8, 12, 17, random.randint(0, 40)])
        msg = bytes(random.getrandbits(8) for _ in range(ln))
        await b.message(msg)
        crc = await b.read(CRC)
        assert crc == zlib.crc32(msg), f"msg {k} len {ln}: crc {crc:#x} zlib {zlib.crc32(msg):#x}"
        assert await b.read(BCNT) == ln
        assert await b.read(BUSY) == ln // 4 + (1 if ln % 4 else 0)


# req: REQ-02, REQ-08, REQ-22
@cocotb.test()
async def test_init(dut):
    b = await setup(dut)
    await b.write(CTRL, 1)
    await b.expect(CRC, 0)
    await b.write(PUSH4, 0xCAFEBABE)
    await b.write(TAIL, 2)
    await b.write(PUSHN, 0x1234)
    await b.expect(CRC, zlib.crc32(bytes.fromhex("beebafca") .__class__(b"\xbe\xba\xfe\xca\x34\x12")))
    await b.expect(BCNT, 6)
    await b.expect(BUSY, 2)
    # CTRL write without bit 0 must not init; reads back 0
    for v in (0, 2, 0xFFFFFFFE, 0x80000000):
        await b.write(CTRL, v)
        await b.expect(CTRL, 0)
        await b.expect(BCNT, 6)
    # INIT with bit 0 and other bits set
    await b.write(CTRL, 0xFFFFFFFF)
    await b.expect(CTRL, 0)
    await b.expect(CRC, 0)
    await b.expect(BCNT, 0)
    await b.expect(BUSY, 0)
    # INIT immediately followed by a read: effect one clock after h_we
    await b.write(PUSH4, 0x11111111)
    await b.write(CTRL, 1)
    await b.tick(re=1, addr=CRC)
    await b.tick()
    assert b.check_rdata("crc after init") == 0


# req: REQ-09, REQ-22
# Reading: the register bus carries one address per clock, so INIT and a push
# cannot be written in the same clock; the "same clock" case is tested as the
# two adjacent writes in both orders (INIT then push: push kept after the
# clear; push then INIT: INIT clears everything), compared with the model.
@cocotb.test()
async def test_init_vs_push_adjacent(dut):
    b = await setup(dut)
    for first_init in (True, False):
        for _ in range(4):
            await b.write(PUSH4, random.getrandbits(32))
            if first_init:
                await b.write(CTRL, 1)
                await b.write(PUSH4, random.getrandbits(32))
            else:
                await b.write(PUSH4, random.getrandbits(32))
                await b.write(CTRL, 1)
            for a in (CRC, BCNT, BUSY):
                await b.expect(a, b.m.read_reg(a))
    # INIT, push, INIT, push chain without gaps
    for _ in range(10):
        await b.write(CTRL, 1)
        await b.write(PUSH4, random.getrandbits(32))
    await b.write(TAIL, 1)
    for _ in range(10):
        await b.write(PUSHN, random.getrandbits(32))
        await b.write(CTRL, 1)
    for a in (CRC, BCNT, BUSY):
        await b.expect(a, b.m.read_reg(a))
    # push write with h_re in the same clock (read of the WO register)
    await b.tick(we=1, re=1, addr=PUSH4, wdata=0x01020304)
    await b.tick()
    assert b.check_rdata("push read same clock") == 0
    await b.expect(BCNT, b.m.read_reg(BCNT))


# req: REQ-05
@cocotb.test()
async def test_tail_len_bits(dut):
    b = await setup(dut)
    for v in list(range(0, 16)) + [0xFFFFFFFC, 0xFFFFFFFD, 0xFFFFFFFE, 0xFFFFFFFF, 0x80000001, 0x100]:
        await b.write(TAIL, v)
        await b.expect(TAIL, v & 3)
    # the stored value is what PUSH_N uses (bits 1:0 only)
    await b.write(CTRL, 1)
    await b.write(TAIL, 0x7)  # stores 3
    await b.write(PUSHN, 0xAABBCCDD)
    await b.expect(BCNT, 3)
    await b.expect(CRC, zlib.crc32(b"\xdd\xcc\xbb"))


# req: REQ-04
@cocotb.test()
async def test_pushn_tail_zero(dut):
    b = await setup(dut)
    await b.write(CTRL, 1)
    await b.write(PUSH4, 0x12345678)
    snap = [await b.read(a) for a in (CRC, BCNT, BUSY)]
    await b.write(TAIL, 0)
    for v in (0, M32, 0x12345678, random.getrandbits(32)):
        await b.write(PUSHN, v)
    await b.write(TAIL, 4)  # stores 0
    await b.write(PUSHN, 0xFFFFFFFF)
    for a, s in zip((CRC, BCNT, BUSY), snap):
        await b.expect(a, s)
    # tail 1..3 each counts bytes and one busy cycle
    for n in (1, 2, 3):
        await b.write(CTRL, 1)
        await b.write(TAIL, n)
        w = random.getrandbits(32)
        await b.write(PUSHN, w)
        await b.expect(BCNT, n)
        await b.expect(BUSY, 1)
        await b.expect(CRC, zlib.crc32(w.to_bytes(4, 'little')[:n]))


# req: REQ-06, REQ-03
@cocotb.test()
async def test_busy_cycles_words(dut):
    b = await setup(dut)
    for n in (0, 1, 2, 3, 7, 16, 33):
        await b.write(CTRL, 1)
        msg = bytes(random.getrandbits(8) for _ in range(4 * n))
        for i in range(n):
            await b.write(PUSH4, int.from_bytes(msg[4 * i:4 * i + 4], 'little'))
        await b.expect(BUSY, n)
        await b.expect(BCNT, 4 * n)
        await b.expect(CRC, zlib.crc32(msg))


# req: REQ-07, REQ-10
@cocotb.test()
async def test_back_to_back_pushes(dut):
    b = await setup(dut)
    await b.write(CTRL, 1)
    msg = bytearray()
    # consecutive clocks, no gap, PUSH4 and PUSH_N alternating
    await b.write(TAIL, 2)
    for i in range(60):
        w = random.getrandbits(32)
        if i % 3 == 2:
            await b.write(PUSHN, w)
            msg += w.to_bytes(4, 'little')[:2]
        else:
            await b.write(PUSH4, w)
            msg += w.to_bytes(4, 'little')
    # read in the clock directly after the last push: push of previous clock is visible
    await b.tick(re=1, addr=CRC)
    await b.tick()
    assert b.check_rdata("crc after burst") == zlib.crc32(bytes(msg))
    await b.expect(BCNT, len(msg))
    await b.expect(BUSY, 60)
    # read at each distance after a single push
    for _ in range(10):
        w = random.getrandbits(32)
        await b.write(PUSH4, w)
        msg += w.to_bytes(4, 'little')
        await b.tick(re=1, addr=CRC)
        await b.tick()
        assert b.check_rdata("crc 1 clock after push") == zlib.crc32(bytes(msg))
    # push in the same clock as a read of CRC address is impossible (one address);
    # push write and h_re with other address: read excludes the push
    await b.tick(we=1, re=1, addr=PUSH4, wdata=0xFFFFFFFF)
    await b.tick()
    assert b.check_rdata("same clock") == 0
    msg += b"\xff" * 4
    await b.expect(CRC, zlib.crc32(bytes(msg)))


# req: REQ-16, REQ-25
@cocotb.test()
async def test_read_hold(dut):
    b = await setup(dut)
    await b.write(PUSH4, 0x01020304)
    v = await b.read(CRC)
    for i in range(6):
        await b.write(PUSH4, random.getrandbits(32) if i < 3 else 0)
        await b.write(0x008, random.getrandbits(32))
        assert int(dut.h_rdata.value) == v, "h_rdata must hold until the next h_re"
        assert b.out['h_rdata'] == v
    await b.tick()
    assert int(dut.h_rdata.value) == v
    # back-to-back reads of different registers
    await b.write(0x008, 0xABCD0123)
    await b.tick(re=1, addr=0x008)
    await b.tick(re=1, addr=0x000)
    await b.tick()
    assert b.check_rdata("second read") == ID_VAL
    # read when the data is only 1 clock old
    await b.write(0x008, 0x77)
    await b.tick(re=1, addr=0x008)
    await b.tick()
    b.check_rdata("scratch 1 clock")


# req: REQ-14, REQ-15, REQ-24
@cocotb.test()
async def test_unmapped_and_readonly(dut):
    b = await setup(dut)
    b.build = 0x1234ABCD
    await b.write(0x008, 0x600DF00D)
    await b.write(CTRL, 1)
    await b.write(PUSH4, 0x0A0B0C0D)
    await b.write(TAIL, 2)

    async def snapshot():
        return [await b.read(a) for a in (0x000, 0x004, 0x008, CTRL, TAIL, CRC, BCNT, BUSY)]

    ref = await snapshot()
    assert ref[0] == ID_VAL and ref[1] == 0x1234ABCD
    # RO registers
    for a in (0x000, 0x004, CRC, BCNT, BUSY):
        for v in (0, M32, 0x5A5A5A5A):
            await b.write(a, v)
    assert await snapshot() == ref
    # unmapped
    unm = [0x00C, 0x02C, 0x030, 0x034, 0x040, 0x080, 0x100, 0x200, 0x400, 0x800, 0xFFC,
           0x0C0, 0x7FC, 0x3FC, 0xF00]
    for a in unm:
        got = await b.read(a)
        assert got == 0, f"unmapped {a:#x} read {got:#x}"
        await b.write(a, M32)
        await b.write(a, 0x1)
    assert await snapshot() == ref
    # unaligned byte addresses decode h_addr[11:2] only
    for a in (0x009, 0x00A, 0x00B, 0x021, 0x022, 0x023, 0x001, 0x02D, 0x011, 0x01F):
        await b.read(a)  # model compares
    await b.write(0x00B, 0x31415926)
    await b.expect(0x008, b.m.read_reg(0x008))
    await b.write(0x01F, 0xFE)
    await b.expect(TAIL, b.m.read_reg(TAIL))


# req: REQ-18
@cocotb.test()
async def test_sfp_tx_disable(dut):
    b = await setup(dut)
    # tick() asserts sfp_tx_disable == 1 on every clock when the port exists
    for _ in range(20):
        await b.tick(we=1, addr=PUSH4, wdata=random.getrandbits(32))
    await b.reset(2)
    for _ in range(5):
        await b.tick()
    if hasattr(dut, 'sfp_tx_disable'):
        assert int(dut.sfp_tx_disable.value) == 1
    assert b.out['sfp_tx_disable'] == 1


# req: REQ-21, REQ-27, REQ-03, REQ-06
# 2^32 wrap is out of reach of simulation; 70000 consecutive pushes prove the
# counters are wider than 16 bits (BUSY > 65535, BYTE_COUNT > 262143).
@cocotb.test()
async def test_counter_width_long(dut):
    b = await setup(dut)
    await b.write(CTRL, 1)
    n = 70000
    for _ in range(n):
        await b.tick(we=1, addr=PUSH4, wdata=0x9E3779B9)
    await b.expect(BUSY, n)
    await b.expect(BCNT, 4 * n)
    await b.expect(CRC, b.m.read_reg(CRC))
    await b.write(TAIL, 3)
    await b.write(PUSHN, 1)
    await b.expect(BUSY, n + 1)
    await b.expect(BCNT, 4 * n + 3)


# req: REQ-01, REQ-03, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-13, REQ-14, REQ-15, REQ-16, REQ-22, REQ-24, REQ-25
@cocotb.test()
async def test_random_traffic(dut):
    b = await setup(dut)

    def val():
        c = random.choice(['zero', 'one', 'max', 'rand', 'rand'])
        return {'zero': 0, 'one': 1, 'max': M32}.get(c) if c != 'rand' else random.getrandbits(32)

    mapped = [0x000, 0x004, 0x008, CTRL, PUSH4, PUSHN, TAIL, CRC, BCNT, BUSY]
    weights = [1, 1, 2, 2, 8, 6, 2, 1, 1, 1]
    for it in range(4000):
        r = random.random()
        if r < 0.50:
            for _ in range(random.randint(1, 8)):
                a = random.choices(mapped, weights)[0] if random.random() < 0.93 else random.getrandbits(12)
                v = val()
                if a == CTRL and random.random() < 0.8:
                    v &= ~1
                await b.write(a, v)
                if random.random() < 0.1:
                    await b.tick()
        elif r < 0.85:
            a = random.choice(mapped) if random.random() < 0.85 else random.getrandbits(12)
            await b.expect(a, b.m.read_reg(a))
        elif r < 0.92:
            a = random.choice(mapped)
            v = val()
            await b.tick(we=1, re=1, addr=a, wdata=v)
            await b.tick()
            b.check_rdata("simultaneous we/re")
        elif r < 0.93:
            b.build = random.getrandbits(32)
            await b.expect(0x004, b.build)
        elif r < 0.94:
            await b.reset(random.randint(1, 3))
            for a in (0x008, TAIL, CRC, BCNT, BUSY):
                await b.expect(a, b.m.read_reg(a))
        else:
            await b.message(bytes(random.getrandbits(8) for _ in range(random.randint(0, 20))))
    for a in (0x008, TAIL, CRC, BCNT, BUSY):
        await b.expect(a, b.m.read_reg(a))
