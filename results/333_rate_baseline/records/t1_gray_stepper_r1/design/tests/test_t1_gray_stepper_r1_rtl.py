"""pytest entry: runs the cocotb bench (gray_stepper_bench) on the RTL, one run per seed."""
import sys
from pathlib import Path

DESIGN_DIR = Path(__file__).resolve().parents[1]
TEST_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(DESIGN_DIR))
sys.path.insert(0, str(TEST_DIR))
try:
    import flow.cocotb_run as cocotb_run  # noqa: E402
except ImportError:  # the repo root is a parent of the design directory
    for p in DESIGN_DIR.parents:
        if (p / "flow").is_dir():
            sys.path.insert(0, str(p))
            break
    import flow.cocotb_run as cocotb_run  # noqa: E402

# same values in the bench (PARAMS) and therefore in the model
PARAMS = dict(CLKS_PER_BIT=8, TIMEOUT_CYCLES=2000, BUILD_STAMP=0x1234ABCD,
              DEBOUNCE_CYCLES=20, TICK_CYCLES=2)

SEEDS = (1, 2, 3)


def _run(seed):
    sources = cocotb_run.SHELL_RTL + sorted((DESIGN_DIR / "rtl").glob("*.sv"))
    return cocotb_run.run(
        "t1_gray_stepper_r1",
        "t1_gray_stepper_top",
        sources,
        "gray_stepper_bench",
        TEST_DIR,
        parameters=PARAMS,
        seed=seed,
    )


def test_rtl_seed1():
    _run(1)


def test_rtl_seed2():
    _run(2)


def test_rtl_seed3():
    _run(3)
