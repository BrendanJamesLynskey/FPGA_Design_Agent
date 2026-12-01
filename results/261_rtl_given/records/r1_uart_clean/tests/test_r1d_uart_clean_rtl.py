import os
from pathlib import Path

import pytest

from flow import cocotb_run

DESIGN_DIR = Path(__file__).resolve().parents[1]

# (seed, CLKS_PER_BIT): seeds 1-3 at the default 16, seeds 4 and 5 at 4 and 6 (REQ-14, REQ-14b)
RUNS = [(1, 16), (2, 16), (3, 16), (4, 4), (5, 6)]


@pytest.mark.parametrize("seed,cpb", RUNS)
def test_uart_rx_rtl(seed, cpb):
    os.environ["UART_CPB"] = str(cpb)
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    cocotb_run.run(
        "r1d_uart_clean",
        "uart_rx",
        sources,
        "test_uart_rx_bench",
        DESIGN_DIR / "tests",
        parameters={"CLKS_PER_BIT": cpb},
        seed=seed,
    )
