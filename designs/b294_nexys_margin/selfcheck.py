"""On-board sweep of the timing-margin harness (brief 294; run by flow/board_check.py for every generated build).

Pass rule (pre-registered in results/294_nexys_timing_margin/PREREG.md, written before any build or board run). This check does not pass or fail the
timing; it passes when the sweep is a valid measurement:
  - the configuration registers name this build (circuit, variant, cycle count, the build's own clock);
  - the clock was reconfigured to every step it was asked for, LOCKED was seen, and the clock measured by the 1 ms gate was within 0.5 % of
    100 MHz * M / (D * O) (a step that is not is repeated once and then void);
  - the lowest three grid steps (100 to 104 MHz) of the up-sweep gave the reference signature and word count in all 5 runs (and, for add128, no error);
  - no step was cut short by a die temperature above 85 C.
The sweep itself (steps, runs, first-failure and all-fail frequencies, the bits that failed, temperature and VCCINT) is the record in the result.
"""

from __future__ import annotations

from typing import Any

from designs.b294_nexys_margin.sweep import run_load

DESIGN_ID = 0x4232_3934          # "B294"


def check_point(sh: Any, cfg: dict[str, Any]) -> dict[str, Any]:
    return run_load(sh, cfg)
