"""Brief 325 (issue 326): a test the fresh run skipped because the runner lacks a tool agrees with a committed pass; every other outcome change differs.
The two skips are the b96 record's own (scheduled run 50014159761): xsim (Vivado settings64.sh) and the board script. Pure Python."""
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from flow import fresh_evidence as F

XSIM = "Vivado 2026.1 settings64.sh not found (XSIM_SETTINGS): the UVM bench runs in xsim, not in CI"
BOARD = "board script lives outside the repo"
PYUVM = "pyuvm or cocotb-coverage not installed (pip install pyuvm cocotb-coverage)"


def junit(path: Path, cases: dict[str, object]) -> Path:
    """cases: 'stem::name' -> 'pass' | 'fail' | ('skip', reason)"""
    path.parent.mkdir(parents=True, exist_ok=True)
    s = ET.Element("testsuite")
    for k, o in cases.items():
        stem, name = k.split("::")
        tc = ET.SubElement(s, "testcase", classname=f"pkg.{stem}", name=name, time="0.1")
        if o == "fail":
            ET.SubElement(tc, "failure", message="x")
        elif isinstance(o, tuple):
            ET.SubElement(tc, "skipped", message=o[1])
    root = ET.Element("testsuites")
    root.append(s)
    ET.ElementTree(root).write(path)
    return path


@pytest.fixture()
def pair(tmp_path, monkeypatch):
    monkeypatch.setattr(F, "ROOT", tmp_path)

    def make(committed, fresh):
        junit(tmp_path / "results" / "j.xml", committed)
        fr = tmp_path / "fresh"
        junit(fr / "results" / "j.xml", fresh)
        return F.compare_record("results/j.xml", "junit", fr)
    return make


@pytest.mark.parametrize("reason", [XSIM, BOARD, "xsim is not installed", "vivado not on PATH", "no xsim on this runner", "needs Vivado"])
def test_a_fresh_skip_for_a_missing_tool_agrees_with_a_committed_pass(pair, reason):
    r = pair({"s::t": "pass"}, {"s::t": ("skip", reason)})
    assert r["state"] == "agrees" and r["not_rerun"] == 1, r


def test_a_fresh_skip_for_any_other_reason_differs_from_a_committed_pass(pair):
    r = pair({"s::t": "pass"}, {"s::t": ("skip", "flaky on this runner")})
    assert r["state"] == "differs" and "committed pass, fresh skipped (flaky on this runner)" in r["details"][0], r
    r = pair({"s::t": "pass"}, {"s::t": ("skip", "")})
    assert r["state"] == "differs", r


def test_a_committed_skip_against_a_fresh_pass_differs_the_record_is_out_of_date(pair):
    """The b96 pyuvm smoke test: skipped when recorded (no pyuvm), passing on the runner."""
    r = pair({"s::pyuvm_smoke": ("skip", PYUVM)}, {"s::pyuvm_smoke": "pass"})
    assert r["state"] == "differs" and "committed skip, fresh pass" in r["details"][0], r


def test_a_committed_fail_against_a_fresh_pass_or_skip_differs(pair):
    assert pair({"s::t": "fail"}, {"s::t": "pass"})["state"] == "differs"
    assert pair({"s::t": "fail"}, {"s::t": ("skip", XSIM)})["state"] == "differs"


def test_a_pass_against_a_fail_still_differs_and_equal_outcomes_agree(pair):
    assert pair({"s::t": "pass"}, {"s::t": "fail"})["state"] == "differs"
    assert pair({"s::t": "pass", "s::u": ("skip", XSIM)}, {"s::t": "pass", "s::u": ("skip", XSIM)})["state"] == "agrees"


def test_the_per_item_reading_follows_the_same_rule(tmp_path, monkeypatch):
    """flow.trace_v1 reads the fresh record through ``fresh_state_of_junit_item``: a committed pass with a tool-less skip is not re-run, never a difference."""
    r = F.junit_item_state({"s::t": "pass", "s::u": "pass"}, {"s::t": "skip", "s::u": "pass"}, {"s::t": XSIM}, ["s::t", "s::u"])
    assert r["state"] == "agrees"
    r = F.junit_item_state({"s::t": "skip"}, {"s::t": "pass"}, {}, ["s::t"])
    assert r["state"] == "differs" and "committed skip, fresh pass" in r["detail"]
    r = F.junit_item_state({"s::t": "pass"}, {"s::t": "skip"}, {"s::t": "flaky"}, ["s::t"])
    assert r["state"] == "differs"
    r = F.junit_item_state({"s::t": "pass"}, {"s::t": "skip"}, {"s::t": XSIM}, ["s::t"])
    assert r["state"] == "not_rerun"


def test_the_skip_reasons_are_read_from_the_junit(tmp_path):
    p = junit(tmp_path / "j.xml", {"s::t": ("skip", XSIM), "s::u": "pass"})
    assert F.junit_skip_reasons(p) == {"s::t": XSIM}
