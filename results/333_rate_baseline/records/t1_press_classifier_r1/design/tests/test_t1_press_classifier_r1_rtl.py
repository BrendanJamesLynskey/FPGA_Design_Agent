"""pytest entry: runs the cocotb bench (tests/press_bench.py) against the RTL, one run per seed."""
import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
for _p in Path(__file__).resolve().parents:
    if (_p / "flow").is_dir():
        sys.path.insert(0, str(_p))
        break
sys.path.insert(0, str(DESIGN))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from flow import cocotb_run  # noqa: E402

# Small timing parameters keep the bench fast; press_bench.py takes the same values for the model.
PARAMS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=500, BUILD_STAMP=0x1234ABCD,
              DEBOUNCE_CYCLES=10, LONG_CYCLES=1000, TICK_CYCLES=4)
SEEDS = [1, 2, 3, 4, 5, 6, 7, 8]


@pytest.mark.parametrize("seed", SEEDS)
def test_rtl_bench(seed):
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN / "rtl").glob("*.sv"))
    cocotb_run.run("t1_press_classifier_r1", "t1_press_classifier_top", sources,
                   "press_bench", DESIGN / "tests", parameters=PARAMS, seed=seed)
