"""pytest entry: run the cocotb bench against the RTL on several seeds."""
from pathlib import Path

from flow import cocotb_run

DESIGN_DIR = Path(__file__).resolve().parents[1]
PARAMS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=4000, BUILD_STAMP=0,
              DEBOUNCE_CYCLES=16, REFRESH_BITS=4)


def test_t1_bcd_updown_r1_rtl():
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run("t1_bcd_updown_r1", "t1_bcd_updown_top", sources,
                       "bench_t1_bcd_updown", DESIGN_DIR / "tests",
                       parameters=PARAMS, seed=seed)
