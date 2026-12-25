"""Bench of the block fmt alone."""
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge


@cocotb.test()
async def stream(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst.value, dut.s_valid.value, dut.s_sum.value, dut.m_ready.value = 1, 0, 0, 0
    dut.beat.value = 0
    seen = 0
    for _ in range(3):
        await FallingEdge(dut.clk)
    dut.rst.value = 0
    sent, got, pending = [], [], None
    for cycle in range(400):
        if pending is None and cycle < 300 and random.random() < 0.7:
            pending = random.randrange(2048)
        dut.s_valid.value = pending is not None
        if pending is not None:
            dut.s_sum.value = pending
        one = random.random() < 0.5
        dut.beat.value = one
        seen += one
        dut.m_ready.value = 0 if (40 < cycle < 70 or random.random() < 0.3) and cycle < 320 else 1
        await RisingEdge(dut.clk)
        if pending is not None and int(dut.s_ready.value):
            sent.append(pending)
            pending = None
        if int(dut.m_valid.value) and int(dut.m_ready.value):
            got.append(int(dut.m_word.value))
        await FallingEdge(dut.clk)
    want = [((i % 32) << 11) | x for i, x in enumerate(sent)]
    assert want, "nothing was due"
    assert got == want, f"got {got[:6]} want {want[:6]}"
    assert int(dut.beats.value) == seen % 256, f"beats {int(dut.beats.value)} after {seen} strobes"
