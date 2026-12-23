"""pytest entry: runs the cocotb bench on p2_bram_rom_core for several seeds."""
import sys
from pathlib import Path

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))
sys.path.insert(0, str(DESIGN_DIR / "tests"))

from flow import cocotb_run  # noqa: E402


def test_p2_bram_rom_r3_rtl():
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            name="p2_bram_rom_r3",
            toplevel="p2_bram_rom_core",
            sources=sources,
            test_module="bench_p2_bram_rom",
            test_dir=DESIGN_DIR / "tests",
            parameters={},
            seed=seed,
        )
