"""A small two-clock bench for the seeded designs whose held data a simulation must answer (brief 460): it starts both clocks and lets the design run.

The periods (ns, 0 for a clock that does not run) and the length come from the environment, so that one bench shows a right and a wrong choice of them."""

import os
from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import Timer


@cocotb.test()
async def crosses(dut):
    for port, ns in zip(("MAX10_CLK1_50", "MAX10_CLK2_50"), os.environ.get("TWO_CLOCKS_NS", "20 13.7").split()):
        getattr(dut, port).value = 0
        if float(ns):
            cocotb.start_soon(Clock(getattr(dut, port), round(float(ns) * 1000 / 2) * 2, unit="ps").start())
    await Timer(int(os.environ.get("TWO_CLOCKS_US", "200")), unit="us")


def simulate(test_file: str) -> None:
    from flow import cocotb_run
    design = Path(test_file).resolve().parents[1]
    cocotb_run.run(design.name, f"{design.name}_top", [cocotb_run.ROOT / "shell" / "rtl" / "sync2.sv", *design.glob("*.sv")], "flow.quartus.proof.two_clocks", Path(test_file).resolve().parent)
