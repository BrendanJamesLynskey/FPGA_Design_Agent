"""pytest entry: runs the cocotb bench against rtl/*.sv for several seeds (V2/V3 read each seed's results.xml)."""
import sys
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))
sys.path.insert(0, str(DESIGN_DIR / "tests"))

from flow import cocotb_run  # noqa: E402

SEEDS = (1, 2, 3)


@pytest.mark.parametrize("seed", SEEDS)
def test_p5_async_fifo_r2_rtl(seed):
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    res = cocotb_run.run(
        "p5_async_fifo_r2",
        "p5_async_fifo_core",
        sources,
        "p5_async_fifo_bench",
        DESIGN_DIR / "tests",
        parameters={},
        seed=seed,
    )
    assert res is not False
