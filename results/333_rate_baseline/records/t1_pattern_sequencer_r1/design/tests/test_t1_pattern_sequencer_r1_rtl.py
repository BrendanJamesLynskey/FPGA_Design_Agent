"""pytest entry: runs the cocotb bench (tests/pseq_bench.py) on the RTL, one run per seed."""
import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
for _p in DESIGN.parents:
    if (_p / "flow").is_dir():
        sys.path.insert(0, str(_p))
        break

import flow.cocotb_run as cocotb_run  # noqa: E402

# small timing values keep the bench fast; pseq_bench.py uses the same numbers for the model
PARAMS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=100000, BUILD_STAMP=0, DEBOUNCE_CYCLES=40, TICK_CYCLES=100)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_rtl(seed):
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN / "rtl").glob("*.sv"))
    res = cocotb_run.run("t1_pattern_sequencer_r1", "t1_pattern_sequencer_top", sources,
                         "pseq_bench", Path(__file__).resolve().parent,
                         parameters=PARAMS, seed=seed)
    if isinstance(res, bool):
        assert res
