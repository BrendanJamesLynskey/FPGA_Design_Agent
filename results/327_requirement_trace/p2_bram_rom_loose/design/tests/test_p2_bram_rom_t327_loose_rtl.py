"""pytest entry: runs the cocotb bench (p2_mem_march_bench) on the RTL for each seed."""
import sys
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))

from flow import cocotb_run  # noqa: E402

NAME = "p2_bram_rom_t327_loose"
TOPLEVEL = "p2_mem_march_core"   # the register core: the one simulated toplevel


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_rtl(seed):
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    cocotb_run.run(
        NAME,
        TOPLEVEL,
        sources,
        "p2_mem_march_bench",
        DESIGN_DIR / "tests",
        parameters={},
        seed=seed,
    )
