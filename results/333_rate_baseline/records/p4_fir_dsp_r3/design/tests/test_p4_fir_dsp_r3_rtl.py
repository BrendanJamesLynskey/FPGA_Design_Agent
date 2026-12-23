"""pytest entry: runs the cocotb bench (tests/fir_bench.py) on p4_fir_dsp_core, three seeds."""
from pathlib import Path

import pytest

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_fir_bench(seed):
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    cocotb_run.run(
        "p4_fir_dsp_r3",
        "p4_fir_dsp_core",
        sources,
        "fir_bench",
        Path(__file__).resolve().parent,
        parameters={},
        seed=seed,
    )
