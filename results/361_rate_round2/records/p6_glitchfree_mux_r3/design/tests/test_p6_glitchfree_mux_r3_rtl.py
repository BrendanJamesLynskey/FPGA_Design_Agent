import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flow import cocotb_run  # noqa: E402


def test_p6_glitchfree_mux_r3_rtl():
    design_dir = Path(__file__).resolve().parents[1]
    sources = sorted((design_dir / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "p6_glitchfree_mux_r3",
            "p6_glitchfree_mux_core",
            sources,
            "bench_p6_glitchfree_mux",
            design_dir / "tests",
            seed=seed,
        )
