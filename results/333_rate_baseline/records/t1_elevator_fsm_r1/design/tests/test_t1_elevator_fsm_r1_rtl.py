"""pytest entry: runs the cocotb bench (tests/elevator_bench.py) against rtl/*.sv for three seeds."""
import sys
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))

from flow import cocotb_run  # noqa: E402

# Small timings for the bench; the model gets the same values (see elevator_bench.PARAMS).
PARAMS = {
    "CLKS_PER_BIT": 8,
    "TIMEOUT_CYCLES": 2000,
    "BUILD_STAMP": 0,
    "FLOOR_CYCLES": 20,
    "DOOR_CYCLES": 30,
}


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_t1_elevator_fsm_r1_rtl(seed):
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    res = cocotb_run.run(
        "t1_elevator_fsm_r1",
        "t1_elevator_fsm_top",
        sources,
        "elevator_bench",
        DESIGN_DIR / "tests",
        parameters=PARAMS,
        seed=seed,
    )
    if isinstance(res, bool):
        assert res
