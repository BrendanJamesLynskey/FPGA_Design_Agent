"""pytest entry: runs the cocotb bench (tests/p6_mux_bench.py) on the RTL, one run per seed."""
from pathlib import Path

from flow import cocotb_run

DESIGN_DIR = Path(__file__).resolve().parents[1]
TEST_DIR = Path(__file__).resolve().parent
NAME = "p6_glitchfree_mux_r2"
TOPLEVEL = "p6_glitchfree_mux_core"
SEEDS = (1, 2, 3)


def test_p6_glitchfree_mux_r2_rtl():
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    for seed in SEEDS:
        cocotb_run.run(NAME, TOPLEVEL, sources, "p6_mux_bench,p6_struct_bench", TEST_DIR,
                       parameters={}, seed=seed)
