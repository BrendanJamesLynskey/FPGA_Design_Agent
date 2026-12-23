"""pytest entry: builds the RTL with the small bench parameters and runs the cocotb bench for several seeds."""
import sys
from pathlib import Path

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from flow import cocotb_run  # noqa: E402
from marquee_params import PARAMS  # noqa: E402

SEEDS = (1, 2, 3)


def test_t2_sevenseg_marquee_r1_rtl():
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    for seed in SEEDS:
        cocotb_run.run(
            "t2_sevenseg_marquee_r1",
            "t2_sevenseg_marquee_top",
            sources,
            "marquee_bench,marquee_static",
            Path(__file__).resolve().parent,
            parameters=dict(PARAMS),
            seed=seed,
        )
