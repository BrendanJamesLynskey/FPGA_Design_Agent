"""pytest entry: runs the cocotb bench on the register core for several seeds."""
import sys
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))
sys.path.insert(0, str(DESIGN_DIR / "tests"))

from flow import cocotb_run  # noqa: E402


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_p2_bram_rom_rtl(seed):
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    cocotb_run.run(
        "p2_bram_rom_r1",
        "p2_bram_rom_core",
        sources,
        "bench_p2_bram_rom",
        DESIGN_DIR / "tests",
        parameters={},
        seed=seed,
    )
