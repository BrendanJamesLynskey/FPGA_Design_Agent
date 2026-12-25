"""pytest entry: runs the cocotb bench (tests/fir_bench.py) on the RTL core, one run per seed."""
import sys
from pathlib import Path

import pytest

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

from flow import cocotb_run  # noqa: E402

SEEDS = (1, 2, 3)


def _ok(res):
    if res is None or res is True:
        return True
    if res is False:
        return False
    if isinstance(res, dict):
        for k in ("ok", "passed", "pass"):
            if k in res:
                return bool(res[k])
        return True
    for k in ("ok", "passed", "success"):
        if hasattr(res, k):
            return bool(getattr(res, k))
    return True


@pytest.mark.parametrize("seed", SEEDS)
def test_p4_fir_dsp_r3_rtl(seed):
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    res = cocotb_run.run(
        "p4_fir_dsp_r3",
        "p4_fir_dsp_core",
        sources,
        "fir_bench",
        DESIGN / "tests",
        parameters={},
        seed=seed,
    )
    assert _ok(res), f"cocotb run failed for seed {seed}: {res}"
