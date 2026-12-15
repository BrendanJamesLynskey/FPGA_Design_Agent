"""Brief 320 (review 315 F3, continued): a waiver list inside a file the Designer or the Verifier writes excuses a finding only when a person wrote it.

On main (aecacc20a) each ``*_agent_added_*`` test fails: an entry added to ``cdc_waivers`` (architecture.yaml), ``waivers`` (verif/testplan.yaml) or
``waive`` (verif/fsm.yaml) after the run started silences the finding. ``snapshot`` is what an agent run calls before its first role speaks."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from flow import cdc_structure, fsm_coverage as fc, gates, verif_gates as G
from flow.tests.test_24_fsm_coverage import FULL, make_design, trace

ROOT = Path(__file__).resolve().parents[2]
FX = Path(__file__).parent / "fixtures" / "cdc_mutants" / "golden" / "cdcfx_m3"
T1 = ROOT / "designs" / "t1_dimmer_counter"
REASON = "static configuration word, changes only in reset"


def _trust():
    from flow import waiver_trust
    return waiver_trust


# ---- cdc_waivers ----------------------------------------------------------------------------------------------------

def _cdc_design(tmp: Path, waivers: list | None) -> tuple[Path, Path]:
    d = tmp / "design"
    b = d / "build" / "synth"
    b.mkdir(parents=True)
    for f in ("cdc_paths_synth.rpt", "cdc_synth.rpt"):
        shutil.copy(FX / f, b / f)
    (d / "architecture.yaml").write_text(yaml.safe_dump({"cdc_waivers": waivers} if waivers is not None else {"name": "x"}))
    return d, b


def test_cdc_waiver_agent_added_does_not_excuse_the_crossing(tmp_path):
    d, b = _cdc_design(tmp_path, None)
    _trust().snapshot(d)                                                    # the run starts: the architecture has no waiver
    (d / "architecture.yaml").write_text(yaml.safe_dump({"cdc_waivers": [{"cell": "s1_reg", "reason": REASON}]}))   # the Designer adds one
    r = gates._cdc_structure(b, None)
    assert not r["pass"] and r["unsafe"], "the unsafe crossing must still be reported"
    assert r["ignored_agent_waivers"] == [{"cell": "s1_reg", "reason": REASON}]


def test_cdc_waiver_from_the_start_or_the_owner_still_excuses(tmp_path):
    d, b = _cdc_design(tmp_path, [{"cell": "s1_reg", "reason": REASON}])
    _trust().snapshot(d)                                                    # it came with the design: trusted
    r = gates._cdc_structure(b, None)
    assert r["pass"] and r["summary"].get("waived") and not r.get("ignored_agent_waivers")
    d2, b2 = _cdc_design(tmp_path / "two", None)
    _trust().snapshot(d2)
    w = [{"cell": "s1_reg", "reason": REASON}]
    (d2 / "architecture.yaml").write_text(yaml.safe_dump({"cdc_waivers": w}))
    (d2 / "approved_waivers.yaml").write_text(yaml.safe_dump({"cdc_waivers": w}))      # the owner's file
    assert gates._cdc_structure(b2, None)["pass"]


def test_no_baseline_is_a_person_running_the_flow_and_everything_counts(tmp_path):
    d, b = _cdc_design(tmp_path, [{"cell": "s1_reg", "reason": REASON}])
    assert gates._cdc_structure(b, None)["pass"]


# ---- testplan waivers -----------------------------------------------------------------------------------------------

def _plan_design(tmp: Path) -> Path:
    d = tmp / "t1"
    shutil.copytree(T1, d, ignore=shutil.ignore_patterns("build", "__pycache__", "sim_build"))
    return d


def test_testplan_waiver_agent_added_is_dropped_and_listed(tmp_path):
    d = _plan_design(tmp_path)
    _trust().snapshot(d)
    p = d / "verif" / "testplan.yaml"
    plan = yaml.safe_load(p.read_text())
    plan["waivers"]["functional_bins"] = [{"item": "cp_a:b0", "reason": "unreachable"}]
    p.write_text(yaml.safe_dump(plan))
    got, _spec = G.load_inputs(d, p)
    assert got["waivers"]["functional_bins"] == []
    assert got["ignored_agent_waivers"] == [{"category": "functional_bins", "entry": {"item": "cp_a:b0", "reason": "unreachable"}}]


def test_testplan_waiver_from_the_start_is_kept(tmp_path):
    d = _plan_design(tmp_path)
    p = d / "verif" / "testplan.yaml"
    plan = yaml.safe_load(p.read_text())
    plan["waivers"]["functional_bins"] = [{"item": "cp_a:b0", "reason": "unreachable"}]
    p.write_text(yaml.safe_dump(plan))
    _trust().snapshot(d)
    got, _spec = G.load_inputs(d, p)
    assert got["waivers"]["functional_bins"] == [{"item": "cp_a:b0", "reason": "unreachable"}] and not got.get("ignored_agent_waivers")


# ---- fsm waivers ----------------------------------------------------------------------------------------------------

def test_fsm_waive_agent_added_does_not_excuse_the_missing_state(tmp_path):
    d = make_design(tmp_path / "d", FULL)
    _trust().snapshot(d)
    cfg = yaml.safe_load((d / "verif" / "fsm.yaml").read_text())
    cfg["fsms"][0]["waive"] = [{"item": "S_D", "reason": "needs a fault"}, {"item": "S_C->S_D", "reason": "same"}, {"item": "S_D->S_IDLE", "reason": "same"}]
    (d / "verif" / "fsm.yaml").write_text(yaml.safe_dump(cfg))
    rep = fc.evaluate(d, [trace(tmp_path, [0, 1, 5, 6])])
    assert not rep["pass"] and "S_D" in rep["fsms"][0]["states_missed"]
    assert len(rep["fsms"][0]["ignored_agent_waivers"]) == 3


# ---- the files that carry trust --------------------------------------------------------------------------------------

def test_roles_cannot_write_the_baseline_or_the_owners_file():
    from agent.graph.built_check import waiver_refusal
    assert waiver_refusal("approved_waivers.yaml")
    from agent.graph.roles import ROLES
    for role, r in ROLES.items():
        assert not any(__import__("fnmatch").fnmatch("build/waiver_baseline.json", p) for p in r["write"]), role
