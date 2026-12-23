"""Pytest entry: runs the cocotb bench against the RTL, one run per seed."""
import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
for _p in DESIGN.parents:
    if (_p / "flow").is_dir():
        sys.path.insert(0, str(_p))
        break


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_p2_bram_rom_r2_rtl(seed):
    from flow import cocotb_run

    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    jtag = DESIGN / "data" / "jtag_bus.sv"  # supplied bus, instantiated by the top
    if jtag.exists():
        sources.append(jtag)
    cocotb_run.run(
        "p2_bram_rom_r2",
        "p2_bram_rom_core",
        sources,
        "p2_bram_rom_r2_bench",
        DESIGN / "tests",
        parameters={},
        seed=seed,
    )
