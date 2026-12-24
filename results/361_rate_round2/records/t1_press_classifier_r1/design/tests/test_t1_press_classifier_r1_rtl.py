"""Pytest entry: runs the cocotb bench (press_bench) against the RTL for several seeds."""
from pathlib import Path

import flow.cocotb_run as cocotb_run

DESIGN = Path(__file__).resolve().parents[1]

# Short link and short timing so the bench is fast; the model takes the same values (press_bench.P).
PARAMS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=600, BUILD_STAMP=0,
              DEBOUNCE_CYCLES=3, LONG_CYCLES=6, TICK_CYCLES=2)


def test_t1_press_classifier_r1_rtl():
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run("t1_press_classifier_r1", "t1_press_classifier_top", sources,
                       "press_bench", DESIGN / "tests", parameters=PARAMS, seed=seed)
