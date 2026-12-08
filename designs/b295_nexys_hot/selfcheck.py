"""On-board hot sweep of the timing-margin harness (brief 295; run by flow/board_check.py for every generated build).

Pass rule (pre-registered in results/295_nexys_hot_margin/PREREG.md, written before any build or board run). This check does not pass or fail the timing; it passes when
the measurement is valid:
  - the configuration registers name this build (circuit, variant, cycle count, the build's own clock) and the heater register is the heater of brief 295;
  - for every stage asked for (environment variable B295_STAGES: a comma list of amb, mid, hot; amb alone if unset) the die was brought to the stage's temperature under the
    settle rule, the clock was reconfigured to every step it was asked for, LOCKED was seen, and the clock measured by the 1 ms gate was within 0.5 % of 100 MHz * M / (D * O)
    (a step that is not is repeated once and then void);
  - the three lowest steps (100 to 103 MHz) gave the reference signature and word count in all 5 runs (and, for add128, no error) in every stage;
  - the die temperature stayed under 75 C (else the heater is switched off and the stage ends) and the heater was read back off at the end, always;
  - no stage was cut short by the hold's time (B295_HOLD_S, default 1500 s).
The sweep itself (steps, runs, first-failure and all-fail frequencies, the bits that failed, temperature and VCCINT) is the record in the result.
"""

from __future__ import annotations

from typing import Any

from designs.b295_nexys_hot.sweep import run_stages

DESIGN_ID = 0x4232_3935          # "B295"


def check_point(sh: Any, cfg: dict[str, Any]) -> dict[str, Any]:
    return run_stages(sh, cfg)
