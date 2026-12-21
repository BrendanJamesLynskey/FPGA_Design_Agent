import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flow import cocotb_run  # noqa: E402

DESIGN = Path(__file__).resolve().parents[1]


def test_p4_fir_dsp_r1_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "p4_fir_dsp_r1",
            "p4_fir_dsp_core",
            sources,
            "fir_bench",
            Path(__file__).resolve().parent,
            parameters={},
            seed=seed,
        )
