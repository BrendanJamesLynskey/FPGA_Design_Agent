"""cocotb bench for the p3_crc_engine register core, checked against model.py and zlib.

Clocking: inputs are driven 1 ns after a rising edge and sampled by the DUT at the next
edge; Bench.tick() steps the model once per edge with the same inputs.
Read convention: h_re at one tick, h_rdata compared after one more tick (2 clocks).
Only word-aligned byte addresses are used (unaligned addresses are not specified).
"""
import random
import re
import sys
import zlib
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402
from model import Model  # noqa: E402

DESIGN_DIR = Path(__file__).resolve().parents[1]
M32 = 0xFFFFFFFF
ID, BUILD, SCRATCH, CTRL, PUSH4, PUSHN, TAIL, CRC, BCNT, BUSY = (
    0x00, 0x04, 0x08, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28)
UNMAPPED = [0x00C, 0x02C, 0x030, 0x034, 0x038, 0x03C, 0x040, 0x080, 0x100, 0x400, 0x800, 0xFFC]
BUILD_NAMES = ["usr_access", "usr_access_data", "build", "build_id", "build_word",
               "usr_access_word", "usr_access_i", "build_i"]


def getseed():
    return getattr(cocotb, "RANDOM_SEED", 1)


class Bench:
    def __init__(self, dut, seed=None):
        self.dut = dut
        self.m = Model()
        self.rng = random.Random(getseed() if seed is None else seed)
        self.build_sig = None
        for n in BUILD_NAMES:
            s = getattr(dut, n, None)
            if s is not None:
                self.build_sig = s
                break
        self.build_val = 0x5A3C1234
        self.pending_build = None
        self.nticks = 0

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, 10, "ns").start())
        for s in (d.h_we, d.h_re, d.h_addr, d.h_wdata):
            s.value = 0
        await self.reset()

    async def reset(self, n=4):
        d = self.dut
        d.rst.value = 1
        for s in (d.h_we, d.h_re, d.h_addr, d.h_wdata):
            s.value = 0
        if self.build_sig is not None:
            self.build_sig.value = self.build_val
        for _ in range(n):
            await RisingEdge(d.clk)
            await Timer(1, "ns")
        self.m.reset()
        self.pending_build = self.build_val if self.build_sig is not None else None
        d.rst.value = 0
        await self.tick()
        await self.tick()

    def set_build(self, v):
        self.build_val = v & M32
        if self.build_sig is not None:
            self.build_sig.value = self.build_val
            self.pending_build = self.build_val

    async def tick(self, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        inp = {"h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata}
        if self.pending_build is not None:
            inp["usr_access"] = self.pending_build
            self.pending_build = None
        await RisingEdge(d.clk)
        out = self.m.step(inp)
        await Timer(1, "ns")
        self.nticks += 1
        return out

    def rd(self):
        return int(self.dut.h_rdata.value)

    async def write(self, addr, val):
        await self.tick(we=1, addr=addr, wdata=val & M32)

    async def read(self, addr, expect=None):
        """h_re at one tick; h_rdata checked after 1 more tick (2 clocks)."""
        await self.tick(re=1, addr=addr)
        await self.tick()
        got = self.rd()
        exp = self.m.rdata
        assert got == exp, f"read 0x{addr:03x}: rtl 0x{got:08x} model 0x{exp:08x}"
        if expect is not None:
            assert got == (expect & M32), f"read 0x{addr:03x}: rtl 0x{got:08x} expected 0x{expect & M32:08x}"
        return got

    async def idle(self, n=1):
        for _ in range(n):
            await self.tick()

    async def init(self):
        await self.write(CTRL, 1)

    async def push_word(self, w):
        await self.write(PUSH4, w)

    async def push_message(self, data, garbage=True):
        """INIT, then PUSH4 words back-to-back, then TAIL_LEN + PUSH_N for the tail."""
        await self.init()
        full = len(data) // 4
        for i in range(full):
            await self.push_word(int.from_bytes(data[4 * i:4 * i + 4], "little"))
        rem = len(data) % 4
        tail = data[4 * full:]
        if rem:
            g = self.rng.getrandbits(30) << 2 if garbage else 0
            await self.write(TAIL, rem | g)
            ug = (self.rng.getrandbits(32) << (8 * rem)) & M32 if garbage else 0
            await self.write(PUSHN, int.from_bytes(tail, "little") | ug)
        return full, rem

    async def check_message(self, data):
        full, rem = await self.push_message(data)
        crc = await self.read(CRC)
        cnt = await self.read(BCNT)
        busy = await self.read(BUSY)
        assert crc == zlib.crc32(bytes(data)), f"len {len(data)}: crc 0x{crc:08x} != zlib 0x{zlib.crc32(bytes(data)):08x}"
        assert cnt == len(data), f"len {len(data)}: BYTE_COUNT {cnt}"
        assert busy == full + (1 if rem else 0), f"len {len(data)}: BUSY_CYCLES {busy}"

    async def read_all(self):
        addrs = [ID, SCRATCH, CTRL, PUSH4, PUSHN, TAIL, CRC, BCNT, BUSY] + UNMAPPED
        if self.build_sig is not None:
            addrs.append(BUILD)
        for a in addrs:
            await self.read(a)


def rnd_bytes(rng, n):
    return bytes(rng.getrandbits(8) for _ in range(n))


def rnd32(rng):
    c = rng.choice(["zero", "one", "max", "rand", "rand"])
    return {"zero": 0, "one": 1, "max": M32}.get(c) if c != "rand" else rng.getrandbits(32)


# req: REQ-13, REQ-14, REQ-15, REQ-02, REQ-24
@cocotb.test()
async def test_smoke_reset_values(dut):
    b = Bench(dut)
    await b.start()
    assert await b.read(ID) == 0x20930001
    assert await b.read(SCRATCH) == 0
    assert await b.read(CRC) == 0
    assert await b.read(BCNT) == 0
    assert await b.read(BUSY) == 0
    assert await b.read(TAIL) == 0
    assert await b.read(CTRL) == 0
    sfp = getattr(dut, "sfp_tx_disable", None)
    if sfp is not None:
        assert int(sfp.value) == 1


# req: REQ-13, REQ-14, REQ-15, REQ-21
@cocotb.test()
async def test_id_scratch(dut):
    b = Bench(dut)
    await b.start()
    for v in [0, 1, M32, 0xA5A5A5A5, 0x5A5A5A5A, 0x80000000, 0x12345678] + [b.rng.getrandbits(32) for _ in range(20)]:
        await b.write(SCRATCH, v)
        assert await b.read(SCRATCH) == v
        assert await b.read(ID) == 0x20930001
    # scratch back-to-back with another register write
    await b.write(SCRATCH, 0xDEADBEEF)
    await b.write(TAIL, 2)
    assert await b.read(SCRATCH) == 0xDEADBEEF
    assert await b.read(TAIL) == 2


# req: REQ-15, REQ-02
@cocotb.test()
async def test_reset_midrun(dut):
    b = Bench(dut)
    await b.start()
    await b.write(SCRATCH, 0xCAFEF00D)
    await b.write(TAIL, 3)
    for w in (1, 2, 3):
        await b.push_word(w)
    await b.write(PUSHN, 0x112233)
    assert await b.read(BCNT) == 15
    await b.reset()
    assert await b.read(SCRATCH) == 0
    assert await b.read(TAIL) == 0
    assert await b.read(CRC) == 0
    assert await b.read(BCNT) == 0
    assert await b.read(BUSY) == 0
    await b.read_all()
    await b.check_message(b"123456789")


# req: REQ-16
@cocotb.test()
async def test_build_word(dut):
    b = Bench(dut)
    await b.start()
    if b.build_sig is None:
        dut._log.warning("core has no recognised build-word input; BUILD checked on hardware only")
        return
    for v in (0, M32, 0x20261130, 0xA5A5A5A5):
        b.set_build(v)
        await b.idle(2)
        assert await b.read(BUILD) == v
    await b.write(BUILD, 0x1)  # RO
    assert await b.read(BUILD) == 0xA5A5A5A5


# req: REQ-01, REQ-02, REQ-03, REQ-04, REQ-09
@cocotb.test()
async def test_crc_directed(dut):
    b = Bench(dut)
    await b.start()
    # INIT with nothing pushed: CRC reads 0 (REQ-02)
    await b.init()
    assert await b.read(CRC) == 0
    assert await b.read(BCNT) == 0
    assert await b.read(BUSY) == 0
    await b.check_message(b"123456789")
    assert await b.read(CRC) == 0xCBF43926
    await b.check_message(b"")
    for n in range(0, 24):
        await b.check_message(rnd_bytes(b.rng, n))
    await b.check_message(b"\x00" * 16)
    await b.check_message(b"\xff" * 17)
    # back-to-back PUSH4: N consecutive clocks, BUSY_CYCLES == N (REQ-04, REQ-09)
    for n in (1, 2, 3, 50, 200):
        data = rnd_bytes(b.rng, 4 * n)
        await b.init()
        for i in range(n):
            await b.push_word(int.from_bytes(data[4 * i:4 * i + 4], "little"))
        assert await b.read(CRC) == zlib.crc32(data)
        assert await b.read(BCNT) == 4 * n
        assert await b.read(BUSY) == n
    # data after more pushes without INIT keeps accumulating
    d1, d2 = rnd_bytes(b.rng, 8), rnd_bytes(b.rng, 12)
    await b.init()
    for d in (d1, d2):
        for i in range(len(d) // 4):
            await b.push_word(int.from_bytes(d[4 * i:4 * i + 4], "little"))
    assert await b.read(CRC) == zlib.crc32(d1 + d2)
    assert await b.read(BCNT) == 20
    assert await b.read(BUSY) == 5


# req: REQ-10, REQ-11, REQ-18
@cocotb.test()
async def test_push_visibility(dut):
    b = Bench(dut)
    await b.start()
    rng = b.rng
    for _ in range(10):
        w = rng.getrandbits(32)
        await b.init()
        await b.push_word(w)                     # push at clock t
        await b.tick(re=1, addr=CRC)             # CRC read at t+1 sees it (REQ-10)
        await b.tick()
        assert b.rd() == zlib.crc32(w.to_bytes(4, "little")) == b.m.rdata
        # read at clock t, push at t+1: the read keeps the earlier value (REQ-11 / REQ-18)
        before = b.rd()
        w2 = rng.getrandbits(32)
        await b.tick(re=1, addr=CRC)
        await b.push_word(w2)
        for _ in range(4):
            assert b.rd() == before == b.m.rdata, "h_rdata changed without a new h_re"
            await b.tick()
        assert await b.read(CRC) == zlib.crc32((w).to_bytes(4, "little") + w2.to_bytes(4, "little"))
    # counters visible at t+1 as well
    await b.init()
    await b.push_word(0x01020304)
    await b.tick(re=1, addr=BCNT)
    await b.tick()
    assert b.rd() == 4 == b.m.rdata
    await b.push_word(5)
    await b.tick(re=1, addr=BUSY)
    await b.tick()
    assert b.rd() == 2 == b.m.rdata
    # h_we and h_re in the same clock: the read sees the old value (write lands next clock)
    await b.write(SCRATCH, 0x11111111)
    await b.idle(2)
    await b.tick(we=1, re=1, addr=SCRATCH, wdata=0x22222222)
    await b.tick()
    assert b.rd() == 0x11111111 == b.m.rdata
    assert await b.read(SCRATCH) == 0x22222222
    # PUSH4 address written and read in one clock: push is taken, read value is 0 (WO)
    await b.init()
    await b.tick(we=1, re=1, addr=PUSH4, wdata=0xFFFFFFFF)
    await b.tick()
    assert b.rd() == 0 == b.m.rdata
    assert await b.read(CRC) == zlib.crc32(b"\xff" * 4)


# req: REQ-17, REQ-18
@cocotb.test()
async def test_read_latency_hold(dut):
    b = Bench(dut)
    await b.start()
    rng = b.rng
    await b.write(SCRATCH, 0xCAFE1234)
    await b.init()
    for i in range(5):
        await b.push_word(rng.getrandbits(32))
    for a in (SCRATCH, ID, CRC, BCNT, BUSY, TAIL, 0x0FC, CTRL, PUSH4):
        await b.tick(re=1, addr=a)
        await b.tick()                           # within 2 clocks of h_re
        exp = b.m.rdata
        assert b.rd() == exp, f"addr 0x{a:03x}: not valid within 2 clocks"
        # hold across idle, writes, pushes with no h_re
        for k in range(6):
            if k % 3 == 1:
                await b.push_word(rng.getrandbits(32))
            elif k % 3 == 2:
                await b.write(SCRATCH, rng.getrandbits(32))
            else:
                await b.tick(we=0, re=0, addr=rng.choice([SCRATCH, CRC]), wdata=rng.getrandbits(32))
            assert b.rd() == exp, "h_rdata not held"
        await b.idle(3)
        assert b.rd() == exp
        # restore SCRATCH for the next iteration
        await b.write(SCRATCH, 0xCAFE1234)
        await b.idle(2)


# req: REQ-12, REQ-05, REQ-06, REQ-07
@cocotb.test()
async def test_tail_len(dut):
    b = Bench(dut)
    await b.start()
    rng = b.rng
    for v, e in [(0, 0), (1, 1), (2, 2), (3, 3), (4, 0), (5, 1), (7, 3), (0xFFFFFFFC, 0),
                 (0xFFFFFFFF, 3), (0x80000002, 2), (0x100, 0)]:
        await b.write(TAIL, v)
        assert await b.read(TAIL) == e
    # PUSH_N with TAIL_LEN 0 changes nothing, whatever the data
    await b.check_message(rnd_bytes(rng, 11))
    c0, n0, y0 = await b.read(CRC), await b.read(BCNT), await b.read(BUSY)
    await b.write(TAIL, 0)
    for v in (0, M32, rng.getrandbits(32)):
        await b.write(PUSHN, v)
    await b.write(TAIL, 4)       # stores 0
    await b.write(PUSHN, M32)
    await b.write(PUSHN, 0x12345678)  # back-to-back N=0
    assert await b.read(CRC) == c0
    assert await b.read(BCNT) == n0
    assert await b.read(BUSY) == y0
    # PUSH_N with 1..3 bytes, upper bytes ignored
    for n in (1, 2, 3):
        data = rnd_bytes(rng, n)
        await b.init()
        await b.write(TAIL, n)
        await b.write(PUSHN, int.from_bytes(data, "little") | (0xA5A5A5A5 << (8 * n) & M32))
        assert await b.read(CRC) == zlib.crc32(data)
        assert await b.read(BCNT) == n
        assert await b.read(BUSY) == 1
        # repeated back-to-back PUSH_N
        await b.write(PUSHN, 0xFFFFFFFF)
        await b.write(PUSHN, 0x01010101)
        exp = zlib.crc32(data + b"\xff" * n + b"\x01" * n)
        assert await b.read(CRC) == exp
        assert await b.read(BCNT) == 3 * n
        assert await b.read(BUSY) == 3
    # a PUSH_N with N=0 between pushes does not disturb the stream
    data = rnd_bytes(rng, 8)
    await b.init()
    await b.write(TAIL, 0)
    await b.push_word(int.from_bytes(data[:4], "little"))
    await b.write(PUSHN, M32)
    await b.push_word(int.from_bytes(data[4:], "little"))
    assert await b.read(CRC) == zlib.crc32(data)
    assert await b.read(BUSY) == 2


# req: REQ-08, REQ-02, REQ-03, REQ-04
# Reading: h_we/h_addr is one bus, so a push and INIT can never be in the same h_we clock; the
# collision is the push and INIT in consecutive clocks (pipeline). The model is asserted: the
# later write wins (push then INIT -> cleared; INIT then push -> push survives).
@cocotb.test()
async def test_init_vs_push(dut):
    b = Bench(dut)
    await b.start()
    rng = b.rng
    for _ in range(6):
        await b.check_message(rnd_bytes(rng, 9))
        await b.write(TAIL, 2)
        # push immediately followed by INIT: state is initial
        await b.push_word(rng.getrandbits(32))
        await b.init()
        assert await b.read(CRC) == 0
        assert await b.read(BCNT) == 0
        assert await b.read(BUSY) == 0
        # several pushes then INIT back-to-back
        for _ in range(3):
            await b.push_word(rng.getrandbits(32))
        await b.write(PUSHN, rng.getrandbits(32))
        await b.init()
        assert await b.read(CRC) == 0
        assert await b.read(BCNT) == 0
        assert await b.read(BUSY) == 0
        # INIT then push immediately: the push counts
        w = rng.getrandbits(32)
        await b.push_word(rng.getrandbits(32))
        await b.init()
        await b.push_word(w)
        assert await b.read(CRC) == zlib.crc32(w.to_bytes(4, "little"))
        assert await b.read(BCNT) == 4
        assert await b.read(BUSY) == 1
        # INIT then PUSH_N immediately, then INIT, push and read each side
        await b.init()
        await b.write(PUSHN, 0xFFFFFFFF)
        assert await b.read(CRC) == zlib.crc32(b"\xff\xff")
        assert await b.read(BCNT) == 2
    # CTRL: reserved bits alone do not INIT; INIT self-clears; CTRL reads 0
    await b.check_message(b"abc")
    await b.write(CTRL, 0xFFFFFFFE)
    assert await b.read(CTRL) == 0
    assert await b.read(CRC) == zlib.crc32(b"abc")
    assert await b.read(BCNT) == 3
    await b.write(CTRL, 0xFFFFFFFF)
    assert await b.read(CTRL) == 0
    assert await b.read(CRC) == 0
    assert await b.read(BCNT) == 0
    await b.push_word(0x64636261)
    assert await b.read(CRC) == zlib.crc32(b"abcd")
    assert await b.read(CTRL) == 0


# req: REQ-19, REQ-20, REQ-21
@cocotb.test()
async def test_unmapped_and_readonly(dut):
    b = Bench(dut)
    await b.start()
    rng = b.rng
    await b.write(SCRATCH, 0x13579BDF)
    await b.write(TAIL, 3)
    await b.check_message(rnd_bytes(rng, 14))
    await b.write(TAIL, 3)
    await b.read_all()
    snap = {a: await b.read(a) for a in (ID, SCRATCH, TAIL, CRC, BCNT, BUSY)}
    for a in UNMAPPED:
        assert await b.read(a) == 0
    # writes to unmapped addresses (all-ones, including PUSH-looking data) change nothing
    for a in UNMAPPED:
        await b.write(a, M32)
        await b.write(a, 1)
    await b.read_all()
    for a, v in snap.items():
        assert await b.read(a) == v, f"reg 0x{a:03x} changed by unmapped write"
    # writes to RO registers are ignored
    for a in (ID, BUILD, CRC, BCNT, BUSY):
        await b.write(a, M32)
        await b.write(a, 0)
        await b.write(a, 0x12345678)
    await b.read_all()
    for a, v in snap.items():
        assert await b.read(a) == v, f"RO reg 0x{a:03x} changed by write"
    # reads of WO registers give 0
    assert await b.read(PUSH4) == 0
    assert await b.read(PUSHN) == 0
    # unmapped write back-to-back with pushes
    await b.init()
    await b.push_word(0x04030201)
    await b.write(0x3C, M32)
    await b.push_word(0x08070605)
    await b.write(CRC, 0)
    assert await b.read(CRC) == zlib.crc32(bytes(range(1, 9)))
    assert await b.read(BCNT) == 8
    assert await b.read(BUSY) == 2


# req: REQ-01, REQ-03, REQ-27, REQ-28, REQ-04
@cocotb.test()
async def test_random_messages(dut):
    b = Bench(dut)
    await b.start()
    rng = b.rng
    fixed = [0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65, 300, 511]
    total = 1000
    for i in range(total):
        if i < 2 * len(fixed):
            n = fixed[i % len(fixed)]
        elif i % 10 == 0:
            n = rng.randint(200, 400)
        else:
            n = rng.randint(0, 130)
        data = rnd_bytes(rng, n)
        full, rem = await b.push_message(data)
        # model check of read values too (via Bench.read), plus the independent oracles
        crc = await b.read(CRC)
        cnt = await b.read(BCNT)
        busy = await b.read(BUSY)
        assert crc == zlib.crc32(data), f"msg {i} len {n}: crc 0x{crc:08x}"
        assert cnt == n, f"msg {i} len {n}: BYTE_COUNT {cnt}"
        assert busy == full + (1 if rem else 0), f"msg {i} len {n}: BUSY_CYCLES {busy}"


# req: REQ-01, REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-09, REQ-10, REQ-12, REQ-14, REQ-17, REQ-18, REQ-19, REQ-20, REQ-21
@cocotb.test()
async def test_random_register_traffic(dut):
    """Constrained-random op mix compared register by register with the model."""
    b = Bench(dut)
    await b.start()
    rng = b.rng
    mapped_rd = [ID, SCRATCH, CTRL, PUSH4, PUSHN, TAIL, CRC, BCNT, BUSY]
    if b.build_sig is not None:
        mapped_rd.append(BUILD)
    for _ in range(4000):
        op = rng.choices(["burst4", "tail", "pushn", "scratch", "init", "unm", "ro", "read", "readu", "idle", "we_re"],
                         weights=[20, 8, 14, 5, 4, 6, 6, 25, 5, 5, 2])[0]
        if op == "burst4":
            for _ in range(rng.randint(1, 8)):
                await b.push_word(rnd32(rng))
        elif op == "tail":
            await b.write(TAIL, rnd32(rng))
        elif op == "pushn":
            for _ in range(rng.randint(1, 3)):
                await b.write(PUSHN, rnd32(rng))
        elif op == "scratch":
            await b.write(SCRATCH, rnd32(rng))
        elif op == "init":
            await b.init()
        elif op == "unm":
            await b.write(rng.choice(UNMAPPED), rnd32(rng))
        elif op == "ro":
            await b.write(rng.choice([ID, BUILD, CRC, BCNT, BUSY]), rnd32(rng))
        elif op == "read":
            await b.read(rng.choice(mapped_rd))
        elif op == "readu":
            await b.read(rng.choice(UNMAPPED))
        elif op == "idle":
            await b.idle(rng.randint(1, 3))
        else:
            # write and read in the same clock, different semantics checked after settling
            a = rng.choice([SCRATCH, TAIL, PUSH4, CRC])
            await b.tick(we=1, re=1, addr=a, wdata=rnd32(rng))
            await b.tick()
            assert b.rd() == b.m.rdata
    await b.read_all()


def _text_files(patterns):
    out = []
    for pat in patterns:
        out += [p for p in DESIGN_DIR.glob(pat) if p.is_file()]
    return out


# req: REQ-22, REQ-23, REQ-24, REQ-25, REQ-26
# Static design-file checks that back the analysis requirements at simulation time:
# the data clock constraint (if present) is at least 100 MHz (period <= 10 ns). The 25 MHz
# board input clock (40 ns, pin C3) is exempt: the 156.25 MHz data clock is MMCM-generated
# from it. No GT primitive appears in rtl/, jtag_bus is not copied into rtl/ and is listed in
# the build sources. WNS / resource numbers are discharged by the post-route analysis gates.
@cocotb.test()
async def test_static_board_checks(dut):
    b = Bench(dut)
    await b.start()
    # REQ-22 / REQ-23: any create_clock period is <= 10 ns, except the 25 MHz board input clock
    for f in _text_files(["constraints/*.xdc", "*.xdc", "rtl/*.xdc", "constr/*.xdc"]):
        for mt in re.finditer(r"create_(?:generated_)?clock[^\n]*?-period\s+([0-9.]+)", f.read_text()):
            p = float(mt.group(1))
            if abs(p - 40.0) < 0.01:
                continue  # 25 MHz board input clock feeding the MMCM
            assert p <= 10.0, f"{f.name}: clock period {mt.group(1)} ns is under 100 MHz"
    # REQ-25: no GT transceiver primitive in the RTL
    for f in sorted((DESIGN_DIR / "rtl").glob("*.sv")):
        txt = re.sub(r"//[^\n]*", "", f.read_text())
        assert not re.search(r"\bGT[HYPX]E?[0-9]*_(?:CHANNEL|COMMON)\b", txt), f"{f.name}: GT primitive"
    # REQ-26: jtag_bus.sv is not duplicated into rtl/, and the build sources name data/jtag_bus.sv
    assert not (DESIGN_DIR / "rtl" / "jtag_bus.sv").exists(), "jtag_bus.sv must stay in data/"
    bf = DESIGN_DIR / "build.yaml"
    if bf.exists():
        assert "data/jtag_bus.sv" in bf.read_text(), "build.yaml does not list data/jtag_bus.sv"
    # REQ-24: the core outputs (when it has them) are legal
    sfp = getattr(dut, "sfp_tx_disable", None)
    if sfp is not None:
        for _ in range(5):
            assert int(sfp.value) == 1
            await b.idle(1)


# structural: reports the cycle count so coverage-export problems are visible; checks nothing of the spec
@cocotb.test()
async def test_structural_tick_count(dut):
    b = Bench(dut)
    await b.start()
    await b.idle(5)
    dut._log.info(f"ticks {b.nticks}")
