import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
sys.path.insert(0, str(DESIGN / "tests"))

SEEDS = (1, 2, 3)


def test_p6_glitchfree_mux_r2_rtl():
    from flow import cocotb_run
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in SEEDS:
        cocotb_run.run(
            "p6_glitchfree_mux_r2",
            "p6_glitchfree_mux_core",
            sources,
            "p6_mux_bench",
            DESIGN / "tests",
            parameters={},
            seed=seed,
        )
