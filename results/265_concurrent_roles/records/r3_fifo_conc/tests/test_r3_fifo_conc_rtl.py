import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flow import cocotb_run  # noqa: E402

DESIGN = Path(__file__).resolve().parents[1]
SEEDS = (1, 2, 3)


def test_r3_fifo_conc_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in SEEDS:
        cocotb_run.run(
            "r3_fifo_conc",
            "sync_fifo",
            sources,
            "tb_fifo",
            DESIGN / "tests",
            parameters={"WIDTH": 8, "DEPTH": 8, "AF_LEVEL": 6},
            seed=seed,
        )
