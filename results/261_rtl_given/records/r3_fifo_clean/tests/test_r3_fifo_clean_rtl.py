import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
for p in DESIGN.parents:
    if (p / "flow").is_dir():
        sys.path.insert(0, str(p))
        break

from flow import cocotb_run  # noqa: E402


def test_r3_fifo_clean_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    params = {"WIDTH": 8, "DEPTH": 8, "AF_LEVEL": 6}
    for seed in (1, 2, 3):
        cocotb_run.run(
            "r3_fifo_clean",
            "sync_fifo",
            sources,
            "bench_r3_fifo_clean",
            Path(__file__).resolve().parent,
            parameters=params,
            seed=seed,
        )
