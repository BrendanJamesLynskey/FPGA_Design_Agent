"""pytest entry: runs the cocotb bench (tests/t1_fifo_bench.py) against the RTL, one run per seed."""
from pathlib import Path

import pytest

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]
TESTS = DESIGN / "tests"
CLKS_PER_BIT = 8  # must equal CPB in t1_fifo_bench.py


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_rtl(seed):
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN / "rtl").glob("*.sv"))
    res = cocotb_run.run(
        "t1_sync_fifo_regs_r1",
        "t1_sync_fifo_regs_top",
        sources,
        "t1_fifo_bench",
        TESTS,
        parameters={"CLKS_PER_BIT": CLKS_PER_BIT, "TIMEOUT_CYCLES": 0},
        seed=seed,
    )
    if isinstance(res, bool):
        assert res
