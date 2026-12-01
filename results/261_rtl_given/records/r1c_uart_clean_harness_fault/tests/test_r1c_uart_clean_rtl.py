import os
import sys
from pathlib import Path

design_dir = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(design_dir))
for p in Path(__file__).resolve().parents[:6]:
    if (p / "flow").is_dir():
        sys.path.insert(0, str(p))
        break

import flow.cocotb_run  # noqa: E402

# (seed, CLKS_PER_BIT): seeds 1-3 at the default, then other even values (REQ-22)
RUNS = [(1, 16), (2, 16), (3, 16), (4, 4), (5, 10)]


def test_uart_rx_rtl():
    sources = sorted((design_dir / "rtl").glob("*.sv"))
    for seed, cpb in RUNS:
        os.environ["UART_CPB"] = str(cpb)
        flow.cocotb_run.run(
            "r1c_uart_clean", "uart_rx", sources, "uart_bench",
            design_dir / "tests",
            parameters={"CLKS_PER_BIT": cpb}, seed=seed,
        )
