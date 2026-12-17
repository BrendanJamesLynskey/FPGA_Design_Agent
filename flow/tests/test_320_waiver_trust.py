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


# ---- translate_off --------------------------------------------------------------------------------------------------

OFF_SV = """module m(input logic clk, output logic q);
  always @(*) q = clk;      // STD-COMB-01 finding, hidden by the region below when it counts
endmodule
"""


def _off_design(tmp: Path, hide: bool) -> Path:
    d = tmp / "d"
    (d / "rtl").mkdir(parents=True)
    body = ("// synthesis translate_off\n" if hide else "") + OFF_SV + ("// synthesis translate_on\n" if hide else "")
    (d / "rtl" / "m.sv").write_text(body)
    (d / "build.yaml").write_text("top: m\nsources: [rtl/m.sv]\n")
    return d


def _comb_findings(d: Path) -> list:
    from flow import standards_check as S
    c = S.Check(d, ROOT)
    c.rule_comb()
    return c.findings["STD-COMB-01"]


def test_translate_off_in_an_agent_written_file_hides_nothing(tmp_path):
    d = _off_design(tmp_path, hide=True)
    assert _comb_findings(d), "brief 323: xvlog (2026.1) compiles a translate_off region, so the scan reads it, with or without a baseline"
    shutil.rmtree(d)
    d = _off_design(tmp_path, hide=True)
    (d / "rtl" / "m.sv").rename(d / "m.sv.keep")           # the run starts with an empty rtl/ ...
    _trust().snapshot(d)
    (d / "m.sv.keep").rename(d / "rtl" / "m.sv")           # ... and the Designer writes the file
    assert _comb_findings(d), "the finding inside the agent's region must be reported"


def test_translate_off_in_a_file_supplied_at_the_start_hides_nothing_either(tmp_path):
    d = _off_design(tmp_path, hide=True)
    _trust().snapshot(d)                                   # the file came with the design, with its one pragma
    assert _comb_findings(d), "brief 323: the region hides nothing, whoever wrote the file (xvlog compiles it)"
    (d / "rtl" / "m.sv").write_text("// synthesis translate_off\n// synthesis translate_off\n" + OFF_SV + "// synthesis translate_on\n")
    assert _comb_findings(d), "a file that gained a pragma is scanned"


# ---- brief 323: the same baseline rule for the declared crossings and the verification depth -------------------------------

R105 = ROOT / "results" / "105_constraints_survey" / "raw" / "m3_c"
LOOSE = {"to": "q1_reg", "type": "handshake", "sync_stages": 20}


def _margin_design(tmp: Path, crossings: list | None) -> tuple[Path, Path, Path]:
    d = tmp / "design"
    b = d / "build" / "synth"
    b.mkdir(parents=True)
    for dst, src in {"bus_skew_route.rpt": "bus_skew.rpt", "cdc_paths_synth.rpt": "cdc_paths_synth.rpt", "cdc_synth.rpt": "cdc_synth.rpt"}.items():
        shutil.copy(R105 / src, b / dst)
    (b / "exceptions_route.rpt").write_text((R105 / "exceptions.rpt").read_text().replace("max_dpo=10 ", "max_dpo=100"))
    arch = d / "architecture.yaml"
    arch.write_text(yaml.safe_dump({"predicted_resources": {"lut": 1}, **({"crossings": crossings} if crossings is not None else {})}))
    return d, b, arch


def _loose(r) -> bool:
    return "CDCM-DPO-LOOSE" in {f["code"] for f in r["findings"]}


def test_crossing_agent_added_does_not_change_the_margin_check(tmp_path):
    d, b, arch = _margin_design(tmp_path, None)
    _trust().snapshot(d)                                                    # the run starts: no crossing declared
    arch.write_text(yaml.safe_dump({"predicted_resources": {"lut": 1}, "crossings": [LOOSE]}))      # the Designer declares one
    r = gates._cdc_margin(b, arch, {})
    assert _loose(r), "a crossing the agent added must not loosen the bound"
    assert r["ignored_agent_crossings"] == [LOOSE]


def test_crossing_from_the_start_or_the_owner_still_counts(tmp_path):
    d, b, arch = _margin_design(tmp_path, [LOOSE])
    _trust().snapshot(d)
    r = gates._cdc_margin(b, arch, {})
    assert not _loose(r) and not r.get("ignored_agent_crossings")
    d2, b2, arch2 = _margin_design(tmp_path / "two", None)
    _trust().snapshot(d2)
    arch2.write_text(yaml.safe_dump({"predicted_resources": {"lut": 1}, "crossings": [LOOSE]}))
    (d2 / "approved_waivers.yaml").write_text(yaml.safe_dump({"crossings": [LOOSE]}))
    assert not _loose(gates._cdc_margin(b2, arch2, {}))
    d3, b3, arch3 = _margin_design(tmp_path / "three", [LOOSE])            # no baseline: a person running the flow
    assert not _loose(gates._cdc_margin(b3, arch3, {}))


def _rigour_design(tmp: Path, depth: dict | None) -> tuple[Path, Path]:
    d = tmp / "design"
    (d / "verif" / "formal").mkdir(parents=True)
    sby = d / "verif" / "formal" / "p.sby"
    sby.write_text("[tasks]\nbmc\n[options]\nbmc: mode bmc\nbmc: depth 10\n[engines]\nsmtbmc\n[script]\nread -formal t.sv\n[files]\nt.sv\n")
    side = {"schema": "fpga-design-agent/formal_rigour/v1", **({"depth": depth} if depth is not None else {})}
    (d / "verif" / "formal" / "p.rigour.yaml").write_text(yaml.safe_dump(side))
    return d, sby


ENOUGH = {"bmc": {"enough": True, "why": "pipeline is 3 deep"}}


def test_depth_agent_added_is_not_a_justification(tmp_path):
    from flow import formal_rigour as FR
    d, sby = _rigour_design(tmp_path, None)
    _trust().snapshot(d)                                                    # the run starts with no depth argument
    (d / "verif" / "formal" / "p.rigour.yaml").write_text(yaml.safe_dump({"schema": "fpga-design-agent/formal_rigour/v1", "depth": ENOUGH}))   # the Verifier writes one
    side = FR.load_sidecar(sby)
    assert not side["depth"], "the agent's own depth claim must not count"
    assert side["ignored_agent_depth"] == [{"task": "bmc", "entry": ENOUGH["bmc"]}]


def test_depth_from_the_start_or_no_baseline_still_counts(tmp_path):
    from flow import formal_rigour as FR
    d, sby = _rigour_design(tmp_path, ENOUGH)
    assert FR.load_sidecar(sby)["depth"] == ENOUGH                         # no baseline: a person's run
    _trust().snapshot(d)
    side = FR.load_sidecar(sby)
    assert side["depth"] == ENOUGH and not side.get("ignored_agent_depth")
    p = d / "verif" / "formal" / "p.rigour.yaml"
    p.write_text(yaml.safe_dump({"schema": "x", "depth": {"bmc": {"enough": True, "why": "changed by the agent"}}}))
    assert not FR.load_sidecar(sby)["depth"], "an entry the agent rewrote is a new entry"
