"""pytest entry: run the cocotb bench (tests/i2c_bench.py) against rtl/*.sv under tb_i2c_wrap.sv.

Reduced timing parameters keep the bench fast: UART at 8 clocks per bit, QUARTER 64 (SCL period 256 clocks),
a short shell frame timeout. The bench and the model use the same values (constants at the top of i2c_bench.py).
"""
import sys
from pathlib import Path

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))

import pytest  # noqa: E402

from flow import cocotb_run  # noqa: E402

PARAMS = {"CLKS_PER_BIT": 8, "TIMEOUT_CYCLES": 1000, "BUILD_STAMP": 0, "QUARTER": 64}
SEEDS = (1, 2, 3)


def _ok(res):
    for attr in ("ok", "passed", "success"):
        if hasattr(res, attr):
            return bool(getattr(res, attr))
    if isinstance(res, bool):
        return res
    return True


@pytest.mark.parametrize("seed", SEEDS)
def test_i2c_cmd_master_rtl(seed):
    sources = list(cocotb_run.SHELL_RTL) + sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    sources.append(DESIGN_DIR / "tests" / "tb_i2c_wrap.sv")
    res = cocotb_run.run(
        "t2_i2c_cmd_master_r1",
        "tb_i2c_wrap",
        sources,
        "i2c_bench",
        DESIGN_DIR / "tests",
        parameters=PARAMS,
        seed=seed,
    )
    assert _ok(res), f"cocotb bench failed for seed {seed}"
