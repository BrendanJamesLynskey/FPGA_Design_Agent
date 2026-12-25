"""pytest entry: runs the cocotb bench p1_clkmeter_bench (+ p1_clkmeter_struct) against rtl/*.sv (toplevel p1_clkmeter_core), 3 seeds."""
from pathlib import Path

import pytest

from flow import cocotb_run

DESIGN_DIR = Path(__file__).resolve().parents[1]
PARAMS = {
    "GATE_LEN_DEFAULT": 3000,
    "LED_REF_HALF_PERIOD_CYCLES": 500,
    "LED_25M_HALF_PERIOD_CYCLES": 50,
}


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_p1_clkmeter_r3_rtl(seed):
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    cocotb_run.run(
        "p1_clkmeter_r3",
        "p1_clkmeter_core",
        sources,
        "p1_clkmeter_bench,p1_clkmeter_struct",
        DESIGN_DIR / "tests",
        parameters=PARAMS,
        seed=seed,
    )
