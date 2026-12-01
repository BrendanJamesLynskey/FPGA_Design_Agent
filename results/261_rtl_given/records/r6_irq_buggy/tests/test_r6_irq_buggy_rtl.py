import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flow import cocotb_run  # noqa: E402

DESIGN = Path(__file__).resolve().parents[1]


def test_r6_irq_buggy_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.vhd"))
    for seed in (1, 2, 3):
        cocotb_run.run(
            "r6_irq_buggy",
            "irq_regs",
            sources,
            "irq_bench",
            DESIGN / "tests",
            parameters={},
            seed=seed,
        )
