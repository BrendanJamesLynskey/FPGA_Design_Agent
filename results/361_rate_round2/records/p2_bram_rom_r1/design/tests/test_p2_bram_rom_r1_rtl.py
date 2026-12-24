"""pytest entry: runs the cocotb bench (tests/p2_bram_rom_bench.py) on the RTL, one run per seed."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
DESIGN_DIR = HERE.parents[1]
for _p in HERE.parents:
    if (_p / "flow").is_dir():
        sys.path.insert(0, str(_p))
        break
sys.path.insert(0, str(DESIGN_DIR))

from flow import cocotb_run  # noqa: E402

SEEDS = (1, 2, 3)


def test_p2_bram_rom_r1_rtl():
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    assert sources, "no RTL sources in rtl/"
    for seed in SEEDS:
        cocotb_run.run(
            "p2_bram_rom_r1",
            "p2_bram_rom_core",
            sources,
            "p2_bram_rom_bench",
            DESIGN_DIR / "tests",
            parameters={},
            seed=seed,
        )
