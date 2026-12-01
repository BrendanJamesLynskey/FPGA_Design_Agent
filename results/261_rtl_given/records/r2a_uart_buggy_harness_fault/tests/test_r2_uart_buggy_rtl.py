"""pytest entry: runs the cocotb bench on the RTL for three seeds / CLKS_PER_BIT values."""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from flow import cocotb_run  # noqa: E402

DESIGN_DIR = Path(__file__).resolve().parents[1]

# seed -> CLKS_PER_BIT (16 default, 4 minimum, 10 another even value)
RUNS = [(1, 16), (2, 4), (3, 10)]


@pytest.mark.parametrize("seed,cpb", RUNS)
def test_uart_rx_rtl(seed, cpb):
    os.environ["UART_CPB"] = str(cpb)
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    cocotb_run.run(
        "r2_uart_buggy",
        "uart_rx",
        sources,
        "uart_bench",
        DESIGN_DIR / "tests",
        parameters={"CLKS_PER_BIT": cpb},
        seed=seed,
    )
