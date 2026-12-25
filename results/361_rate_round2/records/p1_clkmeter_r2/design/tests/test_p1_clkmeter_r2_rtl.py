"""pytest entry: runs the cocotb bench (tests/clkmeter_bench.py) on the register core, one run per seed."""
from pathlib import Path

import pytest

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]
TESTS = Path(__file__).resolve().parent

# Shortened LED half periods (the model in the bench uses the same values: H0=20, H1=100).
PARAMS = {"LED0_HALF_PERIOD_CYCLES": 20, "LED1_HALF_PERIOD_CYCLES": 100}


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_p1_clkmeter_rtl(seed):
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    cocotb_run.run(
        "p1_clkmeter_r2",
        "p1_clkmeter_core",
        sources,
        "clkmeter_bench",
        TESTS,
        parameters=PARAMS,
        seed=seed,
    )
