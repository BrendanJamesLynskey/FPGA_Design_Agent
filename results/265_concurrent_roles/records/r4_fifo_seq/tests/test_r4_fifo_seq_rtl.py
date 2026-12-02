import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

from flow import cocotb_run  # noqa: E402


def test_fifo_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "r4_fifo_seq",
            "sync_fifo",
            sources,
            "fifo_bench",
            Path(__file__).resolve().parent,
            parameters={"WIDTH": 8, "DEPTH": 8, "AF_LEVEL": 6},
            seed=seed,
        )
