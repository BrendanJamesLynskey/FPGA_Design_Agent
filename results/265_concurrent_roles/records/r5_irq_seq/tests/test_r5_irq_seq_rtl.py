from pathlib import Path

from flow import cocotb_run


def test_r5_irq_seq_rtl():
    design_dir = Path(__file__).resolve().parents[1]
    sources = sorted((design_dir / "rtl").glob("*.vhd"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "r5_irq_seq",
            "irq_regs",
            sources,
            "irq_bench",
            design_dir / "tests",
            parameters={},
            seed=seed,
        )
