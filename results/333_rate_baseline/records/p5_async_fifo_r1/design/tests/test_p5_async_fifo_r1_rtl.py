"""pytest entry: runs the cocotb bench (tests/p5_async_fifo_bench.py) on the RTL, three seeds."""
import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
sys.path.insert(0, str(DESIGN / "tests"))

from flow import cocotb_run  # noqa: E402

# same values as PARAMS in p5_async_fifo_bench.py (the model takes them too)
PARAMS = {"LED_TOGGLE_WORDS_LOG2": 6}


def _sources():
    srcs = sorted((DESIGN / "rtl").glob("*.sv"))
    bus = DESIGN / "data" / "jtag_bus.sv"
    if bus.exists():
        srcs.append(bus)  # read-only supplied bus, needed to elaborate the top
    return srcs


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_p5_async_fifo_r1_rtl(seed):
    res = cocotb_run.run(
        "p5_async_fifo_r1",
        "p5_async_fifo_core",
        _sources(),
        "p5_async_fifo_bench",
        DESIGN / "tests",
        parameters=PARAMS,
        seed=seed,
    )
    if isinstance(res, dict):
        ok = res.get("ok", res.get("passed", True))
    else:
        ok = getattr(res, "ok", getattr(res, "passed", True))
    assert ok, f"cocotb run failed for seed {seed}: {res}"
