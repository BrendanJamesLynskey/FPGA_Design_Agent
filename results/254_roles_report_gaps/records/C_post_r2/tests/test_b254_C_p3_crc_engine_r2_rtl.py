"""Pytest entry: runs the cocotb bench (crc_bench) on p3_crc_engine_core for several seeds."""
from pathlib import Path

from flow import cocotb_run

DESIGN_DIR = Path(__file__).resolve().parents[1]
SEEDS = (1, 2, 3)


def test_core_bench():
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    for seed in SEEDS:
        cocotb_run.run(
            "b254_C_p3_crc_engine_r2",
            "p3_crc_engine_core",
            sources,
            "crc_bench",
            DESIGN_DIR / "tests",
            parameters={},
            seed=seed,
        )
