"""Brief 339: the interview's answers reach the customer ledger at the end of the interview (stage 0), the stage-0 exit checks the links, the Clarifier is shown
what is owed with its CUST ids, and stage 0 has one reserved visit for a cause stage 2 sends back. Written before the code (committed failing first)."""
import json
from types import SimpleNamespace

from agent.graph import run as gr
from agent.graph import stages
from agent.graph.stages import MACHINE, RUN_LIMITS
from flow import customer_ledger as CL

REQUEST = "- Register ID at 0x000 reads 0x20910001.\n- There is no UART on this board.\n"
SUMMARY = {"questions": [
    {"id": "q1", "status": "answered", "by": "oracle", "answer": "The top module is named `t_top` in `rtl/t_top.sv`."},
    {"id": "q2", "status": "answered", "by": "oracle", "answer": "INJECT_FAULT makes the test see one wrong word per pass at address 5."},
    {"id": "q3", "status": "defaulted", "by": "oracle", "answer": "Use 32 bits."},
]}


def _rt(tmp_path, services=("req", "design", "verif")):
    CL.write_ledger(tmp_path, REQUEST, None)
    (tmp_path / "spec.yaml").write_text("top: t_top\nrequirements:\n- {id: REQ-01, text: ID reads, proof: [simulation], from: [CUST-01]}\n")
    return SimpleNamespace(design=tmp_path, cfg=SimpleNamespace(services=services), run_dir=tmp_path)


def test_the_answers_are_in_the_ledger_when_the_interview_ends(tmp_path):
    rt = _rt(tmp_path)
    probs = gr._clarify_customer_links(rt, SUMMARY)
    led = CL.load_ledger(tmp_path)
    assert [(e["id"], e["source"], e["kind"]) for e in led["entries"]] == [
        ("CUST-01", "request", "requirement"), ("CUST-02", "request", "context"),
        ("CUST-03", "answer q1", "convention"), ("CUST-04", "answer q2", "requirement")]
    assert len(probs) == 1 and probs[0].startswith("customer requirement CUST-04 ")        # the convention is the spec's top; the behaviour needs a link


def test_the_refresh_at_stage_2_is_a_no_op_when_nothing_new_arrived(tmp_path):
    rt = _rt(tmp_path)
    gr._clarify_customer_links(rt, SUMMARY)
    before = (tmp_path / CL.LEDGER).read_text()
    gr._customer_ledger_refresh(rt, SUMMARY)
    assert (tmp_path / CL.LEDGER).read_text() == before


def test_with_the_tests_given_the_stage_0_exit_has_no_link_check(tmp_path):
    rt = _rt(tmp_path, services=("req", "design"))
    assert gr._clarify_customer_links(rt, SUMMARY) == []


def test_a_run_with_no_interview_answers_adds_nothing(tmp_path):
    rt = _rt(tmp_path)
    assert gr._clarify_customer_links(rt, {"questions": [{"id": "q1", "status": "defaulted", "by": "default", "answer": "x"}]}) == []
    assert len(CL.load_ledger(tmp_path)["entries"]) == 2


def test_the_clarifier_is_shown_what_is_owed_with_ids_and_the_answer_text(tmp_path):
    rt = _rt(tmp_path)
    gr._clarify_customer_links(rt, SUMMARY)
    note = gr._customer_owed_note(rt)
    assert "CUST-04" in note and "INJECT_FAULT makes the test see one wrong word" in note and "answer q2" in note
    assert "CUST-03" not in note and "CUST-01" not in note                                  # the convention is satisfied, the request entry is linked


def test_the_owed_note_is_not_cut_off_at_thirty_entries(tmp_path):
    CL.write_ledger(tmp_path, "\n".join(f"- Register R{i} at 0x{i:03x} reads {i}." for i in range(40)) + "\n", None)
    (tmp_path / "spec.yaml").write_text("top: t\nrequirements: []\n")
    note = gr._customer_owed_note(SimpleNamespace(design=tmp_path, cfg=SimpleNamespace(services=("req", "design", "verif"))))
    assert all(f"CUST-{i:02d}" in note for i in range(1, 41))


def test_stage_0_has_one_reserved_visit_for_a_cause_another_stage_sends_back():
    lim = dict(RUN_LIMITS)
    assert stages.visit_limit(0, lim) == 5
    assert stages.entry_limit(0, lim, routed_in=False) == 4 and stages.entry_limit(0, lim, routed_in=True) == 5
    assert stages.entry_limit(0, {**lim, "visits_per_stage": 2}, routed_in=False) == 2


def test_the_stop_line_names_the_gate_and_the_ids_when_the_reserved_visit_fails_too(monkeypatch):
    lines = [f'customer requirement CUST-{i} has no spec requirement and is not declined: "x" (add a requirement with from: [CUST-{i}], or list it in declined_customer_requirements with a reason)' for i in (38, 39, 44)]
    fails = ["simulate not passing"] + lines
    rows = stages.route_lines(MACHINE[2], fails)
    rt = SimpleNamespace(run_dir=None, cfg=SimpleNamespace(run_limits=dict(RUN_LIMITS)))
    monkeypatch.setattr(gr, "log_routing_event", lambda *a, **k: None)
    upd = gr.route_exhausted_stop(rt, 2, 0, "spec", rows, {"0": 5}, {"fail_gates": ["simulate", "customer_reqs"]})
    assert "customer_reqs" in upd["stop"] and "CUST-38" in upd["stop"] and "CUST-39" in upd["stop"] and "CUST-44" in upd["stop"]
    assert upd["stop_detail"]["customer_ids"] == ["CUST-38", "CUST-39", "CUST-44"]


def test_a_convention_line_routes_to_the_spec():
    line = "customer convention CUST-03 (answer q1) is not in the spec: `t_top` is not the spec's top (add it to the spec, link it with from: [CUST-03], or decline it with a reason)"
    assert stages.classify(MACHINE[2], [line]) == "spec"
