"""pytest entry: runs the cocotb bench (bcd_updown_bench) against the RTL, one run per seed."""
from pathlib import Path

import pytest

import flow.cocotb_run

DESIGN_DIR = Path(__file__).resolve().parents[1]
TESTS_DIR = Path(__file__).resolve().parent

# Same values as PARAMS in bcd_updown_bench.py (the model takes them there).
PARAMS = dict(CLKS_PER_BIT=20, TIMEOUT_CYCLES=4000, BUILD_STAMP=0, DEBOUNCE_CYCLES=8, REFRESH_BITS=5)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_t1_bcd_updown_r1_rtl(seed):
    sources = flow.cocotb_run.SHELL_RTL + sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    flow.cocotb_run.run(
        "t1_bcd_updown_r1",
        "t1_bcd_updown_top",
        sources,
        "bcd_updown_bench",
        TESTS_DIR,
        parameters=PARAMS,
        seed=seed,
    )
