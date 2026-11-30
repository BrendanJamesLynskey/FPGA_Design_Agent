"""cocotb bench for p3_crc_engine_core, checked against model.py and zlib.crc32."""
import random
import sys
import zlib
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

M32 = 0xFFFFFFFF
ID, BUILD, SCRATCH, CTRL, PUSH4, PUSH_N, TAIL, CRC, BCNT, BUSY = (
    0x00, 0x04, 0x08, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28)
USR = 0xCAFE1234


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.usr = None
        self.cands = []
        for h in dut:
            n = h._name.lower()
            if ("usr" in n or "build" in n) and n not in ("h_rdata",):
                self.cands.append(h)
        self.sfp_armed = False
        self.rng = random.Random(cocotb.RANDOM_SEED if hasattr(cocotb, "RANDOM_SEED") else 1)

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 6400, "ps").start())
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        for h in self.cands:
            try:
                h.value = USR
                self.usr = h
                break
            except (TypeError, AttributeError):
                continue
        if self.usr is not None:
            self.m.step({"usr_access": USR})
        await self.reset()

    async def reset(self, n=4):
        self.dut.rst.value = 1
        for _ in range(n):
            await self._edge({"rst": 1, "h_we": 0, "h_re": 0, "h_addr": 0, "h_wdata": 0})
        self.dut.rst.value = 0
        await self._edge({"rst": 0, "h_we": 0, "h_re": 0, "h_addr": 0, "h_wdata": 0})
        self.sfp_armed = True
        await self.tick()

    async def _edge(self, inp):
        self.m.step(inp)
        await RisingEdge(self.dut.clk)
        await Timer(1, "ns")

    async def tick(self, w=0, r=0, addr=0, data=0):
        d = self.dut
        d.h_we.value = w
        d.h_re.value = r
        d.h_addr.value = addr
        d.h_wdata.value = data
        await self._edge({"rst": 0, "h_we": w, "h_re": r, "h_addr": addr, "h_wdata": data})
        if self.sfp_armed and hasattr(d, "sfp_tx_disable"):
            assert int(d.sfp_tx_disable.value) == 1, "sfp_tx_disable must be 1"

    async def idle(self, n=1):
        for _ in range(n):
            await self.tick()

    async def wr(self, addr, val, settle=1):
        await self.tick(w=1, addr=addr, data=val)
        await self.idle(settle)

    async def rd(self, addr, expect=None):
        """h_re for one clock, sample after 2 edges (the h_re edge and one more)."""
        await self.tick(r=1, addr=addr)
        await self.tick()
        got = int(self.dut.h_rdata.value)
        want = self.m._out()["h_rdata"]
        assert got == want, f"read 0x{addr:x}: dut 0x{got:08x} model 0x{want:08x}"
        if expect is not None:
            assert got == (expect & M32), f"read 0x{addr:x}: got 0x{got:08x} expected 0x{expect & M32:08x}"
        return got

    async def init(self):
        await self.wr(CTRL, 1, settle=2)

    async def push_words(self, words):
        """PUSH4 on consecutive clocks, no gap."""
        for w in words:
            await self.tick(w=1, addr=PUSH4, data=w)
        await self.idle(2)

    async def push_msg(self, data: bytes, init=True):
        if init:
            await self.init()
        n4 = len(data) // 4
        words = [int.from_bytes(data[4 * i:4 * i + 4], "little") for i in range(n4)]
        if words:
            await self.push_words(words)
        t = len(data) % 4
        if t:
            await self.wr(TAIL, t)
            await self.wr(PUSH_N, int.from_bytes(data[4 * n4:], "little"))

    async def check_msg(self, data: bytes):
        await self.push_msg(data)
        crc = await self.rd(CRC, zlib.crc32(data))
        await self.rd(BCNT, len(data))
        n4 = len(data) // 4
        await self.rd(BUSY, n4 + (1 if len(data) % 4 else 0))
        return crc

    def rword(self):
        k = self.rng.choice(["zero", "ones", "rand", "rand", "rand"])
        return {"zero": 0, "ones": M32}.get(k) if k != "rand" else self.rng.getrandbits(32)

    def rbytes(self, n):
        return bytes(self.rng.getrandbits(8) for _ in range(n))


async def setup(dut):
    b = Bench(dut)
    await b.start()
    return b


# req: REQ-01, REQ-26, REQ-03, REQ-04, REQ-19
@cocotb.test()
async def test_reset_values(dut):
    b = await setup(dut)
    await b.rd(ID, 0x20930001)
    await b.rd(SCRATCH, 0)
    await b.rd(CTRL, 0)
    await b.rd(PUSH4, 0)
    await b.rd(PUSH_N, 0)
    await b.rd(TAIL, 0)
    await b.rd(CRC, 0)
    await b.rd(BCNT, 0)
    await b.rd(BUSY, 0)
    # reset after use returns SCRATCH, TAIL, counters to 0
    await b.wr(SCRATCH, 0xDEADBEEF)
    await b.wr(TAIL, 3)
    await b.push_words([1, 2, 3])
    await b.reset()
    await b.rd(SCRATCH, 0)
    await b.rd(TAIL, 0)
    await b.rd(CRC, 0)
    await b.rd(BCNT, 0)
    await b.rd(BUSY, 0)
    if b.usr is not None:
        await b.rd(BUILD, USR)


# req: REQ-03, REQ-26
@cocotb.test()
async def test_scratch(dut):
    b = await setup(dut)
    for v in (0, M32, 0x12345678, 0x80000000, 1, 0xA5A5A5A5, 0x5A5A5A5A):
        await b.wr(SCRATCH, v)
        await b.rd(SCRATCH, v)
    for _ in range(20):
        v = b.rword()
        await b.wr(SCRATCH, v)
        await b.rd(SCRATCH, v)


# req: REQ-11, REQ-14
@cocotb.test()
async def test_tail_len_ctrl(dut):
    b = await setup(dut)
    for v in (0, 1, 2, 3, 4, 5, 6, 7, 0xFFFFFFFC, 0xFFFFFFFF, 0x80000002, 0x12345679):
        await b.wr(TAIL, v)
        await b.rd(TAIL, v & 3)
    # CTRL reserved bits read 0, bit 0 reads 0 after INIT
    await b.wr(CTRL, 0xFFFFFFFE)
    await b.rd(CTRL, 0)
    await b.wr(CTRL, 1, settle=0)
    await b.tick(r=1, addr=CTRL)
    await b.tick()
    assert int(dut.h_rdata.value) == 0
    await b.wr(CTRL, 0xFFFFFFFF)
    await b.rd(CTRL, 0)
    # bits 31:1 of CTRL do not init
    await b.push_words([0x11223344])
    await b.wr(CTRL, 0xFFFFFFFE)
    await b.rd(BCNT, 4)
    await b.rd(CRC, zlib.crc32((0x11223344).to_bytes(4, "little")))


# req: REQ-19, REQ-33, REQ-20
@cocotb.test()
async def test_unmapped_and_ro_writes(dut):
    b = await setup(dut)
    await b.wr(SCRATCH, 0xA1B2C3D4)
    await b.wr(TAIL, 2)
    await b.push_words([0xDEADBEEF, 0x01020304])
    snap = {}
    for a in (ID, SCRATCH, TAIL, CRC, BCNT, BUSY):
        snap[a] = await b.rd(a)
    ro = [ID, CRC, BCNT, BUSY]
    if b.usr is not None:
        ro.append(BUILD)
    for a in ro:
        for v in (0, M32, 0x5A5A5A5A):
            await b.wr(a, v)
    unm = [0x00C, 0x02C, 0x030, 0x034, 0x040, 0x080, 0x0FC, 0x100, 0x400, 0x800, 0xFFC,
           0x001, 0x009, 0x011, 0x015, 0x021, 0x024 + 1, 0x3, 0xFFF]
    for a in unm:
        await b.wr(a, M32)
        await b.wr(a, 0)
        await b.rd(a, 0)
    for a in snap:
        await b.rd(a, snap[a])
    for a in (0x02C, 0x030, 0x018 + 0x100, 0x014 + 0x400, 0x010 + 0x800):
        await b.wr(a, M32)
    for a in snap:
        await b.rd(a, snap[a])


# req: REQ-04, REQ-12, REQ-28, REQ-29, REQ-30, REQ-13
@cocotb.test()
async def test_init_semantics(dut):
    b = await setup(dut)
    await b.push_words([0x01020304, 0xA0B0C0D0, 5])
    await b.rd(BCNT, 12)
    await b.rd(BUSY, 3)
    await b.init()
    await b.rd(CRC, 0)
    await b.rd(BCNT, 0)
    await b.rd(BUSY, 0)
    # init state is 0xFFFFFFFF: first push equals crc of that data
    # (word 0x64636261 has bytes 61 62 63 64 = b"abcd", least significant byte first)
    await b.push_words([0x64636261])
    await b.rd(CRC, zlib.crc32(b"abcd"))
    # INIT then immediate PUSH4 in the clock INIT takes effect: dropped.
    await b.tick(w=1, addr=CTRL, data=1)
    await b.tick(w=1, addr=PUSH4, data=0x11111111)
    await b.idle(2)
    await b.rd(CRC, 0)
    await b.rd(BCNT, 0)
    await b.rd(BUSY, 0)
    # same with PUSH_N
    await b.wr(TAIL, 3)
    await b.push_words([7])
    await b.tick(w=1, addr=CTRL, data=1)
    await b.tick(w=1, addr=PUSH_N, data=0x010203)
    await b.idle(2)
    await b.rd(CRC, 0)
    await b.rd(BCNT, 0)
    # push in the clock after the effect is accepted
    await b.tick(w=1, addr=CTRL, data=1)
    await b.tick(w=1, addr=PUSH4, data=0x11111111)
    await b.tick(w=1, addr=PUSH4, data=0x22222222)
    await b.idle(2)
    await b.rd(CRC, zlib.crc32((0x22222222).to_bytes(4, "little")))
    await b.rd(BCNT, 4)
    await b.rd(BUSY, 1)
    # INIT with a non-push write in the following clock: scratch accepted
    await b.tick(w=1, addr=CTRL, data=1)
    await b.tick(w=1, addr=SCRATCH, data=0x77)
    await b.idle(2)
    await b.rd(SCRATCH, 0x77)
    await b.rd(BCNT, 0)
    # INIT on consecutive clocks
    await b.push_words([9])
    await b.tick(w=1, addr=CTRL, data=1)
    await b.tick(w=1, addr=CTRL, data=1)
    await b.idle(2)
    await b.rd(CRC, 0)
    await b.rd(BUSY, 0)
    # INIT write then push 2 clocks later
    await b.tick(w=1, addr=CTRL, data=1)
    await b.tick()
    await b.tick(w=1, addr=PUSH4, data=0x33333333)
    await b.idle(2)
    await b.rd(CRC, zlib.crc32((0x33333333).to_bytes(4, "little")))


# req: REQ-08, REQ-09, REQ-10, REQ-07, REQ-16, REQ-22
@cocotb.test()
async def test_push4_push_n(dut):
    b = await setup(dut)
    for w in (0x00000001, 0x01000000, 0x04030201, 0x80000000, 0xFFFFFFFF, 0, 0x12345678):
        await b.init()
        await b.wr(PUSH4, w)
        await b.rd(CRC, zlib.crc32(w.to_bytes(4, "little")))
        await b.rd(BCNT, 4)
        await b.rd(BUSY, 1)
    for n in range(0, 4):
        for w in (0xAABBCCDD, 0xFFFFFFFF, 0x01020304, 0):
            await b.init()
            await b.wr(TAIL, n)
            await b.wr(PUSH_N, w)
            exp = w.to_bytes(4, "little")[:n]
            await b.rd(CRC, zlib.crc32(exp))
            await b.rd(BCNT, n)
            await b.rd(BUSY, 1 if n else 0)
    await b.init()
    await b.wr(PUSH4, 0xCAFEBABE)
    ref = [await b.rd(CRC), await b.rd(BCNT), await b.rd(BUSY)]
    await b.wr(TAIL, 0)
    for w in (0, M32, 0x12345678):
        await b.wr(PUSH_N, w)
        await b.tick(w=1, addr=PUSH_N, data=w)
        await b.idle(2)
    assert [await b.rd(CRC), await b.rd(BCNT), await b.rd(BUSY)] == ref
    assert ref[0] == zlib.crc32((0xCAFEBABE).to_bytes(4, "little")) and ref[1:] == [4, 1]
    await b.wr(TAIL, 4)
    await b.wr(PUSH_N, M32)
    assert [await b.rd(CRC), await b.rd(BCNT), await b.rd(BUSY)] == ref
    await b.init()
    for k in range(1, 9):
        await b.wr(PUSH4, k * 0x01010101)
        await b.rd(BUSY, k)
        await b.rd(BCNT, 4 * k)


# req: REQ-06, REQ-05
@cocotb.test()
async def test_message_lengths(dut):
    b = await setup(dut)
    for n in (0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65):
        for _ in range(3):
            await b.check_msg(b.rbytes(n))
        await b.check_msg(bytes(n))
        await b.check_msg(b"\xff" * n)


# req: REQ-27
@cocotb.test()
async def test_long_messages(dut):
    b = await setup(dut)
    for n in (256, 300, 301, 302, 303, 500, 513):
        await b.check_msg(b.rbytes(n))


# req: REQ-15, REQ-22, REQ-16, REQ-07
@cocotb.test()
async def test_back_to_back_pushes(dut):
    b = await setup(dut)
    for k in (64, 65, 100, 128):
        await b.init()
        data = b.rbytes(4 * k)
        words = [int.from_bytes(data[4 * i:4 * i + 4], "little") for i in range(k)]
        await b.push_words(words)
        await b.rd(CRC, zlib.crc32(data))
        await b.rd(BCNT, 4 * k)
        await b.rd(BUSY, k)
    await b.init()
    await b.wr(TAIL, 3)
    seq = bytearray()
    for i in range(32):
        w = b.rng.getrandbits(32)
        if i % 2:
            await b.tick(w=1, addr=PUSH_N, data=w)
            seq += w.to_bytes(4, "little")[:3]
        else:
            await b.tick(w=1, addr=PUSH4, data=w)
            seq += w.to_bytes(4, "little")
    await b.idle(2)
    await b.rd(CRC, zlib.crc32(bytes(seq)))
    await b.rd(BCNT, len(seq))
    await b.rd(BUSY, 32)


# req: REQ-18, REQ-32
@cocotb.test()
async def test_read_latency_and_hold(dut):
    b = await setup(dut)
    await b.wr(SCRATCH, 0x13579BDF)
    await b.wr(TAIL, 2)
    await b.push_words([0x01020304])
    for a, exp in ((SCRATCH, 0x13579BDF), (TAIL, 2), (ID, 0x20930001), (BCNT, 4), (BUSY, 1),
                   (CRC, zlib.crc32((0x01020304).to_bytes(4, "little")))):
        await b.tick(r=1, addr=a)
        await b.tick()
        assert int(dut.h_rdata.value) == exp, f"latency read 0x{a:x}"
        for i in range(6):
            if i == 2:
                await b.tick(w=1, addr=SCRATCH, data=0x0BADF00D + i)
            else:
                await b.tick(addr=0x20 + 4 * (i % 3), data=b.rng.getrandbits(32))
            assert int(dut.h_rdata.value) == exp, f"hold of 0x{a:x}"
        await b.wr(SCRATCH, 0x13579BDF)
    await b.tick(r=1, addr=CRC)
    await b.tick()
    v = int(dut.h_rdata.value)
    await b.tick(w=1, addr=PUSH4, data=0x55AA55AA)
    await b.idle(4)
    assert int(dut.h_rdata.value) == v
    await b.tick(r=1, addr=ID)
    await b.tick(r=1, addr=SCRATCH)
    await b.idle(2)
    assert int(dut.h_rdata.value) == b.m._out()["h_rdata"]
    await b.tick(r=1, addr=ID)
    await b.idle(2)
    await b.tick(r=1, addr=0x7FC)
    await b.idle(2)
    assert int(dut.h_rdata.value) == 0


# req: REQ-05, REQ-06, REQ-15
@cocotb.test()
async def test_random_messages(dut):
    b = await setup(dut)
    for i in range(1000):
        n = b.rng.choice([b.rng.randint(0, 40), b.rng.randint(0, 9), b.rng.randint(0, 130)])
        data = b.rbytes(n)
        await b.push_msg(data)
        await b.rd(CRC, zlib.crc32(data))
        if i % 10 == 0:
            await b.rd(BCNT, n)
            await b.rd(BUSY, n // 4 + (1 if n % 4 else 0))


# req: REQ-03, REQ-07, REQ-08, REQ-09, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-16, REQ-18, REQ-19, REQ-20, REQ-32, REQ-33
@cocotb.test()
async def test_random_traffic(dut):
    b = await setup(dut)
    regs = [ID, SCRATCH, CTRL, PUSH4, PUSH_N, TAIL, CRC, BCNT, BUSY]
    unm = [0x00C, 0x02C, 0x030, 0x044, 0x100, 0x7FC, 0xFFC, 0x00D, 0x421]
    for _ in range(4000):
        k = b.rng.random()
        if b.rng.random() < 0.3:
            await b.idle(b.rng.randint(0, 3))
        if k < 0.30:
            await b.tick(w=1, addr=PUSH4, data=b.rword())
        elif k < 0.40:
            await b.tick(w=1, addr=PUSH_N, data=b.rword())
        elif k < 0.48:
            await b.idle(1)
            await b.wr(TAIL, b.rword())
        elif k < 0.54:
            await b.tick(w=1, addr=CTRL, data=b.rng.choice([1, 1, 0, 2, M32]))
        elif k < 0.60:
            await b.wr(SCRATCH, b.rword())
        elif k < 0.66:
            a = b.rng.choice(regs + unm)
            if a in (CTRL, PUSH4, PUSH_N):
                a = SCRATCH
            await b.wr(a, b.rword())
        else:
            await b.idle(1)
            a = b.rng.choice(regs + unm)
            await b.rd(a)
    for a in regs:
        await b.idle(2)
        await b.rd(a)


# req: REQ-23
@cocotb.test()
async def test_sfp_tx_disable(dut):
    b = await setup(dut)
    if hasattr(dut, "sfp_tx_disable"):
        assert int(dut.sfp_tx_disable.value) == 1
        await b.push_words([1, 2, 3])
        await b.reset()
        for _ in range(50):
            await b.tick()
            assert int(dut.sfp_tx_disable.value) == 1
    else:
        dut._log.warning("core has no sfp_tx_disable port; checked in the top by analysis")


# req: REQ-17, REQ-31
@cocotb.test()
async def test_counter_progress(dut):
    # A 2^32 wrap is not reachable in simulation; check counts beyond 16 bits.
    b = await setup(dut)
    await b.init()
    k = 0
    for _ in range(40):
        await b.push_words([b.rword() for _ in range(2000)])
        k += 2000
    await b.rd(BUSY, k)
    await b.rd(BCNT, 4 * k)
    assert k > 65535
