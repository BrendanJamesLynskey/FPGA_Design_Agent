import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flow import cocotb_run  # noqa: E402

DESIGN = Path(__file__).resolve().parents[1]
TESTS = DESIGN / "tests"


def _run(seed, coefs=(3, -7, 7, -3)):
    os.environ["FIR_COEFFS"] = ",".join(str(c) for c in coefs)
    sources = sorted((DESIGN / "rtl").glob("*.sv"))
    params = {"C0": coefs[0], "C1": coefs[1], "C2": coefs[2], "C3": coefs[3]}
    cocotb_run.run(
        "r7_fir4_portable", "fir4", sources, ["fir4_bench"], TESTS,
        parameters=params, seed=seed,
    )


def test_seed1():
    _run(1)


def test_seed2():
    _run(2)


def test_seed3():
    _run(3)


def test_seed4_extreme_coefficients():
    _run(4, (-2048, -2048, -2048, -2048))
