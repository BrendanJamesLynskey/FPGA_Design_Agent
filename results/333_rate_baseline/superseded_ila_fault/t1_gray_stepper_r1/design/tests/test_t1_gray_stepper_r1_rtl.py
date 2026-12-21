"""pytest entry: runs the cocotb bench (tests/gray_bench.py) on the RTL for several seeds."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import flow.cocotb_run as cocotb_run  # noqa: E402

# keep equal to PARAMS in gray_bench.py (the model takes the same values)
PARAMS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=400, BUILD_STAMP=0,
              DEBOUNCE_CYCLES=20, TICK_CYCLES=2)

SEEDS = (1, 2, 3)


def test_t1_gray_stepper_r1_rtl():
    design_dir = Path(__file__).resolve().parents[1]
    sources = cocotb_run.SHELL_RTL + sorted((design_dir / "rtl").glob("*.sv"))
    for seed in SEEDS:
        res = cocotb_run.run(
            "t1_gray_stepper_r1", "t1_gray_stepper_top", sources, "gray_bench",
            design_dir / "tests", parameters=PARAMS, seed=seed)
        if isinstance(res, dict):
            ok = res.get("passed", res.get("ok", True))
        else:
            ok = getattr(res, "passed", getattr(res, "ok", True))
        assert ok, f"seed {seed} failed: {res}"
