"""Brief 420, amendment 1: the handover and the requirements report say what was measured and what a check looks at. Small records written for these tests."""
from __future__ import annotations

import json

import pytest

from agent.graph import document as D
from flow import coverage_loop, handover

BINS = "100.0 (29/29)"


def record(*, bins: str | None, code: bool, unhit: tuple = ()) -> dict:
    """A verification record that reached V2: functional bins collected or not, a Verilator coverage run made or not."""
    why = {} if code else {"why": "not measured: no code-coverage data"}
    v3 = {"seeds_run": {"value": 3, "threshold": ">=3", "pass": True},
          "functional_bins_pct": {"value": bins or "0.0 (0/0)", "threshold": 100, "pass": bool(bins) and not unhit},
          "functional_bins_unhit": {"value": list(unhit), "threshold": [], "pass": not unhit},
          "line_pct": {"value": 97.0 if code else "not measured", "threshold": 95, "pass": code, **why},
          "toggle_pct": {"value": 90.0 if code else "not measured", "threshold": 80, "pass": code, **why},
          "cover_properties_pct": {"value": "0.0", "threshold": 100, "pass": False, **why},
          "cover_properties_unhit": {"value": ["C_step"], "threshold": [], "pass": False, **why}}
    return {"reached": "V2", "traceability": [], "stages": {"V2": {"pass": True, "checks": {}}, "V3": {"pass": False, "checks": v3}}}


@pytest.fixture
def draft(tmp_path, monkeypatch):
    monkeypatch.setattr(handover, "ROOT", tmp_path)
    d = tmp_path / "mini"
    (d / "build" / "verif").mkdir(parents=True)
    (tmp_path / "rd").mkdir()

    def make(vg: dict) -> dict:
        (d / "build" / "verif" / "verif_gates.json").write_text(json.dumps(vg))
        return D.draft(d, tmp_path / "rd", run_id="20261227-000000-0000", board="nexys_a7_100t", gates_last={}, stop="done")[0]
    return make


def said(h: dict) -> str:
    return next(e["what"] for e in h["evidence"] if e["activity"] == "simulation")


def test_no_reading_of_a_cover_property_when_no_coverage_run_was_made(draft) -> None:
    h = draft(record(bins=BINS, code=False))
    assert "cover_properties" not in [g["about"] for g in h["gaps"]] and "0.0" not in json.dumps([h["gaps"], h["measurements"]])
    # the functional bins were collected, and are not listed as missing
    assert "no code coverage was collected (line, toggle, cover properties)" in said(h) and BINS in said(h), said(h)
    assert "functional coverage bins hit" in [m["what"] for m in h["measurements"]]
    assert "no coverage was collected" not in json.dumps(h)


def test_a_cover_property_that_was_measured_at_zero_is_diagnosed(draft) -> None:
    h = draft(record(bins=BINS, code=True))
    gap = next(g["text"] for g in h["gaps"] if g["about"] == "cover_properties")
    assert "C_step read 0.0 %" in gap and "was collected" not in said(h)


def test_functional_bins_that_were_not_collected_are_said_to_be_missing(draft) -> None:
    h = draft(record(bins=None, code=False))
    assert "no coverage was collected (line, toggle, functional bins, cover properties)" in said(h)
    assert "functional coverage bins hit" not in [m["what"] for m in h["measurements"]]


def test_a_functional_bin_that_was_missed_is_named_without_a_coverage_run(draft) -> None:
    assert "functional bins unhit speed:fast" in said(draft(record(bins="96.55 (28/29)", code=False, unhit=("speed:fast",))))


@pytest.mark.parametrize("code, holes", [(False, []), (True, ["cover:C_step"])])
def test_a_cover_property_nobody_measured_is_no_hole(code, holes) -> None:
    assert [x["key"] for x in coverage_loop.holes_of(record(bins=BINS, code=code))] == holes
