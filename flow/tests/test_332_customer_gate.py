"""Brief 332: the customer ledger, the link from spec.yaml to it, and the stage-exit gate. Written before the code (committed failing first)."""
import json

import pytest

from agent.graph.stages import MACHINE, classify, exit_check, failed_gates, route_failure
from flow import customer_ledger as CL

REQUEST = """# P1 meter

- Register ID at 0x000 reads 0x20910001.
- GATE_LEN below 1,000 is clamped to 1,000.
- There is no UART on this board.
- Which clock drives the register bus?
"""

ANSWERS = [
    {"id": "q1", "status": "answered", "by": "oracle", "answer": "The register bus runs on clk_ref."},
    {"id": "q2", "status": "defaulted", "by": "oracle", "answer": "Use 32 bits."},          # the agent's own default: not the customer's
    {"id": "q3", "status": "answered", "by": "human", "answer": "The spec does not say anything about parity."},
]


def _ledger(answers=None):
    return CL.build_ledger(REQUEST, answers)


def test_request_statements_get_stable_ids_and_kinds():
    led = _ledger()
    by_text = {e["text"]: e for e in led["entries"]}
    assert [e["id"] for e in led["entries"]] == ["CUST-01", "CUST-02", "CUST-03", "CUST-04"]
    assert by_text["Register ID at 0x000 reads 0x20910001."]["kind"] == "requirement"
    assert by_text["GATE_LEN below 1,000 is clamped to 1,000."]["kind"] == "requirement"
    assert by_text["There is no UART on this board."]["kind"] == "context"
    assert by_text["Which clock drives the register bus?"]["kind"] == "question"
    assert all(e["source"] == "request" for e in led["entries"])


def test_answers_are_appended_and_request_ids_do_not_move():
    first = _ledger()
    full = _ledger(ANSWERS)
    assert [e["id"] for e in full["entries"][:4]] == [e["id"] for e in first["entries"]]
    ans = [e for e in full["entries"] if e["source"].startswith("answer")]
    assert [e["source"] for e in ans] == ["answer q1", "answer q3"]            # a defaulted question is the agent's, not the customer's
    assert ans[0]["kind"] == "requirement"
    assert ans[1]["kind"] == "context"                                         # the oracle's own commentary is not a requirement


def test_the_ledger_uses_the_327_splitter():
    from tools.requirement_trace import trace as T
    texts = [e["text"] for e in _ledger()["entries"]]
    assert texts == [a for a in T.split_atoms(REQUEST) if a]


def _spec(reqs, declined=None):
    s = {"requirements": reqs}
    if declined is not None:
        s["declined_customer_requirements"] = declined
    return s


def test_unlinked_requirement_entries_are_listed_and_context_never():
    led = _ledger()
    spec = _spec([{"id": "REQ-01", "text": "ID reads 0x20910001", "proof": ["simulation"], "from": ["CUST-01"]}])
    probs = CL.link_problems(led, spec)
    assert len(probs) == 1 and "CUST-02" in probs[0]
    assert not any("CUST-03" in p or "CUST-04" in p for p in probs)


def test_declined_with_a_reason_clears_the_entry_and_without_one_does_not():
    led = _ledger()
    base = [{"id": "REQ-01", "text": "t", "proof": ["simulation"], "from": ["CUST-01"]}]
    ok = CL.link_problems(led, _spec(base, [{"id": "CUST-02", "reason": "the board has no such pin, agreed in the interview"}]))
    assert ok == []
    bad = CL.link_problems(led, _spec(base, [{"id": "CUST-02", "reason": ""}]))
    assert bad and "CUST-02" in bad[0] and "reason" in bad[0]


def test_from_naming_an_unknown_id_is_a_problem():
    led = _ledger()
    spec = _spec([{"id": "REQ-01", "text": "t", "proof": ["simulation"], "from": ["CUST-01", "CUST-02", "CUST-99"]}])
    probs = CL.link_problems(led, spec)
    assert len(probs) == 1 and "CUST-99" in probs[0]


def _trace(rows, defer=()):
    return {"requirements": rows, "defer": list(defer)}


def _row(rid, method, status):
    return {"id": rid, "methods": [{"method": method, "status": status}]}


def _spec_two():
    return _spec([{"id": "REQ-01", "text": "t", "proof": ["simulation"], "from": ["CUST-01"]},
                  {"id": "REQ-02", "text": "t", "proof": ["simulation"], "from": ["CUST-02"]}])


def test_gate_passes_when_everything_is_linked_tested_and_passing():
    g = CL.gate(_ledger(), _spec_two(), _trace([_row("REQ-01", "simulation", "pass"), _row("REQ-02", "simulation", "pass")]))
    assert g["ok"] and g["problems"] == []


def test_gate_names_the_unlinked_customer_id():
    spec = _spec([{"id": "REQ-01", "text": "t", "proof": ["simulation"], "from": ["CUST-01"]}])
    g = CL.gate(_ledger(), spec, _trace([_row("REQ-01", "simulation", "pass")]))
    assert not g["ok"]
    assert any("CUST-02" in p and "no spec requirement" in p for p in g["problems"])


def test_gate_names_a_requirement_with_no_test_but_lists_hardware_only_ones_for_the_owner():
    spec = _spec([{"id": "REQ-01", "text": "t", "proof": ["simulation"], "from": ["CUST-01"]},
                  {"id": "REQ-02", "text": "t", "proof": ["hardware"], "from": ["CUST-02"]}])
    g = CL.gate(_ledger(), spec, _trace([_row("REQ-01", "simulation", "missing"), _row("REQ-02", "hardware", "missing")]))
    assert not g["ok"]
    assert any("REQ-01" in p and "no test" in p for p in g["problems"])
    assert not any("REQ-02" in p for p in g["problems"])
    assert g["hardware"] == ["REQ-02"]


def test_gate_names_a_linked_test_that_did_not_pass():
    g = CL.gate(_ledger(), _spec_two(), _trace([_row("REQ-01", "simulation", "pass"), _row("REQ-02", "simulation", "fail")]))
    assert not g["ok"]
    assert any("CUST-02" in p and "REQ-02" in p and "did not pass" in p for p in g["problems"])


def test_a_deferred_method_is_not_a_failure_before_its_evidence_exists():
    spec = _spec([{"id": "REQ-01", "text": "t", "proof": ["analysis"], "from": ["CUST-01"]},
                  {"id": "REQ-02", "text": "t", "proof": ["simulation"], "from": ["CUST-02"]}])
    rows = [_row("REQ-01", "analysis", "pending"), _row("REQ-02", "simulation", "pass")]
    assert CL.gate(_ledger(), spec, _trace(rows, defer=("analysis",)))["ok"]
    assert not CL.gate(_ledger(), spec, _trace(rows))["ok"]


def test_no_ledger_means_the_gate_does_not_apply():
    g = CL.gate(None, _spec_two(), _trace([]))
    assert g["ok"] and g["applies"] is False


def test_write_and_load_round_trip(tmp_path):
    p = CL.write_ledger(tmp_path, REQUEST, ANSWERS)
    assert p == tmp_path / "build" / "trace" / "customer_ledger.json"
    assert CL.load_ledger(tmp_path) == json.loads(p.read_text())
    again = CL.write_ledger(tmp_path, REQUEST, ANSWERS)
    assert json.loads(again.read_text()) == json.loads(p.read_text())


def test_gate_for_design_reads_the_files(tmp_path):
    CL.write_ledger(tmp_path, REQUEST, None)
    (tmp_path / "spec.yaml").write_text("requirements:\n- {id: REQ-01, text: t, proof: [simulation], from: [CUST-01]}\n")
    (tmp_path / "build" / "trace").mkdir(parents=True, exist_ok=True)
    (tmp_path / "build" / "trace" / "trace.json").write_text(json.dumps(_trace([_row("REQ-01", "simulation", "pass")])))
    g = CL.gate_for_design(tmp_path)
    assert not g["ok"] and any("CUST-02" in p for p in g["problems"])


# ---- the stage machine -----------------------------------------------------------------------------------------------------------

def test_stage_2_and_9_carry_the_customer_gate_and_no_other_stage_does():
    names = {s.n for s in MACHINE if "customer_reqs" in s.gates}
    assert names == {2, 9}


def test_exit_check_fails_on_the_customer_gate_with_the_ids_in_the_message():
    st2 = [s for s in MACHINE if s.n == 2][0]
    import dataclasses
    only = dataclasses.replace(st2, gates=("customer_reqs",))
    ok, fails = exit_check(only, {"customer_reqs": {"ok": False, "applies": True, "problems": ["customer requirement CUST-02 has no spec requirement and is not declined"]}})
    assert not ok and fails == ["customer requirement CUST-02 has no spec requirement and is not declined"]
    ok, fails = exit_check(only, {})
    assert ok and fails == []                                                  # no evidence (the gate did not apply): not a failure


def test_an_unlinked_id_goes_back_to_the_spec_and_a_missing_test_stays_in_stage_2():
    st2 = [s for s in MACHINE if s.n == 2][0]
    a = ["customer requirement CUST-02 has no spec requirement and is not declined"]
    b = ["customer requirement REQ-05 has no test, proof or analysis for simulation"]
    assert classify(st2, a) == "spec" and route_failure(st2, "spec") == 0
    assert classify(st2, b) is None
    c = ["customer requirement CUST-03 (REQ-07): simulation did not pass"]
    assert classify(st2, c) is None
    assert "customer_reqs" in failed_gates(st2, {"customer_reqs": {"ok": False, "applies": True, "problems": a}})


def test_extend_keeps_request_ids_even_when_spec_md_changed_and_counts_answers_once(tmp_path):
    CL.write_ledger(tmp_path, REQUEST, None)
    (tmp_path / "spec.md").write_text("A completely different request.\n")
    before = CL.load_ledger(tmp_path)
    CL.extend_ledger(tmp_path, ANSWERS)
    CL.extend_ledger(tmp_path, ANSWERS)                       # a second interview round with the same answers
    after = CL.load_ledger(tmp_path)
    assert after["entries"][:4] == before["entries"]
    assert [e["id"] for e in after["entries"]] == ["CUST-01", "CUST-02", "CUST-03", "CUST-04", "CUST-05", "CUST-06"]
    assert [e["source"] for e in after["entries"][4:]] == ["answer q1", "answer q3"]
