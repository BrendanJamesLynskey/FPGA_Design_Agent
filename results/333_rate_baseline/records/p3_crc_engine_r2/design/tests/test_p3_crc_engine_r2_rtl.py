"""pytest entry: runs the cocotb bench on the register core for several seeds."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flow import cocotb_run  # noqa: E402

DESIGN_DIR = Path(__file__).resolve().parents[1]
NAME = "p3_crc_engine_r2"
TOPLEVEL = "p3_crc_engine_core"
SEEDS = (1, 2, 3)


def test_p3_crc_engine_r2_rtl():
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    for seed in SEEDS:
        cocotb_run.run(
            NAME,
            TOPLEVEL,
            sources,
            "crc_bench",
            DESIGN_DIR / "tests",
            parameters={},
            seed=seed,
        )
