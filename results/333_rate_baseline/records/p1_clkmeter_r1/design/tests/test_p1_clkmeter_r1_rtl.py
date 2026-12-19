"""pytest entry: runs the cocotb bench (tests/clkmeter_bench.py, tests/structure_bench.py) on the register core, three seeds."""
import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

from flow import cocotb_run  # noqa: E402

TOPLEVEL = "p1_clkmeter_core"
# keep equal to PARAMS in tests/clkmeter_bench.py
PARAMS = {"DEFAULT_GATE_LEN": 2000, "LED0_HALF_PERIOD_CYCLES": 20, "LED1_HALF_PERIOD_CYCLES": 200}


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_p1_clkmeter_r1_rtl(seed):
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    res = cocotb_run.run(
        "p1_clkmeter_r1",
        TOPLEVEL,
        sources,
        "clkmeter_bench,structure_bench",
        DESIGN / "tests",
        parameters=PARAMS,
        seed=seed,
    )
    assert res is not False
