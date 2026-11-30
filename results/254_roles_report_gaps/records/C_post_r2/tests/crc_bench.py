"""cocotb bench for p3_crc_engine_core, checked against model.py (the blind golden model).

Notes on readings:
 * The register port has ONE address per clock, so "INIT in the same clock as a push" cannot be
   driven through the bus; REQ-14 is checked with INIT directly before and directly after a push
   (adjacent clocks) and by the INIT-then-push sequence.
 * h_rdata is compared after the h_re clock plus ONE idle clock (valid within 2 clocks), then held.
"""
import os
import random
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model as model_mod  # noqa: E402

import cocotb  # noqa: E402
from cocotb.clock import Clock  # noqa: E402
from cocotb.triggers import RisingEdge, Timer  # noqa: E402

ID = 0x000
BUILD = 0x004
SCRATCH = 0x008
CTRL = 0x010
PUSH4 = 0x014
PUSH_N = 0x018
TAIL = 0x01C
CRC = 0x020
BYTES = 0x024
BUSY = 0x028
M32 = 0xFFFFFFFF
UNMAPPED = [0x00C, 0x02C, 0x030, 0x034, 0x038, 0x03C, 0x040, 0x044, 0x080, 0x0FC, 0x100,
            0x400, 0x800, 0xFFC]


def _timer(n):
    try:
        return Timer(n, unit="ns")
    except TypeError:
        return Timer(n, units="ns")


def _clock(sig):
    try:
        return Clock(sig, 10, unit="ns")
    except TypeError:
        return Clock(sig, 10, units="ns")


def _rng():
    return random.Random(getattr(cocotb, "RANDOM_SEED", 1))


class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.m = model_mod.Model()
        self.usr = 0
        self.ncycles = 0

    async def start(self):
        d = self.dut
        for n in ("rst", "h_we", "h_re", "h_addr", "h_wdata", "usr_access"):
            getattr(d, n).value = 0
        cocotb.start_soon(_clock(d.clk).start())
        await _timer(1)
        await self.reset()

    async def cycle(self, rst=0, we=0, re=0, addr=0, wdata=0):
        d = self.dut
        inp = dict(rst=rst, h_we=we, h_re=re, h_addr=addr, h_wdata=wdata & M32,
                   usr_access=self.usr)
        d.rst.value = rst
        d.h_we.value = we
        d.h_re.value = re
        d.h_addr.value = addr
        d.h_wdata.value = wdata & M32
        d.usr_access.value = self.usr
        await RisingEdge(d.clk)
        self.m.step(inp)
        self.ncycles += 1
        await _timer(1)

    async def reset(self, n=3):
        for _ in range(n):
            await self.cycle(rst=1)
        await self.cycle()

    async def write(self, addr, val):
        await self.cycle(we=1, addr=addr, wdata=val)

    def check_rdata(self, label):
        got = int(self.dut.h_rdata.value)
        exp = self.m.rdata
        assert got == exp, f"{label}: h_rdata=0x{got:08x} expected 0x{exp:08x}"
        return got

    async def read(self, addr, hold=1, rng=None, label=""):
        """h_re clock, one idle clock, compare; then `hold` more clocks (random writes to
        other addresses if rng given) and compare again each clock."""
        await self.cycle(re=1, addr=addr)
        await self.cycle()
        v = self.check_rdata(f"read 0x{addr:03x} {label}")
        for _ in range(hold):
            if rng is not None and rng.random() < 0.7:
                a = rng.choice([SCRATCH, TAIL, PUSH4, PUSH_N, CTRL, 0x2C, CRC, BYTES])
                if a == CTRL:
                    w = rng.choice([0, 2, 0xFFFFFFFE])  # no INIT here: keep state
                else:
                    w = rng.getrandbits(32)
                await self.cycle(we=1, addr=a, wdata=w)
            else:
                await self.cycle()
            self.check_rdata(f"hold after read 0x{addr:03x} {label}")
        return v

    async def snapshot(self, label=""):
        out = {}
        for n, a in (("id", ID), ("build", BUILD), ("scratch", SCRATCH), ("ctrl", CTRL),
                     ("push4", PUSH4), ("pushn", PUSH_N), ("tail", TAIL), ("crc", CRC),
                     ("bytes", BYTES), ("busy", BUSY)):
            out[n] = await self.read(a, hold=0, label=label)
        return out

    async def send_msg(self, data, rng, check=True):
        """INIT, full words with PUSH4 on consecutive clocks, tail with TAIL_LEN + PUSH_N, then
        read CRC/BYTE_COUNT/BUSY_CYCLES in the clock after the last push."""
        await self.write(CTRL, 1)
        nfull = len(data) // 4
        for i in range(nfull):
            w = int.from_bytes(data[4 * i:4 * i + 4], "little")
            await self.write(PUSH4, w)
        t = len(data) % 4
        if t:
            await self.write(TAIL, t | (rng.getrandbits(30) << 2))
            w = int.from_bytes(data[4 * nfull:], "little") | (rng.getrandbits(32) << (8 * t))
            await self.write(PUSH_N, w & M32)
        if not check:
            return
        crc = await self.read(CRC, hold=0, label="msg")
        cnt = await self.read(BYTES, hold=0, label="msg")
        busy = await self.read(BUSY, hold=0, label="msg")
        z = zlib.crc32(bytes(data))
        assert crc == z, f"CRC 0x{crc:08x} != zlib 0x{z:08x} len={len(data)}"
        assert cnt == len(data), f"BYTE_COUNT {cnt} != {len(data)}"
        assert busy == nfull + (1 if t else 0), f"BUSY {busy} len={len(data)}"
        assert self.m.read_reg(CRC) == z


async def setup(dut):
    b = Bench(dut)
    await b.start()
    return b


# req: REQ-01, REQ-02, REQ-04, REQ-08, REQ-19
@cocotb.test()
async def test_reset_values(dut):
    b = await setup(dut)
    b.usr = 0xCAFEBABE
    await b.cycle()
    s = await b.snapshot("reset")
    assert s["id"] == 0x20930001
    assert s["scratch"] == 0 and s["crc"] == 0 and s["bytes"] == 0 and s["busy"] == 0
    assert s["tail"] == 0 and s["ctrl"] == 0 and s["push4"] == 0 and s["pushn"] == 0
    assert s["build"] == 0xCAFEBABE
    b.usr = 0x12345678
    await b.cycle()
    assert await b.read(BUILD) == 0x12345678
    assert await b.read(ID) == 0x20930001


# req: REQ-03
@cocotb.test()
async def test_scratch(dut):
    b = await setup(dut)
    rng = _rng()
    vals = [0, M32, 0xA5A5A5A5, 0x5A5A5A5A, 1, 0x80000000] + [1 << i for i in range(32)]
    vals += [rng.getrandbits(32) for _ in range(40)]
    for v in vals:
        await b.write(SCRATCH, v)
        assert await b.read(SCRATCH, label="scratch") == v
    # write in clock t, read in clock t+1 sees the new value
    await b.write(SCRATCH, 0x11112222)
    await b.cycle(re=1, addr=SCRATCH)
    await b.cycle()
    assert b.check_rdata("w->r") == 0x11112222
    # read in the same clock as the write sees the old value
    await b.cycle(we=1, re=1, addr=SCRATCH, wdata=0x33334444)
    await b.cycle()
    assert b.check_rdata("same clock") == 0x11112222
    assert await b.read(SCRATCH) == 0x33334444


# req: REQ-05, REQ-06, REQ-07, REQ-09, REQ-10, REQ-13, REQ-31
@cocotb.test()
async def test_message_lengths(dut):
    b = await setup(dut)
    rng = _rng()
    for n in [0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65, 200, 300, 400, 12, 16, 255, 256]:
        for _ in range(2):
            await b.send_msg(bytes(rng.getrandbits(8) for _ in range(n)), rng)
    # all 0xFF and all 0x00 data
    await b.send_msg(bytes([0xFF]) * 37, rng)
    await b.send_msg(bytes(33), rng)


# req: REQ-05, REQ-06, REQ-07, REQ-09, REQ-13, REQ-15, REQ-16, REQ-17, REQ-22
@cocotb.test()
async def test_random_messages(dut):
    b = await setup(dut)
    rng = _rng()
    fixed = [0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65, 250, 333]
    lens = fixed * 3
    while len(lens) < 1000:
        r = rng.random()
        if r < 0.05:
            lens.append(rng.randint(100, 400))
        else:
            lens.append(rng.randint(0, 70))
    rng.shuffle(lens)
    for n in lens:
        await b.send_msg(bytes(rng.getrandbits(8) for _ in range(n)), rng)


# req: REQ-09, REQ-14, REQ-15, REQ-16, REQ-17, REQ-18, REQ-19
@cocotb.test()
async def test_init(dut):
    b = await setup(dut)
    rng = _rng()
    for _ in range(5):
        await b.write(PUSH4, rng.getrandbits(32))
    s = await b.snapshot("pre")
    assert s["bytes"] == 20 and s["busy"] == 5
    # INIT, read in the very next clock
    await b.write(CTRL, 1)
    await b.cycle(re=1, addr=CRC)
    await b.cycle()
    assert b.check_rdata("crc after init") == 0
    s = await b.snapshot("init")
    assert s["crc"] == 0 and s["bytes"] == 0 and s["busy"] == 0 and s["ctrl"] == 0
    # CTRL values without bit 0 do not INIT; bit 0 with others does; CTRL always reads 0
    await b.write(PUSH4, 0x01020304)
    for v in (0, 2, 0xFFFFFFFE, 0x80000000, 6):
        await b.write(CTRL, v)
        assert await b.read(CTRL) == 0
    s = await b.snapshot("noinit")
    assert s["bytes"] == 4 and s["busy"] == 1 and s["crc"] == zlib.crc32(bytes([4, 3, 2, 1]))
    for v in (0xFFFFFFFF, 3, 0x101, 1):
        await b.write(PUSH4, 0xDEADBEEF)
        await b.write(CTRL, v)
        assert await b.read(CTRL) == 0
        s = await b.snapshot("init2")
        assert s["crc"] == 0 and s["bytes"] == 0 and s["busy"] == 0
    # self-clearing: pushes after INIT are accepted (a stuck bit would drop them)
    await b.write(CTRL, 1)
    await b.write(PUSH4, 0x01020304)
    await b.write(PUSH4, 0x05060708)
    s = await b.snapshot("after init push")
    assert s["bytes"] == 8 and s["busy"] == 2
    assert s["crc"] == zlib.crc32(bytes([4, 3, 2, 1, 8, 7, 6, 5]))
    # push directly followed by INIT (adjacent clocks): INIT wins
    await b.write(PUSH4, 0x11223344)
    await b.write(CTRL, 1)
    s = await b.snapshot("push,init")
    assert s["crc"] == 0 and s["bytes"] == 0 and s["busy"] == 0
    # INIT directly followed by push: push is accepted, and a PUSH_N the same way
    await b.write(TAIL, 3)
    await b.write(CTRL, 1)
    await b.write(PUSH_N, 0xAABBCCDD)
    s = await b.snapshot("init,pushn")
    assert s["crc"] == zlib.crc32(bytes([0xDD, 0xCC, 0xBB])) and s["bytes"] == 3 and s["busy"] == 1
    # INIT, push, INIT, push in four consecutive clocks
    await b.write(CTRL, 1)
    await b.write(PUSH4, 0x01010101)
    await b.write(CTRL, 1)
    await b.write(PUSH4, 0x02020202)
    s = await b.snapshot("alt")
    assert s["bytes"] == 4 and s["busy"] == 1 and s["crc"] == zlib.crc32(bytes([2] * 4))


# req: REQ-10, REQ-11, REQ-12, REQ-13
@cocotb.test()
async def test_tail_len(dut):
    b = await setup(dut)
    rng = _rng()
    for v, e in [(0, 0), (1, 1), (2, 2), (3, 3), (4, 0), (5, 1), (6, 2), (7, 3),
                 (0xFFFFFFFC, 0), (0xFFFFFFFD, 1), (0xFFFFFFFE, 2), (0xFFFFFFFF, 3),
                 (0x80000002, 2)]:
        await b.write(TAIL, v)
        assert await b.read(TAIL) == e, hex(v)
    await b.write(PUSH4, 0xCAFEF00D)
    base = await b.snapshot("base")
    for tv in (0, 4, 0xFFFFFFFC):
        await b.write(TAIL, tv)
        for _ in range(4):  # consecutive PUSH_N clocks with TAIL_LEN 0
            await b.write(PUSH_N, rng.getrandbits(32))
        s = await b.snapshot("tail0")
        assert s["crc"] == base["crc"] and s["bytes"] == base["bytes"] and s["busy"] == base["busy"]
    # TAIL_LEN 1..3 fold exactly that many bytes (upper garbage ignored), bits 7:0 first
    data = bytes([0xCA, 0xFE, 0xF0, 0x0D][::-1])
    ref = data
    for n in (1, 2, 3):
        await b.write(TAIL, n | 0xFFFFFFFC)
        w = rng.getrandbits(32)
        await b.write(PUSH_N, w)
        ref += w.to_bytes(4, "little")[:n]
        s = await b.snapshot("tailn")
        assert s["crc"] == zlib.crc32(ref), n
        assert s["bytes"] == len(ref)
    assert s["busy"] == 4


# req: REQ-20, REQ-21, REQ-22, REQ-31
@cocotb.test()
async def test_consecutive_pushes(dut):
    b = await setup(dut)
    rng = _rng()
    for rep in range(4):
        await b.write(CTRL, 1)
        data = bytes(rng.getrandbits(8) for _ in range(256))
        for i in range(64):  # 64 pushes in 64 consecutive clocks
            await b.cycle(we=1, addr=PUSH4, wdata=int.from_bytes(data[4 * i:4 * i + 4], "little"))
        # read in the clock directly after the last push
        await b.cycle(re=1, addr=CRC)
        await b.cycle()
        crc = b.check_rdata("crc t+1")
        assert crc == zlib.crc32(data)
        assert await b.read(BYTES) == 256
        assert await b.read(BUSY) == 64
    # mixed consecutive PUSH4 / PUSH_N on every clock
    await b.write(CTRL, 1)
    await b.write(TAIL, 2)
    ref = b""
    for i in range(40):
        w = rng.getrandbits(32)
        if i % 2:
            await b.cycle(we=1, addr=PUSH_N, wdata=w)
            ref += w.to_bytes(4, "little")[:2]
        else:
            await b.cycle(we=1, addr=PUSH4, wdata=w)
            ref += w.to_bytes(4, "little")
    s = await b.snapshot("mixed")
    assert s["crc"] == zlib.crc32(ref) and s["bytes"] == len(ref) and s["busy"] == 40
    # push in clock t, read of each counter in t+1 sees it
    for a in (CRC, BYTES, BUSY):
        before = (b.m.read_reg(a))
        await b.cycle(we=1, addr=PUSH4, wdata=rng.getrandbits(32))
        await b.cycle(re=1, addr=a)
        await b.cycle()
        v = b.check_rdata("t+1")
        assert v != before or a == CRC and False or v != before


# req: REQ-23, REQ-24, REQ-25, REQ-26, REQ-27
@cocotb.test()
async def test_bus_unmapped_and_ro(dut):
    b = await setup(dut)
    rng = _rng()
    b.usr = 0x0BADF00D
    await b.cycle()
    await b.write(SCRATCH, 0x1234ABCD)
    await b.write(TAIL, 2)
    await b.write(PUSH4, 0x01020304)
    await b.write(PUSH4, 0x05060708)
    base = await b.snapshot("base")
    for a in UNMAPPED:
        assert await b.read(a, hold=3, label="unmapped") == 0
    for a in UNMAPPED:
        for v in (M32, rng.getrandbits(32), 1):
            await b.write(a, v)
    s = await b.snapshot("after unmapped writes")
    assert s == base
    for a in (ID, BUILD, CRC, BYTES, BUSY):
        for v in (M32, 0, rng.getrandbits(32)):
            await b.write(a, v)
    s = await b.snapshot("after RO writes")
    assert s == base
    assert base["id"] == 0x20930001 and base["build"] == 0x0BADF00D
    assert base["bytes"] == 8 and base["busy"] == 2 and base["scratch"] == 0x1234ABCD
    # hold: h_rdata keeps its value over many idle clocks until the next h_re
    await b.cycle(re=1, addr=SCRATCH)
    await b.cycle()
    v = b.check_rdata("hold0")
    for _ in range(12):
        await b.cycle()
        assert b.check_rdata("hold") == v
    # writes (incl. pushes) in the hold window do not move h_rdata
    for a in (PUSH4, SCRATCH, TAIL):
        await b.write(a, rng.getrandbits(32))
        assert b.check_rdata("hold after write") == v


# req: REQ-28, REQ-29
@cocotb.test()
async def test_counters_wide(dut):
    # 66000 consecutive PUSH4: BUSY_CYCLES passes 2^16, BYTE_COUNT passes 2^18, so any narrower
    # counter is caught. The 2^32 wrap itself needs 2^30 clocks and is not reachable in simulation;
    # the model's modulo-2^32 behaviour is the reference and the wrap is covered by analysis of the
    # RTL width (see testplan replan).
    b = await setup(dut)
    rng = _rng()
    await b.write(CTRL, 1)
    w = rng.getrandbits(32)
    for i in range(66000):
        await b.cycle(we=1, addr=PUSH4, wdata=w)
        w = (w * 1664525 + 1013904223) & M32
    s = await b.snapshot("wide")
    assert s["busy"] == 66000 and s["bytes"] == 264000


# req: REQ-32
@cocotb.test()
async def test_leds_sfp(dut):
    b = await setup(dut)
    if hasattr(dut, "sfp_tx_disable"):
        assert int(dut.sfp_tx_disable.value) == 1
    await b.cycle()
    assert (int(dut.led_o.value) >> 1) & 1 == 0
    await b.write(TAIL, 0)
    await b.write(PUSH_N, 5)
    await b.write(PUSH4, 0x01020304)
    await b.cycle()
    await b.cycle()
    assert (int(dut.led_o.value) >> 1) & 1 == 1
    await b.write(CTRL, 1)
    await b.cycle()
    assert (int(dut.led_o.value) >> 1) & 1 == 1  # push seen since reset stays set
    if hasattr(dut, "sfp_tx_disable"):
        assert int(dut.sfp_tx_disable.value) == 1
    await b.reset()
    assert (int(dut.led_o.value) >> 1) & 1 == 0
    await b.write(TAIL, 1)
    await b.write(PUSH_N, 5)
    await b.cycle()
    await b.cycle()
    assert (int(dut.led_o.value) >> 1) & 1 == 1


# req: REQ-04, REQ-08, REQ-03
@cocotb.test()
async def test_reset_midstream(dut):
    b = await setup(dut)
    rng = _rng()
    await b.write(SCRATCH, 0x77777777)
    await b.write(TAIL, 3)
    for _ in range(6):
        await b.write(PUSH4, rng.getrandbits(32))
    # reset with a write in the same clock: reset wins
    await b.cycle(rst=1, we=1, addr=SCRATCH, wdata=0x55)
    await b.cycle(rst=1)
    await b.cycle()
    s = await b.snapshot("after reset")
    assert s["scratch"] == 0 and s["crc"] == 0 and s["bytes"] == 0 and s["busy"] == 0
    assert s["tail"] == 0
    await b.send_msg(bytes(range(11)), rng)


# req: REQ-01, REQ-03, REQ-05, REQ-06, REQ-07, REQ-10, REQ-13, REQ-14, REQ-22, REQ-23, REQ-24, REQ-25, REQ-26, REQ-27
@cocotb.test()
async def test_random_bus_traffic(dut):
    b = await setup(dut)
    rng = _rng()
    addrs = [ID, BUILD, SCRATCH, CTRL, PUSH4, PUSH_N, TAIL, CRC, BYTES, BUSY] + UNMAPPED
    for it in range(3000):
        if rng.random() < 0.01:
            b.usr = rng.getrandbits(32)
        r = rng.random()
        if r < 0.45:
            a = rng.choice(addrs)
            if a == CTRL and rng.random() < 0.9:
                v = rng.getrandbits(32) & ~1
            else:
                v = rng.choice([0, M32, rng.getrandbits(32), rng.getrandbits(8)])
            if a in (PUSH4, PUSH_N) and rng.random() < 0.7:
                await b.cycle(we=1, addr=a, wdata=rng.getrandbits(32))
            else:
                await b.cycle(we=1, addr=a, wdata=v)
        elif r < 0.55:
            await b.cycle()
        else:
            a = rng.choice(addrs)
            await b.read(a, hold=rng.randint(0, 2), rng=rng if rng.random() < 0.5 else None,
                         label=f"rand{it}")
    await b.snapshot("final")
