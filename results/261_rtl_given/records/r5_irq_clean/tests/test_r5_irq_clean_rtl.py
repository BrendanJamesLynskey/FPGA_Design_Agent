import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flow import cocotb_run  # noqa: E402

DESIGN = Path(__file__).resolve().parents[1]


def _go(seed):
    sources = sorted((DESIGN / "rtl").glob("*.vhd"))
    cocotb_run.run(
        "r5_irq_clean",
        "irq_regs",
        sources,
        ["irq_bench", "irq_struct"],
        Path(__file__).resolve().parent,
        seed=seed,
    )


def test_seed1():
    _go(1)


def test_seed2():
    _go(2)


def test_seed3():
    _go(3)
