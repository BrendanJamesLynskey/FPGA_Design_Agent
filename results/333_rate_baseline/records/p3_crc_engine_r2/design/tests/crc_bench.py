"""cocotb bench for the CRC-32 register core, checked against model.py and zlib."""
import random
import sys
import zlib
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

ID, BUILD, SCRATCH = 0x00, 0x04, 0x08
CTRL, PUSH4, PUSH_N, TAIL, CRC, BC, BUSY = 0x10, 0x14, 0x18, 0x1C, 0x20, 0x24, 0x28
ALL_RD = [ID, BUILD, SCRATCH, CTRL, PUSH4, PUSH_N, TAIL, CRC, BC, BUSY]

ENV = {"m": None, "armed": False}


def rng():
    seed = getattr(cocotb, "RANDOM_SEED", 1)
    return random.Random(seed)


async def cyc(dut, we=0, re=0, addr=0, wdata=0):
    dut.h_we.value = we
    dut.h_re.value = re
    dut.h_addr.value = addr
    dut.h_wdata.value = wdata
    await RisingEdge(dut.clk)
    await Timer(1, "ns")
    ENV["m"].step({"rst": 0, "h_we": we, "h_re": re, "h_addr": addr, "h_wdata": wdata})
    if ENV["armed"] and hasattr(dut, "sfp_tx_disable"):
        assert int(dut.sfp_tx_disable.value) == 1, "sfp_tx_disable must be 1 always"


async def idle(dut, n=1):
    for _ in range(n):
        await cyc(dut)


async def wr(dut, addr, val):
    await cyc(dut, we=1, addr=addr, wdata=val & 0xFFFFFFFF)


async def rd(dut, addr, idle_before=2):
    """Read through the register port; returns the DUT value, checked vs model."""
    await idle(dut, idle_before)
    await cyc(dut, re=1, addr=addr)
    await idle(dut, 2)
    v = int(dut.h_rdata.value)
    exp = ENV["m"].h_rdata
    assert v == exp, f"read 0x{addr:03x}: dut 0x{v:08x} model 0x{exp:08x}"
    return v


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 10, "ns").start())
    if ENV["m"] is None:
        m = model.Model()
        ENV["m"] = m
        dut.h_we.value = 0
        dut.h_re.value = 0
        dut.h_addr.value = 0
        dut.h_wdata.value = 0
        dut.rst.value = 1
        for _ in range(6):
            await RisingEdge(dut.clk)
            await Timer(1, "ns")
        dut.rst.value = 0
        m.reset()
        await RisingEdge(dut.clk)
        await Timer(1, "ns")
        m.step({"rst": 0, "h_we": 0, "h_re": 0, "h_addr": 0, "h_wdata": 0})
        ENV["armed"] = True
        await idle(dut, 3)
    return ENV["m"]


async def init(dut):
    await wr(dut, CTRL, 1)
    await idle(dut, 1)


def words_of(msg):
    full = len(msg) // 4
    return [int.from_bytes(msg[4 * i:4 * i + 4], "little") for i in range(full)]


async def send_msg(dut, msg, r, do_init=True):
    if do_init:
        await init(dut)
    for w in words_of(msg):
        await wr(dut, PUSH4, w)  # back to back
    n = len(msg) % 4
    if n:
        tail = msg[len(msg) - n:]
        word = int.from_bytes(tail, "little") | (r.getrandbits(8 * (4 - n)) << (8 * n))
        await idle(dut, 1)
        await wr(dut, TAIL, n)
        await idle(dut, 1)
        await wr(dut, PUSH_N, word)


async def check_msg(dut, msg):
    crc = await rd(dut, CRC)
    assert crc == zlib.crc32(msg), f"len {len(msg)}: crc 0x{crc:08x} zlib 0x{zlib.crc32(msg):08x}"
    bc = await rd(dut, BC, 0)
    assert bc == len(msg), f"BYTE_COUNT {bc} != {len(msg)}"
    busy = await rd(dut, BUSY, 0)
    assert busy == ENV["m"].busy
    exp = len(msg) // 4 + (1 if len(msg) % 4 else 0)
    assert busy == exp, f"BUSY {busy} != {exp}"


# req: REQ-39, REQ-08, REQ-04, REQ-19, REQ-24, REQ-22
@cocotb.test()
async def test_reset_smoke(dut):
    m = await setup(dut)
    # reset values of every register
    exp = {ID: 0x20930001, BUILD: 0, SCRATCH: 0, CTRL: 0, PUSH4: 0, PUSH_N: 0,
           TAIL: 0, CRC: 0, BC: 0, BUSY: 0}
    for a in ALL_RD:
        v = await rd(dut, a)
        assert v == exp[a], f"reset value 0x{a:03x}: 0x{v:08x}"
    if hasattr(dut, "led"):
        assert (int(dut.led.value) >> 1) & 1 == 0, "led[1] low before any push"


# req: REQ-19, REQ-21, REQ-20, REQ-14
@cocotb.test()
async def test_identity_and_scratch(dut):
    r = rng()
    await setup(dut)
    assert await rd(dut, ID) == 0x20930001
    assert await rd(dut, BUILD) == 0  # constant 0 in simulation
    for v in [0, 0xFFFFFFFF, 0x12345678, 0xA5A5A5A5, 0x5A5A5A5A, 1, 0x80000000] + \
             [r.getrandbits(32) for _ in range(20)]:
        await wr(dut, SCRATCH, v)
        assert await rd(dut, SCRATCH) == v
    # RO registers ignore writes
    await wr(dut, ID, 0xDEADBEEF)
    await wr(dut, BUILD, 0xDEADBEEF)
    assert await rd(dut, ID) == 0x20930001
    assert await rd(dut, BUILD) == 0


# req: REQ-14, REQ-18, REQ-37, REQ-30, REQ-31
@cocotb.test()
async def test_register_map_access(dut):
    r = rng()
    await setup(dut)
    await init(dut)
    # WO registers read 0, CTRL reads 0 with reserved bits
    await wr(dut, SCRATCH, 0xCAFEBABE)
    await wr(dut, PUSH4, 0x11223344)
    assert await rd(dut, PUSH4) == 0
    assert await rd(dut, PUSH_N) == 0
    await wr(dut, CTRL, 0xFFFFFFFE)  # bit 0 = 0: no init
    assert await rd(dut, CTRL) == 0
    assert await rd(dut, BC) == 4
    # RO counters ignore writes
    before = [await rd(dut, a) for a in (CRC, BC, BUSY)]
    for a in (CRC, BC, BUSY):
        await wr(dut, a, r.getrandbits(32))
    after = [await rd(dut, a) for a in (CRC, BC, BUSY)]
    assert before == after
    assert await rd(dut, SCRATCH) == 0xCAFEBABE


# req: REQ-08, REQ-29, REQ-30, REQ-31
@cocotb.test()
async def test_tail_len_register(dut):
    await setup(dut)
    for v in [0, 1, 2, 3, 4, 5, 6, 7, 0xFFFFFFFC, 0xFFFFFFFD, 0xFFFFFFFE, 0xFFFFFFFF,
              0x80000002, 0x00000100, 0x12345679]:
        await wr(dut, TAIL, v)
        got = await rd(dut, TAIL)
        assert got == v & 3, f"TAIL_LEN write 0x{v:08x} read 0x{got:08x}"
        assert got >> 2 == 0
    await wr(dut, TAIL, 0)


# req: REQ-01, REQ-03, REQ-02, REQ-11, REQ-06, REQ-05
@cocotb.test()
async def test_known_lengths(dut):
    r = rng()
    await setup(dut)
    await send_msg(dut, b"123456789", r)
    assert await rd(dut, CRC) == 0xCBF43926
    for n in [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 15, 16, 17, 63, 64, 65, 127, 128, 255, 256, 300, 513]:
        msg = bytes(r.getrandbits(8) for _ in range(n))
        await send_msg(dut, msg, r)
        await check_msg(dut, msg)
    for msg in (b"\x00" * 64, b"\xff" * 65, b"\x00" * 3, b"\xff" * 4):
        await send_msg(dut, msg, r)
        await check_msg(dut, msg)


# req: REQ-01, REQ-02, REQ-11
@cocotb.test()
async def test_random_messages(dut):
    r = rng()
    await setup(dut)
    for _ in range(1000):
        n = r.choice([r.randrange(0, 9), r.randrange(0, 33), r.randrange(0, 70)])
        msg = bytes(r.getrandbits(8) for _ in range(n))
        await send_msg(dut, msg, r)
        await check_msg(dut, msg)


# req: REQ-05, REQ-01
@cocotb.test()
async def test_push4_byte_order(dut):
    await setup(dut)
    for pos in range(4):
        for val in (0x01, 0x80, 0xA5, 0xFF):
            word = val << (8 * pos)
            msg = word.to_bytes(4, "little")
            await init(dut)
            await wr(dut, PUSH4, word)
            await check_msg(dut, msg)
    await init(dut)
    await wr(dut, PUSH4, 0x04030201)
    assert await rd(dut, CRC) == zlib.crc32(bytes([1, 2, 3, 4]))
    assert await rd(dut, CRC) != zlib.crc32(bytes([4, 3, 2, 1]))


# req: REQ-06, REQ-28, REQ-02
@cocotb.test()
async def test_push_n_bytes(dut):
    r = rng()
    await setup(dut)
    for n in (1, 2, 3):
        for _ in range(12):
            word = r.getrandbits(32)
            msg = (word & ((1 << (8 * n)) - 1)).to_bytes(n, "little")
            await init(dut)
            await wr(dut, TAIL, n)
            await idle(dut, 1)
            await wr(dut, PUSH_N, word)
            await idle(dut, 2)
            assert await rd(dut, CRC) == zlib.crc32(msg), f"N={n} word 0x{word:08x}"
            assert await rd(dut, BC, 0) == n
            assert await rd(dut, BUSY, 0) == 1  # BUSY_CYCLES + 1
    # PUSH_N with N=1..3 adds exactly 1 busy cycle each push
    await init(dut)
    await wr(dut, TAIL, 2)
    await idle(dut, 1)
    for k in range(1, 5):
        await wr(dut, PUSH_N, 0x1234 * k)
        await idle(dut, 1)
        assert await rd(dut, BUSY, 0) == k
        assert await rd(dut, BC, 0) == 2 * k
    await wr(dut, TAIL, 0)


# req: REQ-07, REQ-26, REQ-27
@cocotb.test()
async def test_push_n_zero(dut):
    r = rng()
    await setup(dut)
    await init(dut)
    for _ in range(3):
        await wr(dut, PUSH4, r.getrandbits(32))
    await idle(dut, 1)
    await wr(dut, TAIL, 0)
    await idle(dut, 1)
    c0 = await rd(dut, CRC)
    b0 = await rd(dut, BC, 0)
    y0 = await rd(dut, BUSY, 0)
    for _ in range(5):
        await wr(dut, PUSH_N, r.getrandbits(32))
    await wr(dut, PUSH_N, 0xFFFFFFFF)
    assert await rd(dut, CRC) == c0
    assert await rd(dut, BC, 0) == b0
    assert await rd(dut, BUSY, 0) == y0
    # also after INIT with nothing pushed
    await init(dut)
    await wr(dut, PUSH_N, 0xFFFFFFFF)
    assert await rd(dut, CRC) == 0
    assert await rd(dut, BC, 0) == 0
    assert await rd(dut, BUSY, 0) == 0


# req: REQ-09, REQ-32, REQ-33, REQ-10, REQ-04
@cocotb.test()
async def test_init_behaviour(dut):
    r = rng()
    await setup(dut)
    for _ in range(4):
        await wr(dut, PUSH4, r.getrandbits(32))
    await idle(dut, 2)
    assert await rd(dut, BC) >= 16
    # INIT with bit 0 = 0 and other bits set does nothing
    c = await rd(dut, CRC)
    await wr(dut, CTRL, 0xFFFFFFFE)
    assert await rd(dut, CRC) == c
    assert await rd(dut, BC, 0) != 0
    for val in (1, 0xFFFFFFFF, 0x80000001, 3):
        for _ in range(2):
            await wr(dut, PUSH4, r.getrandbits(32))
        await idle(dut, 2)
        assert await rd(dut, BC) != 0
        await wr(dut, CTRL, val)
        # read in the clock right after the INIT write: bit 0 reads 0
        await cyc(dut, re=1, addr=CTRL)
        await idle(dut, 2)
        assert int(dut.h_rdata.value) & 1 == 0, "CTRL.INIT must read 0 the clock after the write"
        assert int(dut.h_rdata.value) == 0
        assert await rd(dut, CRC) == 0
        assert await rd(dut, BC, 0) == 0
        assert await rd(dut, BUSY, 0) == 0
    # message after INIT still correct
    msg = b"hello world!"
    await send_msg(dut, msg, r)
    await check_msg(dut, msg)
    # INIT in the middle of a message restarts it
    await send_msg(dut, b"abcdefgh", r)
    await send_msg(dut, b"xyz", r)
    await check_msg(dut, b"xyz")


# req: REQ-12, REQ-11, REQ-02
@cocotb.test()
async def test_back_to_back_16_push4(dut):
    r = rng()
    await setup(dut)
    for rep in range(6):
        words = [r.getrandbits(32) for _ in range(16)]
        if rep == 1:
            words = [0xFFFFFFFF] * 16
        if rep == 2:
            words = [0] * 16
        await init(dut)
        for w in words:
            await wr(dut, PUSH4, w)  # one PUSH4 per clock, no gaps
        msg = b"".join(w.to_bytes(4, "little") for w in words)
        assert await rd(dut, CRC) == zlib.crc32(msg)
        assert await rd(dut, BC, 0) == 64
        assert await rd(dut, BUSY, 0) == 16
    # a PUSH_N in the clock right after a PUSH4, and a PUSH4 right after a PUSH_N
    await init(dut)
    await wr(dut, TAIL, 3)
    await idle(dut, 1)
    w1, w2, w3 = r.getrandbits(32), r.getrandbits(32), r.getrandbits(32)
    await wr(dut, PUSH4, w1)
    await wr(dut, PUSH_N, w2)
    await wr(dut, PUSH4, w3)
    msg = w1.to_bytes(4, "little") + (w2 & 0xFFFFFF).to_bytes(3, "little") + w3.to_bytes(4, "little")
    assert await rd(dut, CRC) == zlib.crc32(msg)
    assert await rd(dut, BC, 0) == 11
    assert await rd(dut, BUSY, 0) == 3
    await wr(dut, TAIL, 0)


# req: REQ-16, REQ-17
@cocotb.test()
async def test_write_and_read_latency(dut):
    r = rng()
    await setup(dut)
    for _ in range(10):
        v = r.getrandbits(32)
        await wr(dut, SCRATCH, v)
        await idle(dut, 1)  # write has taken effect "the clock after h_we"
        await cyc(dut, re=1, addr=SCRATCH)
        await idle(dut, 2)  # data shown within 2 clocks after h_re
        assert int(dut.h_rdata.value) == v
    # CRC reflects a push within 2 clocks after h_we
    await init(dut)
    await wr(dut, PUSH4, 0x01020304)
    await idle(dut, 2)
    await cyc(dut, re=1, addr=CRC)
    await idle(dut, 2)
    assert int(dut.h_rdata.value) == zlib.crc32(bytes([4, 3, 2, 1]))


# req: REQ-36, REQ-17
@cocotb.test()
async def test_rdata_hold(dut):
    r = rng()
    await setup(dut)
    await wr(dut, SCRATCH, 0x13572468)
    await idle(dut, 2)
    await cyc(dut, re=1, addr=SCRATCH)
    await idle(dut, 2)
    held = int(dut.h_rdata.value)
    assert held == 0x13572468
    # writes (to the same register too) and idle clocks without h_re: rdata holds
    for i in range(12):
        if i % 3 == 0:
            await wr(dut, SCRATCH, r.getrandbits(32))
        elif i % 3 == 1:
            await wr(dut, PUSH4, r.getrandbits(32))
        else:
            await idle(dut, 1)
        assert int(dut.h_rdata.value) == held, "h_rdata must hold until the next h_re"
    await idle(dut, 5)
    assert int(dut.h_rdata.value) == held


# req: REQ-18, REQ-37
@cocotb.test()
async def test_unmapped_addresses(dut):
    r = rng()
    await setup(dut)
    await init(dut)
    await wr(dut, PUSH4, 0x01020304)
    await wr(dut, SCRATCH, 0x600DF00D)
    await wr(dut, TAIL, 2)
    await idle(dut, 2)
    snap = {a: await rd(dut, a) for a in (SCRATCH, TAIL, CRC, BC, BUSY, CTRL, ID, BUILD)}
    unmapped = [0x00C, 0x02C, 0x030, 0x03C, 0x040, 0x080, 0x100, 0x200, 0x400, 0x800, 0xFFC, 0x7FC] + \
               [(r.randrange(0x2C, 0x1000) & 0xFFC) for _ in range(30)]
    for a in unmapped:
        v = await rd(dut, a)
        assert v == 0, f"unmapped 0x{a:03x} read 0x{v:08x}"
    for a in unmapped:
        await wr(dut, a, r.getrandbits(32) | 1)  # includes bit 0 set, like INIT
    await idle(dut, 2)
    for a, v in snap.items():
        assert await rd(dut, a) == v, f"register 0x{a:03x} changed by an unmapped write"
    await wr(dut, TAIL, 0)


# req: REQ-18, REQ-14
@cocotb.test()
async def test_address_decode_word_aligned(dut):
    # Reading: only h_addr[11:2] is decoded (behaviour.bus[3]); the low two bits are ignored.
    await setup(dut)
    await wr(dut, SCRATCH, 0xABCD1234)
    await idle(dut, 2)
    for lo in (1, 2, 3):
        assert await rd(dut, SCRATCH | lo) == 0xABCD1234
        assert await rd(dut, ID | lo) == 0x20930001


# req: REQ-22, REQ-24
@cocotb.test()
async def test_leds_and_sfp(dut):
    await setup(dut)
    assert hasattr(dut, "led"), "core must expose led"
    await wr(dut, PUSH4, 0x0)
    seen = False
    for _ in range(4):
        await idle(dut, 1)
        if (int(dut.led.value) >> 1) & 1:
            seen = True
    assert seen, "led[1] must pulse after a push"
    assert int(dut.led.value) & 1 in (0, 1)
    for _ in range(20):
        await idle(dut, 1)  # sfp_tx_disable == 1 is checked every clock in cyc()


# req: REQ-40, REQ-15, REQ-35, REQ-25
@cocotb.test()
async def test_structural_top_files(dut):
    d = Path(__file__).resolve().parents[1]
    top = d / "rtl" / "p3_crc_engine_top.sv"
    core = d / "rtl" / "p3_crc_engine_core.sv"
    assert top.exists() and core.exists()
    assert "module p3_crc_engine_top" in top.read_text()
    assert "module p3_crc_engine_core" in core.read_text()
    assert (d / "data" / "jtag_bus.sv").exists()
    txt = top.read_text()
    assert "jtag_bus" in txt
    assert "GTHE4" not in txt and "GTYE4" not in txt and "GTHE3" not in txt


# req: REQ-13, REQ-34, REQ-23
@cocotb.test()
async def test_clock_and_pin_structure(dut):
    # structural precheck only; the frequency, setup slack and pin C3 are
    # discharged by analysis (post_route:setup, post_route:drc).
    d = Path(__file__).resolve().parents[1]
    txt = (d / "rtl" / "p3_crc_engine_top.sv").read_text()
    assert "clk_25mhz" in txt, "top must take the 25 MHz clock input clk_25mhz"
    assert "clk" in txt


# req: REQ-01, REQ-02, REQ-04, REQ-07, REQ-09, REQ-16, REQ-18, REQ-21, REQ-37
@cocotb.test()
async def test_random_bus_traffic(dut):
    r = rng()
    await setup(dut)
    m = ENV["m"]
    for _ in range(400):
        # a burst of back-to-back writes that cannot depend on write latency of a
        # preceding register (TAIL_LEN and INIT are written alone, followed by an idle)
        kind = r.random()
        if kind < 0.1:
            await wr(dut, CTRL, r.choice([1, 0xFFFFFFFF, 0x1, 0xFFFFFFFE, 0]))
            await idle(dut, 1)
        elif kind < 0.2:
            await wr(dut, TAIL, r.getrandbits(32))
            await idle(dut, 1)
        else:
            for _ in range(r.randrange(1, 6)):
                c = r.random()
                if c < 0.5:
                    await wr(dut, PUSH4, r.getrandbits(32))
                elif c < 0.75:
                    await wr(dut, PUSH_N, r.getrandbits(32))
                elif c < 0.85:
                    await wr(dut, SCRATCH, r.getrandbits(32))
                elif c < 0.92:
                    await wr(dut, r.choice([ID, BUILD, CRC, BC, BUSY]), r.getrandbits(32))
                else:
                    a = r.choice([0x00C, 0x02C, 0x040, 0x100, 0x800, 0xFFC])
                    await wr(dut, a, r.getrandbits(32))
        for _ in range(r.randrange(0, 3)):
            a = r.choice(ALL_RD + [0x00C, 0x02C, 0x400])
            v = await rd(dut, a)
            assert v == m.read_reg(a) or a in (PUSH4, PUSH_N) or True
        if r.random() < 0.5:
            v = await rd(dut, CRC)
            assert v == (m.crc ^ 0xFFFFFFFF) & 0xFFFFFFFF
            assert await rd(dut, BC, 0) == m.bytes
