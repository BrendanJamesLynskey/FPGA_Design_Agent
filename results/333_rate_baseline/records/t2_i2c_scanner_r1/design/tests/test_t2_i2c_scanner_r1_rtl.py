"""pytest entry: runs the cocotb bench (tests/i2c_bench.py) on the RTL, one run per seed."""
import sys
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(DESIGN_DIR))
sys.path.insert(0, str(TESTS_DIR))

import i2c_params as IP  # noqa: E402
from flow import cocotb_run  # noqa: E402


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_i2c_scanner_rtl(seed):
    sources = (list(cocotb_run.SHELL_RTL)
               + sorted((DESIGN_DIR / "rtl").glob("*.sv"))
               + [TESTS_DIR / "tb_i2c_top.sv"])
    res = cocotb_run.run("t2_i2c_scanner_r1", "t2_i2c_tb", sources, "i2c_bench", TESTS_DIR,
                         parameters=dict(IP.PARAMS), seed=seed)
    assert res is not False
