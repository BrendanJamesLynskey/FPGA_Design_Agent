"""Pytest entry: runs the cocotb bench (clkmeter_bench) on the core RTL, three seeds."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
DESIGN_DIR = HERE.parents[1]
sys.path.insert(0, str(DESIGN_DIR))
for p in HERE.parents:
    if (p / "flow").is_dir():
        sys.path.insert(0, str(p))
        break

PARAMS = {"LED0_HALF_PERIOD_CYCLES": 40, "LED1_HALF_PERIOD_CYCLES": 300}


def test_p1_clkmeter_r1_rtl():
    from flow import cocotb_run

    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "p1_clkmeter_r1",
            "p1_clkmeter_core",
            sources,
            "clkmeter_bench",
            DESIGN_DIR / "tests",
            parameters=PARAMS,
            seed=seed,
        )
