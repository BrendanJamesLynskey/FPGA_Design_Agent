import sys
from pathlib import Path

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))

from flow import cocotb_run  # noqa: E402

PARAMS = {"LED0_HALF_PERIOD_CYCLES": 40, "LED1_HALF_PERIOD_CYCLES": 100}
SEEDS = (1, 2, 3)


def test_p1_clkmeter_r1_rtl():
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    for seed in SEEDS:
        cocotb_run.run(
            "p1_clkmeter_r1",
            "p1_clkmeter_core",
            sources,
            "bench_p1_clkmeter",
            DESIGN_DIR / "tests",
            parameters=PARAMS,
            seed=seed,
        )
