"""Whole-design bench of rstream: random bytes, random back-pressure and a reset in the middle, against model.py."""
import random
import sys
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1]))
from model import Model  # noqa: E402


@cocotb.test()
async def stream(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    model = Model()
    for run in range(2):
        dut.rst.value, dut.in_valid.value, dut.in_data.value, dut.out_ready.value = 1, 0, 0, 0
        for _ in range(3):
            await FallingEdge(dut.clk)
        dut.rst.value = 0
        want, got, pending, held = [], [], None, None
        for cycle in range(300):
            if pending is None and cycle < 250 and random.random() < 0.7:
                pending = random.randrange(256)
            dut.in_valid.value = pending is not None
            if pending is not None:
                dut.in_data.value = pending
            stall = 40 < cycle < 90 or random.random() < 0.3
            dut.out_ready.value = 0 if stall and cycle < 270 else 1
            await RisingEdge(dut.clk)
            if pending is not None and int(dut.in_ready.value):
                want.append(model.step({"data": pending})["word"])
                pending = None
            if held is not None:
                assert int(dut.out_valid.value) and int(dut.out_data.value) == held, "a stalled word moved"
            held = None
            if int(dut.out_valid.value):
                if int(dut.out_ready.value):
                    got.append(int(dut.out_data.value))
                else:
                    held = int(dut.out_data.value)
            await FallingEdge(dut.clk)
        assert want, f"run {run}: nothing was accepted"
        assert got == want, f"run {run}: results differ: got {got[:6]} want {want[:6]}"


def test_rstream():
    from flow import cocotb_run
    design = HERE.parents[1]
    cocotb_run.run("rstream", "rstream", sorted((design / "rtl").glob("*.sv")), "test_rstream_rtl", HERE.parent, seed=1)
