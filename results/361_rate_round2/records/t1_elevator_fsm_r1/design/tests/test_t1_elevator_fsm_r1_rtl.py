"""pytest entry: runs the cocotb bench (bench_elevator.py) against rtl/*.sv, one run per seed."""
import sys
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))
try:
    from flow import cocotb_run
except ImportError:  # find the repo root that holds flow/
    for _p in DESIGN_DIR.parents:
        if (_p / "flow" / "cocotb_run.py").exists():
            sys.path.insert(0, str(_p))
            break
    from flow import cocotb_run

# short timing constants for the bench; the model gets the same values (bench_elevator.PARAMS)
PARAMS = {"FLOOR_CYCLES": 2, "DOOR_CYCLES": 2, "CLKS_PER_BIT": 4, "TIMEOUT_CYCLES": 2000}


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_rtl(seed):
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    res = cocotb_run.run(
        "t1_elevator_fsm_r1",
        "t1_elevator_fsm_top",
        sources,
        "bench_elevator",
        DESIGN_DIR / "tests",
        parameters=PARAMS,
        seed=seed,
    )
    if isinstance(res, bool):
        assert res
    elif res is not None:
        for attr in ("passed", "ok", "success"):
            if hasattr(res, attr):
                assert getattr(res, attr)
                break
