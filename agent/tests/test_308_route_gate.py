"""Brief 308: a failed implementation gate must not slip past the closure stages to the programming pause.

Brief 307's runs: stage 5 (implementation) failed on ``post_route:post_route_bus_skew_met`` (the spec's MTBF gate, a CDC-margin finding), the failure
was classified ``timing`` and routed to stage 6 (timing-closure), whose exit check reads only setup/hold/pulse_width (plus the exception and I/O gates);
that passed, stages 7 and 8 passed on their own gates, and stage 9 (paused at the programming approval) only reads the bitstream build. Nothing after
stage 5 read ``post_route_bus_skew_met`` again.
"""
from __future__ import annotations

import copy

from agent.graph.stages import MACHINE, classify, exit_check, route_failure

from agent.tests.test_stages import GATES


def _bad() -> dict:
    g = copy.deepcopy(GATES)
    g["stages"]["post_route"]["gates"]["post_route_bus_skew_met"] = False
    return g


def test_stage5_fails_on_the_bus_skew_gate_and_goes_to_stage_6() -> None:
    ok, fails = exit_check(MACHINE[5], {"gates_base": _bad()})
    assert not ok and fails == ["post_route:post_route_bus_skew_met"]
    assert route_failure(MACHINE[5], classify(MACHINE[5], fails)) == 6


def test_stage_6_does_not_accept_the_gate_stage_5_failed_on() -> None:
    ok, fails = exit_check(MACHINE[6], {"gates_base": _bad()})
    assert not ok and fails == ["post_route:post_route_bus_skew_met"]


def test_stage_6_failure_on_a_cdc_margin_gate_goes_back_to_the_constraints() -> None:
    fails = ["post_route:post_route_bus_skew_met"]
    assert classify(MACHINE[6], fails) == "constraints"
    assert route_failure(MACHINE[6], "constraints") == 3


def test_power_and_drc_gates_stay_with_stages_7_and_8() -> None:
    g = copy.deepcopy(GATES)
    g["stages"]["post_route"]["gates"]["power_junction_ok"] = False
    g["stages"]["post_route"]["gates"]["drc_clean"] = False
    assert exit_check(MACHINE[6], {"gates_base": g})[0]
    assert not exit_check(MACHINE[7], {"gates_base": g})[0]
    assert not exit_check(MACHINE[8], {"gates_base": g})[0]


def test_a_clean_run_still_passes_every_stage() -> None:
    for n in (5, 6, 7, 8):
        assert exit_check(MACHINE[n], {"gates_base": copy.deepcopy(GATES)})[0], n
