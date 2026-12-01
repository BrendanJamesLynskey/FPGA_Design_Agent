import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from flow import cocotb_run  # noqa: E402

DESIGN = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_b256_X1_rtl(seed):
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    cocotb_run.run(
        "b256_X1",
        "p3_crc_engine_core",
        sources,
        "bench_crc",
        DESIGN / "tests",
        parameters={},
        seed=seed,
    )
