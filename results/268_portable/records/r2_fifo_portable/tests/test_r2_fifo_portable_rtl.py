import os
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))

from flow import cocotb_run  # noqa: E402

# (seed, WIDTH, DEPTH, AF_LEVEL): defaults on seeds 1-3, boundary variants on 4-5
CONFIGS = [
    (1, 8, 8, 6),
    (2, 8, 8, 6),
    (3, 8, 8, 6),
    (4, 8, 4, 1),
    (5, 8, 4, 4),
]


def test_r2_fifo_portable_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed, w, d, af in CONFIGS:
        os.environ["FIFO_PARAMS"] = f"{w},{d},{af}"
        cocotb_run.run(
            "r2_fifo_portable",
            "sync_fifo",
            sources,
            "test_r2_fifo_portable",
            DESIGN / "tests",
            parameters={"WIDTH": w, "DEPTH": d, "AF_LEVEL": af},
            seed=seed,
        )
