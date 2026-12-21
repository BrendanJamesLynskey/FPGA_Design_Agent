"""pytest entry: runs the cocotb bench (tests/dice_bench.py) against the RTL, one run per seed."""
import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from flow import cocotb_run  # noqa: E402

# small timing values for the bench; dice_bench.py uses the same numbers for the model
PARAMS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=1000, DEBOUNCE_CYCLES=2, REFRESH_BITS=4)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_t1_lfsr_dice_r1_rtl(seed):
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN / "rtl").glob("*.sv"))
    result = cocotb_run.run(
        "t1_lfsr_dice_r1",
        "t1_lfsr_dice_top",
        sources,
        "dice_bench",
        Path(__file__).resolve().parent,
        parameters=PARAMS,
        seed=seed,
    )
    if isinstance(result, bool):
        assert result
