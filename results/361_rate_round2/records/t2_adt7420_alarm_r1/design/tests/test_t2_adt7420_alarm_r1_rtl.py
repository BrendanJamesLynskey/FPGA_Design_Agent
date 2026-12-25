"""pytest entry: runs the cocotb bench tb_t2_alarm against the RTL for each seed."""
import sys
from pathlib import Path

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))

from flow import cocotb_run  # noqa: E402

# The bench shortens the design's timing so it runs fast; the same values are in tests/tb_t2_alarm.py
# (CPB, TMO, Q, P) and in the model the bench builds.
PARAMETERS = {
    "CLKS_PER_BIT": 8,
    "TIMEOUT_CYCLES": 20000,
    "QUARTER": 6,
    "PERIOD_CYCLES": 16000,
}
SEEDS = (1, 2, 3)


def test_t2_adt7420_alarm_r1_rtl():
    tests_dir = DESIGN_DIR / "tests"
    sources = (list(cocotb_run.SHELL_RTL) + sorted((DESIGN_DIR / "rtl").glob("*.sv"))
               + [tests_dir / "t2_tb_wrap.sv"])
    for seed in SEEDS:
        cocotb_run.run(
            "t2_adt7420_alarm_r1_rtl",
            "t2_tb_wrap",
            sources,
            "tb_t2_alarm",
            tests_dir,
            parameters=PARAMETERS,
            seed=seed,
        )
