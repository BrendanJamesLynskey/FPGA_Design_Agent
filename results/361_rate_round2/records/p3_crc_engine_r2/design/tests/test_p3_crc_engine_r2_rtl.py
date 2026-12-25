"""pytest entry: runs the cocotb bench on the core for several seeds."""
import sys
from pathlib import Path

DESIGN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from flow import cocotb_run  # noqa: E402


def test_p3_crc_engine_r2_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "p3_crc_engine_r2",
            "p3_crc_engine_core",
            sources,
            "p3_crc_engine_bench,p3_crc_engine_struct",
            Path(__file__).resolve().parent,
            parameters={},
            seed=seed,
        )
