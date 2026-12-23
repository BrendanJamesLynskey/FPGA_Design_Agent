"""pytest entry: runs the cocotb bench (tests/p1_clkmeter_bench.py) on the register core, 3 seeds."""
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

from flow import cocotb_run  # noqa: E402

# short LED half periods for speed; the same values are used by the bench for the model
PARAMS = dict(LED0_HALF_PERIOD_CYCLES=40, LED1_HALF_PERIOD_CYCLES=200)


def test_p1_clkmeter_r2_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "p1_clkmeter_r2",
            "p1_clkmeter_core",
            sources,
            "p1_clkmeter_bench",
            DESIGN / "tests",
            parameters=PARAMS,
            seed=seed,
        )
