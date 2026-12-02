"""pytest entry: runs the cocotb bench afifo_bench against rtl/*.sv for three seeds."""
import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

from flow import cocotb_run  # noqa: E402


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_r6_afifo_portable_rtl(seed):
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    cocotb_run.run(
        "r6_afifo_portable",
        "async_fifo",
        sources,
        "afifo_bench",
        DESIGN / "tests",
        parameters={"WIDTH": 8, "DEPTH": 8},
        seed=seed,
    )
