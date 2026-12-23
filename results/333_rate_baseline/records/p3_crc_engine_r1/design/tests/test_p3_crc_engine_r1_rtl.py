"""Pytest entry: runs the cocotb bench (tests/crc_bench.py) on the RTL for several seeds."""
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from flow import cocotb_run  # noqa: E402

HALF = 40


def _run(seed):
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    return cocotb_run.run(
        "p3_crc_engine_r1",
        "p3_crc_engine_core",
        sources,
        "crc_bench",
        Path(__file__).resolve().parent,
        parameters={"HEARTBEAT_HALF_PERIOD_CYCLES": HALF},
        seed=seed,
    )


def test_seed_1():
    _run(1)


def test_seed_2():
    _run(2)


def test_seed_3():
    _run(3)
