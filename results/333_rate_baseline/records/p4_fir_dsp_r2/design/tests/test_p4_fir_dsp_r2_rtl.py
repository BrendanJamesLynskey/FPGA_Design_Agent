"""pytest entry: runs the cocotb bench against the RTL core, one run per seed."""
from pathlib import Path

import pytest

from flow import cocotb_run

DESIGN_DIR = Path(__file__).resolve().parents[1]
TEST_DIR = Path(__file__).resolve().parent


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_p4_fir_dsp_core_bench(seed):
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    cocotb_run.run(
        "p4_fir_dsp_r2",
        "p4_fir_dsp_core",
        sources,
        "p4_fir_dsp_bench,p4_fir_dsp_struct",
        TEST_DIR,
        parameters={},
        seed=seed,
    )
