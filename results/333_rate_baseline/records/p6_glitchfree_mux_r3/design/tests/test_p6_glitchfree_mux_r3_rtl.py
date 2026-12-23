"""pytest entry: runs the cocotb bench on the register core for three seeds."""
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
sys.path.insert(0, str(DESIGN / "tests"))

from flow import cocotb_run  # noqa: E402


def test_p6_glitchfree_mux_r3_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "p6_glitchfree_mux_r3",
            "p6_glitchfree_mux_core",
            sources,
            "test_p6_glitchfree_mux_r3_bench",
            DESIGN / "tests",
            parameters={},
            seed=seed,
        )
