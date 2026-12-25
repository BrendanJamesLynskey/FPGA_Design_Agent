"""pytest entry: runs the cocotb bench (tests/bench_debounce.py) on the RTL for several seeds."""
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
for _p in [DESIGN, *DESIGN.parents]:
    if (_p / "flow").is_dir():
        sys.path.insert(0, str(_p))
        break
sys.path.insert(0, str(DESIGN))

import flow.cocotb_run as cocotb_run  # noqa: E402

# short debounce and fast serial link for the bench; the model takes the same values
PARAMS = {"DEBOUNCE_CYCLES": 16, "CLKS_PER_BIT": 8, "TIMEOUT_CYCLES": 2000, "BUILD_STAMP": 0}
SEEDS = (1, 2, 3)


def test_t1_debounce_bank_r1_rtl():
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in SEEDS:
        res = cocotb_run.run(
            "t1_debounce_bank_r1",
            "t1_debounce_bank_top",
            sources,
            "bench_debounce",
            DESIGN / "tests",
            parameters=PARAMS,
            seed=seed,
        )
        if isinstance(res, bool):
            assert res, "cocotb run failed for seed %d" % seed
