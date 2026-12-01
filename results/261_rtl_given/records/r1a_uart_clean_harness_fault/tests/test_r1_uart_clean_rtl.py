import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flow import cocotb_run  # noqa: E402

DESIGN = Path(__file__).resolve().parents[1]

# (seed, CLKS_PER_BIT): three seeds at the default, then 4 and 64 (REQ-25)
CASES = [(1, 16), (2, 16), (3, 16), (4, 4), (5, 64)]


@pytest.mark.parametrize("seed,cpb", CASES)
def test_r1_uart_clean_rtl(seed, cpb):
    os.environ["UART_CPB"] = str(cpb)
    name = "r1_uart_clean" if cpb == 16 else f"r1_uart_clean_cpb{cpb}"
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    res = cocotb_run.run(
        name,
        "uart_rx",
        sources,
        "uart_bench",
        Path(__file__).resolve().parent,
        parameters={"CLKS_PER_BIT": cpb},
        seed=seed,
    )
    if isinstance(res, bool):
        assert res
