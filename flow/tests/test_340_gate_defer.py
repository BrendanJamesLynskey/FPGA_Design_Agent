"""Brief 340: a requirement whose analysis evidence is a gate that a later stage makes is deferred (pending), not failed, until stage 9. Written before the code
(committed failing first). 338's run 7 stopped at stage 2 because ``post_route:setup`` (value None, stage not run) was counted as a failure."""
import json
import shutil
from pathlib import Path

import pytest

from flow import customer_ledger as CL
from flow import traceability as tr
from flow import verif_gates as vg
from flow.tests.test_53_trace import MINI, TESTS, make_run

NOT_RUN = {"stages": {"rtl": {"ran": True, "gates": {"rtl_methodology_no_critical": True}},
                      "post_synth": {"ran": True, "gates": {"post_synth_resources_in_range": True}},
                      "post_place": {"ran": False, "gates": {}}, "post_route": {"ran": False, "gates": {}}, "bitstream": {"ran": False, "gates": {}}}}
RAN_FAIL = {"stages": {**NOT_RUN["stages"], "post_route": {"ran": True, "gates": {"setup": False}}}}
RAN_PASS = {"stages": {**NOT_RUN["stages"], "post_route": {"ran": True, "gates": {"setup": True}}}}
RAN_MISSING = {"stages": {**NOT_RUN["stages"], "post_route": {"ran": True, "gates": {"hold": True}}}}


def _row(artefact, gates):
    return vg.trace_table([{"id": "REQ-03", "proof": ["analysis"]}],
                          [{"requirement": "REQ-03", "method": "analysis", "artefact": artefact}], {}, {}, gates, None)[0]


def test_a_gate_of_a_stage_that_has_not_run_is_pending_and_awaiting():
    r = _row("post_route:setup", NOT_RUN)
    assert r["result"] == "pending" and r["awaiting"] is True and "has not run" in r["detail"]


def test_post_synth_gate_before_post_synth_ran_is_pending_too():
    g = {"stages": {"post_synth": {"ran": False, "gates": {}}}}
    assert _row("post_synth:post_synth_resources_in_range", g)["result"] == "pending"


def test_a_gate_that_ran_and_is_false_fails():
    r = _row("post_route:setup", RAN_FAIL)
    assert r["result"] == "fail" and not r.get("awaiting")


def test_a_gate_that_ran_and_is_true_passes():
    assert _row("post_route:setup", RAN_PASS)["result"] == "pass"


def test_a_stage_that_ran_without_the_named_gate_still_fails():
    r = _row("post_route:setup", RAN_MISSING)
    assert r["result"] == "fail" and not r.get("awaiting")


def test_no_gates_file_is_as_before():
    assert _row("post_route:setup", None)["result"] == "pending" and not _row("post_route:setup", None).get("awaiting")


def _design(tmp_path: Path, gates: dict) -> Path:
    d = tmp_path / "mini"
    shutil.copytree(MINI, d)
    make_run(d)
    (d / "build" / "gates.json").write_text(json.dumps(gates))
    return d


def _build(d, **kw):
    return tr.build(d, d / "build" / "sim", formal=d / "build" / "formal", gates=d / "build" / "gates.json", **kw)


def test_the_matrix_marks_the_method_awaiting_and_defers_it_only_when_told(tmp_path):
    d = _design(tmp_path, NOT_RUN)
    t = _build(d)
    m = [mm for r in t["requirements"] if r["id"] == "REQ-03" for mm in r["methods"]][0]
    assert m["status"] == "pending" and m["awaiting"] is True
    assert not t["gates"]["requirements_verified"]["pass"]                       # nothing deferred: not verified (stage 9 behaviour)
    assert _build(d, defer=("awaiting",))["gates"]["requirements_verified"]["pass"]


def test_a_real_failure_is_not_deferred(tmp_path):
    d = _design(tmp_path, RAN_FAIL)
    t = _build(d, defer=("awaiting",))
    assert not t["gates"]["requirements_verified"]["pass"]


def _trace(status, awaiting, defer):
    return {"defer": defer, "requirements": [{"id": "REQ-03", "methods": [{"method": "analysis", "status": status, "awaiting": awaiting}]}]}


def _led():
    return CL.build_ledger("- The design closes timing at 100 MHz.\n", None), {"requirements": [{"id": "REQ-03", "text": "t", "proof": ["analysis"], "from": ["CUST-01"]}]}


def test_the_customer_gate_defers_an_awaiting_method_before_stage_9_only():
    led, spec = _led()
    t = _trace("pending", True, ["awaiting"])
    assert CL.gate(led, spec, t, stage=2)["ok"]
    g9 = CL.gate(led, spec, t, stage=9)
    assert not g9["ok"] and "analysis did not pass (pending)" in g9["problems"][0]


def test_the_customer_gate_without_the_defer_token_fails_the_pending_method():
    led, spec = _led()
    assert not CL.gate(led, spec, _trace("pending", True, []), stage=2)["ok"]


def test_the_customer_gate_still_fails_a_real_failure_at_stage_2():
    led, spec = _led()
    g = CL.gate(led, spec, _trace("fail", False, ["awaiting"]), stage=2)
    assert not g["ok"] and "(fail)" in g["problems"][0]


def test_the_338_trace_at_stage_2(tmp_path):
    """338's saved trace: REQ-01, 03 and 32 cite post_route:setup (value None, stage not run); the rule leaves none of them as problems."""
    led, spec = _led()
    t = {"defer": ["hardware", "coverage", "awaiting"], "requirements": [
        {"id": "REQ-03", "methods": [{"method": "hardware", "status": "pending"},
                                     {"method": "analysis", "status": "pending", "awaiting": True}]}]}
    assert CL.gate(led, spec, t, stage=2)["ok"]


def test_the_tests_role_may_cite_post_route_setup_at_stage_2(tmp_path):
    """Choice (brief 340): the Tests role is not told to leave post_route:* out of the testplan. The citation is honest evidence of a timing requirement; the tests
    role's own self-check accepts it with no gates file (a requirement with no analysis citation would fail 'missing'), and the stage rule defers it until stage 9."""
    d = tmp_path / "mini"
    shutil.copytree(MINI, d)
    assert tr.static_problems(d) == []
    plan = (d / "verif" / "testplan.yaml").read_text()
    assert "post_route:setup" in plan
    (d / "verif" / "testplan.yaml").write_text(plan.replace(", artefact: \"post_route:setup\"", ""))
    make_run(d)
    t = tr.build(d, d / "build" / "sim", formal=d / "build" / "formal", gates=d / "build" / "gates.json", defer=("awaiting",))
    assert not t["gates"]["requirements_verified"]["pass"]                      # dropping the citation is not a way to pass: the method is then missing, a failure
