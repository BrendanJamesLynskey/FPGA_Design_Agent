"""pytest entry: runs the cocotb bench (tests/pseq_bench.py) against rtl/*.sv for three seeds."""
from pathlib import Path

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]
# keep identical to P in pseq_bench.py (small values keep the simulation short)
PARAMS = dict(CLKS_PER_BIT=10, TIMEOUT_CYCLES=3000, DEBOUNCE_CYCLES=40, TICK_CYCLES=50)


def test_t1_pattern_sequencer_r1_rtl():
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        res = cocotb_run.run(
            "t1_pattern_sequencer_r1",
            "t1_pattern_sequencer_top",
            sources,
            "pseq_bench",
            DESIGN / "tests",
            parameters=PARAMS,
            seed=seed,
        )
        ok = getattr(res, "passed", res)
        assert ok is not False, f"seed {seed} failed: {res}"
