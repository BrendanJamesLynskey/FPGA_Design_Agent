import random
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

ID, BUILD, SCRATCH, CTRL, PUSH4, PUSH_N, TAIL, CRC, BYTES, BUSY = 0, 4, 8, 16, 20, 24, 28, 32, 36, 40
MASK = 0xFFFFFFFF


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.build = 0

    async def start(self):
        dut = self.dut
        cocotb.start_soon(Clock(dut.clk, 6400, units="ps").start())
        for s in ("h_we", "h_re", "h_addr", "h_wdata", "build_word"):
            getattr(dut, s).value = 0
        dut.rst.value = 1
        for _ in range(4):
            await self.cyc(rst=1)
        await self.cyc(rst=0)

    async def cyc(self, rst=0, we=0, re=0, addr=0, wdata=0, build=None):
        d = self.dut
        if build is not None:
            self.build = build
        d.rst.value = rst
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        d.build_word.value = self.build
        await RisingEdge(d.clk)
        out = self.m.step({"rst": rst, "h_we": we, "h_re": re, "h_addr": addr,
                           "h_wdata": wdata, "build_word": self.build})
        await Timer(1, units="ns")
        if hasattr(d, "led"):
            got = int(d.led.value)
            assert (got >> 1) & 1 == (out["led"] >> 1) & 1, f"led1 {got:#x} vs model {out['led']:#x}"
        if hasattr(d, "sfp_tx_disable"):
            assert int(d.sfp_tx_disable.value) == 1
        return out

    async def write(self, addr, val):
        await self.cyc(we=1, addr=addr, wdata=val & MASK)

    async def idle(self, n=1):
        for _ in range(n):
            await self.cyc()

    def chk_rdata(self, exp, what=""):
        got = int(self.dut.h_rdata.value)
        assert got == exp, f"{what}: h_rdata {got:#x} expected {exp:#x}"

    async def read(self, addr):
        out = await self.cyc(re=1, addr=addr)
        exp = out["h_rdata"]
        await self.idle(2)
        self.chk_rdata(exp, f"read {addr:#x}")
        await self.idle(1)
        self.chk_rdata(exp, f"hold {addr:#x}")
        return exp

    async def push_msg(self, data):
        n4 = len(data) // 4
        for i in range(n4):
            await self.write(PUSH4, int.from_bytes(data[4 * i:4 * i + 4], "little"))
        rem = len(data) % 4
        if rem:
            await self.write(TAIL, rem)
            await self.write(PUSH_N, int.from_bytes(data[4 * n4:], "little") | (random.getrandbits(32) << (8 * rem) & MASK))

    async def all_regs(self):
        return [await self.read(a) for a in (ID, BUILD, SCRATCH, CTRL, PUSH4, PUSH_N, TAIL, CRC, BYTES, BUSY)]


def seed_rng():
    random.seed(cocotb.RANDOM_SEED)


# req: REQ-02, REQ-10, REQ-24, REQ-12, REQ-14
@cocotb.test()
async def test_reset_and_ids(dut):
    b = Bench(dut)
    await b.start()
    vals = await b.all_regs()
    assert vals[0] == 0x20930001, hex(vals[0])  # ID
    assert vals[2] == 0  # SCRATCH reset
    assert vals[7] == 0  # CRC no bytes
    assert vals[8] == 0 and vals[9] == 0
    assert vals[3] == 0 and vals[4] == 0 and vals[5] == 0 and vals[6] == 0
    # reset mid-run restores state
    await b.write(SCRATCH, 0xDEADBEEF)
    await b.write(PUSH4, 0x12345678)
    await b.write(TAIL, 3)
    for _ in range(3):
        await b.cyc(rst=1)
    await b.cyc()
    vals = await b.all_regs()
    assert vals[2] == 0 and vals[6] == 0 and vals[7] == 0 and vals[8] == 0 and vals[9] == 0


# req: REQ-11
@cocotb.test()
async def test_build_word(dut):
    b = Bench(dut)
    await b.start()
    for w in (0, 0xFFFFFFFF, 0xA5C3_1E7F):
        await b.cyc(build=w)
        assert await b.read(BUILD) == w


# req: REQ-19
@cocotb.test()
async def test_board_outputs(dut):
    b = Bench(dut)
    await b.start()
    for _ in range(3):
        await b.write(PUSH4, random.getrandbits(32))  # led1 compared in cyc()
    await b.idle(3)


# req: REQ-12, REQ-09, REQ-25, REQ-15, REQ-14, REQ-27, REQ-13, REQ-26
@cocotb.test()
async def test_registers(dut):
    seed_rng()
    b = Bench(dut)
    await b.start()
    # scratch
    for v in (0, 0xFFFFFFFF, 0x80000001, 0x55AA55AA, random.getrandbits(32)):
        await b.write(SCRATCH, v)
        await b.idle()
        assert await b.read(SCRATCH) == v
    # TAIL_LEN stores bits 1:0
    for v in (0, 1, 2, 3, 4, 5, 6, 7, 0xFFFFFFFC, 0xFFFFFFFF, 0x12345679):
        await b.write(TAIL, v)
        r = await b.read(TAIL)
        assert r == v & 3
    # CTRL reads 0 incl. reserved bits written; INIT self-clearing
    await b.write(CTRL, 0xFFFFFFFE)
    assert await b.read(CTRL) == 0
    await b.write(CTRL, 1)
    assert await b.read(CTRL) == 0
    # build a non-trivial state then write RO regs and unmapped addrs
    await b.write(SCRATCH, 0xCAFEF00D)
    await b.write(TAIL, 2)
    await b.write(PUSH4, 0x01020304)
    await b.write(PUSH_N, 0x0A0B0C0D)
    ref = await b.all_regs()
    for a in (ID, BUILD, CRC, BYTES, BUSY):
        await b.write(a, random.getrandbits(32) | 1)
        await b.write(a, 0)
    assert await b.all_regs() == ref
    unm = [0x00C, 0x02C, 0x030, 0x040, 0x0FC, 0x100, 0x400, 0x800, 0xFFC, 0x7F8, 0x1F4]
    unm += [random.randrange(0x2C, 0x1000) & 0xFFC for _ in range(20)]
    for a in unm:
        await b.write(a, random.getrandbits(32) | 1)
    ref2 = await b.all_regs()
    assert ref2 == ref
    for a in unm:
        assert await b.read(a) == 0
    # low address bits unused
    await b.write(SCRATCH | 3, 0x1111)
    assert await b.read(SCRATCH | 1) == 0x1111
    # read of write-only registers is 0
    assert await b.read(PUSH4) == 0 and await b.read(PUSH_N) == 0
    # holds until next h_re: write other registers while idle
    exp = await b.read(SCRATCH)
    await b.cyc(re=1, addr=SCRATCH)
    for i in range(8):
        await b.write(PUSH4, random.getrandbits(32))
        b.chk_rdata(exp, "hold during writes") if i >= 1 else None
    await b.idle(4)
    b.chk_rdata(exp, "hold after")


# req: REQ-01, REQ-02, REQ-07, REQ-22, REQ-23, REQ-06, REQ-08, REQ-16, REQ-28
@cocotb.test()
async def test_crc_directed(dut):
    seed_rng()
    b = Bench(dut)
    await b.start()
    # check value
    await b.write(CTRL, 1)
    await b.push_msg(b"123456789")
    assert await b.read(CRC) == zlib.crc32(b"123456789") == 0xCBF43926
    assert await b.read(BYTES) == 9
    assert await b.read(BUSY) == 3
    # INIT: everything restored; no-bytes CRC is 0
    await b.write(CTRL, 1)
    assert await b.read(CRC) == 0
    assert await b.read(BYTES) == 0
    assert await b.read(BUSY) == 0
    # INIT effect visible with read in the very next clock
    await b.write(PUSH4, 0xFFFFFFFF)
    await b.write(CTRL, 1)
    out = await b.cyc(re=1, addr=CRC)
    assert out["h_rdata"] == 0
    await b.idle(2)
    b.chk_rdata(0, "init then read next clock")
    for a in (BYTES, BUSY):
        await b.write(PUSH4, 0x1)
        await b.write(CTRL, 1)
        await b.cyc(re=1, addr=a)
        await b.idle(2)
        b.chk_rdata(0, "counter after init")
    # push immediately after INIT (INIT/push ordering; single-port bus has no
    # literal same-clock write, so: INIT clock then push clock, and push then INIT)
    await b.write(PUSH4, 0x11223344)
    await b.write(CTRL, 1)
    await b.write(PUSH4, 0xAABBCCDD)
    d = (0xAABBCCDD).to_bytes(4, "little")
    assert await b.read(CRC) == zlib.crc32(d)
    assert await b.read(BYTES) == 4 and await b.read(BUSY) == 1
    # INIT with the push write in the clock before (push dropped by INIT next clock)
    await b.write(PUSH4, 0x55667788)
    await b.write(CTRL, 3)
    assert await b.read(CRC) == 0 and await b.read(BYTES) == 0
    # INIT with TAIL_LEN set; PUSH_N then INIT back to back
    await b.write(TAIL, 3)
    await b.write(PUSH_N, 0x99887766)
    await b.write(CTRL, 1)
    assert await b.read(CRC) == 0
    # PUSH_N with TAIL_LEN 0 leaves everything unchanged
    await b.write(PUSH4, 0xDEADBEEF)
    ref = [await b.read(CRC), await b.read(BYTES), await b.read(BUSY)]
    await b.write(TAIL, 0)
    for _ in range(3):
        await b.write(PUSH_N, random.getrandbits(32))
    await b.write(TAIL, 4)  # bits 1:0 = 0
    await b.write(PUSH_N, 0xFFFFFFFF)
    assert [await b.read(CRC), await b.read(BYTES), await b.read(BUSY)] == ref
    # PUSH_N for each TAIL_LEN 1..3 ignores upper bytes
    for n in (1, 2, 3):
        await b.write(CTRL, 1)
        w = random.getrandbits(32)
        await b.write(TAIL, n)
        await b.write(PUSH_N, w)
        data = w.to_bytes(4, "little")[:n]
        assert await b.read(CRC) == zlib.crc32(data)
        assert await b.read(BYTES) == n and await b.read(BUSY) == 1
    # read the clock after a push includes it (push_to_crc_visible)
    await b.write(CTRL, 1)
    await b.write(PUSH4, 0x01020304)
    out = await b.cyc(re=1, addr=CRC)
    await b.idle(2)
    b.chk_rdata(zlib.crc32(bytes([1, 2, 3, 4][::-1])), "includes previous-clock push")
    # read excludes a push in the following/same clock: push at each clock of the window
    for k in (0, 1):
        await b.write(CTRL, 1)
        await b.write(PUSH4, 0x01020304)
        await b.cyc(re=1, addr=CRC)
        for j in range(k):
            await b.idle()
        await b.write(PUSH4, 0xA0B0C0D0)
        await b.idle(2)
        b.chk_rdata(zlib.crc32((0x01020304).to_bytes(4, "little")), f"push {k} clocks after read excluded")
    # back to back read of CRC every clock with pushes in between
    await b.write(CTRL, 1)
    await b.cyc(we=1, addr=PUSH4, wdata=0x01010101)
    await b.cyc(re=1, addr=CRC)
    await b.cyc(we=1, addr=PUSH4, wdata=0x02020202)
    await b.idle(2)


# req: REQ-05, REQ-01, REQ-03, REQ-04
@cocotb.test()
async def test_push_stream(dut):
    seed_rng()
    b = Bench(dut)
    await b.start()
    await b.write(CTRL, 1)
    data = bytearray()
    for _ in range(1000):
        w = random.getrandbits(32)
        data += w.to_bytes(4, "little")
        await b.write(PUSH4, w)  # one per clock, no gap
    assert await b.read(CRC) == zlib.crc32(bytes(data))
    assert await b.read(BYTES) == 4000
    assert await b.read(BUSY) == 1000
    # read every clock while pushing every other clock
    for i in range(40):
        w = random.getrandbits(32)
        data += w.to_bytes(4, "little")
        await b.cyc(we=1, addr=PUSH4, wdata=w)
        await b.cyc(re=1, addr=CRC)
    await b.idle(3)
    assert await b.read(CRC) == zlib.crc32(bytes(data))


# req: REQ-01, REQ-03, REQ-04, REQ-17, REQ-29, REQ-08, REQ-06, REQ-14, REQ-27
@cocotb.test()
async def test_random_messages(dut):
    seed_rng()
    b = Bench(dut)
    await b.start()
    lens = [0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65]
    for it in range(1000):
        r = random.random()
        if r < 0.7:
            n = random.choice(lens[:8])
        elif r < 0.97:
            n = random.choice(lens)
        else:
            n = random.randrange(100, 400)
        data = bytes(random.getrandbits(8) for _ in range(n))
        await b.write(CTRL, 1 | (random.getrandbits(31) << 1) * random.randint(0, 1))
        if random.random() < 0.15:  # noise: unmapped / RO writes between messages
            await b.write(random.choice([0x2C, 0x30, 0x400, 0xFFC, CRC, BYTES, BUSY, ID]),
                          random.getrandbits(32))
        await b.push_msg(data)
        full, rem = divmod(n, 4)
        if rem == 0 and random.random() < 0.3:
            await b.write(PUSH_N, random.getrandbits(32))  # TAIL_LEN stale; model decides
            if b.m.tail:
                data = data + b""  # keep zlib check only when TAIL_LEN is 0 (below)
        crc = await b.read(CRC)
        bc = await b.read(BYTES)
        bz = await b.read(BUSY)
        if b.m.tail == rem or rem == 0 and b.m.tail == 0:
            pass
        # model-independent cross-check on clean messages
        if not (rem == 0 and b.m.tail):
            assert crc == zlib.crc32(data), f"msg {it} len {n}"
            assert bc == n, f"msg {it} bytes"
            assert bz == full + (1 if rem else 0), f"msg {it} busy"
        # TAIL_LEN: randomly zero, to exercise PUSH_N with N=0
        if random.random() < 0.1:
            await b.write(TAIL, random.getrandbits(32))


# req: REQ-01, REQ-06, REQ-13, REQ-14, REQ-26, REQ-27, REQ-16, REQ-28
@cocotb.test()
async def test_random_bus_traffic(dut):
    seed_rng()
    b = Bench(dut)
    await b.start()
    addrs = [ID, BUILD, SCRATCH, CTRL, PUSH4, PUSH_N, TAIL, CRC, BYTES, BUSY, 0x0C, 0x2C, 0x100, 0xFFC]
    for _ in range(3000):
        r = random.random()
        a = random.choice(addrs) | random.choice([0, 0, 0, 1, 2, 3])
        if r < 0.4:
            wd = random.choice([0, 1, 0xFFFFFFFF, random.getrandbits(32)])
            await b.cyc(we=1, addr=random.choice([PUSH4, PUSH_N, PUSH4, TAIL, CTRL, a]), wdata=wd,
                        build=random.getrandbits(32) if random.random() < 0.05 else None)
        elif r < 0.7:
            # read then compare after the window; other port inputs driven inside it
            out = await b.cyc(re=1, addr=a)
            exp = out["h_rdata"]
            for k in range(2):
                if random.random() < 0.5:
                    await b.cyc(we=1, addr=random.choice([PUSH4, SCRATCH, TAIL]), wdata=random.getrandbits(32))
                else:
                    await b.idle()
            b.chk_rdata(exp, "random read window")
            await b.idle(1)
            b.chk_rdata(exp, "random read hold")
        else:
            await b.idle()
    for a in (ID, SCRATCH, TAIL, CRC, BYTES, BUSY):
        await b.read(a)
