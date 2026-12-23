"""pytest entry: runs the cocotb bench (qspi_sfdp_bench) on the RTL, one run per seed.

Each seed uses a different HALF (default 10, then 9 and 12) so the SCK half period is tested
against the parameter; the bench and the model take the same value (env T2_HALF).
"""
import os
import sys
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))

from flow import cocotb_run  # noqa: E402

SEEDS = [(1, 10), (2, 9), (3, 12)]


@pytest.mark.parametrize("seed,half", SEEDS)
def test_t2_qspi_sfdp_r1_rtl(seed, half):
    os.environ["T2_HALF"] = str(half)
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    res = cocotb_run.run(
        "t2_qspi_sfdp_r1",
        "t2_qspi_sfdp_top",
        sources,
        "qspi_sfdp_bench",
        DESIGN_DIR / "tests",
        parameters={"CLKS_PER_BIT": 8, "HALF": half},
        seed=seed,
    )
    if res is not None and hasattr(res, "passed"):
        assert res.passed
