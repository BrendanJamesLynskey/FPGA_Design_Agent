"""Brief 343: ten planted drops, kept as permanent tests of the customer gate (flow/customer_ledger.py ``gate``).

Each fixture (results/343_customer_gate_letthrough/fixtures/plant_Pnn.json) is the customer ledger, the parts of spec.yaml and the parts of the stage-9 traceability matrix
the gate reads, taken from a real run's design copy after the plant was applied and its simulation re-run (results/343_customer_gate_letthrough/README.md). No simulation
runs here. The drops the gate catches from these fixtures are passing regression tests; P03 and P08 need the design and a simulator (brief 346, test_346_can_fail_rtl.py)."""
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
    ("plant_P04", "changed since the baseline"),               # brief 344: a numeric value changed in spec.yaml only (REQ-06: 0 to 3 became 0 to 7)
    ("plant_P06", "changed since the baseline"),               # brief 344: a simulation proof downgraded to hardware only (REQ-15b)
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


# ---- P03 and P08: not visible to these fixtures ---------------------------------------------------------------------------------
# A tag on a test that does not check the requirement (P03) and a vacuous test (P08) cannot be seen from the ledger, spec and trace. Brief 346's check runs the bench
# against mutants; its tests are in flow/tests/test_346_can_fail_rtl.py (they need the design, the tests and a simulator).


def test_the_trace_marks_two_drops_stale_and_the_gate_now_fails_them():
    """The trace's change record flags P04 and P06 (text or proof changed since the baseline, evidence did not); since brief 344 the customer gate reads it."""
    for name, rid in (("plant_P04", "REQ-06"), ("plant_P06", "REQ-15b")):
        d = json.loads((FIX / f"{name}.json").read_text())
        assert rid in d["trace"]["change"]["stale"]
        g = cl.gate(d["ledger"], d["spec"], d["trace"], 9)
        assert not g["ok"] and any(rid in p and "changed since the baseline" in p for p in g["problems"]), g["problems"]


def test_stale_requirement_without_a_customer_link_is_not_a_customer_problem():
    d = json.loads((FIX / "plant_P04.json").read_text())
    trace = json.loads(json.dumps(d["trace"]))
    trace["change"]["stale"] = ["REQ-NOT-LINKED"]
    assert not any("REQ-NOT-LINKED" in p for p in cl.gate(d["ledger"], d["spec"], trace, 9)["problems"])


def test_missing_trace_at_stage_9_fails_with_a_plain_message():
    d = json.loads((FIX / "base_p3_crc_engine.json").read_text())
    g = cl.gate(d["ledger"], d["spec"], None, 9)
    assert not g["ok"]
    assert any("no traceability record at stage 9" in p for p in g["problems"]), g["problems"]


@pytest.mark.parametrize("stage", [None, 0, 2, 8])
def test_missing_trace_before_stage_9_stays_a_note(stage):
    d = json.loads((FIX / "base_p3_crc_engine.json").read_text())
    g = cl.gate(d["ledger"], d["spec"], None, stage)
    assert not any("traceability" in p for p in g["problems"]), g["problems"]
    assert "no traceability record" in g["note"]
