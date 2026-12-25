import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flow import cocotb_run  # noqa: E402

DESIGN_DIR = Path(__file__).resolve().parents[1]
SEEDS = (1, 2, 3)


def test_p3_crc_engine_r3_rtl():
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    for seed in SEEDS:
        cocotb_run.run(
            "p3_crc_engine_r3",
            "p3_crc_engine_core",
            sources,
            "crc_bench",
            DESIGN_DIR / "tests",
            parameters={},
            seed=seed,
        )
