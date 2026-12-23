"""pytest entry: runs the cocotb bench (tests/p5_bench.py) on the register core, three seeds.

Seed 2 builds the core with COUNTER_WIDTH=16 so the counter-wrap test reaches the wrap in
65536 clocks; the model takes the same value through P5_CW.
"""
import os
import re
from pathlib import Path

import pytest

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]
TESTS = DESIGN / "tests"


def _core_name(sources):
    """The module with the register port (declares h_we as an input); the top only wires it."""
    for f in sources:
        text = f.read_text()
        for m in re.finditer(r"\bmodule\s+(\w+)(.*?)\bendmodule", text, re.S):
            if re.search(r"\binput\b[^;,)]*\bh_we\b", m.group(2)):
                return m.group(1)
    return "p5_async_fifo_core"


@pytest.mark.parametrize("seed,cw", [(1, 32), (2, 16), (3, 32)])
def test_p5_async_fifo_r1_rtl(seed, cw):
    os.environ["P5_CW"] = str(cw)
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    params = {} if cw == 32 else {"COUNTER_WIDTH": cw}
    cocotb_run.run(
        "p5_async_fifo_r1",
        _core_name(sources),
        sources,
        "p5_bench",
        TESTS,
        parameters=params,
        seed=seed,
    )
