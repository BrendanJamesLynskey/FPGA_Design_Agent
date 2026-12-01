import os
import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from flow import cocotb_run  # noqa: E402

# seed -> CLKS_PER_BIT (even, >= 4): the bench is run at several bit widths (REQ-25)
CONFIGS = [(1, 16), (2, 8), (3, 4), (4, 6)]


@pytest.mark.parametrize("seed,cpb", CONFIGS)
def test_rtl(seed, cpb):
    os.environ["BENCH_CPB"] = str(cpb)
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    cocotb_run.run(
        "r2b_uart_buggy",
        "uart_rx",
        sources,
        "uart_rx_bench",
        DESIGN / "tests",
        parameters={"CLKS_PER_BIT": cpb},
        seed=seed,
    )
