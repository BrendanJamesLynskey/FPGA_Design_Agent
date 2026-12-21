"""pytest entry: runs the cocotb bench (debounce_bank_bench) on the RTL at three seeds."""
from pathlib import Path

import flow.cocotb_run as cocotb_run

DESIGN = Path(__file__).resolve().parents[1]
# Short timing parameters for the bench; the bench's model uses the same values.
PARAMS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=1000, BUILD_STAMP=0, DEBOUNCE_CYCLES=20)


def test_t1_debounce_bank_r1_rtl():
    sources = list(cocotb_run.SHELL_RTL) + sorted((DESIGN / "rtl").glob("*.sv"))
    for seed in (1, 2, 3):
        res = cocotb_run.run(
            "t1_debounce_bank_r1",
            "t1_debounce_bank_top",
            sources,
            "debounce_bank_bench",
            DESIGN / "tests",
            parameters=PARAMS,
            seed=seed,
        )
        for attr in ("passed", "ok", "success"):
            if res is not None and hasattr(res, attr):
                assert getattr(res, attr), f"seed {seed}: {res}"
                break
