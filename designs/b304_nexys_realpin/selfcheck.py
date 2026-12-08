"""On-board sweep of the real-pin loop harness (brief 304; run by flow/board_check.py for every generated build).

Pass rule (pre-registered in results/304_boundary_real_pin/PREREG.md, written before any build or board run). This check does not pass or fail the
timing; it passes when the sweep is a valid measurement:
  - the configuration registers name this build (the pad loop, the register placement, cycle count, the build's own clock);
  - the clock was reconfigured to every step it was asked for, LOCKED was seen, and the clock measured by the 1 ms gate was within 0.5 % of
    100 MHz * M / (D * O) (a step that is not is repeated once and then void);
  - the lowest three grid steps (50 to 52 MHz) of the up-sweep gave the reference signature, word count, error count (0) and three sub-signatures in all 5 runs;
  - no step was cut short by a die temperature above 85 C.
The sweep itself (steps, runs, first-failure and all-fail frequencies, the error count of every run, temperature and VCCINT) is the record in the result.
"""

from __future__ import annotations

from typing import Any

from designs.b304_nexys_realpin.sweep import run_load

DESIGN_ID = 0x4233_3034          # "B304"


def check_point(sh: Any, cfg: dict[str, Any]) -> dict[str, Any]:
    return run_load(sh, cfg)
