from pathlib import Path

from flow import cocotb_run

DESIGN_DIR = Path(__file__).resolve().parents[1]


def test_rtl():
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    cocotb_run.run("sync_fifo_given", "sync_fifo", sources, "sync_fifo_bench", DESIGN_DIR / "tests", parameters={}, seed=1)
