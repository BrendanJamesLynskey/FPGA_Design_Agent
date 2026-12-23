"""pytest entry: runs the cocotb bench (tests/p11_bench.py) on the counter."""
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]

from flow import cocotb_run  # noqa: E402


def test_p11_two_digit_rtl():
    cocotb_run.run("p11_two_digit", "p11_two_digit", sorted((DESIGN / "rtl").glob("*.sv")), "p11_bench", Path(__file__).resolve().parent, seed=1)
