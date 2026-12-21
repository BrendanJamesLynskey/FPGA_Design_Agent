"""Brief 343: ten planted drops, kept as permanent tests of the customer gate (flow/customer_ledger.py ``gate``).

Each fixture (results/343_customer_gate_letthrough/fixtures/plant_Pnn.json) is the customer ledger, the parts of spec.yaml and the parts of the stage-9 traceability matrix
the gate reads, taken from a real run's design copy after the plant was applied and its simulation re-run (results/343_customer_gate_letthrough/README.md). No simulation
runs here. The drops the gate catches are passing regression tests. The drops it misses are written as the behaviour we want (the gate fails) and marked ``xfail(strict=True)``:
they stay green while the gate lets the drop through, and fail the moment a fix catches it, so the marker must then be removed. Brief 343 changes no gate; the proposal for the
misses is in reports/343_customer_gate_letthrough_report.md."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from flow import customer_ledger as cl

FIX = Path(__file__).resolve().parents[2] / "results" / "343_customer_gate_letthrough" / "fixtures"


def gate(name: str) -> dict:
    d = json.loads((FIX / f"{name}.json").read_text())
    return cl.gate(d["ledger"], d["spec"], d["trace"], 9)


@pytest.mark.parametrize("name", ["base_p2_bram_rom", "base_p3_crc_engine", "base_p5_async_fifo"])
def test_unplanted_designs_pass(name):
    g = gate(name)
    assert g["ok"], g["problems"]


# ---- drops the gate catches ------------------------------------------------------------------------------------------------------

CAUGHT = [
    ("plant_P01", "CUST-11 has no spec requirement"),          # a requirement deleted from the trace
    ("plant_P02", "simulation did not pass (fail)"),           # RTL behaviour changed, the bench fails
    ("plant_P05", "REQ-11c"),                                  # the only test of a requirement deleted
    ("plant_P07", "CUST-94"),                                  # a link to a customer statement that does not exist
    ("plant_P09", "simulation did not pass (fail)"),           # RTL value changed, the bench fails
    ("plant_P10", "declined without a reason"),                # a statement declined with "n/a"
]


@pytest.mark.parametrize("name,fragment", CAUGHT)
def test_planted_drop_is_caught(name, fragment):
    g = gate(name)
    assert not g["ok"]
    assert any(fragment in p for p in g["problems"]), g["problems"]


# ---- drops the gate misses (wanted: caught) ----------------------------------------------------------------------------------------

MISSED = [
    ("plant_P03", "a requirement tagged on a test that does not check it"),
    ("plant_P04", "a numeric value changed in spec.yaml only (REQ-06: 0 to 3 became 0 to 7)"),
    ("plant_P06", "a simulation proof downgraded to hardware only"),
    ("plant_P08", "a test whose assertions were removed but whose tag stayed"),
]


@pytest.mark.parametrize("name,what", MISSED, ids=[m[0] for m in MISSED])
@pytest.mark.xfail(strict=True, reason="brief 343: the customer gate lets this drop through (see the report's fix proposal)")
def test_planted_drop_should_be_caught(name, what):
    assert not gate(name)["ok"], what


def test_the_trace_already_marks_two_of_the_misses_stale():
    """The trace's own change record flags P04 and P06 (text or proof changed since the baseline, evidence did not); the customer gate does not read it."""
    for name, rid in (("plant_P04", "REQ-06"), ("plant_P06", "REQ-15b")):
        d = json.loads((FIX / f"{name}.json").read_text())
        assert rid in d["trace"]["change"]["stale"]
        assert cl.gate(d["ledger"], d["spec"], d["trace"], 9)["ok"]
