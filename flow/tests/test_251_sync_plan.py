"""Brief 251 item 4: the rule for proposing ce_sync instead of the XPM default (flow/sync_plan.py)."""
from __future__ import annotations

import json
from pathlib import Path

from flow import sync_plan as SP

R = json.loads((Path(__file__).resolve().parents[2] / "results" / "251_ce_sync" / "results.json").read_text())
ROW = {x["config"]: x for x in R["rows"]}


def test_the_estimate_reproduces_the_measured_xpm_rows_within_a_decade_or_two():
    """The constants are fitted from two XPM rows and the stage losses from the first: the third XPM row and the settling times are the check."""
    for cfg, n in (("xpm_2_1_2.000", 2), ("xpm_3_1_2.000", 3), ("xpm_4_1_2.000", 4)):
        meas = float(ROW[cfg]["settling_ns"])
        assert abs(SP.settling_xpm(n, 2.0) - meas) < 0.2, cfg
    for cfg, s in (("ce_2_2_2.000", 2), ("ce_3_2_2.000", 3)):
        assert abs(SP.settling_ce(s, 2, 2.0) - float(ROW[cfg]["settling_ns"])) < 0.5, cfg


def test_default_stands_when_xpm_meets_it():
    p = SP.plan(1e9, 2.0, 4, "ultrascale+")
    assert not p["propose"] and p["default"] == "xpm_cdc_single" and "default stands" in p["reason"]


def test_with_a_latency_budget_alone_the_rule_never_fires():
    """The measured null: at the same worst-case latency more XPM stages beat ce_sync (5.36e+40 against 2.06e+29 years at 4 clocks), so a latency budget alone never asks for it."""
    for budget in range(3, 13):
        for req in (1e20, 1e30, 1e40, 1e50, 1e60, 1e80):
            assert not SP.plan(req, 2.0, budget, "ultrascale+")["propose"], (budget, req)


def test_a_flip_flop_budget_per_bit_can_make_it_the_choice_and_the_proposal_carries_latency_and_contract():
    p = SP.plan(1e20, 2.0, 8, "ultrascale+", ff_per_bit=2)        # 2 XPM stages ~ 1.7e13; ce_sync with 2 stages and M >= 2 reaches 1e20 inside 8 clocks
    assert p["propose"] and p["ce_sync"]["stages"] == 2 and p["ce_sync"]["M"] >= 2 and p["ce_sync"]["worst_latency_clocks"] <= 8
    lo, hi = p["latency_clocks"]
    assert lo == (2 - 1) * p["ce_sync"]["M"] + 1 and hi == 2 * p["ce_sync"]["M"]
    assert "stable for at least M x (STAGES + 1)" in p["contract"] and "ce_sync" in p["text"] and p["default"] == "xpm_cdc_single"
    assert "estimate_is" in p and p["xpm"]["stages"] == 2
    # and it is the SMALLEST latency that does it: M = 2 is not enough for 1e20 here? whichever is chosen, the next smaller M is estimated to miss
    m = p["ce_sync"]["M"]
    if m > 2:
        assert SP.mtbf_years(SP.settling_ce(2, m - 1, 2.0)) < 1e20


def test_the_default_stands_when_it_meets_the_requirement_even_under_a_flip_flop_budget():
    p = SP.plan(1e9, 2.0, 8, "ultrascale+", ff_per_bit=2)
    assert not p["propose"] and "default stands" in p["reason"]


def test_never_for_pulses_buses_or_7series():
    assert "level" in SP.plan(1e50, 2.0, 8, "ultrascale+", crossing="pulse")["reason"]
    assert not SP.plan(1e50, 2.0, 8, "ultrascale+", crossing="gray")["propose"]
    p = SP.plan(1e50, 2.0, 8, "artix7")
    assert not p["propose"] and "no MTBF" in p["reason"]
