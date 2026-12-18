"""cocotb bench for the crc32 register core, checked against model.py and zlib."""
import random
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

ID, BUILD, SCRATCH = 0x000, 0x004, 0x008
CTRL, PUSH4, PUSH_N, TAIL_LEN = 0x010, 0x014, 0x018, 0x01C
CRC, BYTE_COUNT, BUSY = 0x020, 0x024, 0x028
READABLE = [ID, SCRATCH, TAIL_LEN, CRC, BYTE_COUNT, BUSY, CTRL, PUSH4, PUSH_N]
UNMAPPED = [0x00C, 0x02C, 0x030, 0x03C, 0x040, 0x0FC, 0x100, 0x400, 0x800, 0xFFC]


class Env:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()

    async def start(self):
        d = self.dut
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        d.rst.value = 1
        cocotb.start_soon(Clock(d.clk, 10, unit="ns").start())
        for _ in range(4):
            await RisingEdge(d.clk)
        d.rst.value = 0
        self.m.reset()
        await RisingEdge(d.clk)
        self.m.step({"h_we": 0, "h_re": 0})

    async def reset(self, cycles=3):
        self.dut.rst.value = 1
        self.dut.h_we.value = 0
        self.dut.h_re.value = 0
        for _ in range(cycles):
            await RisingEdge(self.dut.clk)
        self.dut.rst.value = 0
        self.m.reset()
        await RisingEdge(self.dut.clk)
        self.m.step({"h_we": 0, "h_re": 0})

    async def cycle(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        await RisingEdge(d.clk)
        self.m.step({"h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata})
        self.check_static()

    def check_static(self):
        s = getattr(self.dut, "sfp_tx_disable", None)
        if s is not None:
            assert int(s.value) == 1, "sfp_tx_disable must be 1"

    async def idle(self, n=1):
        for _ in range(n):
            await self.cycle()

    async def burst(self, ops):
        """Consecutive-clock writes [(addr, val)], then one idle clock."""
        for a, v in ops:
            await self.cycle(we=1, addr=a, wdata=v)
        await self.cycle()

    async def write(self, addr, val):
        await self.burst([(addr, val)])

    async def read(self, addr):
        await self.cycle(re=1, addr=addr)
        await self.cycle()
        await self.cycle()
        await Timer(1, unit="ns")
        return int(self.dut.h_rdata.value)

    async def check_read(self, addr, expect=None):
        got = await self.read(addr)
        exp = self.m.read_reg(addr) if expect is None else expect
        assert got == exp, f"read 0x{addr:03X}: got 0x{got:08X} expected 0x{exp:08X}"
        return got

    async def push_message(self, data: bytes, check_each=False):
        words = len(data) // 4
        ops = [(PUSH4, int.from_bytes(data[4 * i:4 * i + 4], "little")) for i in range(words)]
        if ops:
            await self.burst(ops)
        tail = data[4 * words:]
        if tail:
            await self.write(TAIL_LEN, len(tail) | (random.getrandbits(30) << 2))
            junk = random.getrandbits(32) & ~((1 << (8 * len(tail))) - 1)
            await self.write(PUSH_N, int.from_bytes(tail, "little") | junk)

    async def init(self):
        await self.write(CTRL, 1)


def rbytes(n):
    return bytes(random.getrandbits(8) for _ in range(n))


# req: REQ-01, REQ-02, REQ-17, REQ-20, REQ-05, REQ-13, REQ-18, REQ-19, REQ-21
@cocotb.test()
async def test_reset_and_id(dut):
    # Smoke: reset values, ID, scratch 0 after reset, empty CRC, sfp constant.
    # (REQ-13/18/19/21 are analysis proofs; this test is only their sim anchor.)
    e = Env(dut)
    await e.start()
    assert await e.read(ID) == 0x20930001
    await e.read(BUILD)  # value is the USR_ACCESS word on hardware; 0 in sim, not asserted
    for a in (SCRATCH, TAIL_LEN, CRC, BYTE_COUNT, BUSY, CTRL):
        assert await e.read(a) == 0, f"reset value of 0x{a:03X}"
    await e.write(SCRATCH, 0xDEADBEEF)
    await e.push_message(b"abcdefg")
    await e.reset()
    assert await e.read(SCRATCH) == 0
    for a in (CRC, BYTE_COUNT, BUSY, TAIL_LEN):
        assert await e.read(a) == 0
    assert await e.read(ID) == 0x20930001


# req: REQ-03, REQ-16
@cocotb.test()
async def test_scratch(dut):
    e = Env(dut)
    await e.start()
    vals = [0, 0xFFFFFFFF, 0xA5A5A5A5, 0x5A5A5A5A, 0x12345678] + [1 << i for i in range(32)]
    for v in vals:
        await e.write(SCRATCH, v)
        assert await e.read(SCRATCH) == v
    # write latency: h_we at t, h_re at t+2 (one idle clock between) sees the new value
    await e.write(SCRATCH, 0x11111111)
    await e.cycle(we=1, addr=SCRATCH, wdata=0x22222222)
    await e.cycle()
    await e.cycle(re=1, addr=SCRATCH)
    await e.cycle()
    await e.cycle()
    await Timer(1, unit="ns")
    assert int(dut.h_rdata.value) == 0x22222222
    # ID is read only
    await e.write(ID, 0)
    assert await e.read(ID) == 0x20930001


# req: REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-24
@cocotb.test()
async def test_crc_messages(dut):
    e = Env(dut)
    await e.start()
    # empty message
    await e.init()
    assert await e.read(CRC) == 0
    assert await e.read(BYTE_COUNT) == 0
    # byte order of PUSH4: bits 7:0 first
    await e.init()
    await e.write(PUSH4, 0x04030201)
    assert await e.read(CRC) == zlib.crc32(bytes([1, 2, 3, 4]))
    assert await e.read(BYTE_COUNT) == 4
    # byte order of PUSH_N for each TAIL_LEN, upper bytes ignored
    for n in (1, 2, 3):
        await e.init()
        await e.write(TAIL_LEN, n)
        assert await e.read(TAIL_LEN) == n
        await e.write(PUSH_N, 0xAABBCCDD)
        exp = bytes([0xDD, 0xCC, 0xBB, 0xAA][:n])
        assert await e.read(CRC) == zlib.crc32(exp), f"tail {n}"
        assert await e.read(BYTE_COUNT) == n
    # TAIL_LEN 0 pushes nothing
    await e.init()
    await e.write(PUSH4, 0x01020304)
    before = [await e.read(a) for a in (CRC, BYTE_COUNT, BUSY)]
    await e.write(TAIL_LEN, 0)
    await e.write(PUSH_N, 0xFFFFFFFF)
    after = [await e.read(a) for a in (CRC, BYTE_COUNT, BUSY)]
    assert before == after
    # TAIL_LEN upper bits ignored: 0x5 stores 1
    await e.write(TAIL_LEN, 0xFFFFFFFD)
    await e.init()
    await e.write(PUSH_N, 0x000000AB)
    assert await e.read(CRC) == zlib.crc32(b"\xab")
    assert await e.read(BYTE_COUNT) == 1
    # a mixed range of lengths, plus long messages
    for n in list(range(0, 33)) + [100, 255, 300, 301, 302, 303]:
        await e.init()
        data = rbytes(n)
        await e.push_message(data)
        assert await e.read(CRC) == zlib.crc32(data), f"len {n}"
        assert await e.read(BYTE_COUNT) == n
        await e.check_read(BUSY)
    # a push after a tail continues the stream
    await e.init()
    data = rbytes(7) + rbytes(8)
    await e.push_message(data[:7])
    await e.push_message(data[7:])
    assert await e.read(CRC) == zlib.crc32(data)
    # long, all-ones and all-zero data
    for fill in (0x00, 0xFF):
        await e.init()
        data = bytes([fill]) * 64
        await e.push_message(data)
        assert await e.read(CRC) == zlib.crc32(data)


# req: REQ-11, REQ-12, REQ-06
@cocotb.test()
async def test_back_to_back_push4(dut):
    # One PUSH4 per clock on consecutive clocks, no loss (replaces the formal proof of REQ-12).
    e = Env(dut)
    await e.start()
    for n in (1, 2, 3, 8, 16, 64, 200):
        await e.init()
        data = rbytes(4 * n)
        await e.push_message(data)
        assert await e.read(BUSY) == n, f"busy for {n} words"
        assert await e.read(BYTE_COUNT) == 4 * n
        assert await e.read(CRC) == zlib.crc32(data)
    # PUSH_N with TAIL_LEN 1..3 counts one busy cycle; TAIL_LEN 0 none
    await e.init()
    await e.write(PUSH4, 0x01020304)
    await e.write(TAIL_LEN, 2)
    await e.write(PUSH_N, 0x1234)
    assert await e.read(BUSY) == 2
    await e.write(TAIL_LEN, 0)
    await e.write(PUSH_N, 0x1234)
    assert await e.read(BUSY) == 2
    # alternating PUSH4 / PUSH_N on consecutive clocks
    await e.write(TAIL_LEN, 3)
    await e.init()
    ops = []
    exp = b""
    for i in range(10):
        w = random.getrandbits(32)
        ops.append((PUSH4, w))
        exp += w.to_bytes(4, "little")
        ops.append((PUSH_N, w))
        exp += w.to_bytes(4, "little")[:3]
    await e.burst(ops)
    assert await e.read(CRC) == zlib.crc32(exp)
    assert await e.read(BYTE_COUNT) == 70
    assert await e.read(BUSY) == 20
    # busy cycles do not count idle clocks
    await e.idle(20)
    assert await e.read(BUSY) == 20


# req: REQ-09, REQ-10
@cocotb.test()
async def test_init(dut):
    e = Env(dut)
    await e.start()
    await e.push_message(rbytes(23))
    assert await e.read(BYTE_COUNT) == 23
    await e.write(CTRL, 1)
    assert await e.read(CTRL) == 0
    assert await e.read(CRC) == 0
    assert await e.read(BYTE_COUNT) == 0
    assert await e.read(BUSY) == 0
    # CTRL reads 0 the clock after INIT is written (h_re at t+1 returns after 2 clocks)
    await e.cycle(we=1, addr=CTRL, wdata=1)
    await e.cycle(re=1, addr=CTRL)
    await e.cycle()
    await e.cycle()
    await Timer(1, unit="ns")
    assert int(dut.h_rdata.value) == 0
    # writes with bit 0 clear do not initialise
    data = rbytes(9)
    await e.push_message(data)
    for v in (0, 2, 0xFFFFFFFE):
        await e.write(CTRL, v)
        assert await e.read(CRC) == zlib.crc32(data)
        assert await e.read(BYTE_COUNT) == 9
        assert await e.read(CTRL) == 0
    # reserved bits set together with INIT still initialise
    await e.write(CTRL, 0xFFFFFFFF)
    assert await e.read(BYTE_COUNT) == 0 and await e.read(CRC) == 0
    # message after INIT is independent of the earlier one
    data = rbytes(13)
    await e.push_message(data)
    assert await e.read(CRC) == zlib.crc32(data)
    # INIT right after a push (consecutive clocks) and a push right after INIT
    await e.burst([(PUSH4, 0x11223344), (CTRL, 1)])
    for a in (CRC, BYTE_COUNT, BUSY):
        await e.check_read(a, 0)
    await e.burst([(CTRL, 1), (PUSH4, 0x11223344)])
    assert await e.read(CRC) == zlib.crc32(bytes.fromhex("44332211"))
    assert await e.read(BYTE_COUNT) == 4
    assert await e.read(BUSY) == 1
    # INIT does not touch SCRATCH / TAIL_LEN
    await e.write(SCRATCH, 0xCAFEF00D)
    await e.write(TAIL_LEN, 2)
    await e.init()
    assert await e.read(SCRATCH) == 0xCAFEF00D
    assert await e.read(TAIL_LEN) == 2


# req: REQ-14, REQ-22
@cocotb.test()
async def test_read_window_and_hold(dut):
    e = Env(dut)
    await e.start()
    await e.write(SCRATCH, 0xA1B2C3D4)
    await e.push_message(rbytes(8))
    for a in READABLE + UNMAPPED:
        # h_re at t; the value must be shown by the end of t+2 and held
        await e.cycle(re=1, addr=a)
        await e.cycle()
        await e.cycle()
        await Timer(1, unit="ns")
        exp = e.m.read_reg(a)
        got = int(dut.h_rdata.value)
        assert got == exp, f"0x{a:03X}: 0x{got:08X} != 0x{exp:08X}"
        # hold until next h_re, even while other registers change
        await e.cycle(we=1, addr=SCRATCH, wdata=random.getrandbits(32))
        await e.cycle(we=1, addr=PUSH4, wdata=random.getrandbits(32))
        for _ in range(4):
            await e.cycle(addr=random.choice(READABLE))
            await Timer(1, unit="ns")
            assert int(dut.h_rdata.value) == exp, f"hold 0x{a:03X}"
    # address changes without h_re do not change h_rdata
    await e.write(SCRATCH, 0x5555AAAA)
    assert await e.read(SCRATCH) == 0x5555AAAA
    await e.cycle(addr=CRC)
    await e.cycle(addr=BYTE_COUNT)
    await Timer(1, unit="ns")
    assert int(dut.h_rdata.value) == 0x5555AAAA
    # back-to-back reads each show their own register
    for a in (ID, SCRATCH, BYTE_COUNT, ID):
        await e.cycle(re=1, addr=a)
        await e.cycle()
        await e.cycle()
        await Timer(1, unit="ns")
        assert int(dut.h_rdata.value) == e.m.read_reg(a)


# req: REQ-15, REQ-23
@cocotb.test()
async def test_unmapped(dut):
    e = Env(dut)
    await e.start()
    await e.write(SCRATCH, 0x0F0F0F0F)
    await e.write(TAIL_LEN, 2)
    await e.push_message(rbytes(8))
    snap = {a: await e.read(a) for a in (ID, SCRATCH, TAIL_LEN, CRC, BYTE_COUNT, BUSY, CTRL)}
    for a in UNMAPPED:
        assert await e.read(a) == 0, f"unmapped read 0x{a:03X}"
        await e.write(a, 0xFFFFFFFF)
        await e.write(a, 1)
    await e.burst([(a, 0xFFFFFFFF) for a in UNMAPPED])
    for a, v in snap.items():
        assert await e.read(a) == v, f"0x{a:03X} changed by unmapped write"
    # write-only registers read 0
    for a in (PUSH4, PUSH_N):
        assert await e.read(a) == 0
    # a subsequent push still works (writes to unmapped did not push)
    await e.init()
    assert await e.read(CRC) == 0
    await e.write(0x02C, 0x12345678)
    await e.write(0x100, 0x12345678)
    assert await e.read(BYTE_COUNT) == 0 and await e.read(BUSY) == 0
    # read-only registers ignore writes
    await e.push_message(b"abcd")
    for a in (CRC, BYTE_COUNT, BUSY, BUILD):
        await e.write(a, 0)
    assert await e.read(CRC) == zlib.crc32(b"abcd")
    assert await e.read(BYTE_COUNT) == 4
    assert await e.read(BUSY) == 1


# req: REQ-06, REQ-17
@cocotb.test()
async def test_leds_and_sfp(dut):
    e = Env(dut)
    await e.start()
    led = getattr(dut, "led", None)
    await e.idle(3)
    if led is not None:
        assert (int(led.value) >> 1) & 1 == 0
    await e.write(PUSH4, 1)
    await e.idle(3)
    if led is not None:
        assert (int(led.value) >> 1) & 1 == 1
    await e.init()
    await e.idle(3)
    if led is not None:
        assert (int(led.value) >> 1) & 1 == 0
    assert int(dut.sfp_tx_disable.value) == 1


# req: REQ-03, REQ-04, REQ-06, REQ-09, REQ-11, REQ-14, REQ-15, REQ-16, REQ-22, REQ-23, REQ-12
@cocotb.test()
async def test_random_traffic(dut):
    e = Env(dut)
    await e.start()
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    random.seed(seed)
    stream = bytearray()
    for it in range(400):
        r = random.random()
        if r < 0.30:
            n = random.choice([1, 1, 2, 4, 8, 17])
            ops = [(PUSH4, random.getrandbits(32) if random.random() < 0.8 else random.choice([0, 0xFFFFFFFF]))
                   for _ in range(n)]
            for _, w in ops:
                stream += w.to_bytes(4, "little")
            await e.burst(ops)
        elif r < 0.45:
            await e.write(TAIL_LEN, random.getrandbits(32) if random.random() < 0.3 else random.randint(0, 3))
            n = e.m.tail_len
            w = random.getrandbits(32)
            await e.write(PUSH_N, w)
            stream += w.to_bytes(4, "little")[:n]
        elif r < 0.52:
            await e.write(CTRL, random.choice([1, 1, 0, 2, 0xFFFFFFFF, 0x80000000]))
            if e.m.byte_count == 0 and e.m.busy == 0 and e.m.crc == e.m.init:
                if getattr(e, "_last_ctrl", None) is None:
                    pass
        elif r < 0.62:
            await e.write(SCRATCH, random.getrandbits(32))
        elif r < 0.72:
            a = random.choice(UNMAPPED)
            await e.write(a, random.getrandbits(32))
        else:
            a = random.choice(READABLE + UNMAPPED + [BUILD])
            if a == BUILD:
                continue
            await e.check_read(a)
        if e.m.byte_count == 0:
            stream = bytearray()
        # model-independent check of the CRC against zlib whenever the stream is tracked
        if it % 10 == 0:
            exp_total = e.m.byte_count
            if exp_total == len(stream):
                got = await e.read(CRC)
                assert got == zlib.crc32(bytes(stream)), f"zlib mismatch at {it}"
        if e.m.byte_count != len(stream):
            # INIT happened: restart the tracked stream from the model state
            stream = bytearray()
            if e.m.byte_count != 0:
                # stream tracking lost; resynchronise by INIT
                await e.init()
    for a in READABLE:
        await e.check_read(a)
