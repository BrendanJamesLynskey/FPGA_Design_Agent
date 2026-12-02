from pathlib import Path

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]
PARAMS = {"WIDTH": 8, "DEPTH": 8, "AF_LEVEL": 6}


def test_r1_fifo_fpga_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "r1_fifo_fpga",
            "sync_fifo",
            sources,
            "test_fifo",
            DESIGN / "tests",
            parameters=PARAMS,
            seed=seed,
        )
