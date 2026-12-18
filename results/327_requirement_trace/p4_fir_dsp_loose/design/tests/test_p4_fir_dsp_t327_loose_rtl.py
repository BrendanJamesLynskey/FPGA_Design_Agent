"""Pytest entry: runs the cocotb bench (tests/fir_bench.py) on the register core, three seeds."""
import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

from flow import cocotb_run  # noqa: E402


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_fir_core(seed):
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    cocotb_run.run(
        "p4_fir_dsp_t327_loose",
        "p4_fir_dsp_core",
        sources,
        ["fir_bench"],
        DESIGN / "tests",
        parameters={},
        seed=seed,
    )
