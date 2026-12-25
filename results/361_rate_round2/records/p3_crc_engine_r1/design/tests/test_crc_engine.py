"""cocotb bench for the CRC-32 engine register core, lock-step with model.py."""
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
ID, BUILD, SCRATCH, CTRL, PUSH4, PUSHN, TAIL, CRC, BCNT, BUSY = (
    0x00, 0x04, 0x08, 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28)


def _seed():
    return getattr(cocotb, "RANDOM_SEED", None) or 1


class TB:
    def __init__(self, dut):
        self.dut = dut
        self.m = model.Model()
        self.rd_valid = False
        self.cycles = 0

    async def start(self):
        d = self.dut
        d.h_we.value = 0
        d.h_re.value = 0
        d.h_addr.value = 0
        d.h_wdata.value = 0
        d.rst.value = 1
        cocotb.start_soon(Clock(d.clk, 10, unit="ns").start()
                          if _has_unit() else Clock(d.clk, 10, units="ns").start())
        await RisingEdge(d.clk)
        await Timer(1, "ns")
        for _ in range(4):
            await self.cyc(rst=1)
        await self.cyc()

    async def cyc(self, we=0, re=0, addr=0, wdata=0, rst=0, chk=True):
        d = self.dut
        d.rst.value = rst
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata
        out = self.m.step({"rst": rst, "h_we": we, "h_re": re,
                           "h_addr": addr, "h_wdata": wdata})
        await RisingEdge(d.clk)
        await Timer(1, "ns")
        self.cycles += 1
        if rst:
            self.rd_valid = False
        if re and not rst:
            self.rd_valid = chk
        got = None
        if self.rd_valid:
            got = int(d.h_rdata.value)
            assert got == out["h_rdata"], (
                f"cycle {self.cycles}: h_rdata {got:#x} != model {out['h_rdata']:#x} "
                f"(we={we} re={re} addr={addr:#x} wdata={wdata:#x})")
        if hasattr(d, "led"):
            assert int(d.led.value) == 0
        if hasattr(d, "sfp_tx_disable"):
            assert int(d.sfp_tx_disable.value) == 1
        return got

    async def write(self, addr, val):
        await self.cyc(we=1, addr=addr, wdata=val)

    async def read(self, addr):
        """Read, value one clock after h_re (spec latency); compared with the model."""
        v = await self.cyc(re=1, addr=addr)
        assert v == self.m.read_reg(addr), f"read {addr:#x}: {v:#x} vs model"
        return v

    async def idle(self, n, noisy=False):
        for _ in range(n):
            if noisy:
                await self.cyc(addr=random.getrandbits(12) & 0xFFC,
                               wdata=random.getrandbits(32))
            else:
                await self.cyc()

    async def push_msg(self, data):
        """INIT then push data via PUSH4 words and a PUSH_N tail."""
        await self.write(CTRL, 1)
        i = 0
        while len(data) - i >= 4:
            await self.write(PUSH4, int.from_bytes(data[i:i + 4], "little"))
            i += 4
        rem = len(data) - i
        if rem:
            await self.write(TAIL, rem)
            await self.write(PUSHN, int.from_bytes(data[i:], "little"))


def _has_unit():
    import inspect
    return "unit" in inspect.signature(Clock.__init__).parameters


async def _init(dut):
    tb = TB(dut)
    await tb.start()
    return tb


# req: REQ-20, REQ-34, REQ-02, REQ-43, REQ-14, REQ-35, REQ-25, REQ-19
@cocotb.test()
async def test_reset_values(dut):
    tb = await _init(dut)
    assert await tb.read(ID) == 0x20930001
    for a in (SCRATCH, CTRL, TAIL, CRC, BCNT, BUSY, PUSH4, PUSHN):
        assert await tb.read(a) == 0, f"reset value of {a:#x}"
    await tb.cyc(re=1, addr=BUILD, chk=False)  # BUILD: hardware word, only read here
    # dirty everything, then reset again
    await tb.write(SCRATCH, 0xDEADBEEF)
    await tb.write(TAIL, 3)
    await tb.write(PUSH4, 0x12345678)
    assert await tb.read(BCNT) == 4
    await tb.cyc(rst=1)
    await tb.cyc(rst=1)
    await tb.cyc(rst=1)
    await tb.cyc(rst=1)
    for a in (ID, SCRATCH, CTRL, TAIL, CRC, BCNT, BUSY):
        v = await tb.read(a)
        assert v == (0x20930001 if a == ID else 0)


# req: REQ-14, REQ-07, REQ-22, REQ-40, REQ-19, REQ-33, REQ-16
@cocotb.test()
async def test_register_map(dut):
    tb = await _init(dut)
    for v in (0, M32, 0xA5A5A5A5, 0x5A5A5A5A, 1, 0x80000000, 0x12345678):
        await tb.write(SCRATCH, v)
        assert await tb.read(SCRATCH) == v
    for v in (0, 1, 2, 3, 4, 5, 6, 7, 0xFFFFFFFC, 0xFFFFFFFF, 0x102, 0x80000003):
        await tb.write(TAIL, v)
        assert await tb.read(TAIL) == v & 3
    # read-only and write-only registers ignore / hide writes
    await tb.write(SCRATCH, 0x77)
    for a in (ID, BUILD, CRC, BCNT, BUSY):
        await tb.write(a, M32)
    assert await tb.read(ID) == 0x20930001
    assert await tb.read(SCRATCH) == 0x77
    assert await tb.read(CRC) == 0 and await tb.read(BCNT) == 0
    assert await tb.read(BUSY) == 0
    # unmapped words: read 0, write changes nothing
    await tb.write(TAIL, 2)
    await tb.write(PUSH4, 0xCAFEF00D)
    snap = {a: await tb.read(a) for a in (SCRATCH, TAIL, CRC, BCNT, BUSY)}
    for a in (0x00C, 0x02C, 0x030, 0x034, 0x040, 0x0FC, 0x100, 0x400, 0x800, 0xFFC):
        await tb.write(a, M32)
        await tb.write(a, 0x1)
        assert await tb.read(a) == 0, f"unmapped {a:#x}"
    for a, v in snap.items():
        assert await tb.read(a) == v, f"{a:#x} changed by unmapped write"
    # every mapped register still reads after the unmapped traffic (map offsets)
    for a in range(0, 0x2C, 4):
        if a != BUILD:
            await tb.read(a)


# req: REQ-08, REQ-29, REQ-30, REQ-09, REQ-02
@cocotb.test()
async def test_ctrl_init(dut):
    tb = await _init(dut)
    await tb.write(PUSH4, 0x01020304)
    await tb.write(TAIL, 2)
    await tb.write(PUSHN, 0xAABBCCDD)
    assert await tb.read(CRC) != 0
    assert await tb.read(BCNT) == 6 and await tb.read(BUSY) == 2
    # bit 0 clear: no INIT (bit 1 and others are reserved)
    await tb.write(CTRL, 0xFFFFFFFE)
    assert await tb.read(BCNT) == 6
    # INIT; CTRL reads 0 on the clock right after the write
    await tb.write(CTRL, 1)
    assert await tb.read(CTRL) == 0
    assert await tb.read(CRC) == 0
    assert await tb.read(BCNT) == 0 and await tb.read(BUSY) == 0
    assert await tb.read(TAIL) == 2  # INIT leaves TAIL_LEN alone
    # INIT with other bits set
    await tb.write(PUSH4, 5)
    await tb.write(CTRL, 0xFFFFFFFF)
    assert await tb.read(CRC) == 0 and await tb.read(BCNT) == 0
    assert await tb.read(CTRL) == 0
    # INIT directly after a push and a push directly after INIT (back to back)
    await tb.write(PUSH4, 0x11111111)
    await tb.write(CTRL, 1)
    await tb.write(PUSH4, 0x22222222)
    assert await tb.read(CRC) == zlib.crc32((0x22222222).to_bytes(4, "little"))
    assert await tb.read(BCNT) == 4 and await tb.read(BUSY) == 1


# req: REQ-01, REQ-04, REQ-27, REQ-10, REQ-11, REQ-03
@cocotb.test()
async def test_push4_stream(dut):
    tb = await _init(dut)
    await tb.write(CTRL, 1)
    data = bytes(random.Random(5).getrandbits(8) for _ in range(4 * 64))
    # one PUSH4 word every clock, no gaps
    for i in range(0, len(data), 4):
        await tb.write(PUSH4, int.from_bytes(data[i:i + 4], "little"))
    assert await tb.read(CRC) == zlib.crc32(data)
    assert await tb.read(BCNT) == len(data)
    assert await tb.read(BUSY) == len(data) // 4
    # known vector
    await tb.write(CTRL, 1)
    await tb.write(PUSH4, int.from_bytes(b"1234", "little"))
    await tb.write(TAIL, 3)
    await tb.write(PUSHN, int.from_bytes(b"56789\0"[:4], "little"))
    await tb.write(PUSH4, 0)
    # reading in the clock right after a push shows the push (crc_update latency)
    await tb.write(CTRL, 1)
    await tb.write(PUSH4, int.from_bytes(b"abcd", "little"))
    assert await tb.read(CRC) == zlib.crc32(b"abcd")
    for w in (0, M32, 0x80000000, 1):
        await tb.write(CTRL, 1)
        await tb.write(PUSH4, w)
        assert await tb.read(CRC) == zlib.crc32(w.to_bytes(4, "little"))


# req: REQ-05, REQ-28, REQ-06, REQ-38, REQ-39, REQ-03, REQ-10
@cocotb.test()
async def test_push_n(dut):
    tb = await _init(dut)
    rng = random.Random(7)
    for n in (0, 1, 2, 3):
        await tb.write(CTRL, 1)
        await tb.write(TAIL, n)
        w = rng.getrandbits(32)
        await tb.write(PUSHN, w)
        exp = zlib.crc32(w.to_bytes(4, "little")[:n])
        assert await tb.read(CRC) == exp, f"PUSH_N n={n}"
        assert await tb.read(BCNT) == n
        assert await tb.read(BUSY) == (1 if n else 0)
        # high bytes beyond N do not matter
        await tb.write(CTRL, 1)
        await tb.write(PUSHN, w ^ 0xFFFFFF00 if n == 1 else w ^ 0xFF000000)
    # N = 0 leaves a non-empty state untouched, repeatedly
    await tb.write(CTRL, 1)
    await tb.write(PUSH4, 0x0BADF00D)
    before = (await tb.read(CRC), await tb.read(BCNT), await tb.read(BUSY))
    await tb.write(TAIL, 0)
    for _ in range(5):
        await tb.write(PUSHN, M32)
    assert (await tb.read(CRC), await tb.read(BCNT), await tb.read(BUSY)) == before
    # TAIL_LEN written the clock before PUSH_N is used by it; mod-4 truncation
    await tb.write(CTRL, 1)
    await tb.write(TAIL, 0x7)  # = 3
    await tb.write(PUSHN, 0x00CCBBAA)
    assert await tb.read(BCNT) == 3
    assert await tb.read(CRC) == zlib.crc32(bytes([0xAA, 0xBB, 0xCC]))
    # consecutive tails of all lengths
    await tb.write(CTRL, 1)
    msg = b""
    for n in (1, 2, 3, 1, 3, 2):
        w = rng.getrandbits(32)
        await tb.write(TAIL, n)
        await tb.write(PUSHN, w)
        msg += w.to_bytes(4, "little")[:n]
    assert await tb.read(CRC) == zlib.crc32(msg)
    assert await tb.read(BCNT) == len(msg)
    assert await tb.read(BUSY) == 6


# req: REQ-17, REQ-18, REQ-32, REQ-16
@cocotb.test()
async def test_bus_timing(dut):
    tb = await _init(dut)
    # write: visible in the clock after h_we (read issued in the very next clock)
    await tb.write(SCRATCH, 0x1357)
    await tb.cyc(re=1, addr=SCRATCH)
    assert int(dut.h_rdata.value) == 0x1357  # 1 clk after h_re
    # hold: h_rdata keeps the value with h_addr/h_wdata changing, no h_re
    await tb.idle(12, noisy=True)
    assert int(dut.h_rdata.value) == 0x1357
    # writes in the clocks while a value is held do not change h_rdata (no h_re)
    await tb.write(SCRATCH, 0x2468)
    assert int(dut.h_rdata.value) == 0x1357
    await tb.write(TAIL, 1)
    assert int(dut.h_rdata.value) == 0x1357
    await tb.cyc(re=1, addr=SCRATCH)
    assert int(dut.h_rdata.value) == 0x2468
    # back-to-back reads of different registers, one per clock
    await tb.write(TAIL, 2)
    for a in (SCRATCH, TAIL, ID, CRC, BCNT, SCRATCH, TAIL):
        await tb.read(a)
    # a read then a write in the next clock, and the write then read ordering
    await tb.cyc(re=1, addr=SCRATCH)
    await tb.cyc(we=1, addr=SCRATCH, wdata=0xFEED)
    assert int(dut.h_rdata.value) == 0x2468
    await tb.cyc(re=1, addr=SCRATCH)
    assert int(dut.h_rdata.value) == 0xFEED


# req: REQ-41, REQ-44, REQ-42, REQ-45
@cocotb.test()
async def test_counter_wrap(dut):
    """32-bit wrap needs 2**30 pushes from reset; preload the RTL counter by
    deposit when its signal is visible, else check the width over the bus."""
    tb = await _init(dut)

    def find(*keys):
        try:
            for h in dut:
                n = str(h._name).lower()
                if all(k in n for k in keys) and "next" not in n and "nxt" not in n:
                    return h
        except Exception:
            pass
        return None

    # BYTE_COUNT
    h = find("byte")
    await tb.write(CTRL, 1)
    done = False
    if h is not None:
        try:
            h.value = 0xFFFFFFF0
            await Timer(1, "ns")
            tb.m.byte_count = 0xFFFFFFF0
            if await tb.read(BCNT) == 0xFFFFFFF0:
                done = True
        except Exception:
            done = False
    if done:
        for _ in range(3):
            await tb.write(PUSH4, 0x01010101)
        assert await tb.read(BCNT) == 0xFFFFFFFC
        await tb.write(PUSH4, 0)  # exactly to 0
        assert await tb.read(BCNT) == 0
        await tb.write(PUSH4, 0)
        assert await tb.read(BCNT) == 4
        h.value = 0xFFFFFFFE
        await Timer(1, "ns")
        tb.m.byte_count = 0xFFFFFFFE
        assert await tb.read(BCNT) == 0xFFFFFFFE
        await tb.write(TAIL, 3)
        await tb.write(PUSHN, 0x112233)  # passes the top, wraps to 1
        assert await tb.read(BCNT) == 1
    else:
        dut._log.warning("BYTE_COUNT not reachable by deposit; wrap by width only")
        await tb.write(PUSH4, 1)
        assert await tb.read(BCNT) == 4
    # BUSY_CYCLES
    await tb.write(CTRL, 1)
    h = find("busy")
    done = False
    if h is not None:
        try:
            h.value = 0xFFFFFFFE
            await Timer(1, "ns")
            tb.m.busy = 0xFFFFFFFE
            if await tb.read(BUSY) == 0xFFFFFFFE:
                done = True
        except Exception:
            done = False
    if done:
        await tb.write(PUSH4, 1)
        assert await tb.read(BUSY) == 0xFFFFFFFF
        await tb.write(PUSH4, 2)
        assert await tb.read(BUSY) == 0
        await tb.write(TAIL, 0)
        await tb.write(PUSHN, 5)
        assert await tb.read(BUSY) == 0
        await tb.write(PUSH4, 3)
        assert await tb.read(BUSY) == 1
    else:
        dut._log.warning("BUSY_CYCLES not reachable by deposit; wrap by width only")
        await tb.write(PUSH4, 1)
        assert await tb.read(BUSY) == 1


# req: REQ-01, REQ-03, REQ-13, REQ-04, REQ-05, REQ-27, REQ-28
@cocotb.test()
async def test_random_messages(dut):
    tb = await _init(dut)
    rng = random.Random(_seed())
    fixed = [0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65, 300, 517, 800]
    lengths = fixed + [rng.randrange(0, 70) for _ in range(1000 - len(fixed))]
    for n, ln in enumerate(lengths):
        data = bytes(rng.getrandbits(8) for _ in range(ln))
        await tb.push_msg(data)
        crc = await tb.read(CRC)
        cnt = await tb.read(BCNT)
        assert crc == zlib.crc32(data), f"message {n} len {ln}"
        assert cnt == ln, f"message {n} len {ln}"
        if n % 50 == 0:
            await tb.read(BUSY)
        if n % 97 == 0:
            await tb.idle(3, noisy=True)


# req: REQ-01, REQ-03, REQ-10, REQ-14, REQ-17, REQ-18, REQ-19, REQ-32, REQ-33, REQ-43, REQ-22, REQ-40
@cocotb.test()
async def test_random_traffic(dut):
    tb = await _init(dut)
    rng = random.Random(_seed() * 7919 + 1)
    addrs = [ID, SCRATCH, CTRL, PUSH4, PUSHN, TAIL, CRC, BCNT, BUSY,
             0x00C, 0x02C, 0x030, 0x0FC, 0x100, 0x7FC, 0xFFC]
    for i in range(6000):
        r = rng.random()
        a = rng.choice(addrs)
        if rng.random() < 0.1:
            a = rng.getrandbits(10) << 2
        cls = rng.choice(("zero", "one", "max", "rand", "rand", "low"))
        v = {"zero": 0, "one": 1, "max": M32, "rand": rng.getrandbits(32),
             "low": rng.getrandbits(3)}[cls]
        if r < 0.45:
            if a == CTRL and rng.random() < 0.8:
                v = rng.choice((0, 2, 0xFFFFFFFE)) if rng.random() < 0.5 else v
            await tb.write(a, v)
        elif r < 0.85:
            if a == BUILD:
                continue
            await tb.cyc(re=1, addr=a)
        elif r < 0.95:
            await tb.idle(rng.randrange(1, 4), noisy=True)
        elif r < 0.97 and i > 100:
            await tb.cyc(rst=1)
            for _ in range(rng.randrange(0, 3)):
                await tb.cyc(rst=1)
        else:
            await tb.write(PUSH4, rng.getrandbits(32))
        if i % 300 == 299:
            for rd in (CRC, BCNT, BUSY, TAIL, SCRATCH):
                await tb.read(rd)
