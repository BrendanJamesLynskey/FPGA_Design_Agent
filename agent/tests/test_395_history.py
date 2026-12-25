"""Brief 395: the run's history is appended to. What routing learns about an entry goes beside it, and readers see both."""

from __future__ import annotations

import copy

from agent.graph import history
from agent.graph.repair import last_failure

FAILED = {"n": 3, "stage": "synthesis", "passed": False, "visit": 1, "fails": ["x"]}
ROUTED = {"cause": "rtl", "routed_to": {"stage": 2, "stage_name": "rtl"}}


def test_a_route_is_appended_and_the_entry_is_left_alone():
    state = {"history": [dict(FAILED)]}
    before = copy.deepcopy(state)
    upd = history.annotate(state, ROUTED)
    assert state == before and "history" not in upd and upd["routes"] == [{"of": 0, **ROUTED}]
    assert history.view({**state, **upd})[0]["routed_to"]["stage"] == 2
    assert last_failure({**state, **upd})["routed_to"]["stage"] == 2            # a reader of the history sees it
    again = history.annotate({**state, **upd}, {"cause": "tests"})
    assert [r["cause"] for r in again["routes"]] == ["rtl", "tests"]            # nothing earlier is lost


def test_the_switch_restores_the_rewrite(monkeypatch):
    monkeypatch.setenv(history.SWITCH, "0")
    upd = history.annotate({"history": [dict(FAILED)]}, ROUTED)
    assert "routes" not in upd and upd["history"][-1]["cause"] == "rtl"


def test_an_entry_that_ran_no_gate_takes_no_route():
    assert history.annotate({"history": [{**FAILED, "gated": False}]}, ROUTED) == {}
