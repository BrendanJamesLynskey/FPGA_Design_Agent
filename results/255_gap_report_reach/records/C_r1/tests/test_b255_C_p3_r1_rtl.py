from pathlib import Path

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]


def test_p3_crc_engine_core():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "b255_C_p3_r1",
            "p3_crc_engine_core",
            sources,
            ["p3_bench", "p3_analysis_links"],
            DESIGN / "tests",
            parameters={},
            seed=seed,
        )
