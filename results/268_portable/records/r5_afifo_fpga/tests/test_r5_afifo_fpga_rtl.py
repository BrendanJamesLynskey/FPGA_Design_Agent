import os
from pathlib import Path

from flow import cocotb_run

DESIGN = Path(__file__).resolve().parents[1]
SOURCES = sorted((DESIGN / "rtl").glob("*.sv"))
TESTS = DESIGN / "tests"

# (DEPTH, seed): default DEPTH 8 on seeds 1-3, DEPTH 4 and 16 elaboration checks (REQ-14) on seeds 4 and 5.
CONFIGS = [(8, 1), (8, 2), (8, 3), (4, 4), (16, 5)]


def _run(depth, seed):
    os.environ["AF_DEPTH"] = str(depth)
    return cocotb_run.run(
        "r5_afifo_fpga",
        "async_fifo",
        SOURCES,
        "afifo_bench",
        TESTS,
        parameters={"WIDTH": 8, "DEPTH": depth},
        seed=seed,
    )


def test_async_fifo_all_seeds():
    for depth, seed in CONFIGS:
        res = _run(depth, seed)
        if res is False:
            raise AssertionError("cocotb run failed: DEPTH=%d seed=%d" % (depth, seed))
