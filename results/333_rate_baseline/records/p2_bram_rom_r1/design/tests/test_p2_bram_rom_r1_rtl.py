"""pytest entry: runs the cocotb bench on p2_bram_rom_core for several seeds."""
from pathlib import Path

import pytest

from flow import cocotb_run

DESIGN_DIR = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_p2_bram_rom_r1_rtl(seed):
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    res = cocotb_run.run(
        "p2_bram_rom_r1",
        "p2_bram_rom_core",
        sources,
        "bench_p2_bram_rom",
        DESIGN_DIR / "tests",
        parameters={},
        seed=seed,
    )
    assert res is not False
