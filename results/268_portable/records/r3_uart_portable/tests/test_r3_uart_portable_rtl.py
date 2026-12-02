"""pytest entry: runs the cocotb bench (uart_rx_tests) on the RTL for several seeds and CLKS_PER_BIT values."""
import os
import sys
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))

from flow import cocotb_run  # noqa: E402

NAME = "r3_uart_portable"
TOP = "uart_rx"
MODULES = "uart_rx_tests"


def _run(cpb, seed):
    os.environ["UART_CPB"] = str(cpb)
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    res = cocotb_run.run(
        NAME,
        TOP,
        sources,
        MODULES,
        DESIGN_DIR / "tests",
        parameters={"CLKS_PER_BIT": cpb},
        seed=seed,
    )
    if isinstance(res, bool):
        assert res
    return res


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_default_cpb_seeds(seed):
    _run(16, seed)


# REQ-21: other even CLKS_PER_BIT values (own seed numbers so seed1..3 results stay those of the default run)
@pytest.mark.parametrize("cpb,seed", [(4, 11), (6, 12), (8, 13), (10, 14), (12, 15)])
def test_even_cpb(cpb, seed):
    _run(cpb, seed)
