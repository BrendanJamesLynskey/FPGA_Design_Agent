"""Brief 293: the Fmax validation harness in simulation (Icarus Verilog), at a short cycle count.

The full-length reference signatures are results/293_nexys_fmax_validation/reference.json (made by reference.py); these tests
check what they rest on: both starts of the test give one signature, the two RAM variants of a block agree, and the
independent Python model of the adc_histogram stimulus equals the RTL.
"""
from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
REF_DIR = ROOT / "results" / "293_nexys_fmax_validation"
pytestmark = pytest.mark.skipif(shutil.which("iverilog") is None, reason="Icarus Verilog not installed")


def _load(name: str):
    sys.path.insert(0, str(REF_DIR))
    try:
        spec = importlib.util.spec_from_file_location(name, REF_DIR / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(str(REF_DIR))


@pytest.fixture(scope="module")
def ref():
    _load("points")
    return _load("reference")


def test_adc_python_model_equals_rtl(ref):
    r = ref.simulate("adcd", 6000)
    assert r["python_model_match"] is True
    assert r["nfold"] == 68                                  # 64 bins, min, max, total, overflow


def test_adc_variants_agree(ref):
    assert ref.simulate("adcd", 3000)["sig"] == ref.simulate("adcb", 3000)["sig"]


def test_udp_tx_starts_agree_and_variants_agree(ref):
    a, b = ref.simulate("utx", 3000), ref.simulate("utl", 3000)    # simulate() raises if the two starts differ
    assert a["sig"] == b["sig"] and a["nfold"] == b["nfold"] and a["nfold"] > 100
