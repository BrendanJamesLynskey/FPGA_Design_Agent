"""Pytest entry: runs the cocotb bench on p3_crc_engine_core for several seeds."""
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

from flow import cocotb_run  # noqa: E402


def _run(seed):
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    cocotb_run.run(
        "p3_crc_engine_r3",
        "p3_crc_engine_core",
        sources,
        "test_p3_crc_engine_bench",
        DESIGN / "tests",
        parameters={},
        seed=seed,
    )


def test_seed_1():
    _run(1)


def test_seed_2():
    _run(2)


def test_seed_3():
    _run(3)
