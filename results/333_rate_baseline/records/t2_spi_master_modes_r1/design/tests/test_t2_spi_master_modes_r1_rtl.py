"""Pytest entry: runs the cocotb bench (tests/spi_bench.py) on the RTL for several seeds."""
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
for p in Path(__file__).resolve().parents:
    if (p / "flow").is_dir() and str(p) not in sys.path:
        sys.path.append(str(p))

from flow import cocotb_run  # noqa: E402

PARAMS = {"CLKS_PER_BIT": 12, "TIMEOUT_CYCLES": 2000, "BUILD_STAMP": 0}


def _run(seed):
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN / "rtl").glob("*.sv"))
    return cocotb_run.run(
        "t2_spi_master_modes_r1",
        "t2_spi_master_modes_top",
        sources,
        "spi_bench",
        DESIGN / "tests",
        parameters=PARAMS,
        seed=seed,
    )


def test_rtl_seed1():
    _run(1)


def test_rtl_seed2():
    _run(2)


def test_rtl_seed3():
    _run(3)
