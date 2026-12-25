from pathlib import Path

import pytest

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_p2_bram_rom_r3_rtl(seed):
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    cocotb_run.run(
        "p2_bram_rom_r3",
        "p2_bram_rom_core",
        sources,
        "bench_p2",
        DESIGN / "tests",
        parameters={},
        seed=seed,
    )
