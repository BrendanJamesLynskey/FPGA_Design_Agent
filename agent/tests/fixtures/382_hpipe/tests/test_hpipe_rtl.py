"""Whole-design bench of hpipe: random bytes and random back-pressure against model.py."""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
from model import Model  # noqa: E402


async def reset(dut):
    dut.rst.value, dut.in_valid.value, dut.in_data.value, dut.out_ready.value = 1, 0, 0, 0
    for _ in range(3):
        await FallingEdge(dut.clk)
    dut.rst.value = 0


@cocotb.test()
async def stream(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await reset(dut)
    model, want, got, sent, pending = Model(), [], [], 0, None
    for cycle in range(600):
        if pending is None and cycle < 500 and random.random() < 0.7:
            pending = random.randrange(256)
        dut.in_valid.value = pending is not None
        if pending is not None:
            dut.in_data.value = pending
        stall = 40 < cycle < 90 or random.random() < 0.3
        dut.out_ready.value = 0 if stall and cycle < 520 else 1
        await RisingEdge(dut.clk)
        if pending is not None and int(dut.in_ready.value):
            word = model.step({"data": pending}).get("word")
            want += [] if word is None else [word]
            sent, pending = sent + 1, None
        if int(dut.out_valid.value) and int(dut.out_ready.value):
            got.append(int(dut.out_data.value))
        await FallingEdge(dut.clk)
    assert want, "no result was due"
    assert got == want, f"results differ: got {got[:6]} want {want[:6]}"
    assert int(dut.beats.value) == sent % 256, f"beats {int(dut.beats.value)}, sent {sent}"


def test_hpipe():
    from flow import cocotb_run
    design = HERE.parents[1]
    cocotb_run.run("hpipe", "hpipe", sorted((design / "rtl").glob("*.sv")), "test_hpipe_rtl", HERE.parent, seed=1)
