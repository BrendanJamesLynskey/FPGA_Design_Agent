"""pytest entry: runs the cocotb bench (t2_i2c_scanner_bench) on the RTL for three seeds."""
import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

import flow.cocotb_run as cocotb_run  # noqa: E402

# short link and short quarter so the bench stays fast; the bench's constants (T2_QUARTER, T2_CLKS_PER_BIT
# defaults 6 and 8) are the same values
PARAMS = {"CLKS_PER_BIT": 8, "TIMEOUT_CYCLES": 1000, "QUARTER": 6}


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_rtl_bench(seed):
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN / "rtl").glob("*.sv"))
    res = cocotb_run.run(
        "t2_i2c_scanner_r1_rtl",
        "t2_i2c_scanner_top",
        sources,
        "t2_i2c_scanner_bench",
        Path(__file__).resolve().parent,
        parameters=PARAMS,
        seed=seed,
    )
    assert res is not False
