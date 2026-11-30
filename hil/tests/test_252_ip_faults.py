"""Brief 252: hil/ip_faults.py counts a fault as caught only when the test FAILED; a pytest usage or collection error is "error", not caught.
Before the fix a bad -k expression (pytest exit status 4) made the fault look caught."""
import tempfile
from pathlib import Path

from hil import ip_faults as F


def test_classify():
    assert F.classify(0, "1 passed in 0.1s") == "SURVIVED"
    assert F.classify(1, "1 failed, 15 deselected in 4.9s") == "caught"
    assert F.classify(1, "1 error in 0.3s") == "error"           # a setup error is not a failed test
    assert F.classify(2, "1 error in 0.3s") == "error"           # collection error / interrupted
    assert F.classify(4, "ERROR: Wrong expression passed to '-k'") == "error"
    assert F.classify(5, "no tests ran in 0.01s") == "error"


def test_a_usage_error_is_not_caught():
    m = {"name": "bad_selector", "file": "ce_sync.sv", "old": "assign q = chain[STAGES-1];", "new": "assign q = chain[0];", "class": "value", "why": "x",
         "test": "ip_lib/ce_sync/tb/test_ce_sync_rtl.py -k test_point and ("}
    with tempfile.TemporaryDirectory() as t:
        r = F.run_one("ce_sync", m, Path(t))
    assert r["status"] == "error" and r["returncode"] == 4, r


def test_a_failing_test_is_still_caught():
    m = {"name": "q_from_first_stage", "file": "ce_sync.sv", "old": "assign q = chain[STAGES-1];", "new": "assign q = chain[0];", "class": "value", "why": "x",
         "test": "ip_lib/ce_sync/tb/test_ce_sync_rtl.py -k test_point"}
    with tempfile.TemporaryDirectory() as t:
        assert F.run_one("ce_sync", m, Path(t))["status"] == "caught"
