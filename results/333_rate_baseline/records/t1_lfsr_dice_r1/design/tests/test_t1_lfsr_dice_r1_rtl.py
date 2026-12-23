"""pytest entry: runs the cocotb bench tests/t1_dice_bench.py against rtl/*.sv for several seeds."""
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

from flow import cocotb_run  # noqa: E402

# the same values as P in t1_dice_bench.py (and so as the model's)
PARAMS = dict(CLKS_PER_BIT=16, TIMEOUT_CYCLES=2000, BUILD_STAMP=0, DEBOUNCE_CYCLES=3, REFRESH_BITS=4)


def test_t1_lfsr_dice_r1_rtl():
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "t1_lfsr_dice_r1",
            "t1_lfsr_dice_top",
            sources,
            "t1_dice_bench",
            Path(__file__).resolve().parent,
            parameters=PARAMS,
            seed=seed,
        )
