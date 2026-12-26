"""Brief 416: a re-planned proof is shown as not run, never as a pass, and the handover names only the simulation that ran. No simulator, no model."""

from __future__ import annotations

import json
import shutil

import pytest
import yaml

from agent.graph.stages import signoff_failures
from flow import customer_ledger, readiness
from flow import requirements_report as RR
from flow import traceability as tr
from flow import verif_gates as vg
from flow.tests.test_53_trace import MINI, build, make_run

WHY = "SymbiYosys is not installed on the build PC, so the check moves to the bench."


@pytest.fixture
def mini(tmp_path):
    d = tmp_path / "mini"
    shutil.copytree(MINI, d)
    return d


def replan(design, monkeypatch) -> None:
    monkeypatch.setattr(vg, "formal_installed", lambda: False)
    shutil.rmtree(design / "verif" / "formal")
    p = design / "verif" / "testplan.yaml"
    plan = yaml.safe_load(p.read_text())
    plan["proof"] = [e for e in plan["proof"] if e["method"] != "formal"]
    plan["replan"] = [{"requirement": "REQ-01", "method": "formal", "replaced_by": "simulation",
                       "artefact": "mini_bench.counts_and_wraps", "why": WHY}]
    p.write_text(yaml.safe_dump(plan))


def formal_of(t) -> dict:
    return next(m for r in t["requirements"] if r["id"] == "REQ-01" for m in r["methods"] if m["method"] == "formal")


def shown(design, t) -> tuple[str, dict]:
    RR.write(design, t)
    row = next(x for x in (design / "REQUIREMENTS_REPORT.md").read_text().splitlines() if x.startswith("| REQ-01 |"))
    return row, json.loads((design / "build" / "requirements" / "report.json").read_text())


def test_a_replanned_proof_is_not_run_everywhere_and_no_gate_changes(mini, monkeypatch) -> None:
    replan(mini, monkeypatch)
    make_run(mini)
    t = build(mini)
    m = formal_of(t)
    assert m["status"] == "replaced" and m["replacement"] == {"by": "simulation", "result": "pass", "why": WHY}
    assert t["pass"], {k: v.get("why") for k, v in t["gates"].items() if not v["pass"]}                 # as before: the replacement decides
    assert next(r for r in t["requirements"] if r["id"] == "REQ-01")["status"] == "pass"
    said = f"formal: not run, checked by simulation instead ({WHY[:-1]})"
    row, rep = shown(mini, t)
    assert said in row and "formal: pass" not in row, row
    r1 = next(r for r in rep["requirements"] if r["id"] == "REQ-01")
    assert [x["status"] for x in r1["methods"]] == ["pass", "replaced"] and r1["result"] == "pass"
    assert "| formal |" in tr.to_markdown(t) and said.removeprefix("formal: ") in tr.to_markdown(t)
    from agent.graph.review import trace_matrix_html
    page = trace_matrix_html(t)
    assert "not run, checked by simulation instead" in page
    assert readiness.independence_of(r1) == "own testbench: NOT independent"
    ledger = {"entries": [{"id": "CUST-01", "kind": "requirement", "source": "request", "text": "It counts."}]}
    spec = yaml.safe_load((mini / "spec.yaml").read_text())
    spec["requirements"][0]["from"] = ["CUST-01"]
    assert not [p for p in customer_ledger.gate(ledger, spec, t)["problems"] if "did not pass" in p]


def test_a_failed_replacement_is_said_to_have_failed_and_still_fails_the_gates(mini, monkeypatch) -> None:
    replan(mini, monkeypatch)
    make_run(mini, {"counts_and_wraps": False, "holds_when_disabled": True, "reset_mid_count": True, "zz_export": True})
    t = build(mini)
    assert not t["gates"]["requirements_verified"]["pass"] and "REQ-01:formal=replaced" in t["gates"]["requirements_verified"]["value"]
    spec = yaml.safe_load((mini / "spec.yaml").read_text())
    spec["requirements"][0]["from"] = ["CUST-01"]
    ledger = {"entries": [{"id": "CUST-01", "kind": "requirement", "source": "request", "text": "It counts."}]}
    problems = customer_ledger.gate(ledger, spec, t)["problems"]                            # the failed replacement still stops the customer gate
    assert any("(REQ-01): formal did not pass (fail)" in p for p in problems), problems
    row, _ = shown(mini, t)
    assert "not run, checked by simulation instead" in row and "that check failed" in row and "a verification failed" in row, row


def test_a_proof_that_ran_and_passed_still_reads_pass(mini) -> None:
    make_run(mini)
    t = build(mini)
    assert formal_of(t)["status"] == "pass" and "replacement" not in formal_of(t)
    row, _ = shown(mini, t)
    assert "formal: pass" in row and "not run" not in row, row


def test_the_sign_off_table_reads_not_run_and_signs_off_as_before(monkeypatch) -> None:
    rows = [{"requirement": "REQ-02", "method": "formal", "artefact": "t", "result": "not run", "replaced_by": "simulation",
             "replacement_result": "pass", "detail": "re-planned"}]
    v = {"traceability": rows, "stages": {"SIGNOFF": {"pass": False, "checks": {}}}}
    assert vg.effective(rows[0]) == "pass"
    assert signoff_failures(v) == (False, [])                       # only rows whose replacement did not pass are listed
    from agent.graph.review import traceability_html
    assert "not run" in traceability_html(v) and "PASS" not in traceability_html(v)


# ---- the handover says what ran ----------------------------------------------------------------------------------------------------------

def gates_record(coverage: bool) -> dict:
    """The verification record of a run that reached V2, with and without a Verilator coverage run."""
    v3 = {"seeds_run": {"value": 3, "threshold": 3, "pass": True},
          "line_pct": {"value": 95.0 if coverage else "not measured", "threshold": 90, "pass": coverage},
          "cover_properties_pct": {"value": 0.0, "threshold": 100, "pass": False},
          "cover_properties_unhit": {"value": ["C_step"], "threshold": [], "pass": False}}
    return {"reached": "V2", "traceability": [], "stages": {"V2": {"pass": True, "checks": {}}, "V3": {"pass": False, "checks": v3}}}


@pytest.mark.parametrize("coverage", [False, True])
def test_the_handover_names_only_the_simulation_that_ran(mini, tmp_path, monkeypatch, coverage) -> None:
    from agent.graph import document as D
    from flow import handover
    monkeypatch.setattr(handover, "ROOT", tmp_path)                                       # the paths a handover names are relative to the repository
    (mini / "build" / "verif").mkdir(parents=True)
    (mini / "build" / "verif" / "verif_gates.json").write_text(json.dumps(gates_record(coverage)))
    (mini / "tests" / "test_mini_hw.py").write_text("\n")
    (tmp_path / "rd").mkdir()
    h, _ = D.draft(mini, tmp_path / "rd", run_id="r416", board="nexys_a7_100t", gates_last={}, stop="done")
    seeds = next(m for m in h["measurements"] if m["what"] == "simulation seeds run")
    lines = [m for m in h["measurements"] if m["what"] in ("line coverage", "cover properties hit")]
    text = next(e["what"] for e in h["evidence"] if e["activity"] == "simulation")
    said = json.dumps(seeds)
    if coverage:
        assert "Verilator coverage simulation" in said and lines and "cover properties unhit C_step" in text, text
    else:
        assert "Verilator" not in said and "no coverage was collected" in said, said
        assert not lines and "unhit" not in text and "no coverage was collected" in text, text
    assert "formal tasks" not in text and "with no formal job passed" in text, text
    what = next(f["what"] for f in h["files"] if f["path"].endswith("tests/test_mini_hw.py"))
    assert what == "the Verifier's board tests, run at bring-up (not simulated)"


def test_the_handover_check_asks_no_gap_for_a_replaced_proof_that_passed(mini, tmp_path, monkeypatch) -> None:
    from agent.graph import document as D
    from flow import handover
    monkeypatch.setattr(handover, "ROOT", tmp_path)
    (mini / "build" / "verif").mkdir(parents=True)
    rows = [{"requirement": f"REQ-0{k}", "method": "formal", "artefact": "t", "result": "not run", "replaced_by": "simulation",
             "replacement_result": got, "detail": "re-planned"} for k, got in ((1, "pass"), (2, "fail"))]
    (mini / "build" / "verif" / "verif_gates.json").write_text(json.dumps({**gates_record(False), "traceability": rows}))
    (tmp_path / "rd").mkdir()
    h, _ = D.draft(mini, tmp_path / "rd", run_id="r416", board="nexys_a7_100t", gates_last={}, stop="done")
    assert [g["about"] for g in h["gaps"] if g["about"].startswith("REQ-")] == ["REQ-02"]
    h["gaps"] = [g for g in h["gaps"] if not g["about"].startswith("REQ-")]
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / ".github" / "workflows" / "ci.yml").write_text("\n")
    monkeypatch.setattr(handover, "_validate", lambda h: [])                               # the rest of the record is not what this is about
    errs = [e for e in handover.problems(mini, h, "")[0] if e.startswith("requirement REQ-")]
    assert len(errs) == 1 and errs[0].startswith("requirement REQ-02: formal evidence is fail"), errs


def test_a_doubt_whose_test_still_fails_is_said_in_the_statements_line(mini) -> None:
    make_run(mini)
    spec = yaml.safe_load((mini / "spec.yaml").read_text())
    spec["requirements"][0]["from"] = ["CUST-01"]
    (mini / "spec.yaml").write_text(yaml.safe_dump(spec))
    RR.write(mini, build(mini))
    RR.record_doubts(mini, [{"id": "CUST-01", "statement": "It counts.", "status": "open: its test still fails, for you to decide", "tested": True}])
    text = (mini / "REQUIREMENTS_REPORT.md").read_text()
    row = next(x for x in text.splitlines() if x.startswith("| REQ-01 |"))
    assert "doubted CUST-01; the test written for it still fails" in row and "not tested" not in row, row
    assert "## Doubted by an independent reader, with a test that still fails" in text
