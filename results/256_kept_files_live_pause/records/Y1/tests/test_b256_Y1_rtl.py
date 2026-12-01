"""pytest entry: runs the cocotb bench (tests/crc_bench.py) on p3_crc_engine_core for 3 seeds."""
from pathlib import Path

import pytest

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_b256_Y1_rtl(seed):
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    cocotb_run.run(
        "b256_Y1",
        "p3_crc_engine_core",
        sources,
        "crc_bench",
        DESIGN / "tests",
        parameters={},
        seed=seed,
    )
