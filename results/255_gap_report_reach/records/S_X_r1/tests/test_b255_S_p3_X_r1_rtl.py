import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import model  # noqa: F401,E402  (the bench imports it too)

from flow import cocotb_run  # noqa: E402

DESIGN_DIR = Path(__file__).resolve().parents[1]
TEST_DIR = DESIGN_DIR / "tests"
TOPLEVEL = "p3_crc_engine_core"  # register core: clk, rst, h_* port


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_p3_crc_engine_rtl(seed):
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    cocotb_run.run(
        "b255_S_p3_X_r1",
        TOPLEVEL,
        sources,
        "crc_bench",
        TEST_DIR,
        parameters={},
        seed=seed,
    )
