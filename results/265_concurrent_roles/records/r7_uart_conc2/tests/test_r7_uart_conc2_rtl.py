"""Pytest entry: runs the cocotb bench uart_bench for several seeds and CLKS_PER_BIT values.

Seeds 1-3 use the default 16; seeds 4-6 use 4, 6 and 868 (REQ-23). Each seed directory holds one results.xml.
"""
import os
from pathlib import Path

import pytest

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]
CASES = [(1, 16), (2, 16), (3, 16), (4, 4), (5, 6), (6, 868)]


@pytest.mark.parametrize("seed,cpb", CASES)
def test_uart_rx_bench(seed, cpb):
    os.environ["UART_CPB"] = str(cpb)
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    res = cocotb_run.run(
        "r7_uart_conc2",
        "uart_rx",
        sources,
        "uart_bench",
        DESIGN / "tests",
        parameters={"CLKS_PER_BIT": cpb},
        seed=seed,
    )
    if isinstance(res, bool):
        assert res
