"""Pytest entry: runs the cocotb bench tests/gray_bench.py against the RTL for three seeds."""
from pathlib import Path

import flow.cocotb_run

DESIGN_DIR = Path(__file__).resolve().parents[1]
# Shortened timing (the model in the bench takes the same values); the shell link is made fast too.
PARAMS = {
    "CLKS_PER_BIT": 8,
    "TIMEOUT_CYCLES": 1000,
    "DEBOUNCE_CYCLES": 20,
    "TICK_CYCLES": 2,
}
SEEDS = (1, 2, 3)


def _sources():
    rtl = sorted(list((DESIGN_DIR / "rtl").glob("*.sv")) + list((DESIGN_DIR / "rtl").glob("*.v")))
    return flow.cocotb_run.SHELL_RTL + rtl


def test_t1_gray_stepper_r1_rtl():
    for seed in SEEDS:
        flow.cocotb_run.run(
            "t1_gray_stepper_r1",
            "t1_gray_stepper_top",
            _sources(),
            "gray_bench",
            DESIGN_DIR / "tests",
            parameters=PARAMS,
            seed=seed,
        )
