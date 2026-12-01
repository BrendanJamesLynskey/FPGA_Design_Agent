import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
sys.path.insert(0, str(DESIGN / "tests"))

from flow import cocotb_run  # noqa: E402


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_r4_fifo_buggy_rtl(seed):
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    cocotb_run.run(
        "r4_fifo_buggy",
        "sync_fifo",
        sources,
        "fifo_bench",
        DESIGN / "tests",
        parameters={"WIDTH": 8, "DEPTH": 8, "AF_LEVEL": 6},
        seed=seed,
    )
