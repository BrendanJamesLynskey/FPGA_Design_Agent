"""cocotb bench for p3_crc_engine_core: RTL checked against model.py (blind model)."""
import random
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import FallingEdge  # noqa: E402

ID, BUILD, SCRATCH = 0x000, 0x004, 0x008
CTRL, PUSH4, PUSH_N, TAIL, CRC, BCNT, BUSY = 0x010, 0x014, 0x018, 0x01C, 0x020, 0x024, 0x028
M32 = 0xFFFFFFFF


def _rng():
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    return random.Random(seed)


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.since_re = None
        self.exp = 0

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 6400, "ps").start())
        d.rst.value = 1
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        for n in ("locked", "mmcm_locked", "pll_locked", "lock"):
            if hasattr(d, n):
                getattr(d, n).value = 1
        for _ in range(12):
            await FallingEdge(d.clk)
        d.rst.value = 0
        for _ in range(3):
            await FallingEdge(d.clk)
        self.m.reset()
        self.since_re = None

    async def tick(self, we=0, re=0, addr=None, wdata=None):
        d, m = self.dut, self.m
        if addr is None:
            addr = int(d.h_addr.value)
        if wdata is None:
            wdata = int(d.h_wdata.value)
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata & M32
        await FallingEdge(d.clk)
        out = m.step({"h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata & M32})
        if re:
            self.since_re = 0
            # BUILD is the USR_ACCESS word: not predicted by the model, only held
            self.exp = None if (addr & 0xFFF) == BUILD else out["h_rdata"]
        elif self.since_re is not None:
            self.since_re += 1
            if self.since_re >= 2:
                got = int(d.h_rdata.value)
                if self.exp is None:
                    self.exp = got
                assert got == self.exp, f"h_rdata {got:#x} != {self.exp:#x} (age {self.since_re})"
        if hasattr(d, "led"):
            led = int(d.led.value)
            assert ((led >> 1) & 1) == (out["led"] >> 1) & 1, f"led[1]={led:#x} expected {out['led']:#x}"
        if hasattr(d, "sfp_tx_disable"):
            assert int(d.sfp_tx_disable.value) == 1, "sfp_tx_disable not 1"
        return out

    async def idle(self, n=1):
        for _ in range(n):
            await self.tick()

    async def write(self, addr, val, gap=1):
        await self.tick(we=1, addr=addr, wdata=val)
        await self.idle(gap)

    async def read(self, addr):
        await self.tick(re=1, addr=addr)
        await self.idle(2)
        return int(self.dut.h_rdata.value)

    async def read_check(self, addr, want=None):
        got = await self.read(addr)
        if want is None:
            want = self.m.read_reg(addr)
        assert got == want, f"read {addr:#x}: {got:#x} != {want:#x}"
        return got

    async def init(self):
        await self.write(CTRL, 1)

    async def send_message(self, data, check=True):
        await self.init()
        n4 = len(data) // 4
        for i in range(n4):
            w = int.from_bytes(data[4 * i:4 * i + 4], "little")
            await self.tick(we=1, addr=PUSH4, wdata=w)
        rem = data[4 * n4:]
        if rem:
            await self.write(TAIL, len(rem))
            await self.tick(we=1, addr=PUSH_N, wdata=int.from_bytes(rem, "little"))
        await self.idle(1)
        crc = await self.read(CRC)
        cnt = await self.read(BCNT)
        if check:
            assert crc == zlib.crc32(bytes(data)) & M32, f"crc {crc:#x} vs zlib {zlib.crc32(bytes(data)):#x} len {len(data)}"
            assert cnt == len(data), f"bytecount {cnt} != {len(data)}"
            assert crc == self.m.read_reg(CRC) and cnt == self.m.read_reg(BCNT)
        return crc, cnt


async def setup(dut):
    b = Bench(dut)
    await b.start()
    return b


# req: REQ-18, REQ-37, REQ-20, REQ-02, REQ-19, REQ-07, REQ-40, REQ-23, REQ-21
@cocotb.test()
async def test_smoke_reset_values(dut):
    b = await setup(dut)
    assert await b.read(ID) == 0x20930001
    assert await b.read(SCRATCH) == 0
    for a in (CTRL, PUSH4, PUSH_N, TAIL, CRC, BCNT, BUSY):
        await b.read_check(a, 0)
    b1 = await b.read(BUILD)  # BUILD is the USR_ACCESS word on hardware: only stability checked
    assert b1 == await b.read(BUILD)
    await b.write(SCRATCH, 0xDEADBEEF)
    assert await b.read(SCRATCH) == 0xDEADBEEF
    if hasattr(dut, "sfp_tx_disable"):
        assert int(dut.sfp_tx_disable.value) == 1


# req: REQ-08, REQ-17, REQ-36
@cocotb.test()
async def test_register_map_and_unmapped(dut):
    b = await setup(dut)
    await b.write(SCRATCH, 0x12345678)
    await b.write(TAIL, 2)
    await b.send_message(b"abcdefg")
    snap = {a: await b.read(a) for a in (ID, SCRATCH, TAIL, CRC, BCNT, BUSY)}
    await b.write(PUSH4, 0xFFFFFFFF)
    await b.write(PUSH_N, 0xFFFFFFFF)
    await b.write(CTRL, 0xFFFFFFFE)  # bit0 = 0: no init
    for a in (CTRL, PUSH4, PUSH_N):
        await b.read_check(a, 0)
    await b.read_check(BCNT)
    await b.read_check(CRC)
    for a in (ID, BUILD, CRC, BCNT, BUSY):
        before = await b.read(a)
        await b.write(a, 0xA5A5A5A5)
        await b.read_check(a, before)
    unm = [0x00C, 0x02C, 0x030, 0x034, 0x040, 0x080, 0x100, 0x3FC, 0x800, 0xFFC, 0x012, 0x021, 0x1FC]
    for a in unm:
        await b.read_check(a, 0)
    before = {x: await b.read(x) for x in (SCRATCH, TAIL, CRC, BCNT, BUSY, ID)}
    for a in unm:
        await b.write(a, 0xFFFFFFFF)
    for x, v in before.items():
        await b.read_check(x, v)
    assert snap[ID] == 0x20930001


# req: REQ-12, REQ-30, REQ-31, REQ-20
@cocotb.test()
async def test_scratch_and_tail_len(dut):
    b = await setup(dut)
    for v in (0, 1, 0xFFFFFFFF, 0x80000000, 0xA5A5A5A5, 0x5A5A5A5A):
        await b.write(SCRATCH, v)
        assert await b.read(SCRATCH) == v
    for v in (0, 1, 2, 3, 4, 5, 6, 7, 0x1F, 0xFFFFFFFF, 0x80000002, 0x100, 3, 0):
        await b.write(TAIL, v)
        got = await b.read(TAIL)
        assert got == (v & 3), f"TAIL {v:#x} -> {got}"


# req: REQ-01, REQ-10, REQ-11, REQ-04, REQ-13, REQ-02, REQ-29
@cocotb.test()
async def test_crc_known_vectors(dut):
    b = await setup(dut)
    await b.init()
    assert await b.read(CRC) == 0  # empty message
    assert await b.read(BCNT) == 0
    await b.send_message(b"123456789")
    assert (await b.read(CRC)) == 0xCBF43926
    await b.init()
    await b.write(PUSH4, 0x04030201)
    assert await b.read(CRC) == zlib.crc32(bytes([1, 2, 3, 4]))
    for n in (0, 1, 2, 3):
        for word in (0x04030201, 0xFFFFFFFF, 0x80000081):
            await b.init()
            await b.write(TAIL, n)
            await b.write(PUSH_N, word)
            want = zlib.crc32(word.to_bytes(4, "little")[:n])
            assert await b.read(CRC) == want
            assert await b.read(BCNT) == n
    for ln in (0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65, 200, 257, 300):
        await b.send_message(bytes((i * 37 + ln) & 0xFF for i in range(ln)))


# req: REQ-09, REQ-26, REQ-27, REQ-28, REQ-02
@cocotb.test()
async def test_init_behaviour(dut):
    b = await setup(dut)
    await b.send_message(b"hello world")
    await b.write(TAIL, 3)
    await b.write(PUSH_N, 0x010203)
    assert await b.read(BCNT) == 14 and await b.read(BUSY) == 4
    await b.write(CTRL, 0xFFFFFFFF)
    assert await b.read(CRC) == 0
    assert await b.read(BCNT) == 0
    assert await b.read(BUSY) == 0
    assert await b.read(CTRL) == 0
    assert await b.read(TAIL) == 3  # INIT does not touch TAIL_LEN
    # CTRL reads 0 on the clock after an INIT write
    await b.write(PUSH4, 0x11223344)
    await b.tick(we=1, addr=CTRL, wdata=1)
    await b.tick(re=1, addr=CTRL)
    await b.idle(2)
    assert int(dut.h_rdata.value) == 0
    await b.write(PUSH4, 0x11223344)
    cnt = await b.read(BCNT)
    await b.write(CTRL, 0xFFFFFFFE)
    assert await b.read(BCNT) == cnt and cnt == 4
    await b.init()
    await b.init()
    await b.read_check(CRC, 0)


# req: REQ-05, REQ-06, REQ-32, REQ-33, REQ-04
@cocotb.test()
async def test_throughput_and_busy(dut):
    b = await setup(dut)
    await b.init()
    n = 64
    data = bytes((i * 7 + 3) & 0xFF for i in range(4 * n))
    for i in range(n):  # one PUSH4 word per clock, no gap
        await b.tick(we=1, addr=PUSH4, wdata=int.from_bytes(data[4 * i:4 * i + 4], "little"))
    await b.tick()
    assert await b.read(BUSY) == n
    assert await b.read(BCNT) == 4 * n
    assert await b.read(CRC) == zlib.crc32(data)
    await b.init()
    await b.write(TAIL, 0)
    for _ in range(5):
        await b.write(PUSH_N, 0xFFFFFFFF)
    assert await b.read(BUSY) == 0 and await b.read(BCNT) == 0 and await b.read(CRC) == 0
    for t in (1, 2, 3):
        await b.write(TAIL, t)
        await b.write(PUSH_N, 0xCAFEBABE)
    assert await b.read(BUSY) == 3
    assert await b.read(BCNT) == 6
    await b.write(TAIL, 0)
    await b.write(PUSH_N, 1)
    assert await b.read(BUSY) == 3 and await b.read(BCNT) == 6
    # led[1] toggles on each push (checked against the model every tick)
    for _ in range(6):
        await b.write(PUSH4, 0x1, gap=0)
    await b.idle(3)


# req: REQ-15, REQ-16, REQ-35, REQ-03
@cocotb.test()
async def test_bus_timing_and_hold(dut):
    b = await setup(dut)
    await b.tick(we=1, addr=SCRATCH, wdata=0xCAFE0001)
    await b.tick(re=1, addr=SCRATCH)
    await b.idle(2)
    assert int(dut.h_rdata.value) == 0xCAFE0001
    await b.init()
    await b.tick(we=1, addr=PUSH4, wdata=0x01020304)
    await b.tick(re=1, addr=CRC)
    await b.idle(2)
    assert int(dut.h_rdata.value) == zlib.crc32(bytes([4, 3, 2, 1]))
    await b.tick(re=1, addr=BCNT)
    await b.idle(2)
    assert int(dut.h_rdata.value) == 4
    await b.tick(we=1, addr=CTRL, wdata=1)
    await b.tick(we=1, addr=TAIL, wdata=3)
    await b.tick(we=1, addr=PUSH_N, wdata=0xAABBCCDD)
    await b.tick(we=1, addr=PUSH4, wdata=0x01020304)
    await b.idle(1)
    assert await b.read(BCNT) == 7
    assert await b.read(CRC) == zlib.crc32(bytes([0xDD, 0xCC, 0xBB, 4, 3, 2, 1]))
    await b.read(CRC)
    held = int(dut.h_rdata.value)
    for i in range(10):
        await b.tick(we=1, addr=PUSH4, wdata=0x1000 + i)
        assert int(dut.h_rdata.value) == held
    for _ in range(5):
        await b.idle()
        assert int(dut.h_rdata.value) == held
    # CRC reads do not disturb the running state
    await b.init()
    data = bytes(range(40))
    for i in range(10):
        await b.write(PUSH4, int.from_bytes(data[4 * i:4 * i + 4], "little"))
        await b.read_check(CRC, zlib.crc32(data[:4 * i + 4]))
        await b.read(BUSY)
    assert await b.read(CRC) == zlib.crc32(data)
    await b.tick(re=1, addr=ID)
    await b.tick(re=1, addr=SCRATCH)
    await b.tick(re=1, addr=BCNT)
    await b.idle(2)
    assert int(dut.h_rdata.value) == 40


# req: REQ-01, REQ-04, REQ-13, REQ-02, REQ-11, REQ-29, REQ-32, REQ-33
@cocotb.test()
async def test_random_messages(dut):
    b = await setup(dut)
    r = _rng()
    lens = [0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65, 150, 257, 300]
    lens += [r.choice([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 15, 16, 17, 31, 63, 64, 65, r.randint(0, 100)])
             for _ in range(1000 - len(lens))]
    for ln in lens:
        data = bytes(r.getrandbits(8) for _ in range(ln))
        await b.send_message(data)


# req: REQ-01, REQ-04, REQ-08, REQ-15, REQ-16, REQ-17, REQ-35, REQ-36, REQ-09, REQ-26, REQ-27, REQ-11, REQ-29, REQ-31, REQ-32, REQ-33, REQ-20
@cocotb.test()
async def test_random_register_ops(dut):
    b = await setup(dut)
    r = _rng()
    addrs = [ID, BUILD, SCRATCH, CTRL, PUSH4, PUSH_N, TAIL, CRC, BCNT, BUSY]
    unm = [0x00C, 0x02C, 0x030, 0x044, 0x100, 0x7FC, 0xFFC, 0x01D, 0x023]
    vals = [0, 1, 2, 3, 0xFFFFFFFF, 0x80000000, 0x80000001]
    for _ in range(3000):
        c = r.random()
        a = r.choice(addrs) if c < 0.8 else r.choice(unm)
        v = r.choice(vals) if r.random() < 0.5 else r.getrandbits(32)
        if a == CTRL and r.random() < 0.6:
            v &= ~1
        k = r.random()
        if k < 0.55:
            await b.tick(we=1, addr=a, wdata=v)
            if r.random() < 0.3:
                await b.tick(we=1, addr=r.choice([PUSH4, PUSH_N, TAIL]), wdata=r.getrandbits(32))
        elif k < 0.85 and a != BUILD:
            await b.read_check(a)
        else:
            await b.idle(r.randint(1, 3))
    await b.idle(3)
    for a in addrs:
        if a != BUILD:
            await b.read_check(a)
