"""cocotb bench for p3_crc_engine_core, checked against model.py and zlib.

Reading choices (spec ambiguities, see comments): a read is never issued on the clock
right after a write (the old/new value race is not specified), reads are sampled
2 clocks after h_re (spec: valid 1 clock after, at most 2). "Push and INIT on the same
clock" cannot occur on a one-write-per-clock port; it is tested as adjacent writes
(push then INIT, INIT then push) and compared with the model.
"""
import random
import sys
import zlib
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

CTRL, PUSH4, PUSHN, TAIL, CRC, BYTES, BUSY = 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28
ID = 0x20930001


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.led = getattr(dut, "led", None)

    async def tick(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        await RisingEdge(d.clk)
        self.m.step({"rst": 0, "h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata})
        await Timer(1, "ns")

    async def reset(self):
        d = self.dut
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        for _ in range(4):
            await RisingEdge(d.clk)
        self.m.reset()
        d.rst.value = 0
        await RisingEdge(d.clk)
        self.m.step({"rst": 0, "h_we": 0, "h_re": 0})
        await Timer(1, "ns")

    async def write(self, addr, val, gap=1):
        await self.tick(we=1, addr=addr, wdata=val)
        for _ in range(gap):
            await self.tick()

    async def settle(self, n=2):
        for _ in range(n):
            await self.tick()

    async def read(self, addr, check=True):
        await self.tick(re=1, addr=addr)
        await self.tick()
        await self.tick()
        v = int(self.dut.h_rdata.value)
        exp = self.m.read_reg(addr) if False else self.m.rdata
        if check:
            assert v == exp, f"read {addr:#x}: rtl {v:#x} model {exp:#x}"
        # hold until next h_re
        for _ in range(3):
            await self.tick()
            assert int(self.dut.h_rdata.value) == v, "h_rdata did not hold"
        return v

    async def check_led(self):
        if self.led is not None:
            await self.settle(2)
            exp = self.m._out()["led"] >> 1
            assert (int(self.led.value) >> 1) & 1 == exp, "led[1] mismatch"

    async def check_all(self):
        await self.settle(2)
        for a in (CRC, BYTES, BUSY, TAIL):
            await self.read(a)

    async def message(self, data):
        """INIT then push data using PUSH4 for full words and PUSH_N for the tail."""
        await self.write(CTRL, 1)
        i = 0
        while len(data) - i >= 4:
            w = int.from_bytes(data[i:i + 4], "little")
            await self.tick(we=1, addr=PUSH4, wdata=w)
            i += 4
        n = len(data) - i
        if n:
            await self.tick(we=1, addr=TAIL, wdata=n)
            tail = int.from_bytes(data[i:], "little") | (random.getrandbits(32) & ~((1 << (8 * n)) - 1))
            await self.tick(we=1, addr=PUSHN, wdata=tail & 0xFFFFFFFF)
        await self.settle(2)


async def start(dut):
    cocotb.start_soon(Clock(dut.clk, 6400, "ps").start())
    b = Bench(dut)
    await b.reset()
    return b


# req: REQ-34, REQ-37, REQ-01, REQ-28, REQ-39
@cocotb.test()
async def test_reset_values(dut):
    b = await start(dut)
    assert await b.read(0x000) == ID
    assert await b.read(0x008) == 0
    assert await b.read(CTRL) == 0
    assert await b.read(CRC) == 0
    assert await b.read(BYTES) == 0
    assert await b.read(BUSY) == 0
    assert await b.read(TAIL) == 0
    sfp = getattr(dut, "sfp_tx_disable", None)
    if sfp is not None:
        assert int(sfp.value) == 1
    await b.check_led()


# req: REQ-01, REQ-10, REQ-11, REQ-12, REQ-13, REQ-29, REQ-21
@cocotb.test()
async def test_init_clears(dut):
    b = await start(dut)
    await b.write(TAIL, 3)
    await b.write(PUSH4, 0xDEADBEEF)
    await b.write(PUSHN, 0x112233)
    assert await b.read(CRC) != 0
    assert await b.read(BYTES) == 7
    assert await b.read(BUSY) == 2
    await b.write(CTRL, 0xFFFFFFFF)
    # INIT takes effect one clock after h_we: read two clocks after INIT is safe
    assert await b.read(CTRL) == 0  # req REQ-13: self-clearing
    assert await b.read(CRC) == 0
    assert await b.read(BYTES) == 0
    assert await b.read(BUSY) == 0
    # CTRL write without bit 0 does not INIT
    await b.write(PUSH4, 1)
    await b.write(CTRL, 0xFFFFFFFE)
    assert await b.read(BYTES) == 4
    # next push after INIT starts from 0xFFFFFFFF state
    await b.write(CTRL, 1)
    await b.write(PUSH4, 0x04030201)
    assert await b.read(CRC) == zlib.crc32(bytes([1, 2, 3, 4]))


# req: REQ-03, REQ-02, REQ-14, REQ-15, REQ-41, REQ-04
@cocotb.test()
async def test_lengths(dut):
    b = await start(dut)
    for n in (0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65):
        data = bytes(random.getrandbits(8) for _ in range(n))
        await b.message(data)
        assert await b.read(CRC) == zlib.crc32(data), f"crc len {n}"
        assert await b.read(BYTES) == n
        # intermediate checks: finished value at any read time
    # incremental
    data = bytes(range(40))
    await b.write(CTRL, 1)
    for k in range(0, 40, 4):
        await b.write(PUSH4, int.from_bytes(data[k:k + 4], "little"))
        assert await b.read(CRC) == zlib.crc32(data[:k + 4])


# req: REQ-14
@cocotb.test()
async def test_byte_order(dut):
    b = await start(dut)
    for w in (0x00000001, 0x00000100, 0x00010000, 0x01000000, 0x04030201, 0x80000000):
        await b.write(CTRL, 1)
        await b.write(PUSH4, w)
        assert await b.read(CRC) == zlib.crc32(w.to_bytes(4, "little"))


# req: REQ-15, REQ-16, REQ-17, REQ-04
@cocotb.test()
async def test_push_n(dut):
    b = await start(dut)
    await b.write(CTRL, 1)
    await b.write(TAIL, 0)
    await b.write(PUSHN, 0x12345678)
    assert await b.read(CRC) == 0
    assert await b.read(BYTES) == 0
    assert await b.read(BUSY) == 0
    for n in (1, 2, 3):
        await b.write(CTRL, 1)
        await b.write(TAIL, n)
        w = 0xA1B2C3D4
        await b.write(PUSHN, w)
        exp = w.to_bytes(4, "little")[:n]  # bytes above TAIL_LEN ignored
        assert await b.read(CRC) == zlib.crc32(exp)
        assert await b.read(BYTES) == n
        assert await b.read(BUSY) == 1
        await b.write(PUSHN, w)
        assert await b.read(BYTES) == 2 * n
        assert await b.read(BUSY) == 2
        assert await b.read(CRC) == zlib.crc32(exp * 2)


# req: REQ-18, REQ-19
@cocotb.test()
async def test_tail_len(dut):
    b = await start(dut)
    for v in (0, 1, 2, 3, 4, 5, 6, 7, 0xFFFFFFFC, 0xFFFFFFFD, 0xFFFFFFFF, 0x80000002):
        await b.write(TAIL, v)
        r = await b.read(TAIL)
        assert r == v & 3


# req: REQ-05, REQ-06, REQ-42, REQ-05, REQ-04
@cocotb.test()
async def test_back_to_back(dut):
    b = await start(dut)
    for n in (1, 2, 4, 8, 16):
        await b.write(CTRL, 1)
        data = bytes(random.getrandbits(8) for _ in range(4 * n))
        for k in range(n):
            await b.tick(we=1, addr=PUSH4, wdata=int.from_bytes(data[4 * k:4 * k + 4], "little"))
        await b.settle(2)
        assert await b.read(CRC) == zlib.crc32(data)
        assert await b.read(BUSY) == n
        assert await b.read(BYTES) == 4 * n
    await b.check_led()
    # mixed PUSH4/PUSH_N back to back
    await b.write(CTRL, 1)
    await b.write(TAIL, 2, gap=0)
    await b.tick(we=1, addr=PUSH4, wdata=0x11223344)
    await b.tick(we=1, addr=PUSHN, wdata=0x5566)
    await b.tick(we=1, addr=PUSH4, wdata=0x778899AA)
    await b.settle(2)
    assert await b.read(CRC) == zlib.crc32(bytes.fromhex("44332211665544332211"[:0]) +
        (0x11223344).to_bytes(4, "little") + (0x5566).to_bytes(2, "little") +
        (0x778899AA).to_bytes(4, "little"))
    assert await b.read(BUSY) == 3
    assert await b.read(BYTES) == 10


# Reading: writes land one at a time; "push on the same clock as INIT" is tested as
# adjacent writes; both orders are compared with the model (push then INIT -> INIT
# state; INIT then push -> push counted).
# req: REQ-20, REQ-21
@cocotb.test()
async def test_init_push_adjacent(dut):
    b = await start(dut)
    await b.write(CTRL, 1)
    await b.write(PUSH4, 0x12345678)
    await b.tick(we=1, addr=PUSH4, wdata=0xCAFEBABE)
    await b.tick(we=1, addr=CTRL, wdata=1)
    await b.settle(2)
    assert await b.read(CRC) == 0
    assert await b.read(BYTES) == 0
    assert await b.read(BUSY) == 0
    await b.tick(we=1, addr=CTRL, wdata=1)
    await b.tick(we=1, addr=PUSH4, wdata=0xCAFEBABE)
    await b.settle(2)
    assert await b.read(CRC) == zlib.crc32((0xCAFEBABE).to_bytes(4, "little"))
    assert await b.read(BYTES) == 4
    assert await b.read(BUSY) == 1
    # PUSH_N then INIT adjacent
    await b.write(TAIL, 3)
    await b.tick(we=1, addr=PUSHN, wdata=0x010203)
    await b.tick(we=1, addr=CTRL, wdata=1)
    await b.settle(2)
    assert await b.read(CRC) == 0
    assert await b.read(BYTES) == 0
    assert await b.read(BUSY) == 0


# req: REQ-22, REQ-23, REQ-24, REQ-33, REQ-34
@cocotb.test()
async def test_ro_and_unmapped_writes(dut):
    b = await start(dut)
    await b.write(CTRL, 1)
    await b.write(PUSH4, 0x01020304)
    await b.write(TAIL, 2)
    await b.write(0x008, 0xA5A5A5A5)
    crc = await b.read(CRC)
    for a in (CRC, BYTES, BUSY, 0x000, 0x004):
        await b.write(a, 0xFFFFFFFF)
        await b.write(a, 0)
    assert await b.read(CRC) == crc
    assert await b.read(BYTES) == 4
    assert await b.read(BUSY) == 1
    assert await b.read(0x000) == ID
    for a in (0x02C, 0x030, 0x040, 0x100, 0x400, 0x800, 0xFFC, 0x80C, 0x814, 0x818, 0x81C, 0x830):
        await b.write(a, 0xFFFFFFFF)
    assert await b.read(CRC) == crc
    assert await b.read(BYTES) == 4
    assert await b.read(BUSY) == 1
    assert await b.read(TAIL) == 2
    assert await b.read(0x008) == 0xA5A5A5A5
    assert await b.read(0x000) == ID


# req: REQ-32, REQ-25, REQ-26
@cocotb.test()
async def test_unmapped_reads_and_map(dut):
    b = await start(dut)
    await b.write(0x008, 0xFFFFFFFF)
    await b.write(TAIL, 3)
    for a in (0x02C, 0x030, 0x03C, 0x040, 0x0FC, 0x100, 0x400, 0x800, 0x814, 0x818, 0xFFC):
        assert await b.read(a) == 0, f"unmapped {a:#x}"
    # WO registers read 0 after being written
    await b.write(PUSH4, 0xFFFFFFFF)
    await b.write(PUSHN, 0xFFFFFFFF)
    assert await b.read(PUSH4) == 0
    assert await b.read(PUSHN) == 0
    # every register distinct and 32-bit wide
    await b.write(0x008, 0x80000001)
    assert await b.read(0x008) == 0x80000001
    await b.write(CTRL, 1)
    for a in (0x010, 0x014, 0x018, 0x01C, 0x020, 0x024, 0x028):
        await b.read(a)


# req: REQ-36, REQ-37, REQ-33
@cocotb.test()
async def test_scratch(dut):
    b = await start(dut)
    for v in (0, 1, 0xFFFFFFFF, 0x80000000, 0x12345678, 0xAAAAAAAA, 0x55555555, 1 << 16):
        await b.write(0x008, v)
        assert await b.read(0x008) == v
    # scratch is not touched by INIT / pushes
    await b.write(CTRL, 1)
    await b.write(PUSH4, 5)
    assert await b.read(0x008) == (1 << 16)
    # reset clears
    await b.reset()
    assert await b.read(0x008) == 0
    assert await b.read(CRC) == 0


# req: REQ-30, REQ-31, REQ-29
@cocotb.test()
async def test_read_timing(dut):
    b = await start(dut)
    await b.write(0x008, 0xCAFE0001)
    await b.write(TAIL, 2)
    await b.tick(re=1, addr=0x008)
    await b.tick(re=0, addr=0x00C)
    await b.tick()
    assert int(dut.h_rdata.value) == 0xCAFE0001
    for _ in range(6):
        await b.tick(addr=0x01C)
        assert int(dut.h_rdata.value) == 0xCAFE0001
    # consecutive reads, each value visible within 2 clocks
    await b.tick(re=1, addr=0x01C)
    await b.tick(re=1, addr=0x008)
    await b.tick()
    await b.tick()
    assert int(dut.h_rdata.value) == 0xCAFE0001
    # write while a value is held does not change h_rdata
    await b.tick(we=1, addr=0x008, wdata=0x1)
    await b.tick(we=1, addr=0x01C, wdata=0x1)
    await b.tick()
    await b.tick()
    assert int(dut.h_rdata.value) == 0xCAFE0001


# req: REQ-02, REQ-04, REQ-05, REQ-41, REQ-42, REQ-16, REQ-17
@cocotb.test()
async def test_random_messages(dut):
    b = await start(dut)
    rnd = random.Random(cocotb.RANDOM_SEED)
    random.seed(cocotb.RANDOM_SEED)
    for it in range(1000):
        n = rnd.choice([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 16, 17, 31, 32])
        data = bytes(rnd.getrandbits(8) for _ in range(n))
        await b.message(data)
        assert await b.read(CRC) == zlib.crc32(data), f"msg {it} len {n}"
        if it % 5 == 0:
            assert await b.read(BYTES) == n
            assert await b.read(BUSY) == n // 4 + (1 if n % 4 else 0)
    await b.check_led()


# req: REQ-02, REQ-20, REQ-22, REQ-29, REQ-32, REQ-33, REQ-41
@cocotb.test()
async def test_random_traffic(dut):
    """Constrained-random register traffic, every read compared with the model."""
    b = await start(dut)
    rnd = random.Random(cocotb.RANDOM_SEED + 99)
    addrs = [0x008, 0x010, 0x014, 0x018, 0x01C, 0x020, 0x024, 0x028, 0x02C, 0x040, 0x814, 0x000, 0x004]
    pending_write = False
    for _ in range(4000):
        op = rnd.random()
        a = rnd.choice(addrs)
        v = rnd.choice([0, 1, 0xFFFFFFFF, rnd.getrandbits(32), rnd.getrandbits(2)])
        if a == 0x010 and rnd.random() < 0.8:
            v &= ~1  # INIT is rarer
        if op < 0.6:
            await b.tick(we=1, addr=a, wdata=v)
            pending_write = True
        elif op < 0.8:
            await b.tick()
            await b.tick()
            if a == 0x004:
                continue  # BUILD is a bitstream value on hardware
            await b.read(a)
            pending_write = False
        else:
            await b.tick()
    await b.settle(3)
    for a in (CRC, BYTES, BUSY, TAIL, 0x008):
        await b.read(a)
    await b.check_led()


# req: REQ-39, REQ-38
@cocotb.test()
async def test_outputs(dut):
    b = await start(dut)
    sfp = getattr(dut, "sfp_tx_disable", None)
    for _ in range(5):
        await b.write(PUSH4, 1)
        await b.check_led()
        if sfp is not None:
            assert int(sfp.value) == 1
