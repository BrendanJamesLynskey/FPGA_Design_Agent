"""pytest entry: runs the cocotb bench (clkmeter_bench) against rtl/ for several seeds."""
import sys
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))
sys.path.insert(0, str(DESIGN_DIR / "tests"))

PARAMS = {
    "LED_C3_HALF_PERIOD_CYCLES": 20,
    "LED_REF_HALF_PERIOD_CYCLES": 100,
}


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_p1_clkmeter_r3_rtl(seed):
    from flow import cocotb_run

    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    bus = DESIGN_DIR / "data" / "jtag_bus.sv"
    if bus.exists() and bus not in sources:
        sources.append(bus)
    cocotb_run.run(
        "p1_clkmeter_r3",
        "p1_clkmeter_core",
        sources,
        "clkmeter_bench",
        DESIGN_DIR / "tests",
        parameters=PARAMS,
        seed=seed,
    )
