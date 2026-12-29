"""Brief 493, mend 2: a test plan that names a gate no build has. ``post_synth:ports_match_spec`` was accepted when it was written, and the trace then said it "has not run
yet", so three requirements waited for a check that does not exist. The name is refused when it is written, with the names that do exist, and never waited for."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from agent.core.artefacts import check_artefact
from agent.core.session import ROOT
from flow import gate_names as gn
from flow import security
from flow import verif_gates as vg

PLAN = {"schema": "fpga-design-agent/testplan", "design": "d", "spec": "s", "model": "m", "bench": {"modules": ["t"], "dir": "d"}, "checkers": "c", "formal_dir": "f", "requirements": [{"id": "REQ-05", "spec": ["ports"]}],
        "thresholds": {k: 1 for k in ("seeds_min", "functional_bins_pct", "cover_properties_pct", "line_pct", "toggle_pct", "mutation_score_pct")}}
NOT_RUN = {"stages": {"post_synth": {"ran": False, "gates": {}}, "post_route": {"ran": False, "gates": {}}}}


def written(ref: str, board: str | None, replan: bool = False) -> str | None:
    e = {"requirement": "REQ-05", "artefact": ref}
    p = {**PLAN, "replan": [{**e, "method": "formal", "replaced_by": "analysis", "why": "no formal tool here"}]} if replan else {**PLAN, "proof": [{**e, "method": "analysis"}]}
    return check_artefact("verif/testplan.yaml", "# fpga-design-agent/testplan\n" + yaml.safe_dump(p), board)


def row(ref: str, gates: dict | None = NOT_RUN) -> dict:
    return vg.trace_table([{"id": "REQ-05", "proof": ["analysis"]}], [{"requirement": "REQ-05", "method": "analysis", "artefact": ref}], {}, {}, gates, None)[0]


@pytest.mark.parametrize("ref", ["post_synth:ports_match_spec", "ports_match_spec", "post_synth:setup", "lint:lint_clean", "post_route:cdc"])
def test_a_check_that_does_not_exist_is_refused_when_it_is_written(ref):
    for replan in (False, True):
        bad = written(ref, "nexys_a7_100t", replan)
        assert bad and "no such gate" in bad and "post_route:setup" in bad and "post_synth:post_synth_io_constraints_clean" in bad


@pytest.mark.parametrize("ref", ["post_route:setup", "setup", "post_synth:post_synth_exceptions_clean", "bitstream:security_encrypt", "post_synth:post_synth_gt_lane_pins", "iob_packed"])
def test_a_check_that_exists_is_accepted(ref):
    assert written(ref, "nexys_a7_100t") is None


def test_each_vendor_has_its_own_names_and_an_unknown_board_has_both():
    assert written("post_route:pins_assigned", "de10_lite") is None and written("post_route:pins_assigned", "nexys_a7_100t")
    assert written("post_synth:post_synth_resets_clean", "nexys_a7_100t") is None and written("post_synth:post_synth_resets_clean", "de10_lite")
    assert written("post_route:pins_assigned", None) is None and written("post_synth:post_synth_resets_clean", "a board nobody lists") is None


@pytest.mark.parametrize("gates", [None, NOT_RUN])
def test_it_never_reads_as_not_run_yet(gates):
    r = row("post_synth:ports_match_spec", gates)
    assert r["result"] == "fail" and not r.get("awaiting") and "not run" not in r["detail"] and "no gate" in r["detail"]
    assert row("post_route:setup", NOT_RUN)["awaiting"] is True


def test_the_list_is_read_from_the_code_that_judges():
    names = set(gn.vivado_gates())
    assert {f"bitstream:security_{k}" for k in security.SUBSWITCHES if f'"security_{k}"' in (ROOT / "flow" / "security.py").read_text()} <= names
    kept = [f for f in [*ROOT.glob("designs/*/reports/gates.json"), *ROOT.glob("results/102_managed/*/gates.json"), *ROOT.glob("pilots/*/*/*/gates.json")]]
    got = {f"{s}:{g}" for f in kept for s, st in (json.loads(f.read_text()).get("stages") or {}).items() for g in (st or {}).get("gates") or {}}
    assert len(got) > 15 and got - names <= {"post_synth:post_synth_qor_assessment"}                # a gate until brief 05g, a recorded warning since


def test_a_new_gate_is_known_without_a_change_here(tmp_path, monkeypatch):
    src = Path(gn.FLOW / "gates.py").read_text()
    for f in ("gt_gates.py", "security.py"):
        (tmp_path / f).write_text((gn.FLOW / f).read_text())
    (tmp_path / "gates.py").write_text(src.replace('"pulse_width": _slack_ok', '"brand_new_gate": True, "pulse_width": _slack_ok'))
    monkeypatch.setattr(gn, "FLOW", tmp_path)
    assert "post_route:brand_new_gate" in gn.vivado_gates.__wrapped__()
