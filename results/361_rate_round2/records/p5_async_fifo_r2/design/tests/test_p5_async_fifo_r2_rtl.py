"""pytest entry: runs the cocotb bench on the register-port core for several seeds."""
import sys
from pathlib import Path

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))


def test_p5_async_fifo_r2_rtl():
    from flow import cocotb_run

    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "p5_async_fifo_r2",
            "p5_async_fifo_core",
            sources,
            "p5_async_fifo_bench",
            DESIGN_DIR / "tests",
            parameters={},
            seed=seed,
        )
