"""Brief 266: a power goal for a stated activity in the closure loop (G4), the lever list in the build digest, the skill routing and the
build's lever switch. No model call, no Vivado."""
from pathlib import Path

import pytest

from agent.graph import closure, goals as G, router
from flow import power_saif as PS
from flow.tests.test_266_power_saif import report, rec

SPEC = {"clocks": [{"name": "clk", "freq_mhz": 50}], "budget": {"lut": 2500, "ff": 3000, "power_w": 1.0}}
DG = {"ran": True, "timing": {"wns_ns": 1.0, "whs_ns": 0.1, "period_ns": 20.0}, "utilization": {"lut": 100, "ff": 100, "bram_tile": 0, "dsp": 0, "iob": 3},
      "power": {"total_w": 0.09, "junction_c": 30.0, "confidence": "Low"}, "gates": {}}


def spec_with(*texts, **kw):
    return {**SPEC, "goals": [G.parse_goal(t).as_dict() for t in texts], **kw}


def test_saif_goal_does_not_become_the_vectorless_limit() -> None:
    g = closure.goals_from_spec(spec_with("power<=2mW@saif", "idle_power<=0.2mW@saif"))
    assert g["G4"]["power_w"] == 1.0                                   # the budget stays the vectorless total limit
    assert [d["metric"] for d in g["G4"]["saif"]] == ["power_w", "idle_power_w"]
    assert {r["applied"] for r in g["typed_goals"]} == {"G4 saif (flow/power_saif.py)"}
    plain = closure.goals_from_spec(spec_with("power<=0.5W"))
    assert plain["G4"]["power_w"] == 0.5 and "saif" not in plain["G4"]


def test_g4_is_not_met_on_the_vectorless_number() -> None:
    goals = closure.goals_from_spec(spec_with("power<=2mW@saif"))
    v = closure.goal_vector({"pass": True, "tests": {"a": True}}, DG, goals)["G4"]
    assert v["met"] is False and v["shortfall"] == 0.01 and "never judged on the vectorless number" in v["detail"]


def test_g4_met_and_not_met_on_saif_evidence() -> None:
    ok = "95%   (950/1000)"
    goals = closure.goals_from_spec(spec_with("power<=2mW@saif", "idle_power<=0.2mW@saif"))
    good = {**DG, "power_saif": rec(active=report(dyn=1500.0, matched=ok), idle=report(dyn=150.0, matched=ok))}
    assert closure.goal_vector(None, good, goals)["G4"]["met"] is True
    bad = {**DG, "power_saif": rec(active=report(dyn=3000.0, matched=ok), idle=report(dyn=150.0, matched=ok))}
    v = closure.goal_vector(None, bad, goals)["G4"]
    assert v["met"] is False and v["shortfall"] == pytest.approx(0.5) and "NOT met" in v["detail"]
    thin = {**DG, "power_saif": rec(active=report(dyn=1500.0, matched="46%   (46/100)"), idle=report(dyn=150.0, matched=ok))}
    v = closure.goal_vector(None, thin, goals)["G4"]
    assert v["met"] is False and "under 90%" in v["detail"]            # reported, not used to pass


def test_board_limit_still_judged_beside_a_saif_goal() -> None:
    goals = closure.goals_from_spec(spec_with("power<=2mW@saif"))
    ok = "95%   (950/1000)"
    hot = {**DG, "power": {"total_w": 1.5, "junction_c": 30.0, "confidence": "Low"}, "power_saif": rec(active=report(dyn=1500.0, matched=ok))}
    assert closure.goal_vector(None, hot, goals)["G4"]["met"] is False


def test_build_digest_carries_the_records(tmp_path: Path) -> None:
    from flow import gates
    assert gates._power_saif_evidence(tmp_path) == {}
    (tmp_path / "power_saif.json").write_text('{"schema": 1, "runs": {}}')
    (tmp_path / "power_levers.json").write_text("{not json")
    assert set(gates._power_saif_evidence(tmp_path)) == {"power_saif"}


def test_router_brings_the_power_skills() -> None:
    assert "low-power" in router.rule_sections("The block shall use under 2 mW when idle; clock gating is allowed.", 2)
    assert "power-analysis" in router.rule_sections("Power requirement: 5 mW at 50 MHz.", 2)
    assert "low-power" not in router.rule_sections("A UART with a baud generator.", 2)[1:]            # only stage 7 lists it by itself


def test_build_tool_sets_the_lever_switch_for_a_power_goal(tmp_path: Path) -> None:
    from agent.core import tools
    assert tools._power_goal(tmp_path) is False
    (tmp_path / "spec.yaml").write_text("budget: {lut: 10}\n")
    assert tools._power_goal(tmp_path) is False
    (tmp_path / "spec.yaml").write_text("goals:\n  - {metric: idle_power_w, op: le, bound: 0.0002, at: {activity: saif}}\n")
    assert tools._power_goal(tmp_path) is True
    (tmp_path / "spec.yaml").write_text("budget: {power_w: 0.5}\n")
    assert tools._power_goal(tmp_path) is True


def test_closure_history_records_the_levers_when_present() -> None:
    assert "power_levers" not in closure._small({**DG})
    dg = {**DG, "power_levers": {"advisory": True, "items": [{"id": "clock_gating", "status": "used"}, {"id": "bram_enable", "status": "n/a"}]}}
    assert closure._small(dg)["power_levers"] == {"clock_gating": "used", "bram_enable": "n/a"}
