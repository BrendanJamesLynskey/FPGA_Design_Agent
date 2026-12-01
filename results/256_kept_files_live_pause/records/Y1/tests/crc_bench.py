"""cocotb bench for p3_crc_engine_core, checked against model.py and zlib.crc32."""
import sys
import random
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

ID = 0x20930001
A_ID, A_BUILD, A_SCR, A_CTRL, A_P4, A_PN, A_TAIL, A_CRC, A_BC, A_BUSY = (
    0x000, 0x004, 0x008, 0x010, 0x014, 0x018, 0x01C, 0x020, 0x024, 0x028)
MAPPED = [A_ID, A_BUILD, A_SCR, A_CTRL, A_P4, A_PN, A_TAIL, A_CRC, A_BC, A_BUSY]
UNMAPPED = [0x00C, 0x02C, 0x030, 0x040, 0x080, 0x100, 0x400, 0x7FC, 0x800, 0xFFC]


def rng_for():
    return random.Random(getattr(cocotb, "RANDOM_SEED", 1))


class Bench:
    def __init__(self, dut, build=0xA5C31234):
        self.dut = dut
        self.build = build
        self.m = Model()
        self.has_build = hasattr(dut, "build_id")
        self.has_sfp = hasattr(dut, "sfp_tx_disable")

    def _drive_idle(self):
        d = self.dut
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        if self.has_build:
            d.build_id.value = self.build

    def _sfp(self):
        if self.has_sfp:
            assert int(self.dut.sfp_tx_disable.value) == 1, "sfp_tx_disable must be 1"

    async def start(self, build=0xA5C31234):
        self.build = build
        cocotb.start_soon(Clock(self.dut.clk, 10, "ns").start())
        self.dut.rst.value = 1
        self._drive_idle()
        await self.reset_pulse()

    async def reset_pulse(self, n=4):
        self.dut.rst.value = 1
        self._drive_idle()
        for _ in range(n):
            await RisingEdge(self.dut.clk)
            await Timer(1, "ns")
            self._sfp()
        self.m.reset()
        self.m.inp["build_id"] = self.build
        self.dut.rst.value = 0

    async def cyc(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        if self.has_build:
            d.build_id.value = self.build
        await RisingEdge(d.clk)
        await Timer(1, "ns")
        out = self.m.step({"h_we": we, "h_re": re, "h_addr": addr,
                           "h_wdata": wdata, "build_id": self.build})
        self._sfp()
        return out

    async def idle(self, n=1):
        for _ in range(n):
            await self.cyc()

    async def write(self, addr, val):
        await self.cyc(we=1, addr=addr, wdata=val)

    async def read(self, addr):
        await self.cyc(re=1, addr=addr)
        await self.cyc()
        out = await self.cyc()
        got = int(self.dut.h_rdata.value)
        assert got == out["h_rdata"], (
            f"read 0x{addr:03x}: dut 0x{got:08x} model 0x{out['h_rdata']:08x}")
        return got

    async def dump(self):
        for a in MAPPED + UNMAPPED:
            await self.read(a)

    # ---- message helpers
    async def send(self, msg: bytes, rng, tail_zero_push=False):
        """INIT, full words back-to-back via PUSH4, then tail via TAIL_LEN+PUSH_N."""
        await self.write(A_CTRL, 1)
        await self.idle(1)  # gap after INIT (see GAP_REPORT.yaml)
        nfull = len(msg) // 4
        for i in range(nfull):
            w = int.from_bytes(msg[4 * i:4 * i + 4], "little")
            await self.write(A_P4, w)
        tail = msg[4 * nfull:]
        n = len(tail)
        if n or tail_zero_push:
            await self.write(A_TAIL, n | (rng.getrandbits(30) << 2))
            junk = rng.getrandbits(32) & ~((1 << (8 * n)) - 1) & 0xFFFFFFFF
            await self.write(A_PN, int.from_bytes(tail, "little") | junk)
        await self.idle(1)

    async def check_msg(self, msg: bytes, busy_exp=None):
        crc = await self.read(A_CRC)
        assert crc == zlib.crc32(msg), f"crc 0x{crc:08x} != zlib 0x{zlib.crc32(msg):08x} len {len(msg)}"
        bc = await self.read(A_BC)
        assert bc == len(msg), f"byte count {bc} != {len(msg)}"
        busy = await self.read(A_BUSY)
        exp = busy_exp if busy_exp is not None else \
            len(msg) // 4 + (1 if len(msg) % 4 else 0)
        assert busy == exp, f"busy {busy} != {exp}"


async def setup(dut, build=0xA5C31234):
    b = Bench(dut, build)
    await b.start(build)
    return b


# req: REQ-01, REQ-05, REQ-27, REQ-20, REQ-03, REQ-24, REQ-19
@cocotb.test()
async def test_reset_smoke(dut):
    b = await setup(dut)
    assert await b.read(A_ID) == ID
    assert await b.read(A_CRC) == 0
    assert await b.read(A_SCR) == 0
    assert await b.read(A_BC) == 0
    assert await b.read(A_BUSY) == 0
    assert await b.read(A_TAIL) == 0
    assert await b.read(A_CTRL) == 0
    await b.dump()
    # reset in mid-operation clears everything (CRC reads 0 again)
    await b.write(A_SCR, 0xDEADBEEF)
    await b.write(A_TAIL, 3)
    for i in range(5):
        await b.write(A_P4, 0x11223344 + i)
    await b.idle(2)
    assert await b.read(A_CRC) != 0
    await b.reset_pulse(3)
    assert await b.read(A_CRC) == 0
    assert await b.read(A_SCR) == 0
    assert await b.read(A_TAIL) == 0
    assert await b.read(A_BC) == 0
    assert await b.read(A_BUSY) == 0
    assert await b.read(A_ID) == ID


# req: REQ-24
@cocotb.test()
async def test_sfp_tx_disable(dut):
    b = await setup(dut)
    for i in range(50):
        await b.cyc(we=1, addr=A_P4, wdata=i * 0x01010101)
    await b.reset_pulse(2)
    await b.idle(10)
    if b.has_sfp:
        assert int(dut.sfp_tx_disable.value) == 1


# req: REQ-03, REQ-27, REQ-01, REQ-21
@cocotb.test()
async def test_scratch(dut):
    b = await setup(dut)
    rng = rng_for()
    vals = [0, 0xFFFFFFFF, 0xA5A5A5A5, 0x5A5A5A5A] + [1 << i for i in range(32)] + \
           [rng.getrandbits(32) for _ in range(20)]
    for v in vals:
        await b.write(A_SCR, v)
        got = await b.read(A_SCR)   # read in the clock after the write
        assert got == v
    await b.write(A_SCR, 0x12345678)
    await b.write(A_P4, 1)
    await b.write(A_CTRL, 1)
    await b.idle(2)
    assert await b.read(A_SCR) == 0x12345678
    assert await b.read(A_ID) == ID


# req: REQ-02
@cocotb.test()
async def test_build_register(dut):
    b = await setup(dut, build=0x01234567)
    if b.has_build:
        for v in (0x01234567, 0, 0xFFFFFFFF, 0xCAFEF00D):
            b.build = v
            await b.idle(3)
            assert await b.read(A_BUILD) == v
    else:
        await b.read(A_BUILD)
    await b.write(A_BUILD, 0x55555555)
    await b.read(A_BUILD)


# req: REQ-04, REQ-07, REQ-08, REQ-23, REQ-14, REQ-18
@cocotb.test()
async def test_crc_directed(dut):
    b = await setup(dut)
    rng = rng_for()
    # check value 123456789 -> 0xCBF43926
    await b.send(b"123456789", rng)
    assert await b.read(A_CRC) == 0xCBF43926
    await b.check_msg(b"123456789")
    # byte order of PUSH4: bits 7:0 first
    for msg in (b"\x01\x02\x03\x04", b"\x80\x00\x00\x00", b"\x00\x00\x00\x80",
                b"\x00\xFF\x00\x00", b"\xFF\xFF\xFF\xFF", b"\x00\x00\x00\x00"):
        await b.send(msg, rng)
        await b.check_msg(msg)
    # PUSH_N bytes 1..3 with garbage in the upper bytes
    for n in (1, 2, 3):
        for _ in range(8):
            msg = bytes(rng.getrandbits(8) for _ in range(n))
            await b.send(msg, rng)
            await b.check_msg(msg)
    # mixed without INIT between: cumulative equals zlib of concatenation
    await b.write(A_CTRL, 1)
    await b.idle(1)
    acc = b""
    pushes = 0  # BUSY_CYCLES counts one per PUSH4 and per PUSH_N with TAIL_LEN > 0
    for _ in range(30):
        if rng.random() < 0.6:
            w = rng.getrandbits(32)
            acc += w.to_bytes(4, "little")
            await b.write(A_P4, w)
            pushes += 1
        else:
            n = rng.randrange(4)
            w = rng.getrandbits(32)
            acc += (w & ((1 << 8 * n) - 1)).to_bytes(n, "little")
            await b.write(A_TAIL, n)
            await b.write(A_PN, w)
            if n:
                pushes += 1
    await b.idle(1)
    await b.check_msg(acc, busy_exp=pushes)


# req: REQ-06, REQ-15, REQ-16, REQ-09
@cocotb.test()
async def test_lengths(dut):
    b = await setup(dut)
    rng = rng_for()
    for n in (0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65):
        msg = bytes(rng.getrandbits(8) for _ in range(n))
        await b.send(msg, rng, tail_zero_push=(n % 4 == 0))
        await b.check_msg(msg)
    # BUSY_CYCLES == N for N full words
    for n in (1, 2, 16, 100):
        msg = bytes(rng.getrandbits(8) for _ in range(4 * n))
        await b.send(msg, rng)
        assert await b.read(A_BUSY) == n
        assert await b.read(A_BC) == 4 * n
    # PUSH_N with TAIL_LEN 0 changes nothing
    await b.write(A_P4, 0x01020304)
    await b.write(A_TAIL, 0)
    await b.idle(2)
    c, bc, bu = await b.read(A_CRC), await b.read(A_BC), await b.read(A_BUSY)
    for w in (0, 0xFFFFFFFF, 0x12345678):
        await b.write(A_PN, w)
    await b.idle(2)
    assert (await b.read(A_CRC), await b.read(A_BC), await b.read(A_BUSY)) == (c, bc, bu)
    # TAIL_LEN 1..3: busy +1 and bytes +n per PUSH_N
    for n in (1, 2, 3):
        await b.write(A_TAIL, n)
        await b.write(A_PN, 0xFFFFFFFF)
        await b.idle(2)
        assert await b.read(A_BC) == bc + n
        assert await b.read(A_BUSY) == bu + 1
        bc += n
        bu += 1


# req: REQ-04
@cocotb.test()
async def test_random_messages(dut):
    b = await setup(dut)
    rng = rng_for()
    for i in range(1000):
        n = rng.choice([rng.randrange(0, 70), rng.randrange(0, 9)])
        msg = bytes(rng.getrandbits(8) for _ in range(n))
        await b.send(msg, rng, tail_zero_push=rng.random() < 0.2 and n % 4 == 0)
        await b.check_msg(msg)


# req: REQ-10, REQ-08, REQ-16
@cocotb.test()
async def test_tail_len(dut):
    b = await setup(dut)
    rng = rng_for()
    for v in (0, 1, 2, 3, 4, 5, 7, 0xFFFFFFFC, 0xFFFFFFFD, 0xFFFFFFFE, 0xFFFFFFFF,
              0x80000003, 0x00000104, rng.getrandbits(32), rng.getrandbits(32)):
        await b.write(A_TAIL, v)
        assert await b.read(A_TAIL) == v & 3
    # stored bits drive PUSH_N length
    await b.write(A_CTRL, 1)
    await b.idle(1)
    await b.write(A_TAIL, 0xFFFFFFFE)  # stores 2
    await b.write(A_PN, 0xAABBCCDD)
    await b.idle(2)
    assert await b.read(A_BC) == 2
    assert await b.read(A_CRC) == zlib.crc32(b"\xDD\xCC")


# req: REQ-11, REQ-12, REQ-13, REQ-28, REQ-29, REQ-36, REQ-05
@cocotb.test()
async def test_init(dut):
    b = await setup(dut)
    rng = rng_for()
    for k in range(10):
        for _ in range(rng.randrange(1, 8)):
            await b.write(A_P4, rng.getrandbits(32))
        await b.write(A_TAIL, 2)
        await b.write(A_PN, rng.getrandbits(32))
        await b.idle(1)
        await b.write(A_CTRL, 1)
        # CTRL bit 0 reads 0 in the clock after the write
        assert await b.read(A_CTRL) == 0
        assert await b.read(A_CRC) == 0
        assert await b.read(A_BC) == 0
        assert await b.read(A_BUSY) == 0
    # INIT via value with other bits; bit 0 clear does nothing
    await b.write(A_P4, 0xCAFEBABE)
    await b.write(A_CTRL, 0xFFFFFFFE)
    await b.idle(2)
    assert await b.read(A_BC) == 4
    assert await b.read(A_CRC) == zlib.crc32(b"\xBE\xBA\xFE\xCA")
    await b.write(A_CTRL, 0xFFFFFFFF)
    await b.idle(2)
    assert await b.read(A_BC) == 0
    assert await b.read(A_CTRL) == 0
    # push in the clock before INIT is dropped by INIT; INIT then a clean message
    for _ in range(5):
        await b.write(A_P4, rng.getrandbits(32))
        await b.write(A_CTRL, 1)
        await b.idle(2)
        assert await b.read(A_CRC) == 0
        assert await b.read(A_BC) == 0
        assert await b.read(A_BUSY) == 0
        await b.write(A_P4, 0x01020304)
        await b.idle(1)
        assert await b.read(A_CRC) == zlib.crc32(b"\x04\x03\x02\x01")
    # INIT with a PUSH_N (TAIL_LEN 3) dropped
    await b.write(A_TAIL, 3)
    await b.write(A_PN, 0x00ABCDEF)
    await b.write(A_CTRL, 1)
    await b.idle(2)
    assert await b.read(A_CRC) == 0
    assert await b.read(A_BUSY) == 0


# req: REQ-12, REQ-11
# Reading chosen here (assumed by model): the INIT write at clock t and a push
# write at clock t+1 are sequential; the push is kept. See GAP_REPORT.yaml.
@cocotb.test()
async def test_init_then_push_adjacent(dut):
    b = await setup(dut)
    await b.write(A_P4, 0x11111111)
    await b.write(A_CTRL, 1)
    await b.write(A_P4, 0x22222222)
    await b.idle(2)
    await b.read(A_CRC)
    await b.read(A_BC)
    await b.read(A_BUSY)


# req: REQ-18, REQ-37, REQ-19, REQ-31
@cocotb.test()
async def test_read_timing_hold(dut):
    b = await setup(dut)
    rng = rng_for()
    # push at clock t is visible to a CRC read at t+1
    for _ in range(10):
        msg_w = rng.getrandbits(32)
        await b.write(A_CTRL, 1)
        await b.idle(1)
        await b.cyc(we=1, addr=A_P4, wdata=msg_w)
        await b.cyc(re=1, addr=A_CRC)
        await b.idle(1)
        out = await b.cyc()
        assert int(dut.h_rdata.value) == zlib.crc32(msg_w.to_bytes(4, "little"))
        assert out["h_rdata"] == zlib.crc32(msg_w.to_bytes(4, "little"))
    # read at clock t, push at clock t+1: the read shows the state before the push,
    # and holds that value while later pushes/writes happen, until the next h_re
    await b.write(A_CTRL, 1)
    await b.idle(1)
    await b.write(A_P4, 0x01020304)
    await b.idle(1)
    old = zlib.crc32(b"\x04\x03\x02\x01")
    await b.cyc(re=1, addr=A_CRC)
    await b.cyc(we=1, addr=A_P4, wdata=0xFFFFFFFF)
    out = await b.cyc(we=1, addr=A_P4, wdata=0x12345678)
    for i in range(12):
        assert int(dut.h_rdata.value) == out["h_rdata"] == old, f"hold broken at {i}"
        out = await b.cyc(we=1, addr=rng.choice([A_P4, A_SCR, A_TAIL, A_PN]),
                          wdata=rng.getrandbits(32))
    for _ in range(5):
        out = await b.cyc()
        assert int(dut.h_rdata.value) == old
    # a new read replaces it
    assert await b.read(A_CRC) != old
    # holding of other register values through unrelated writes
    await b.write(A_SCR, 0xABCD1234)
    await b.cyc(re=1, addr=A_SCR)
    await b.idle(1)
    for _ in range(6):
        out = await b.cyc(we=1, addr=A_P4, wdata=rng.getrandbits(32))
        assert int(dut.h_rdata.value) == 0xABCD1234


# req: REQ-20, REQ-21, REQ-32, REQ-01
@cocotb.test()
async def test_unmapped_and_ro(dut):
    b = await setup(dut)
    rng = rng_for()
    await b.write(A_SCR, 0x5555AAAA)
    await b.write(A_TAIL, 2)
    await b.write(A_P4, 0x89ABCDEF)
    await b.idle(2)
    snap = {a: await b.read(a) for a in MAPPED}
    for a in UNMAPPED:
        assert await b.read(a) == 0
    # writes to unmapped
    for a in UNMAPPED:
        for v in (0xFFFFFFFF, 1, rng.getrandbits(32)):
            await b.write(a, v)
    await b.idle(2)
    for a in MAPPED:
        assert await b.read(a) == snap[a], f"unmapped write changed 0x{a:03x}"
    # writes to RO
    for a in (A_ID, A_BUILD, A_CRC, A_BC, A_BUSY):
        for v in (0, 0xFFFFFFFF, rng.getrandbits(32)):
            await b.write(a, v)
    await b.idle(2)
    for a in MAPPED:
        assert await b.read(a) == snap[a], f"RO write changed 0x{a:03x}"
    assert await b.read(A_ID) == ID
    # write-only registers read 0
    assert await b.read(A_P4) == 0
    assert await b.read(A_PN) == 0
    await b.dump()


# req: REQ-17, REQ-34, REQ-30, REQ-35, REQ-06, REQ-15, REQ-14, REQ-23
@cocotb.test()
async def test_counters_long_burst(dut):
    b = await setup(dut)
    rng = rng_for()
    await b.write(A_CTRL, 1)
    await b.idle(1)
    n = 3000
    msg = b""
    for i in range(n):
        w = rng.getrandbits(32)
        msg += w.to_bytes(4, "little")
        await b.cyc(we=1, addr=A_P4, wdata=w)   # every clock, no gap
    await b.idle(1)
    await b.check_msg(msg)
    assert await b.read(A_BC) == 4 * n
    assert await b.read(A_BUSY) == n


# req: REQ-04, REQ-06, REQ-14, REQ-18, REQ-19, REQ-20, REQ-21, REQ-32, REQ-31, REQ-10
@cocotb.test()
async def test_random_traffic(dut):
    b = await setup(dut)
    rng = rng_for()
    regs_w = [A_SCR, A_CTRL, A_P4, A_PN, A_TAIL, A_ID, A_BUILD, A_CRC, A_BC, A_BUSY] + UNMAPPED
    for step in range(3000):
        r = rng.random()
        if r < 0.45:
            # burst of pushes in consecutive clocks
            for _ in range(rng.randrange(1, 9)):
                if rng.random() < 0.6:
                    await b.cyc(we=1, addr=A_P4, wdata=rng.getrandbits(32))
                elif rng.random() < 0.5:
                    await b.cyc(we=1, addr=A_TAIL, wdata=rng.getrandbits(32))
                else:
                    await b.cyc(we=1, addr=A_PN, wdata=rng.getrandbits(32))
            await b.idle(1)
        elif r < 0.55:
            a = rng.choice(regs_w)
            v = rng.choice([0, 1, 0xFFFFFFFF, rng.getrandbits(32)])
            await b.write(a, v)
            if a == A_CTRL and v & 1:
                await b.idle(1)
        elif r < 0.60:
            await b.write(A_CTRL, 1)
            await b.idle(1)
        else:
            a = rng.choice(MAPPED + UNMAPPED)
            if rng.random() < 0.4:
                a = rng.choice([A_CRC, A_BC, A_BUSY])
            await b.read(a)
    for a in MAPPED + UNMAPPED:
        await b.read(a)
