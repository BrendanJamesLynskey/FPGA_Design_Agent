import os
from pathlib import Path

import pytest

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]

# (seed, CLKS_PER_BIT): default 16 twice, then other even values (REQ-24)
RUNS = [(1, 16), (2, 16), (3, 4), (4, 6), (5, 10)]


@pytest.mark.parametrize("seed,cpb", RUNS)
def test_uart_rx_rtl(seed, cpb):
    os.environ["UART_CPB"] = str(cpb)
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    cocotb_run.run(
        "r1_uart_seq",
        "uart_rx",
        sources,
        "tb_uart_rx",
        DESIGN / "tests",
        parameters={"CLKS_PER_BIT": cpb},
        seed=seed,
    )
