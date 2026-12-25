"""pytest entry: runs the cocotb bench against the RTL, one run per seed."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DESIGN_DIR = HERE.parent
sys.path.insert(0, str(DESIGN_DIR))
for _p in HERE.parents:
    if (_p / "flow" / "cocotb_run.py").is_file():
        sys.path.insert(0, str(_p))
        break

import flow.cocotb_run  # noqa: E402

# Small values for the link, the debounce and the refresh so that the bench is fast;
# the model in the bench takes the same values (tests/t1_bcd_updown_bench.py PARAMS).
PARAMETERS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=0, BUILD_STAMP=0,
                  DEBOUNCE_CYCLES=8, REFRESH_BITS=4)
SEEDS = (1, 2, 3, 4)


def test_t1_bcd_updown_r1_rtl():
    sources = flow.cocotb_run.SHELL_RTL + sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    for seed in SEEDS:
        flow.cocotb_run.run("t1_bcd_updown_r1", "t1_bcd_updown_top", sources,
                            "t1_bcd_updown_bench", HERE,
                            parameters=PARAMETERS, seed=seed)
