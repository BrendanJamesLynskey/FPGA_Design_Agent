"""cocotb pulse-count monitor for a pulse crossing (brief 252; the cocotb twin of flow/cdc_models/pulse_count_chk.sv).

    mon = PulseMonitor(src_clk, src_pulse, dst_clk, dest_pulse)     # starts two coroutines
    ... drive src_pulse ...
    await mon.drain(dst_cycles=20)                                  # let the last pulse arrive
    mon.check()                                                     # AssertionError names the lost pulses

It counts a source pulse at each rising edge of ``src_pulse`` seen on ``src_clk`` and a destination pulse at each destination clock edge where ``dest_pulse`` is high, and
fails when the destination has seen fewer pulses than the source sent (a loss: two pulses merged in the crossing) or more (a pulse invented). While the run is going
``in_flight`` is the number of pulses sent and not yet seen, which a bench may bound. Written for a crossing whose destination pulse is one clock wide, as xpm_cdc_pulse's is.
"""

from __future__ import annotations

import cocotb
from cocotb.triggers import RisingEdge


class PulseMonitor:
    def __init__(self, src_clk, src_pulse, dst_clk, dest_pulse):
        self.src_clk, self.src_pulse, self.dst_clk, self.dest_pulse = src_clk, src_pulse, dst_clk, dest_pulse
        self.sent = 0
        self.seen = 0
        self.max_in_flight = 0
        self._tasks = [cocotb.start_soon(self._src()), cocotb.start_soon(self._dst())]

    async def _src(self):
        prev = 0
        while True:
            await RisingEdge(self.src_clk)
            cur = int(self.src_pulse.value)          # the value just before this edge (the edge's own update is not yet visible)
            if cur and not prev:
                self.sent += 1
                self.max_in_flight = max(self.max_in_flight, self.in_flight)
            prev = cur

    async def _dst(self):
        while True:
            await RisingEdge(self.dst_clk)
            if int(self.dest_pulse.value) == 1:
                self.seen += 1

    @property
    def in_flight(self) -> int:
        return self.sent - self.seen

    async def drain(self, dst_cycles: int = 20):
        for _ in range(dst_cycles):
            await RisingEdge(self.dst_clk)

    def check(self) -> None:
        if self.seen < self.sent:
            raise AssertionError(f"pulse loss: {self.sent} source pulses, {self.seen} destination pulses ({self.sent - self.seen} lost; pulses closer together than the crossing can carry)")
        if self.seen > self.sent:
            raise AssertionError(f"pulse invented: {self.sent} source pulses, {self.seen} destination pulses")

    def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
