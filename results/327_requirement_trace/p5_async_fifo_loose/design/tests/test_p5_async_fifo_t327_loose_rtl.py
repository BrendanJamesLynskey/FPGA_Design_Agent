"""pytest entry: runs the cocotb bench (tests/p5_async_fifo_bench.py) against the register core, 3 seeds."""
import re
import sys
from pathlib import Path

import pytest

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))

from flow import cocotb_run  # noqa: E402

NAME = "p5_async_fifo_t327_loose"


def find_core(sources):
    """The register core: the module with the h_we/h_rdata port that does not instantiate jtag_bus."""
    best = None
    for f in sources:
        text = f.read_text()
        for m in re.finditer(r"\bmodule\s+(\w+)(.*?)\bendmodule", text, re.S):
            name, body = m.group(1), m.group(2)
            if "h_rdata" not in body or "h_we" not in body:
                continue
            if "jtag_bus" in body:
                continue
            if name.endswith("_core"):
                return name
            best = best or name
    assert best, "no register core module (with h_we/h_rdata ports) found in rtl/"
    return best


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_rtl(seed):
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    top = find_core(sources)
    res = cocotb_run.run(
        NAME,
        top,
        sources,
        "p5_async_fifo_bench",
        DESIGN_DIR / "tests",
        parameters={"COUNTER_WIDTH": 12},
        seed=seed,
    )
    if isinstance(res, bool):
        assert res
