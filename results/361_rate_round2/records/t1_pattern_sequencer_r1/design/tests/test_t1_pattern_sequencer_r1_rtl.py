"""pytest entry: runs the cocotb bench against rtl/*.sv for three seeds (shortened timing parameters)."""
from pathlib import Path

import pytest

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]
PARAMS = {"CLKS_PER_BIT": 8, "TIMEOUT_CYCLES": 4000, "BUILD_STAMP": 0,
          "DEBOUNCE_CYCLES": 40, "TICK_CYCLES": 3}


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_t1_pattern_sequencer_r1_rtl(seed):
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN / "rtl").glob("*.sv"))
    res = cocotb_run.run("t1_pattern_sequencer_r1_rtl", "t1_pattern_sequencer_top", sources,
                         "t1_pattern_sequencer_bench", DESIGN / "tests",
                         parameters=PARAMS, seed=seed)
    if res is False:
        pytest.fail("cocotb run failed")
    for attr in ("ok", "passed", "success"):
        if getattr(res, attr, True) is False:
            pytest.fail(f"cocotb run failed ({attr} is False)")
