import sys
from pathlib import Path

from flow import cocotb_run

DESIGN_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DESIGN_DIR))

NAME = "b254_S_p3_crc_engine_r1"


def test_rtl():
    sources = sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run(NAME, "p3_crc_engine_core", sources, "crc_bench",
                       DESIGN_DIR / "tests", parameters={}, seed=seed)
