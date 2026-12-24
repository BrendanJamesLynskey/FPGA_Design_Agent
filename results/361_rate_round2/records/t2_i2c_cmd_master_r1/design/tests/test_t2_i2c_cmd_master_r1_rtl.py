"""pytest entry: runs the cocotb bench (tests/i2c_bench.py) against rtl/*.sv on three seeds.

Seeds 1 and 2 use a small QUARTER and a fast UART so the bench is quick; seed 3 uses the default QUARTER of 250
(100 kHz SCL), which covers REQ-13 with the real divider.  The bench reads QUARTER from the INFO register and
sets the model to the same value.  CLKS_PER_BIT and TIMEOUT_CYCLES belong to the shell link only.
"""
import os
import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
for p in [DESIGN, *DESIGN.parents]:
    if (p / "flow").is_dir():
        sys.path.insert(0, str(p))
        break

from flow import cocotb_run  # noqa: E402

CPB = 10
TMO = 4000

CASES = [(1, 4), (2, 6), (3, 250)]


@pytest.mark.parametrize("seed,quarter", CASES)
def test_i2c_cmd_master(seed, quarter):
    os.environ["I2C_CPB"] = str(CPB)
    os.environ["I2C_TMO"] = str(TMO)
    os.environ["I2C_QUARTER"] = str(quarter)
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN / "rtl").glob("*.sv"))
    cocotb_run.run(
        "t2_i2c_cmd_master_r1",
        "t2_i2c_cmd_master_top",
        sources,
        "i2c_bench",
        DESIGN / "tests",
        parameters={"CLKS_PER_BIT": CPB, "TIMEOUT_CYCLES": TMO, "BUILD_STAMP": 0, "QUARTER": quarter},
        seed=seed,
    )
