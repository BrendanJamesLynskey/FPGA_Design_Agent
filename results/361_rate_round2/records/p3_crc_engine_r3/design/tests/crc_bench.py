"""cocotb bench for p3_crc_engine_core, checked against model.py (register port driven directly)."""
import random
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

M32 = 0xFFFFFFFF
ID, SCRATCH, CTRL, PUSH4, PUSHN, TAIL, CRC, BCNT, BUSY = 0x0, 0x8, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()

    async def start(self):
        cocotb.start_soon(Clock(self.dut.clk, 6400, units="ps").start())
        self.dut.h_we.value = 0
        self.dut.h_re.value = 0
        self.dut.h_addr.value = 0
        self.dut.h_wdata.value = 0
        for _ in range(3):
            await RisingEdge(self.dut.clk)

    async def cyc(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata & M32
        await RisingEdge(d.clk)
        self.m.step({'h_we': we, 'h_re': re, 'h_addr': addr, 'h_wdata': wdata & M32})

    async def idle(self, n=1):
        for _ in range(n):
            await self.cyc()

    async def write(self, addr, val, gap=1):
        await self.cyc(we=1, addr=addr, wdata=val)
        if gap:
            await self.idle(gap)

    async def sample(self):
        await Timer(1, units="ns")
        return int(self.dut.h_rdata.value)

    async def read(self, addr, check=True):
        await self.cyc(re=1, addr=addr)
        await self.idle(3)
        got = await self.sample()
        exp = self.m.read_reg(addr)
        if check:
            assert got == exp, f"read 0x{addr:03x}: rtl 0x{got:08x} model 0x{exp:08x}"
        return got

    async def sync(self):
        """Bring RTL and model to the same known state (no reset exists)."""
        self.m = model.Model()
        await self.write(CTRL, 1)
        await self.write(SCRATCH, 0)
        await self.write(TAIL, 0)

    async def send(self, data, gap=0, junk=None):
        """INIT must be done by the caller. Pushes bytes: PUSH4 words then tail via PUSH_N."""
        rnd = junk or random
        n4 = len(data) // 4
        for i in range(n4):
            w = int.from_bytes(data[4 * i:4 * i + 4], 'little')
            await self.cyc(we=1, addr=PUSH4, wdata=w)
            if gap:
                await self.idle(gap)
        t = len(data) - 4 * n4
        if t:
            await self.cyc(we=1, addr=TAIL, wdata=t)
            w = int.from_bytes(data[4 * n4:], 'little') | (rnd.getrandbits(32) << (8 * t) & M32)
            await self.cyc(we=1, addr=PUSHN, wdata=w)
        await self.idle(2)


def exp_crc(data):
    return zlib.crc32(bytes(data)) if data else 0


# req: REQ-43, REQ-02, REQ-20, REQ-08, REQ-16
@cocotb.test()
async def test_a_reset_values(dut):
    b = Bench(dut)
    await b.start()
    assert await b.read(ID) == 0x20930001
    for a in (SCRATCH, CTRL, TAIL, CRC, BCNT, BUSY):
        assert await b.read(a) == 0, f"reset value of 0x{a:03x}"


# req: REQ-08, REQ-14, REQ-16, REQ-19, REQ-20, REQ-22, REQ-32, REQ-33, REQ-38, REQ-42
@cocotb.test()
async def test_register_map(dut):
    b = Bench(dut)
    await b.start()
    await b.sync()
    assert await b.read(ID) == 0x20930001
    for v in (0, 1, 0xFFFFFFFF, 0xA5A55A5A, 0x80000000, 0x12345678):
        await b.write(SCRATCH, v)
        assert await b.read(SCRATCH) == v
    await b.write(SCRATCH, 0)
    for v in (0, 1, 2, 3, 4, 5, 0xFFFFFFF5, 0xFFFFFFFC, 7):
        await b.write(TAIL, v)
        assert await b.read(TAIL) == v & 3
    await b.write(TAIL, 0)
    # push some data so counters are non-trivial, then write RO regs
    await b.send(bytes(range(10)))
    await b.write(TAIL, 2)
    c, n, y = await b.read(CRC), await b.read(BCNT), await b.read(BUSY)
    assert c == zlib.crc32(bytes(range(10))) and n == 10 and y == 3
    for a in (ID, 0x4, CRC, BCNT, BUSY):
        await b.write(a, 0xDEADBEEF)
        await b.write(a, 0)
    assert await b.read(ID) == 0x20930001
    assert (await b.read(CRC), await b.read(BCNT), await b.read(BUSY)) == (c, n, y)
    # WO / unmapped reads are 0, unmapped writes change nothing
    for a in (PUSH4, PUSHN, 0xC, 0x2C, 0x30, 0x40, 0x100, 0x800, 0xFFC):
        assert await b.read(a) == 0, f"read 0x{a:03x}"
    await b.write(SCRATCH, 0x77)
    for a in (0xC, 0x2C, 0x30, 0x34, 0x40, 0x100, 0x800, 0xFFC):
        await b.write(a, 0xFFFFFFFF)
    assert await b.read(SCRATCH) == 0x77
    assert await b.read(TAIL) == 2
    assert (await b.read(CRC), await b.read(BCNT), await b.read(BUSY)) == (c, n, y)
    await b.write(SCRATCH, 0)


# req: REQ-21
@cocotb.test()
async def test_build_register(dut):
    # BUILD (0x004) is RO: it reads a stable word (the USR_ACCESS stand-in in simulation)
    # and a write to it is ignored. The real USR_ACCESS value is checked on hardware.
    b = Bench(dut)
    await b.start()
    await b.sync()
    first = await b.read(0x4, check=False)
    await b.write(0x4, 0xDEADBEEF)
    await b.write(0x4, 0)
    second = await b.read(0x4, check=False)
    assert first == second, "BUILD is read-only and stable"
    assert first != 0xDEADBEEF


# req: REQ-23, REQ-25
@cocotb.test()
async def test_led_outputs(dut):
    # led[1] is 0 (led[0] follows MMCM lock, not observable in the core bench). The core
    # drives only the led port, no GT transceiver outputs exist on it.
    b = Bench(dut)
    await b.start()
    await b.idle(5)
    v = dut.led.value
    assert v.is_resolvable, "led resolves to 0/1"
    assert (int(v) >> 1) & 1 == 0, "led[1] is 0"


# req: REQ-17, REQ-18, REQ-41, REQ-03, REQ-26
@cocotb.test()
async def test_read_latency_hold(dut):
    b = Bench(dut)
    await b.start()
    await b.sync()
    await b.write(SCRATCH, 0xCAFEF00D, gap=0)
    await b.idle(1)                      # write effect one clock after h_we
    await b.cyc(re=1, addr=SCRATCH)      # h_re edge
    await b.cyc()
    await b.cyc()
    assert await b.sample() == 0xCAFEF00D, "h_rdata valid within 2 clocks of h_re"
    # holds: no h_re -> value stays, even when addr/data/writes change
    await b.cyc(we=1, addr=SCRATCH, wdata=0x11111111)
    for i in range(8):
        await b.cyc(addr=random.choice([ID, CRC, BCNT]), wdata=random.getrandbits(32))
        assert await b.sample() == 0xCAFEF00D, "h_rdata holds until next h_re"
    assert await b.read(SCRATCH) == 0x11111111
    # read of changing counters at any time (each back-to-back with a push)
    await b.write(CTRL, 1)
    for i in range(6):
        await b.cyc(we=1, addr=PUSH4, wdata=0x01020304 * (i + 1))
        await b.cyc(re=1, addr=BCNT)
        await b.idle(2)
        got = await b.sample()
        assert got in (4 * i, 4 * (i + 1)), f"BCNT mid-stream {got}"
        await b.idle(2)
    await b.read(BCNT)
    await b.read(CRC)


# req: REQ-01, REQ-11, REQ-12, REQ-27, REQ-03
@cocotb.test()
async def test_known_vectors(dut):
    b = Bench(dut)
    await b.start()
    await b.sync()
    await b.send(b"123456789")
    assert await b.read(CRC) == 0xCBF43926
    assert await b.read(BCNT) == 9
    await b.write(CTRL, 1)
    await b.send(b"\x01\x02\x03\x04")
    assert await b.read(CRC) == zlib.crc32(b"\x01\x02\x03\x04")
    # byte order inside a word: bits 7:0 first
    await b.write(CTRL, 1)
    await b.write(PUSH4, 0x000000AA)
    await b.write(PUSH4, 0xBB000000)
    assert await b.read(CRC) == zlib.crc32(bytes([0xAA, 0, 0, 0, 0, 0, 0, 0xBB]))
    for t in (1, 2, 3):
        await b.write(CTRL, 1)
        await b.write(TAIL, t)
        await b.write(PUSHN, 0xDDCCBBAA)
        assert await b.read(CRC) == zlib.crc32(bytes([0xAA, 0xBB, 0xCC, 0xDD][:t]))
        assert await b.read(BCNT) == t
    # a finished (final-XOR applied) value is never a raw register value
    await b.write(CTRL, 1)
    await b.write(PUSH4, 0)
    assert await b.read(CRC) == zlib.crc32(bytes(4))


# req: REQ-09, REQ-29, REQ-30, REQ-10, REQ-02, REQ-36, REQ-37
@cocotb.test()
async def test_init(dut):
    # The register port has one h_we per clock, so a push and an INIT cannot share a clock
    # on the bus. Both orderings in adjacent clocks are checked (INIT then push, push then INIT);
    # a push immediately before INIT must be wiped, one immediately after must survive.
    b = Bench(dut)
    await b.start()
    await b.sync()
    await b.send(bytes(range(37)))
    assert await b.read(BCNT) == 37
    await b.write(CTRL, 1)
    assert await b.read(CTRL) == 0
    assert (await b.read(CRC), await b.read(BCNT), await b.read(BUSY)) == (0, 0, 0)
    # INIT value with bit 0 clear does nothing; other bits ignored
    await b.send(b"abcdef")
    await b.write(CTRL, 0xFFFFFFFE)
    assert await b.read(BCNT) == 6
    assert await b.read(CRC) == zlib.crc32(b"abcdef")
    await b.write(CTRL, 0xFFFFFFFF)
    assert (await b.read(CRC), await b.read(BCNT), await b.read(BUSY)) == (0, 0, 0)
    # push in the clock before INIT: dropped
    await b.cyc(we=1, addr=PUSH4, wdata=0x11223344)
    await b.cyc(we=1, addr=CTRL, wdata=1)
    await b.idle(3)
    assert (await b.read(CRC), await b.read(BCNT), await b.read(BUSY)) == (0, 0, 0)
    # push in the clock after INIT: kept
    await b.cyc(we=1, addr=CTRL, wdata=1)
    await b.cyc(we=1, addr=PUSH4, wdata=0x11223344)
    await b.idle(3)
    assert await b.read(CRC) == zlib.crc32(bytes.fromhex("44332211"))
    assert (await b.read(BCNT), await b.read(BUSY)) == (4, 1)
    # tail push right before INIT
    await b.write(TAIL, 3, gap=0)
    await b.cyc(we=1, addr=PUSHN, wdata=0x00ABCDEF)
    await b.cyc(we=1, addr=CTRL, wdata=1)
    await b.idle(3)
    assert (await b.read(CRC), await b.read(BCNT), await b.read(BUSY)) == (0, 0, 0)
    # INIT back-to-back with INIT, and CRC restarts from the start value
    await b.cyc(we=1, addr=CTRL, wdata=1)
    await b.cyc(we=1, addr=CTRL, wdata=1)
    await b.send(b"123456789")
    assert await b.read(CRC) == 0xCBF43926
    await b.write(TAIL, 0)


# req: REQ-13, REQ-31, REQ-35, REQ-34, REQ-12, REQ-14
@cocotb.test()
async def test_push_n_tail(dut):
    b = Bench(dut)
    await b.start()
    await b.sync()
    await b.send(b"hello world!")
    c, n, y = await b.read(CRC), await b.read(BCNT), await b.read(BUSY)
    assert (c, n, y) == (zlib.crc32(b"hello world!"), 12, 3)
    await b.write(TAIL, 0)
    for v in (0, 0xFFFFFFFF, 0x12345678):
        await b.write(PUSHN, v)
    assert (await b.read(CRC), await b.read(BCNT), await b.read(BUSY)) == (c, n, y)
    # TAIL_LEN written as 4 reads back 0 and PUSH_N then pushes nothing
    await b.write(TAIL, 4)
    await b.write(PUSHN, 0xFFFFFFFF)
    assert await b.read(TAIL) == 0
    assert (await b.read(CRC), await b.read(BCNT), await b.read(BUSY)) == (c, n, y)
    data = bytearray(b"hello world!")
    for t in (1, 2, 3, 3, 2, 1):
        w = random.getrandbits(32)
        await b.write(TAIL, t)
        await b.write(PUSHN, w)
        data += w.to_bytes(4, 'little')[:t]
        assert await b.read(CRC) == zlib.crc32(bytes(data))
        assert await b.read(BCNT) == len(data)
    assert await b.read(BUSY) == 3 + 6


# req: REQ-06, REQ-05, REQ-34, REQ-11, REQ-01, REQ-04, REQ-39, REQ-40
@cocotb.test()
async def test_streaming_push4(dut):
    b = Bench(dut)
    await b.start()
    await b.sync()
    rnd = random.Random(1234)
    data = bytearray()
    N = 3000
    for i in range(N):
        w = rnd.getrandbits(32)
        data += w.to_bytes(4, 'little')
        await b.cyc(we=1, addr=PUSH4, wdata=w)      # one PUSH4 per clock, back to back
    await b.idle(3)
    assert await b.read(CRC) == zlib.crc32(bytes(data))
    assert await b.read(BCNT) == 4 * N
    assert await b.read(BUSY) == N
    # a second burst accumulates
    for i in range(100):
        await b.cyc(we=1, addr=PUSH4, wdata=0xFFFFFFFF)
    await b.idle(3)
    assert await b.read(BCNT) == 4 * (N + 100)
    assert await b.read(BUSY) == N + 100


# req: REQ-04, REQ-01, REQ-03, REQ-26, REQ-27, REQ-05, REQ-34, REQ-35, REQ-12, REQ-11
@cocotb.test()
async def test_random_messages(dut):
    b = Bench(dut)
    await b.start()
    await b.sync()
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    rnd = random.Random(seed)
    fixed = [0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65, 300]
    for k in range(1000):
        if k < len(fixed):
            ln = fixed[k]
        elif rnd.random() < 0.03:
            ln = rnd.randint(100, 300)
        else:
            ln = rnd.randint(0, 40)
        data = bytes(rnd.getrandbits(8) for _ in range(ln))
        await b.write(CTRL, 1, gap=rnd.choice([0, 1, 2]))
        await b.send(data, gap=rnd.choice([0, 0, 0, 1]), junk=rnd)
        assert await b.read(CRC) == exp_crc(data), f"msg {k} len {ln}"
        assert await b.read(BCNT) == ln, f"msg {k} len {ln}"
        assert await b.read(BUSY) == ln // 4 + (1 if ln % 4 else 0), f"msg {k} len {ln}"
        if k % 7 == 0:
            await b.read(CRC)


# req: REQ-03, REQ-26, REQ-38, REQ-19, REQ-42, REQ-17, REQ-18, REQ-41, REQ-22, REQ-33, REQ-36
@cocotb.test()
async def test_random_register_traffic(dut):
    b = Bench(dut)
    await b.start()
    await b.sync()
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    rnd = random.Random(seed + 99)
    addrs = [ID, SCRATCH, CTRL, PUSH4, PUSHN, TAIL, CRC, BCNT, BUSY, 0xC, 0x2C, 0x3C, 0x400, 0xFFC]
    for _ in range(3000):
        a = rnd.choice(addrs)
        r = rnd.random()
        v = rnd.choice([0, 1, 4, 0xFFFFFFFF, rnd.getrandbits(32)])
        if a == CTRL and rnd.random() < 0.8:
            v &= ~1
        if r < 0.55:
            await b.cyc(we=1, addr=a, wdata=v)
            if rnd.random() < 0.5:
                await b.idle(rnd.randint(1, 2))
        elif r < 0.9:
            await b.cyc(re=1, addr=a)
            await b.idle(3)
            got = await b.sample()
            assert got == b.m.read_reg(a), f"read 0x{a:03x} got 0x{got:08x} exp 0x{b.m.read_reg(a):08x}"
        else:
            await b.idle(rnd.randint(1, 3))
    await b.idle(3)
    for a in (CRC, BCNT, BUSY, TAIL, SCRATCH):
        await b.read(a)
