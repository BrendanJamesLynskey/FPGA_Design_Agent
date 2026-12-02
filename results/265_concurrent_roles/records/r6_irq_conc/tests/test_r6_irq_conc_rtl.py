from pathlib import Path

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]


def test_irq_regs_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.vhd"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "r6_irq_conc",
            "irq_regs",
            sources,
            "irq_bench",
            DESIGN / "tests",
            parameters={},
            seed=seed,
        )
