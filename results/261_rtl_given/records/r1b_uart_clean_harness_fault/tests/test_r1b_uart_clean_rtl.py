import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from flow import cocotb_run  # noqa: E402

DESIGN = Path(__file__).resolve().parents[1]

# seeds 1-3: default CLKS_PER_BIT 16; seeds 4-6: the other values of REQ-25 (4, 6, 20)
RUNS = [(1, 16), (2, 16), (3, 16), (4, 4), (5, 6), (6, 20)]


def test_r1b_uart_clean_rtl():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed, n in RUNS:
        os.environ["CPB"] = str(n)
        cocotb_run.run(
            "r1b_uart_clean",
            "uart_rx",
            sources,
            "tb_uart_rx",
            Path(__file__).resolve().parent,
            parameters={"CLKS_PER_BIT": n},
            seed=seed,
        )
