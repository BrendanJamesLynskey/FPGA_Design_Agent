"""pytest entry: runs the cocotb bench on the RTL for several seeds."""
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
for p in [DESIGN, *DESIGN.parents]:
    if (p / "flow").is_dir():
        sys.path.insert(0, str(p))
        break

from flow import cocotb_run  # noqa: E402

SEEDS = (1, 2, 3)


def test_p4_fir_dsp_r2_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in SEEDS:
        res = cocotb_run.run(
            "p4_fir_dsp_r2",
            "fir32_core",
            sources,
            "test_p4_fir_dsp_r2_bench",
            DESIGN / "tests",
            parameters={},
            seed=seed,
        )
        if res is False:
            raise AssertionError(f"cocotb run failed for seed {seed}")
        ok = getattr(res, "ok", None)
        if ok is False:
            raise AssertionError(f"cocotb run failed for seed {seed}")
