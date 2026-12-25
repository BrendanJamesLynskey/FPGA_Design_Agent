"""pytest entry: runs the cocotb bench (tests/p5_bench.py) against rtl/*.sv on several seeds."""
from pathlib import Path

from flow import cocotb_run

DESIGN_DIR = Path(__file__).resolve().parents[1]
# COUNTER_WIDTH is shortened so that the counters wrap within the bench; the bench's model uses the same value
PARAMETERS = {"COUNTER_WIDTH": 12}
SEEDS = (1, 2, 3)


def test_p5_async_fifo_r1_rtl():
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    assert sources, "no RTL sources"
    for seed in SEEDS:
        cocotb_run.run(
            "p5_async_fifo_r1",
            "p5_async_fifo_core",
            sources,
            "p5_bench",
            DESIGN_DIR / "tests",
            parameters=PARAMETERS,
            seed=seed,
        )
