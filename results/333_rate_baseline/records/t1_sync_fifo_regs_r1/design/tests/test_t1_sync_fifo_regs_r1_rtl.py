"""pytest entry: runs the cocotb bench (test_fifo_bench) on the RTL for each seed."""
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from flow import cocotb_run  # noqa: E402

PARAMS = {"CLKS_PER_BIT": 8, "TIMEOUT_CYCLES": 2000}  # same values as PARAMS in test_fifo_bench.py
SEEDS = (1, 2, 3)


def test_rtl_bench():
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in SEEDS:
        cocotb_run.run(
            "t1_sync_fifo_regs_r1",
            "t1_sync_fifo_regs_top",
            sources,
            "test_fifo_bench",
            Path(__file__).resolve().parent,
            parameters=PARAMS,
            seed=seed,
        )
