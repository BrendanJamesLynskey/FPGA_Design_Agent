import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
for _p in DESIGN.parents:
    if (_p / "flow").is_dir():
        sys.path.insert(0, str(_p))
        break

from flow import cocotb_run  # noqa: E402

SEEDS = (1, 2, 3)


def test_p6_glitchfree_mux_r1_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in SEEDS:
        cocotb_run.run(
            "p6_glitchfree_mux_r1",
            "p6_glitchfree_mux_core",
            sources,
            "p6_mux_bench",
            DESIGN / "tests",
            parameters={},
            seed=seed,
        )
