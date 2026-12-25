"""cocotb bench for p3_crc_engine_core, checked against model.py and zlib."""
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
ID, BUILD, SCRATCH, CTRL, PUSH4, PUSHN, TAIL, CRC, BCNT, BUSY = (
    0x000, 0x004, 0x008, 0x010, 0x014, 0x018, 0x01C, 0x020, 0x024, 0x028)
UNMAPPED = [0x00C, 0x02C, 0x030, 0x034, 0x040, 0x100, 0x7FC, 0x800, 0xFFC, 0x00C + 0x400]

_B = {}


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.started = False

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 10, "ns").start())
        if not self.started:
            self.started = True
            d.rst.value = 1
            d.h_we.value = 0
            d.h_re.value = 0
            d.h_addr.value = 0
            d.h_wdata.value = 0
            for _ in range(4):
                await RisingEdge(d.clk)
                await Timer(1, "ns")
                self.m.step({"rst": 1})
            d.rst.value = 0
            await RisingEdge(d.clk)
            await Timer(1, "ns")
            self.m.step({"rst": 0})
        else:
            await Timer(1, "ns")

    async def cyc(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        await RisingEdge(d.clk)
        await Timer(1, "ns")
        self.m.step({"rst": 0, "h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata})
        assert int(d.led.value) == 0, "led must be driven 0"

    async def idle(self, n=1):
        for _ in range(n):
            await self.cyc()

    async def write(self, addr, val, gap=0):
        await self.cyc(we=1, addr=addr, wdata=val & M32)
        await self.idle(gap)

    async def read(self, addr, pre=1, expect=None):
        """Issue h_re, wait 2 more clocks, return value (checked against the model)."""
        await self.idle(pre)
        await self.cyc(re=1, addr=addr)
        await self.idle(2)
        got = int(self.dut.h_rdata.value)
        exp = self.m.rdata
        assert got == exp, f"read {addr:#x}: rtl {got:#x} model {exp:#x}"
        if expect is not None:
            assert got == expect, f"read {addr:#x}: rtl {got:#x} expected {expect:#x}"
        return got

    async def init(self):
        await self.write(CTRL, 1)

    async def push_msg(self, rng, msg, pure):
        """Push bytes using PUSH4/PUSH_N chunks; return number of busy cycles expected."""
        i = 0
        chunks = 0
        while i < len(msg):
            rem = len(msg) - i
            if rem >= 4 and (pure or rng.random() < 0.7):
                w = int.from_bytes(msg[i:i + 4], "little")
                await self.write(PUSH4, w, gap=rng.choice([0, 0, 0, 1]))
                i += 4
            else:
                n = rng.randint(1, min(3, rem))
                if pure:
                    n = rem  # pure messages have len%4==0 so never reached
                tv = n | (rng.getrandbits(30) << 2 if rng.random() < 0.3 else 0)
                await self.write(TAIL, tv)
                w = int.from_bytes(msg[i:i + n], "little") | (rng.getrandbits(32 - 8 * n) << (8 * n))
                await self.write(PUSHN, w & M32, gap=rng.choice([0, 1]))
                i += n
            chunks += 1
        return chunks


def bench(dut):
    b = _B.get(id(dut))
    if b is None:
        b = _B[id(dut)] = Bench(dut)
    return b


def rng_():
    return random.Random(cocotb.RANDOM_SEED)


# req: REQ-22, REQ-25, REQ-15, REQ-16, REQ-13, REQ-19, REQ-03
@cocotb.test()
async def test_reset_values(dut):
    b = bench(dut)
    await b.start()
    await b.read(ID, expect=0x20930001)
    await b.read(BUILD, expect=0)
    await b.read(SCRATCH, expect=0)
    for a in (CTRL, PUSH4, PUSHN, TAIL, BCNT, BUSY):
        await b.read(a, expect=0)
    await b.read(CRC, expect=0)  # empty message after reset-state init reads 0
    await b.idle(2)


# req: REQ-21, REQ-24, REQ-25, REQ-12, REQ-34, REQ-08
@cocotb.test()
async def test_scratch_tail_ctrl(dut):
    b = bench(dut)
    await b.start()
    rng = rng_()
    pats = [0, M32, 0x55555555, 0xAAAAAAAA, 0x80000000, 1, 0x12345678] + [rng.getrandbits(32) for _ in range(20)]
    for p in pats:
        await b.write(SCRATCH, p)
        await b.read(SCRATCH, pre=0, expect=p)  # takes effect 1 clock after h_we
        await b.read(ID, expect=0x20930001)  # scratch write does not disturb ID
    for v in [0, 1, 2, 3, 4, 5, 7, 0x10, 0xFFFFFFFF, 0xFFFFFFFE, 0x80000003, 0x12345676]:
        await b.write(TAIL, v)
        await b.read(TAIL, pre=0, expect=v & 3)
    # a write directly after a write to a different register, read next clock
    await b.write(TAIL, 2)
    await b.write(SCRATCH, 0xCAFEBABE)
    await b.read(TAIL, pre=0, expect=2)
    await b.read(SCRATCH, expect=0xCAFEBABE)
    # CTRL reads 0 on the clock after the INIT write (and always)
    for v in (1, 0xFFFFFFFF, 3, 0, 2):
        await b.write(CTRL, v)
        await b.read(CTRL, pre=0, expect=0)
    await b.write(SCRATCH, 0)
    await b.write(TAIL, 0)
    await b.idle(2)


# req: REQ-03, REQ-37, REQ-38, REQ-39, REQ-08
@cocotb.test()
async def test_init_clears_state(dut):
    b = bench(dut)
    await b.start()
    rng = rng_()
    await b.init()
    await b.read(CRC, expect=0)
    await b.read(BCNT, expect=0)
    await b.read(BUSY, expect=0)
    for _ in range(5):
        await b.write(PUSH4, rng.getrandbits(32))
    await b.write(TAIL, 3)
    await b.write(PUSHN, rng.getrandbits(32))
    assert await b.read(BCNT) == 23
    assert await b.read(BUSY) == 6
    assert await b.read(CRC) != 0
    # CTRL write with bit 0 clear does nothing
    for v in (0, 2, 0xFFFFFFFE):
        await b.write(CTRL, v)
    assert await b.read(BCNT) == 23
    assert await b.read(BUSY) == 6
    # INIT with other bits set
    await b.write(CTRL, 0xFFFFFFFF)
    await b.read(CRC, expect=0)
    await b.read(BCNT, expect=0)
    await b.read(BUSY, expect=0)
    # CRC state is 0xFFFFFFFF after INIT: pushing b"123456789" gives the check value
    for w in (b"1234", b"5678"):
        await b.write(PUSH4, int.from_bytes(w, "little"))
    await b.write(TAIL, 1)
    await b.write(PUSHN, int.from_bytes(b"9", "little"))
    await b.read(CRC, expect=0xCBF43926)
    # INIT back-to-back with a push in the next clock
    await b.write(CTRL, 1)
    await b.write(PUSH4, 0x04030201)
    await b.read(CRC, expect=zlib.crc32(bytes([1, 2, 3, 4])))
    await b.read(BCNT, expect=4)
    await b.read(BUSY, expect=1)
    await b.init()
    await b.idle(2)


# req: REQ-09, REQ-01
@cocotb.test()
async def test_push4_byte_order(dut):
    b = bench(dut)
    await b.start()
    await b.init()
    await b.write(PUSH4, 0x04030201)
    await b.read(CRC, expect=zlib.crc32(bytes([1, 2, 3, 4])))
    await b.init()
    await b.write(PUSH4, 0x000000FF)
    await b.read(CRC, expect=zlib.crc32(bytes([0xFF, 0, 0, 0])))
    await b.init()
    await b.write(PUSH4, 0xFF000000)
    await b.read(CRC, expect=zlib.crc32(bytes([0, 0, 0, 0xFF])))
    await b.init()
    await b.write(PUSH4, 0xDEADBEEF)
    await b.write(PUSH4, 0x01234567)
    await b.read(CRC, expect=zlib.crc32(bytes.fromhex("efbeadde67452301")))
    await b.init()
    await b.idle(2)


# req: REQ-10, REQ-11, REQ-33, REQ-02
@cocotb.test()
async def test_push_n_tail(dut):
    b = bench(dut)
    await b.start()
    rng = rng_()
    for n in (0, 1, 2, 3, 0, 3, 2, 1):
        await b.init()
        pre = bytes(rng.getrandbits(8) for _ in range(4))
        await b.write(PUSH4, int.from_bytes(pre, "little"))
        await b.write(TAIL, n)
        w = rng.getrandbits(32)
        await b.write(PUSHN, w)
        body = pre + w.to_bytes(4, "little")[:n]
        await b.read(CRC, expect=zlib.crc32(body))
        await b.read(BCNT, expect=4 + n)
        await b.read(BUSY, expect=1 + (1 if n else 0))
    # N=0 changes nothing, repeated, from a nonzero state
    await b.init()
    await b.write(PUSH4, 0x11223344)
    await b.write(TAIL, 0)
    for _ in range(4):
        await b.write(PUSHN, rng.getrandbits(32))
    await b.write(TAIL, 4)  # reduces to 0
    await b.write(PUSHN, 0xFFFFFFFF)
    await b.read(CRC, expect=zlib.crc32(bytes.fromhex("44332211")))
    await b.read(BCNT, expect=4)
    await b.read(BUSY, expect=1)
    # each PUSH_N with N in 1..3 adds exactly 1 busy cycle
    await b.init()
    for k in range(1, 10):
        await b.write(TAIL, (k % 3) + 1)
        await b.write(PUSHN, rng.getrandbits(32))
        await b.read(BUSY, expect=k)
    await b.init()
    await b.idle(2)


# req: REQ-01, REQ-02, REQ-04, REQ-13, REQ-33, REQ-15, REQ-16
@cocotb.test()
async def test_random_messages(dut):
    b = bench(dut)
    await b.start()
    rng = rng_()
    lengths = [0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65, 200, 255, 256, 301, 400]
    lengths += [rng.randint(0, 70) for _ in range(1000 - len(lengths))]
    for idx, ln in enumerate(lengths):
        pure = (ln % 4 == 0) and rng.random() < 0.5
        msg = bytes(rng.getrandbits(8) for _ in range(ln))
        await b.init()
        chunks = await b.push_msg(rng, msg, pure)
        c = await b.read(CRC, expect=zlib.crc32(msg))
        n = await b.read(BCNT, expect=ln)
        bz = await b.read(BUSY, expect=chunks)
        if pure:
            assert bz == ln // 4, "N full words give BUSY_CYCLES N"
        if ln == 0:
            assert c == 0
    await b.init()
    await b.idle(2)


# req: REQ-05, REQ-04, REQ-02, REQ-35, REQ-36, REQ-40, REQ-41
# note: a true 2^32 wrap needs 2^30 pushes, out of simulation reach; this test pushes 66000
# words back-to-back so BUSY_CYCLES passes 16 bits and BYTE_COUNT passes 18 bits, and
# the wrap itself is compared against the model's masking only by the model arithmetic.
@cocotb.test()
async def test_back_to_back_push4_counters(dut):
    b = bench(dut)
    await b.start()
    rng = rng_()
    await b.init()
    data = bytearray()
    nwords = 66000
    for i in range(nwords):
        w = rng.getrandbits(32)
        data += w.to_bytes(4, "little")
        await b.cyc(we=1, addr=PUSH4, wdata=w)  # one PUSH4 every clock
    await b.cyc()
    await b.read(CRC, expect=zlib.crc32(bytes(data)))
    await b.read(BCNT, expect=4 * nwords)
    await b.read(BUSY, expect=nwords)
    await b.init()
    await b.read(BCNT, expect=0)
    await b.read(BUSY, expect=0)
    await b.idle(2)


# req: REQ-19, REQ-20, REQ-13
@cocotb.test()
async def test_unmapped_and_wo(dut):
    b = bench(dut)
    await b.start()
    rng = rng_()
    await b.init()
    await b.write(PUSH4, 0x01020304)
    await b.write(SCRATCH, 0xA5A5A5A5)
    await b.write(TAIL, 3)
    base = {}
    for a in (ID, BUILD, SCRATCH, CTRL, PUSH4, PUSHN, TAIL, CRC, BCNT, BUSY):
        base[a] = await b.read(a)
    for a in UNMAPPED:
        assert await b.read(a) == 0, f"unmapped {a:#x} reads 0"
        await b.write(a, rng.getrandbits(32) | 1)
        await b.write(a, M32)
    for a in (ID, BUILD, SCRATCH, CTRL, PUSH4, PUSHN, TAIL, CRC, BCNT, BUSY):
        assert await b.read(a) == base[a], f"register {a:#x} changed by unmapped write"
    # write-only registers read 0 even right after a write
    await b.write(PUSH4, 0xFFFFFFFF)
    await b.read(PUSH4, expect=0)
    await b.write(PUSHN, 0xFFFFFFFF)
    await b.read(PUSHN, expect=0)
    # writes to read-only registers are ignored
    for a in (ID, BUILD, CRC, BCNT, BUSY):
        before = await b.read(a)
        await b.write(a, rng.getrandbits(32))
        assert await b.read(a) == before
    await b.init()
    await b.write(SCRATCH, 0)
    await b.write(TAIL, 0)
    await b.idle(2)


# req: REQ-17, REQ-18, REQ-15
@cocotb.test()
async def test_read_latency_and_hold(dut):
    b = bench(dut)
    await b.start()
    rng = rng_()
    await b.write(SCRATCH, 0x13579BDF)
    await b.write(TAIL, 2)
    await b.idle(2)
    await b.cyc(re=1, addr=SCRATCH)
    await b.idle(2)  # shown within 2 clocks of h_re
    assert int(dut.h_rdata.value) == 0x13579BDF
    # holds while the address, write data and writes change but h_re does not pulse
    for i in range(30):
        a = rng.choice([SCRATCH, TAIL, PUSH4, CTRL, 0x100, ID, CRC])
        if a in (PUSH4,):
            await b.cyc(we=1, addr=a, wdata=rng.getrandbits(32))
        elif a in (SCRATCH, TAIL):
            await b.cyc(we=1, addr=a, wdata=rng.getrandbits(32))
        else:
            await b.cyc(addr=a, wdata=rng.getrandbits(32))
        if a == SCRATCH:
            break
        assert int(dut.h_rdata.value) == 0x13579BDF, "h_rdata holds until next h_re"
    await b.idle(5)
    got = int(dut.h_rdata.value)
    assert got == 0x13579BDF
    # next h_re gives the new value
    await b.read(SCRATCH)
    await b.read(CRC)
    await b.read(0x100, expect=0)
    await b.write(SCRATCH, 0)
    await b.write(TAIL, 0)
    await b.init()
    await b.idle(2)


# req: REQ-01, REQ-02, REQ-13, REQ-17, REQ-18, REQ-19, REQ-20, REQ-21, REQ-11, REQ-33, REQ-34
@cocotb.test()
async def test_random_bus_traffic(dut):
    b = bench(dut)
    await b.start()
    rng = rng_()
    mapped = [ID, BUILD, SCRATCH, CTRL, PUSH4, PUSHN, TAIL, CRC, BCNT, BUSY]
    pool = mapped + UNMAPPED + [rng.randrange(0, 4096, 4) for _ in range(10)]

    def val():
        k = rng.random()
        if k < 0.15:
            return 0
        if k < 0.3:
            return M32
        if k < 0.4:
            return 1
        return rng.getrandbits(32)

    for _ in range(3000):
        r = rng.random()
        if r < 0.55:
            a = rng.choice([PUSH4, PUSHN, PUSHN, TAIL, SCRATCH, CTRL, rng.choice(pool)])
            v = val()
            if a == CTRL and rng.random() < 0.9:
                v &= ~1  # keep INIT rare so counters grow
            await b.write(a, v, gap=rng.choice([0, 0, 1, 2]))
        else:
            await b.read(rng.choice(mapped + pool), pre=rng.choice([1, 1, 2]))
    await b.init()
    await b.write(SCRATCH, 0)
    await b.write(TAIL, 0)
    await b.idle(2)


# req: REQ-26
@cocotb.test()
async def test_led_off(dut):
    b = bench(dut)
    await b.start()
    for _ in range(20):
        await b.idle(1)  # cyc() asserts led == 0 every clock
    assert int(dut.led.value) == 0
