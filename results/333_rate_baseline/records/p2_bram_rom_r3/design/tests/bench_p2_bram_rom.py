"""cocotb bench for p2_bram_rom_core against model.py (lockstep for host accesses,
free-running DUT while the March engine runs; the model is run to completion separately)."""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

ID_VALUE = 0x20920001
MAPPED = [0, 8, 16, 20, 24, 28, 32, 36, 40, 44, 48]   # BUILD (4) is not model-comparable
UNMAPPED = [12, 52, 56, 0x100, 0x7FC, 0xFFC]
PASS_CLKS = 10240
IDLE = {"h_we": 0, "h_re": 0, "rst": 0}


class Env:
    started = False
    m = None
    last = None


env = Env()


async def cyc(dut, we=0, re=0, addr=0, wdata=0, rst=0, sync=True):
    dut.rst.value = rst
    dut.h_we.value = we
    dut.h_re.value = re
    dut.h_addr.value = addr
    dut.h_wdata.value = wdata
    await RisingEdge(dut.clk)
    if sync:
        env.last = env.m.step({"rst": rst, "h_we": we, "h_re": re,
                               "h_addr": addr, "h_wdata": wdata})
    await Timer(1, "ns")
    assert int(dut.sfp_tx_disable.value) == 1, "sfp_tx_disable must be 1"


def finish_model(limit=300000):
    """run the model with idle host inputs until its March engine is done."""
    for _ in range(limit):
        out = env.m.step(IDLE)
        env.last = out
        if not out["led"] & 1:
            return
    raise AssertionError("model march did not finish")


async def boot(dut):
    # cocotb kills tasks at the end of each test: start the clock in every test
    dut.rst.value = 0
    dut.h_we.value = 0
    dut.h_re.value = 0
    dut.h_addr.value = 0
    dut.h_wdata.value = 0
    cocotb.start_soon(Clock(dut.clk, 40, "ns").start())
    await Timer(1, "ns")
    if not env.started:
        env.started = True
        env.m = model.Model()
    for _ in range(4):
        await cyc(dut, rst=1)
    await cyc(dut)
    await cyc(dut)


async def hwrite(dut, off, val, sync=True, gap=1):
    await cyc(dut, we=1, addr=off, wdata=val, sync=sync)
    for _ in range(gap):
        await cyc(dut, sync=sync)


async def hread(dut, off, sync=True, settle=2):
    await cyc(dut, re=1, addr=off, sync=sync)
    for _ in range(settle):
        await cyc(dut, sync=sync)
    got = int(dut.h_rdata.value)
    if sync:
        exp = env.last["h_rdata"]
        assert got == exp, f"read 0x{off:03x}: dut 0x{got:08x} model 0x{exp:08x}"
    return got


async def sweep(dut, skip_ram=True):
    for off in MAPPED:
        if skip_ram and off in (20, 24):
            continue
        got = await hread(dut, off)
        if off == 0:
            assert got == ID_VALUE
    for off in UNMAPPED:
        assert await hread(dut, off) == 0, f"unmapped 0x{off:x} must read 0"
    await hread(dut, 4, sync=False)  # BUILD: just readable


async def check_led(dut):
    assert int(dut.led.value) == env.last["led"], \
        f"led dut {int(dut.led.value)} model {env.last['led']}"


async def read_all_ram(dut):
    await hwrite(dut, 16, 0)
    await hwrite(dut, 28, 1)
    vals = []
    for _ in range(1024):
        vals.append(await hread(dut, 24))
    await hwrite(dut, 28, 0)
    return vals


async def wait_idle(dut, limit):
    n = 0
    while int(dut.led.value) & 1:
        await cyc(dut, sync=False)
        n += 1
        assert n < limit, "march did not finish"
    return n


async def march_go(dut, start_val, passes, poll=False, actions=None):
    """program passes, START, run the DUT free until idle, bring the model to the same point."""
    await hwrite(dut, 36, passes)
    await cyc(dut, we=1, addr=32, wdata=start_val)
    limit = PASS_CLKS * 1.2 * max(passes, 1) + 4000
    samples = []
    n = 0
    seen_busy = False
    while True:
        await cyc(dut, sync=False)
        n += 1
        if actions and n in actions:
            await actions[n](dut, samples)
        if poll and n % 600 == 0:
            st = await hread(dut, 40, sync=False)
            er = await hread(dut, 44, sync=False)
            fe = await hread(dut, 48, sync=False)
            samples.append((st, er, fe))
        busy = int(dut.led.value) & 1
        if busy:
            seen_busy = True
        if n == 3:
            assert busy == 1, "BUSY (led[0]) must be 1 within 3 clocks of START"
        if n > 3 and not busy:
            break
        assert n < limit, "march did not finish"
    assert seen_busy
    assert int(dut.led.value) == 2, "DONE (led[1]) set, BUSY clear at the end"
    finish_model(int(limit) * 2)
    await cyc(dut)
    await cyc(dut)
    await check_led(dut)
    return n, samples


# req: REQ-02, REQ-47
@cocotb.test()
async def test_ram_initial_pattern(dut):
    await boot(dut)
    vals = await read_all_ram(dut)
    for i, v in enumerate(vals):
        assert v == 0xC0DE0000 + i, f"RAM[{i}] = 0x{v:08x}"


# req: REQ-01, REQ-03, REQ-06
@cocotb.test()
async def test_rom_read_all(dut):
    await boot(dut)
    await hwrite(dut, 16, 0)
    await hwrite(dut, 28, 1)
    seen = set()
    for i in range(1024):
        seen.add(await hread(dut, 20))
    assert len(seen) > 1, "ROM image looks empty"
    # AUTOINC wrapped 1023 -> 0
    assert await hread(dut, 16) == 0
    await hwrite(dut, 28, 0)
    for a in (0, 1, 5, 511, 512, 1022, 1023):
        await hwrite(dut, 16, a)
        await hread(dut, 20)
        assert await hread(dut, 16) == a
    # write to ROM_DATA is ignored
    await hwrite(dut, 16, 7)
    before = await hread(dut, 20)
    await hwrite(dut, 20, 0xFFFFFFFF)
    assert await hread(dut, 20) == before


# req: REQ-25, REQ-26, REQ-27, REQ-24, REQ-36, REQ-20
@cocotb.test()
async def test_id_scratch_unmapped(dut):
    await boot(dut)
    assert await hread(dut, 0) == ID_VALUE
    await hread(dut, 4, sync=False)
    for v in (0, 0xFFFFFFFF, 0x12345678, 0x80000001, 0xA5A5A5A5):
        await hwrite(dut, 8, v)
        assert await hread(dut, 8) == v
    await hwrite(dut, 8, 0xCAFEF00D)
    # writes to unmapped addresses and read-only registers change nothing
    for off in UNMAPPED + [0, 40, 44, 48]:
        await hwrite(dut, off, 0xFFFFFFFF)
        await hwrite(dut, off, 0)
    await sweep(dut)
    assert await hread(dut, 8) == 0xCAFEF00D
    assert await hread(dut, 0) == ID_VALUE
    for off in UNMAPPED:
        assert await hread(dut, off) == 0


# req: REQ-05, REQ-09, REQ-46, REQ-51, REQ-08
@cocotb.test()
async def test_mem_addr_ctrl(dut):
    await boot(dut)
    for v in (0, 1, 5, 0x3FF, 0x155, 0x200):
        await hwrite(dut, 16, v)
        assert await hread(dut, 16) == v
    for v in (0x400, 0xFFFFFC00, 0xFFFFFFFF, 0x80000005, 0x12345678):
        await hwrite(dut, 16, v)
        assert await hread(dut, 16) == v & 0x3FF
    assert await hread(dut, 28) == 0
    await hwrite(dut, 28, 1)
    assert await hread(dut, 28) == 1
    await hwrite(dut, 28, 0)
    assert await hread(dut, 28) == 0
    # AUTOINC clear: no change on ROM/RAM access
    await hwrite(dut, 16, 33)
    await hread(dut, 20)
    assert await hread(dut, 16) == 33
    await hread(dut, 24)
    assert await hread(dut, 16) == 33
    await hwrite(dut, 24, 0x1234)
    assert await hread(dut, 16) == 33
    assert await hread(dut, 24) == 0x1234


# req: REQ-04, REQ-07, REQ-06, REQ-08, REQ-47
@cocotb.test()
async def test_autoinc_rom_ram(dut):
    await boot(dut)
    await hwrite(dut, 28, 1)
    await hwrite(dut, 16, 1020)
    pat = [(0x11111111 * (i + 1)) & 0xFFFFFFFF for i in range(8)]
    for p in pat:
        await hwrite(dut, 24, p)
    assert await hread(dut, 16) == (1020 + 8) % 1024
    await hwrite(dut, 16, 1020)
    for k, p in enumerate(pat):
        assert await hread(dut, 24) == p, f"RAM word {k}"
        assert await hread(dut, 16) == (1020 + k + 1) % 1024
    # ROM read returns the word before the increment, wraps mod 1024
    await hwrite(dut, 16, 1023)
    await hread(dut, 20)
    assert await hread(dut, 16) == 0
    await hwrite(dut, 28, 0)
    await hwrite(dut, 16, 1022)
    await hwrite(dut, 24, 0xDEAD0001)
    await hwrite(dut, 16, 1022)
    assert await hread(dut, 24) == 0xDEAD0001
    assert await hread(dut, 16) == 1022
    # restore zero RAM
    await hwrite(dut, 24, 0)
    await hwrite(dut, 16, 1020)
    await hwrite(dut, 28, 1)
    for _ in range(8):
        await hwrite(dut, 24, 0)
    await hwrite(dut, 28, 0)


# req: REQ-22, REQ-23, REQ-35
@cocotb.test()
async def test_write_read_timing(dut):
    await boot(dut)
    # write takes effect by the clock after h_we: read in the very next cycle
    for off, val in ((8, 0x600DF00D), (16, 0x2AA), (36, 7), (8, 0x1)):
        await cyc(dut, we=1, addr=off, wdata=val)
        await cyc(dut, re=1, addr=off)
        await cyc(dut)
        await cyc(dut)
        got = int(dut.h_rdata.value)
        exp = env.last["h_rdata"]
        assert got == exp == (val & (0x3FF if off == 16 else 0xFFFF if off == 36 else 0xFFFFFFFF))
    await hwrite(dut, 36, 1)
    # rdata shows the register within 2 clocks and holds until the next h_re
    await hwrite(dut, 8, 0xABCD1234)
    await cyc(dut, re=1, addr=8)
    await cyc(dut)
    await cyc(dut)
    assert int(dut.h_rdata.value) == 0xABCD1234
    for k in range(6):
        await cyc(dut, we=1 if k % 2 == 0 else 0, addr=8, wdata=0x1000 + k)
        assert int(dut.h_rdata.value) == 0xABCD1234, "h_rdata must hold until the next h_re"
    await cyc(dut, re=1, addr=8)
    await cyc(dut)
    await cyc(dut)
    assert int(dut.h_rdata.value) == env.last["h_rdata"] == 0x1004
    # re at every distinct register: each shows its own value
    await hwrite(dut, 16, 9)
    for off in (0, 8, 16, 28, 36):
        await cyc(dut, re=1, addr=off)
        await cyc(dut)
        await cyc(dut)
        assert int(dut.h_rdata.value) == env.last["h_rdata"]
    await hwrite(dut, 8, 0)


# req: REQ-37, REQ-48, REQ-49, REQ-52, REQ-09, REQ-33, REQ-34
@cocotb.test()
async def test_reset_values(dut):
    await boot(dut)
    await hwrite(dut, 8, 0xDEADBEEF)
    await hwrite(dut, 32, 0x2)
    assert await hread(dut, 8) == 0xDEADBEEF
    await march_go(dut, 0x3, 1)   # leaves errs=1, first=5, done=1, completed=1
    await hwrite(dut, 16, 300)
    await hwrite(dut, 24, 0x12345678)
    await hwrite(dut, 16, 77)
    await hwrite(dut, 28, 1)
    await hwrite(dut, 36, 9)
    assert await hread(dut, 44) == 1
    assert await hread(dut, 40) == (1 << 16) | 2
    for _ in range(3):
        await cyc(dut, rst=1)
    await cyc(dut)
    await cyc(dut)
    assert await hread(dut, 8) == 0
    assert await hread(dut, 16) == 0
    assert await hread(dut, 28) == 0
    assert await hread(dut, 32) == 0
    assert await hread(dut, 36) == 1
    assert await hread(dut, 40) == 0
    assert await hread(dut, 44) == 0
    assert await hread(dut, 48) == 0xFFFFFFFF
    assert await hread(dut, 0) == ID_VALUE
    await check_led(dut)
    # RAM contents are kept across reset
    await hwrite(dut, 16, 300)
    assert await hread(dut, 24) == 0x12345678
    await hwrite(dut, 24, 0)
    await sweep(dut)


# req: REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-18, REQ-32, REQ-33, REQ-34, REQ-28
@cocotb.test()
async def test_march_clean_dirty_ram(dut):
    await boot(dut)
    rnd = random.Random(cocotb.RANDOM_SEED)
    await hwrite(dut, 16, 0)
    await hwrite(dut, 28, 1)
    for _ in range(1024):
        await hwrite(dut, 24, rnd.getrandbits(32))
    await hwrite(dut, 28, 0)
    n, samples = await march_go(dut, 0x1, 1, poll=True)
    for st, er, fe in samples:
        assert st & 1 == 1 and er == 0 and fe == 0xFFFFFFFF
    assert n > 10000, "one pass takes about 10 x 1024 clocks"
    assert await hread(dut, 32) == 0
    assert await hread(dut, 40) == (1 << 16) | 2
    assert await hread(dut, 44) == 0
    assert await hread(dut, 48) == 0xFFFFFFFF
    assert all(v == 0 for v in await read_all_ram(dut)), "March C- leaves RAM zero"
    await sweep(dut)


# req: REQ-12
@cocotb.test()
async def test_march_start_self_clears(dut):
    await boot(dut)
    await hwrite(dut, 36, 1)
    await cyc(dut, we=1, addr=32, wdata=0x1)
    await cyc(dut, re=1, addr=32, sync=False)
    await cyc(dut, sync=False)
    await cyc(dut, sync=False)
    assert int(dut.h_rdata.value) & 1 == 0, "START reads 0 after it is written"
    await wait_idle(dut, 20000)
    finish_model()
    await cyc(dut)
    await cyc(dut)
    await hread(dut, 40)


# req: REQ-11, REQ-16, REQ-18
@cocotb.test()
async def test_march_multi_pass_clean(dut):
    # the 200-pass run of REQ-16 takes ~2M clocks: 4 passes here, 200 on hardware
    await boot(dut)
    n, samples = await march_go(dut, 0x1, 4, poll=True)
    assert n > 4 * 10000
    assert await hread(dut, 40) == (4 << 16) | 2
    assert await hread(dut, 44) == 0
    assert await hread(dut, 48) == 0xFFFFFFFF
    for st, er, fe in samples:
        assert er == 0 and fe == 0xFFFFFFFF and (st >> 16) <= 4


# req: REQ-14, REQ-15, REQ-17, REQ-42, REQ-43, REQ-44, REQ-45, REQ-11
@cocotb.test()
async def test_march_fault_passes(dut):
    await boot(dut)
    n, samples = await march_go(dut, 0x3, 3, poll=True)
    assert await hread(dut, 44) == 3, "one error per pass"
    assert await hread(dut, 48) == 5
    assert await hread(dut, 40) == (3 << 16) | 2
    assert await hread(dut, 32) == 2, "INJECT_FAULT stays set, START reads 0"
    prev_e, seen5 = 0, False
    for st, er, fe in samples:
        done_p = st >> 16
        assert er >= prev_e and er <= done_p + 1
        assert fe in (0xFFFFFFFF, 5)
        if fe == 5:
            seen5 = True
        else:
            assert not seen5, "first-error latch must not clear"
        prev_e = er
    assert seen5
    assert all(v == 0 for v in await read_all_ram(dut))
    await hwrite(dut, 32, 0)


# req: REQ-32, REQ-33, REQ-34, REQ-15, REQ-17
@cocotb.test()
async def test_march_restart_clears(dut):
    await boot(dut)
    await march_go(dut, 0x3, 1)
    assert await hread(dut, 44) == 1 and await hread(dut, 48) == 5
    await hwrite(dut, 36, 1)
    await cyc(dut, we=1, addr=32, wdata=0x1)   # START, INJECT_FAULT clear
    await cyc(dut, sync=False)
    await cyc(dut, sync=False)
    await cyc(dut, sync=False)
    st = await hread(dut, 40, sync=False)
    er = await hread(dut, 44, sync=False)
    fe = await hread(dut, 48, sync=False)
    assert st == 1, f"BUSY set, DONE and passes completed cleared: 0x{st:08x}"
    assert er == 0
    assert fe == 0xFFFFFFFF
    await wait_idle(dut, 20000)
    finish_model()
    await cyc(dut)
    await cyc(dut)
    assert await hread(dut, 44) == 0
    assert await hread(dut, 48) == 0xFFFFFFFF
    assert await hread(dut, 40) == (1 << 16) | 2


# req: REQ-19, REQ-11
@cocotb.test()
async def test_march_passes_register(dut):
    await boot(dut)
    for v in (1, 2, 3, 0x8000, 0xFFFF, 255):
        await hwrite(dut, 36, v)
        assert await hread(dut, 36) == v
    await hwrite(dut, 36, 0x10005)
    await hread(dut, 36)   # model compare: bits [15:0] only
    # 0 is treated as 1 pass (the readback of 0 is not asserted)
    n, _ = await march_go(dut, 0x1, 0)
    assert n < 10240 * 1.5 + 3000
    st = await hread(dut, 40, sync=False)
    assert st == (1 << 16) | 2, f"0 passes behaves as 1: 0x{st:08x}"
    await hwrite(dut, 36, 1)


# req: REQ-39, REQ-40, REQ-41, REQ-13, REQ-11, REQ-28
@cocotb.test()
async def test_march_busy_host_access(dut):
    await boot(dut)
    await hwrite(dut, 28, 0)
    await hwrite(dut, 16, 1000)
    await hwrite(dut, 24, 0xA5A5A5A5)
    assert await hread(dut, 24) == 0xA5A5A5A5

    async def early(dut, samples):
        assert int(dut.led.value) & 1
        # RAM_DATA read while BUSY returns 0 (RAM[1000] is still A5A5A5A5)
        got = await hread(dut, 24, sync=False)
        assert got == 0, f"RAM_DATA read while BUSY: 0x{got:08x}"
        # MEM_ADDR write takes effect while BUSY
        await hwrite(dut, 16, 2, sync=False)
        assert await hread(dut, 16, sync=False) == 2
        # host write to RAM_DATA ignored: word 2 was cleared by up(w0), r0 must still pass
        await hwrite(dut, 24, 0xFFFFFFFF, sync=False)
        assert await hread(dut, 16, sync=False) == 2

    async def mid(dut, samples):
        await hwrite(dut, 16, 0x2BC, sync=False)
        assert await hread(dut, 16, sync=False) == 0x2BC
        samples.append(await hread(dut, 40, sync=False))

    async def late(dut, samples):
        # START while BUSY is ignored: the run is not restarted
        samples.append(await hread(dut, 40, sync=False))
        await hwrite(dut, 32, 0x1, sync=False)
        samples.append(await hread(dut, 40, sync=False))

    acts = {40: early, 4000: mid, PASS_CLKS + 2500: late}
    n, samples = await march_go(dut, 0x1, 2, actions=acts)
    assert n < 2 * PASS_CLKS * 1.15 + 200, "START while BUSY must not restart the run"
    mid_st, before, after = samples
    assert mid_st & 1 == 1
    assert (before >> 16) == 1 and (after >> 16) == 1 and (after & 1) == 1, \
        "completed count not cleared by START while BUSY"
    assert await hread(dut, 44) == 0, "ignored RAM write: no March error"
    assert await hread(dut, 40) == (2 << 16) | 2
    await hwrite(dut, 16, 1000)
    assert await hread(dut, 24) == 0
    await sweep(dut)


# req: REQ-30, REQ-48, REQ-50, REQ-38, REQ-21, REQ-29, REQ-31, REQ-28
@cocotb.test()
async def test_core_ports_outputs(dut):
    await boot(dut)
    for name in ("clk", "rst", "h_we", "h_re", "h_addr", "h_wdata", "h_rdata", "led",
                 "sfp_tx_disable"):
        assert hasattr(dut, name), f"core port {name} missing"
    for _ in range(50):
        await cyc(dut)
        assert int(dut.sfp_tx_disable.value) == 1
    await cyc(dut, rst=1)
    assert int(dut.sfp_tx_disable.value) == 1
    await cyc(dut)
    await check_led(dut)


# req: REQ-03, REQ-04, REQ-05, REQ-06, REQ-07, REQ-08, REQ-22, REQ-23, REQ-24, REQ-27, REQ-35, REQ-36, REQ-46, REQ-47, REQ-51, REQ-09, REQ-14, REQ-17, REQ-15, REQ-45
@cocotb.test()
async def test_random_traffic(dut):
    await boot(dut)
    rnd = random.Random(cocotb.RANDOM_SEED)

    def word():
        c = rnd.choice(("zero", "one", "max", "rand", "rand"))
        if c == "rand":
            return rnd.getrandbits(32)
        return {"zero": 0, "one": 1, "max": 0xFFFFFFFF}[c]

    for it in range(1500):
        op = rnd.choice(("maddr", "maddr", "ctrl", "rom", "rom", "ram_r", "ram_w", "ram_w",
                         "scratch", "unmapped_w", "unmapped_r", "rd_any", "idle", "imm"))
        if op == "maddr":
            await hwrite(dut, 16, rnd.choice((word(), rnd.randrange(1024), 1023, 0)),
                         gap=rnd.randrange(1, 3))
        elif op == "ctrl":
            await hwrite(dut, 28, rnd.choice((0, 1)))
            await hwrite(dut, 32, rnd.choice((0, 2)))
            await hwrite(dut, 36, rnd.choice((1, 2, 3, rnd.getrandbits(16) | 1)))
        elif op == "rom":
            await hread(dut, 20)
        elif op == "ram_r":
            await hread(dut, 24)
        elif op == "ram_w":
            await hwrite(dut, 24, word(), gap=rnd.randrange(1, 3))
        elif op == "scratch":
            await hwrite(dut, 8, word())
            await hread(dut, 8)
        elif op == "unmapped_w":
            await hwrite(dut, rnd.choice(UNMAPPED), word())
        elif op == "unmapped_r":
            assert await hread(dut, rnd.choice(UNMAPPED)) == 0
        elif op == "rd_any":
            await hread(dut, rnd.choice(MAPPED))
        elif op == "imm":
            off = rnd.choice((8, 16, 28, 36))
            val = word()
            if off == 28:
                val &= 1
            if off == 36:
                val = (val & 0xFFFF) | 1   # 0 is a special case, tested directed
            await cyc(dut, we=1, addr=off, wdata=val)
            await cyc(dut, re=1, addr=off)
            await cyc(dut)
            await cyc(dut)
            assert int(dut.h_rdata.value) == env.last["h_rdata"]
        else:
            for _ in range(rnd.randrange(1, 5)):
                await cyc(dut)
    await hwrite(dut, 28, 0)
    await sweep(dut)
    # one randomised short march (1 pass), with or without the fault
    inj = rnd.choice((0, 2))
    await march_go(dut, 0x1 | inj, 1)
    await sweep(dut)
    await hwrite(dut, 32, 0)
    await hwrite(dut, 16, 0)
    await hwrite(dut, 28, 1)
    for _ in range(1024):
        assert await hread(dut, 24) == 0
    await hwrite(dut, 28, 0)
