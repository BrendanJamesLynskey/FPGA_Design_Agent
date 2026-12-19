"""Pytest entry: runs the cocotb bench on the register core for several seeds."""
import sys
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))

from flow import cocotb_run  # noqa: E402

SEEDS = (1, 2, 3)


@pytest.mark.parametrize("seed", SEEDS)
def test_p4_fir_dsp_r1_rtl(seed):
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    cocotb_run.run(
        "p4_fir_dsp_r1",
        "p4_fir_dsp_core",
        sources,
        "p4_fir_dsp_r1_bench",
        DESIGN_DIR / "tests",
        parameters={},
        seed=seed,
    )
