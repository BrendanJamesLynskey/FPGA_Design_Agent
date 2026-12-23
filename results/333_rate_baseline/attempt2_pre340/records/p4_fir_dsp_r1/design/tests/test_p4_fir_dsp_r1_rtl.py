import sys
from pathlib import Path

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))
sys.path.insert(0, str(DESIGN_DIR / "tests"))

from flow import cocotb_run  # noqa: E402


def test_p4_fir_dsp_r1_rtl():
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "p4_fir_dsp_r1",
            "p4_fir_dsp_core",
            sources,
            "p4_fir_dsp_bench",
            DESIGN_DIR / "tests",
            parameters={},
            seed=seed,
        )
