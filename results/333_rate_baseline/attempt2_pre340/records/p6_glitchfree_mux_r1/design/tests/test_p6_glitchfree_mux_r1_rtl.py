"""pytest entry: runs the cocotb bench (tests/p6_bench.py) on the register core, one run per seed."""
import sys
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))

from flow import cocotb_run  # noqa: E402


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_p6_glitchfree_mux_r1_rtl(seed):
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    cocotb_run.run(
        "p6_glitchfree_mux_r1",
        "p6_glitchfree_mux_core",
        sources,
        "p6_bench",
        DESIGN_DIR / "tests",
        parameters={},
        seed=seed,
    )
