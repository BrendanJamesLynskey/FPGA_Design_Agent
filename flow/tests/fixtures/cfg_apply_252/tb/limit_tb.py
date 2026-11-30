"""Bench for limit_live and limit_staged (brief 252): a frame of 8 beats; the configuration value changes on beat 4. The limit the datapath uses (limit_q) must be the same
on the first and the last beat of the frame. The staged register passes; the live one fails (one frame judged against two limits)."""
from __future__ import annotations

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge


@cocotb.test()
async def test_one_limit_per_frame(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst.value, dut.frame_start.value, dut.cfg_limit.value = 1, 0, 100
    for _ in range(3):
        await RisingEdge(dut.clk)
    dut.rst.value = 0
    await FallingEdge(dut.clk)
    seen = []
    for frame, (old, new) in enumerate([(100, 200), (200, 300)]):
        dut.cfg_limit.value = old
        await FallingEdge(dut.clk)
        for beat in range(8):
            dut.frame_start.value = 1 if beat == 0 else 0
            if beat == 4:
                dut.cfg_limit.value = new                     # the handshake delivers a new value in the middle of the frame
            await FallingEdge(dut.clk)
            seen.append((frame, beat, int(dut.limit_q.value)))
    for frame in (0, 1):
        used = {v for f, b, v in seen if f == frame and b >= 1}
        assert len(used) == 1, f"frame {frame} was judged against {sorted(used)}: the limit changed mid-frame"
