"""pytest entry: runs the cocotb bench (tests/bcd_updown_bench.py) against rtl/*.sv, one run per seed.

The long timing parameters are overridden with small values; bcd_updown_bench.PARAMS holds the same values
for the model.
"""
from pathlib import Path

import pytest

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]
TESTS = Path(__file__).resolve().parent

PARAMS = dict(CLKS_PER_BIT=12, TIMEOUT_CYCLES=2000, BUILD_STAMP=0,
              DEBOUNCE_CYCLES=12, REFRESH_BITS=4)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_t1_bcd_updown_r1_rtl(seed):
    sources = list(cocotb_run.SHELL_RTL) + sorted((DESIGN / "rtl").glob("*.sv"))
    cocotb_run.run("t1_bcd_updown_r1", "t1_bcd_updown_top", sources,
                   "bcd_updown_bench", TESTS, parameters=PARAMS, seed=seed)
