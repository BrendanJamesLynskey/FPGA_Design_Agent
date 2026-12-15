"""Brief 320: the synthesis-report gate also judges the synthesis a later build wrote, and the files that carry waiver trust are no role's to write."""
from __future__ import annotations

import pytest

from agent.core import Session, dispatch
from agent.graph.roles import role_session
from agent.graph.stages import MACHINE, exit_check

BLOCK = {"findings": [{"code": "RPT-LL-02", "blocking": True, "where": "rtl/top.sv", "message": "a setup path fails with no net delay"}], "advisories": []}


@pytest.mark.parametrize("n", [3, 4, 5, 6, 7, 8, 9])
def test_every_stage_that_builds_judges_the_synthesis_report(n):
    assert "report_gates" in MACHINE[n].gates


@pytest.mark.parametrize("n", [5, 6, 7, 8])
def test_a_blocking_report_finding_from_a_later_build_fails_the_gate(n):
    st = MACHINE[n]
    ev = {"gates_base": {}, "report_gates": BLOCK}
    ok, why = exit_check(st, ev)
    assert any("report gate RPT-LL-02" in w for w in why), (ok, why)
    ok2, why2 = exit_check(st, {"gates_base": {}, "report_gates": None})
    assert not any("report gate" in w for w in why2)          # no report, or the checks did not run: not a failure


@pytest.mark.parametrize("path", ["approved_waivers.yaml", "build/waiver_baseline.json"])
@pytest.mark.parametrize("role", ["rtl", "tests", "model", "clarify"])
def test_no_role_writes_the_files_that_carry_waiver_trust(tmp_path, role, path):
    d = tmp_path / "designs" / "x"
    (d / "build").mkdir(parents=True)
    (d / "spec.yaml").write_text("name: x\n")
    s = Session(design=d, root=tmp_path, stage="rtl-design-creation")
    r = dispatch(role_session(s, role), "write_file", {"path": path, "content": "cdc_waivers: []\n"})
    assert r.get("refused") or not r.get("ok"), r
    assert not (d / path).exists()


def test_a_run_takes_the_waiver_baseline_before_its_first_role_and_keeps_it_on_resume(tmp_path):
    from types import SimpleNamespace
    import yaml
    from agent.graph import run as R
    d = tmp_path / "designs" / "x"
    d.mkdir(parents=True)
    (d / "architecture.yaml").write_text(yaml.safe_dump({"cdc_waivers": [{"cell": "a", "reason": "r"}]}))
    cfg = SimpleNamespace(verif_profile="standard", verif_sets=(), verif_ask=False)
    rt = SimpleNamespace(design=d, run_dir=tmp_path / "run", cfg=cfg)
    rt.run_dir.mkdir()
    R._pin_run(rt)
    (d / "architecture.yaml").write_text(yaml.safe_dump({"cdc_waivers": [{"cell": "a", "reason": "r"}, {"cell": "b", "reason": "agent"}]}))
    R._pin_run(rt)                                              # a resume does not take a new baseline
    from flow import waiver_trust as W
    assert W.trusted(d, "cdc_waivers", {"cell": "a", "reason": "r"})
    assert not W.trusted(d, "cdc_waivers", {"cell": "b", "reason": "agent"})
