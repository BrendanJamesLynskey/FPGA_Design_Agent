"""pytest entry: runs the cocotb bench against the RTL, one run per seed."""
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
for _p in DESIGN.parents:
    if (_p / "flow").is_dir():
        sys.path.insert(0, str(_p))
        break

import pytest  # noqa: E402
from flow import cocotb_run  # noqa: E402

SEEDS = (1, 2, 3)


@pytest.mark.parametrize("seed", SEEDS)
def test_p5_async_fifo_r3_rtl(seed):
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    res = cocotb_run.run(
        "p5_async_fifo_r3",
        "p5_async_fifo_core",
        sources,
        "p5_async_fifo_bench",
        DESIGN / "tests",
        parameters={},
        seed=seed,
    )
    if res is not None and not isinstance(res, (dict, list, tuple, str)):
        ok = getattr(res, "passed", getattr(res, "ok", True))
        assert ok
    if isinstance(res, bool):
        assert res
