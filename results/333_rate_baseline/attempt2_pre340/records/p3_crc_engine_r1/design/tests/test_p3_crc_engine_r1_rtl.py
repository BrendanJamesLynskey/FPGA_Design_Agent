"""pytest entry: runs the cocotb bench on p3_crc_engine_core for several seeds."""
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from flow import cocotb_run  # noqa: E402

SEEDS = (1, 2, 3)


def test_p3_crc_engine_r1_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in SEEDS:
        cocotb_run.run(
            "p3_crc_engine_r1",
            "p3_crc_engine_core",
            sources,
            "crc_bench",
            Path(__file__).resolve().parent,
            parameters={},
            seed=seed,
        )
