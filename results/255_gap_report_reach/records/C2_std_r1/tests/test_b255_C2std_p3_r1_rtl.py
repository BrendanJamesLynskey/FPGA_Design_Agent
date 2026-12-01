from pathlib import Path

import pytest

from flow import cocotb_run

DESIGN_DIR = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_rtl(seed):
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    cocotb_run.run(
        "b255_C2std_p3_r1",
        "p3_crc_engine_core",
        sources,
        "b255_bench",
        DESIGN_DIR / "tests",
        parameters={},
        seed=seed,
    )
