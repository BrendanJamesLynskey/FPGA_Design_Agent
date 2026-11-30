"""Bench for pulse_xing (brief 252): N one-cycle source pulses at a fixed spacing of SPACING source cycles; the pulse monitor (flow/cdc_pulse_monitor.py) must count as many
destination pulses as source pulses. Environment: PS_SRC_NS and PS_DST_NS (clock periods), PS_SPACING (source cycles between pulse starts), PS_N (pulses).
The check is the design's own functional one and knows nothing about the delay injection: a crossing used inside its spacing passes with and without it."""
from __future__ import annotations

import os

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

from flow.cdc_pulse_monitor import PulseMonitor

SRC_NS = float(os.environ.get("PS_SRC_NS", "10"))
DST_NS = float(os.environ.get("PS_DST_NS", "20"))
SPACING = int(os.environ.get("PS_SPACING", "5"))
N = int(os.environ.get("PS_N", "200"))


@cocotb.test()
async def test_pulse_count(dut):
    cocotb.start_soon(Clock(dut.src_clk, SRC_NS, unit="ns").start())
    await Timer(3.1, unit="ns")                                  # unrelated phase
    cocotb.start_soon(Clock(dut.dst_clk, DST_NS, unit="ns").start())
    dut.src_pulse.value = 0
    mon = PulseMonitor(dut.src_clk, dut.src_pulse, dut.dst_clk, dut.dest_pulse)
    for _ in range(12):
        await RisingEdge(dut.src_clk)
    for _ in range(N):
        dut.src_pulse.value = 1
        await RisingEdge(dut.src_clk)
        dut.src_pulse.value = 0
        for _ in range(SPACING - 1):
            await RisingEdge(dut.src_clk)
    await mon.drain(30)
    cocotb.log.info(f"pulse_xing: {mon.sent} source pulses, {mon.seen} destination pulses, spacing {SPACING} x {SRC_NS} ns")
    mon.check()
