import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

from flow import cocotb_run  # noqa: E402


def test_fir4_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "r8_fir4_fpga",
            "fir4",
            sources,
            "fir4_bench",
            DESIGN / "tests",
            parameters={},
            seed=seed,
        )
