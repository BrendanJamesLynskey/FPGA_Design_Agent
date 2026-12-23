"""pytest entry: runs the cocotb bench (bench_adt7420) against the RTL, one run per seed."""
from pathlib import Path

import flow.cocotb_run as cocotb_run

DESIGN_DIR = Path(__file__).resolve().parents[1]
TEST_DIR = DESIGN_DIR / "tests"

# Small timing values for simulation (same values as PARAMS in bench_adt7420.py and in the model).
PARAMS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=2000, BUILD_STAMP=0x5A5A1234, QUARTER=8, PERIOD_CYCLES=7000)
SEEDS = (1, 2, 3)


def _sources():
    rtl = DESIGN_DIR / "rtl"
    return (cocotb_run.SHELL_RTL + sorted(rtl.glob("*.sv")) + sorted(rtl.glob("*.v"))
            + [TEST_DIR / "tb_adt7420.sv"])


def test_t2_adt7420_alarm_r1_rtl():
    for seed in SEEDS:
        cocotb_run.run("t2_adt7420_alarm_r1", "tb_adt7420", _sources(), "bench_adt7420", TEST_DIR,
                       parameters=PARAMS, seed=seed)
