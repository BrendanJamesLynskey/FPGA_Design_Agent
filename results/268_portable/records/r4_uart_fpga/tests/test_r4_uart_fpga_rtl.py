import os
from pathlib import Path

from flow import cocotb_run as flow_cocotb_run

DESIGN = Path(__file__).resolve().parents[1]
TESTS = DESIGN / "tests"

# seed -> CLKS_PER_BIT (REQ-19: several even values; seeds 1-3 use the default 16)
SEED_N = {1: 16, 2: 16, 3: 16, 4: 4, 5: 6, 6: 10, 7: 8}


def test_uart_rx_bench():
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    for seed, n in SEED_N.items():
        os.environ["UART_CLKS_PER_BIT"] = str(n)
        flow_cocotb_run.run(
            "r4_uart_fpga",
            "uart_rx",
            sources,
            "test_uart_rx_bench",
            TESTS,
            parameters={"CLKS_PER_BIT": n},
            seed=seed,
        )
