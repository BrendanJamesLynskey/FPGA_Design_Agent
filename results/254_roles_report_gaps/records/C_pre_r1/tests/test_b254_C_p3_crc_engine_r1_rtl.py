"""Pytest entry: runs the cocotb bench on p3_crc_engine_core for three seeds."""
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

import pytest
from flow import cocotb_run


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_rtl(seed):
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    cocotb_run.run(
        "p3_crc_engine",
        "p3_crc_engine_core",
        sources,
        "test_p3_crc_engine_bench",
        DESIGN / "tests",
        parameters={},
        seed=seed,
    )
