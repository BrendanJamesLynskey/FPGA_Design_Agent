import os
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

from flow import cocotb_run  # noqa: E402

# (seed, CLKS_PER_BIT): seeds 1-3 at the default, others cover other even values (REQ-21)
RUNS = [(1, 16), (2, 16), (3, 16), (4, 4), (5, 6), (6, 10)]


def test_uart_rx_bench():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed, cpb in RUNS:
        os.environ["BENCH_CPB"] = str(cpb)
        cocotb_run.run(
            "r2_uart_conc",
            "uart_rx",
            sources,
            "uart_rx_bench",
            DESIGN / "tests",
            parameters={"CLKS_PER_BIT": cpb},
            seed=seed,
        )
