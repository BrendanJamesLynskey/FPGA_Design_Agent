"""pytest entry: runs the cocotb bench on the RTL for three seeds."""
import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
sys.path.insert(0, str(DESIGN / "tests"))

from flow import cocotb_run  # noqa: E402

PARAMS = dict(CLKS_PER_BIT=4, TIMEOUT_CYCLES=2000, SCROLL_CYCLES=2000, REFRESH_BITS=6)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_t2_sevenseg_marquee_r1_rtl(seed):
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN / "rtl").glob("*.sv"))
    cocotb_run.run(
        "t2_sevenseg_marquee_r1",
        "t2_sevenseg_marquee_top",
        sources,
        "test_t2_sevenseg_marquee_bench",
        DESIGN / "tests",
        parameters=PARAMS,
        seed=seed,
    )
