"""pytest entry: runs the cocotb bench on the register core for several seeds."""
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
sys.path.insert(0, str(DESIGN / "tests"))

# Short LED periods keep the bench fast; the bench and model use the same values.
PARAMS = {"LED0_TOGGLE_CYCLES": 20, "LED1_TOGGLE_CYCLES": 50}
SEEDS = (1, 2, 3)


def test_p1_clkmeter_rtl():
    from flow import cocotb_run

    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in SEEDS:
        cocotb_run.run(
            "p1_clkmeter_r1",
            "p1_clkmeter_core",
            sources,
            "p1_clkmeter_bench",
            DESIGN / "tests",
            parameters=PARAMS,
            seed=seed,
        )
