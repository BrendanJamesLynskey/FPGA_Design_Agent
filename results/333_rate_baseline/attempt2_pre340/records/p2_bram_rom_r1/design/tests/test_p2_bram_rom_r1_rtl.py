"""pytest entry: runs the cocotb bench on p2_bram_rom_core for several seeds."""
from pathlib import Path

from flow import cocotb_run

DESIGN_DIR = Path(__file__).resolve().parents[1]
TEST_DIR = Path(__file__).resolve().parent


def test_rtl_bench():
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "p2_bram_rom_r1",
            "p2_bram_rom_core",
            sources,
            "p2_bram_rom_bench",
            TEST_DIR,
            parameters={},
            seed=seed,
        )
