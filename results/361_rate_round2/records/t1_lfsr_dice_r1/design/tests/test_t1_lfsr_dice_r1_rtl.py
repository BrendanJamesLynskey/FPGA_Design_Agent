"""Pytest entry: runs the cocotb bench dice_bench on the RTL, one run per seed."""
import inspect
from pathlib import Path

import pytest

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]
PARAMS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=4000, BUILD_STAMP=0,
              DEBOUNCE_CYCLES=3, REFRESH_BITS=4)


def _module_arg(name):
    try:
        ann = str(inspect.signature(cocotb_run.run).parameters["test_module"].annotation)
    except Exception:
        ann = ""
    return [name] if ("list" in ann.lower() or "sequence" in ann.lower()) else name


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_rtl(seed):
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN / "rtl").glob("*.sv"))
    res = cocotb_run.run(
        "t1_lfsr_dice_r1",
        "t1_lfsr_dice_top",
        sources,
        _module_arg("dice_bench"),
        DESIGN / "tests",
        parameters=PARAMS,
        seed=seed,
    )
    if isinstance(res, bool):
        assert res
