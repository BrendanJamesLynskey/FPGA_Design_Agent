"""Pytest entry: runs the cocotb bench against the RTL for three seeds."""
import sys
from pathlib import Path

import pytest

from flow import cocotb_run

TESTS_DIR = Path(__file__).resolve().parent
DESIGN_DIR = TESTS_DIR.parent
sys.path.insert(0, str(TESTS_DIR))

PARAMS = dict(CLKS_PER_BIT=4, TIMEOUT_CYCLES=2000, BUILD_STAMP=0,
              FLOOR_CYCLES=600, DOOR_CYCLES=400)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_t1_elevator_fsm_rtl(seed):
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    cocotb_run.run(DESIGN_DIR.name, "t1_elevator_fsm_top", sources, "bench_elevator",
                   TESTS_DIR, parameters=PARAMS, seed=seed)
