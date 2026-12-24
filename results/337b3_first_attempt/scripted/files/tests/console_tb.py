"""cocotb bench of the serial console: UART bytes in and out, compared with model.py. Scripted-run content (brief 337B3)."""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Edge, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: E402

BIT = 868
BANNER = b"MBVCON 1.0 SELFTEST PASS\r\n"
T_REL = [0.0]


async def monitor(dut, got):
    while True:
        await FallingEdge(dut.UART_RXD_OUT)
        if int(dut.CPU_RESETN.value) == 0:
            continue
        await ClockCycles(dut.CLK100MHZ, BIT + BIT // 2)
        b = 0
        for i in range(8):
            b |= int(dut.UART_RXD_OUT.value) << i
            await ClockCycles(dut.CLK100MHZ, BIT)
        got.append((b, get_sim_time("ns")))


async def send(dut, m, data):
    for c in data:
        for bit in [0, *[(c >> i) & 1 for i in range(8)], 1]:
            dut.UART_TXD_IN.value = bit
            for _ in range(BIT):
                m.step({"UART_TXD_IN": bit})
            await ClockCycles(dut.CLK100MHZ, BIT)


async def start(dut):
    cocotb.start_soon(Clock(dut.CLK100MHZ, 10, unit="ns").start())
    dut.UART_TXD_IN.value = 1
    dut.CPU_RESETN.value = 0
    got = []
    cocotb.start_soon(monitor(dut, got))
    await ClockCycles(dut.CLK100MHZ, 50)
    assert int(dut.UART_RXD_OUT.value) == 1, "UART_RXD_OUT must idle high while reset is held"
    await ClockCycles(dut.CLK100MHZ, 5000)
    dut.CPU_RESETN.value = 1
    T_REL[0] = get_sim_time("ns")
    m = model.Model()
    return got, m, get_sim_time("ns")


async def expect(dut, got, want, ms=10):
    t0 = get_sim_time("ns")
    while len(got) < len(want):
        assert get_sim_time("ns") - t0 < ms * 1e6, f"timeout: expected {want!r}, got {bytes(b for b, _ in got)!r}"
        await ClockCycles(dut.CLK100MHZ, 2000)
    have = bytes(b for b, _ in got)
    del got[:]
    return have


async def banner(dut, got, m):
    have = await expect(dut, got, BANNER, 10)
    assert have == BANNER, have
    m.sent.clear()


async def command(dut, got, m, line):
    m.sent.clear()
    await send(dut, m, line.encode("latin-1") + b"\r")
    sent_at = (get_sim_time("ns") - T_REL[0]) / 1e6
    want = bytes(m.sent)
    if not want:
        await ClockCycles(dut.CLK100MHZ, 200_000)
        assert not got, got
        return
    have = await expect(dut, got, want)
    if line == "T":
        assert have.startswith(b"T=") and have.endswith(b"\r\n"), have
        assert abs(int(have[2:-2]) - sent_at) <= 2, (have, sent_at)
    else:
        assert have == want, (line, have, want)


# req: REQ-07, REQ-12, REQ-13, REQ-14, REQ-20
@cocotb.test()
async def banner_and_self_test(dut):
    got, m, _ = await start(dut)
    await banner(dut, got, m)
    await ClockCycles(dut.CLK100MHZ, 100_000)
    assert not got
    await command(dut, got, m, "S")


# req: REQ-02, REQ-06, REQ-08, REQ-09, REQ-10, REQ-16, REQ-17, REQ-18, REQ-19, REQ-21, REQ-22, REQ-24
@cocotb.test()
async def commands_match_the_model(dut):
    got, m, _ = await start(dut)
    await banner(dut, got, m)
    for line in ["T", "L 1a2B", "L", "E hi", "L 12345", "X", "T 1", "\nS\n"]:
        await command(dut, got, m, line)
        assert int(dut.LED.value) == m.led


# req: REQ-23, REQ-11
@cocotb.test()
async def long_line_and_back_to_back(dut):
    got, m, _ = await start(dut)
    await banner(dut, got, m)
    await command(dut, got, m, "E " + "x" * 80)
    m.sent.clear()
    await send(dut, m, b"L 00FF\rL\rS\r")
    want = bytes(m.sent)
    assert await expect(dut, got, want) == want


# req: REQ-15
@cocotb.test()
async def reset_forgets_a_half_line(dut):
    got, m, _ = await start(dut)
    await banner(dut, got, m)
    await send(dut, m, b"L 12")
    dut.CPU_RESETN.value = 0
    await ClockCycles(dut.CLK100MHZ, 200)
    dut.CPU_RESETN.value = 1
    m.reset()
    T_REL[0] = get_sim_time("ns")
    await banner(dut, got, m)
    await command(dut, got, m, "L")


# req: REQ-04, REQ-25, REQ-26
@cocotb.test()
async def heartbeat_intervals(dut):
    got, m, _ = await start(dut)
    await banner(dut, got, m)
    cocotb.start_soon(send(dut, m, b"E busy busy busy busy\r"))
    edges = []
    for _ in range(5):
        await First(Edge(dut.LED16_G), Timer(3, unit="ms"))
        edges.append(get_sim_time("ns"))
    gaps = [b - a for a, b in zip(edges, edges[1:])]
    assert all(abs(g - 1e6) <= 5000 for g in gaps), gaps


# req: REQ-18, REQ-19, REQ-21, REQ-22
@cocotb.test()
async def test_random_traffic(dut):
    got, m, _ = await start(dut)
    await banner(dut, got, m)
    rng = random.Random(int(cocotb.plusargs.get("seed", 1)) if "seed" in cocotb.plusargs else 1)
    for _ in range(3):
        line = rng.choice(["L %x" % rng.getrandbits(rng.choice([4, 8, 16, 20])), "L", "E " + "ab" * rng.randrange(1, 5), "Q", "S"])
        await command(dut, got, m, line)
        assert int(dut.LED.value) == m.led
