"""Pytest entry: runs the cocotb bench against the RTL, one run per seed.

The runs differ in HALF (10 is the spec default, 56 makes transaction 1 longer than a UART access so the
mid-transaction reads see the old ID, 13 is an odd value).  CLKS_PER_BIT and TIMEOUT_CYCLES belong to the test
shell's serial link and are shortened to keep the bench fast.
"""
import os
from pathlib import Path

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]

RUNS = ((1, 10), (2, 56), (3, 13))


def test_t2_qspi_sfdp_r1_rtl():
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN / "rtl").glob("*.sv"))
    for seed, half in RUNS:
        os.environ["T2_HALF"] = str(half)
        os.environ["T2_CPB"] = "16"
        res = cocotb_run.run(
            "t2_qspi_sfdp_r1",
            "t2_qspi_sfdp_top",
            sources,
            "t2_qspi_sfdp_bench",
            DESIGN / "tests",
            parameters={"CLKS_PER_BIT": 16, "TIMEOUT_CYCLES": 3000, "HALF": half},
            seed=seed,
        )
        assert res is not False, "cocotb run failed for seed %d" % seed
