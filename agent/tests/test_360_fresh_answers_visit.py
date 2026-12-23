"""Brief 360: a stage-0 visit whose gate fails only for want of a link to a customer statement that joined the ledger during that same visit is not charged against the
visit limit (at most two such visits a run). The gate itself does not change. Written before the code (committed failing first). No model, no network."""
import json
import shutil
import uuid
from pathlib import Path

import pytest
import yaml

from agent.core.runner import RunResult
from agent.core.session import ROOT
from agent.graph import run as gr
from agent.graph import stages
from agent.graph.stages import MACHINE, RUN_LIMITS
from flow import customer_ledger as CL

GOOD = yaml.safe_load((ROOT / "designs" / "t1_dimmer_counter" / "spec.yaml").read_text())
REQUEST = "- The counter shall wrap to zero after 255.\n"
ANSWER = "INJECT_FAULT shall make the test see one wrong word per pass at address 5."
ANSWER_2 = "The duty output shall be inverted when the swap input is high."


class OkRunner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, f"{kind}: ok", "", 0.0)


def _spec(extra_text=None, declined=()):
    reqs = [{"id": "REQ-01", "text": "The counter shall wrap to zero after 255.", "proof": ["simulation"], "from": ["CUST-01"]}]
    if extra_text:
        reqs.append({"id": "REQ-02", "text": extra_text, "proof": ["simulation"]})
    spec = {**GOOD, "open_questions": [], "requirements": reqs}
    if declined:
        spec["declined_customer_requirements"] = [{"id": i, "reason": "the customer withdrew this when asked again later"} for i in declined]
    return spec


@pytest.fixture
def rt(tmp_path, monkeypatch):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    req = tmp_path / "request.md"
    req.write_text(REQUEST)
    r = gr.new_runtime(gr.Config(spec_md=req, name="t1_dimmer_counter", interview="off"), lambda *a, **k: None, runner=OkRunner())
    (r.design / "spec.yaml").write_text(yaml.safe_dump(_spec()))
    monkeypatch.setattr(gr, "_rt", lambda state: r)
    yield r
    shutil.rmtree(runs, ignore_errors=True)


def _interview_gives(monkeypatch, *answers, open_questions=()):
    """The interview replaced by its result: the spec as it is on disk, and these customer answers."""
    def fake(rt, spec, state):
        summary = {"questions": [{"id": f"q{i + 1}", "status": "answered", "by": "oracle", "answer": a} for i, a in enumerate(answers)]}
        return {**spec, "open_questions": list(open_questions)}, summary
    monkeypatch.setattr(gr, "_interview", fake)


def _gate(rt, visit, records=None, **state):
    return gr.node_gate({"run_id": rt.run_id, "stage": 0, "visits": {"0": visit}, **({"not_charged": records} if records is not None else {}), **state})


def _events(rt, name):
    return [e for e in gr.routing_events(rt) if e["event"] == name]


def _records(*visits):
    return [{"stage": 0, "visit": v, "ids": [f"CUST-{v + 1:02d}"]} for v in visits]


# --- the count: which visit is not charged ----------------------------------------------------------------------------

def test_a_visit_that_fails_only_on_links_to_fresh_answers_is_not_charged(rt, monkeypatch):
    _interview_gives(monkeypatch, ANSWER)
    out = _gate(rt, 1)
    assert out["fails"] and out["fail_gates"] == ["spec_signed"]                      # the gate has not moved: the visit still fails
    assert "CUST-02" in out["fails"][0] and out["evidence"]["signed_off"] is True
    assert out["not_charged"] == [{"stage": 0, "visit": 1, "ids": ["CUST-02"]}]
    (e,) = _events(rt, "visit_not_charged")
    assert e["ids"] == ["CUST-02"] and e["n"] == 0 and e["count"] == 1 and e["cap"] == 2


def test_fresh_links_with_a_compound_requirement_are_charged(rt, monkeypatch):
    (rt.design / "spec.yaml").write_text(yaml.safe_dump(_spec("The design shall count up and shall set done when it wraps.")))
    _interview_gives(monkeypatch, ANSWER)
    out = _gate(rt, 1)
    assert len(out["fails"]) >= 2 and "not_charged" not in out
    assert not _events(rt, "visit_not_charged")


def test_an_old_unlinked_statement_is_charged(rt, monkeypatch):
    _interview_gives(monkeypatch, ANSWER)
    gr._customer_ledger_refresh(rt, {"questions": [{"id": "q1", "status": "answered", "by": "oracle", "answer": ANSWER}]})     # it joined on an earlier visit
    out = _gate(rt, 2)
    assert "CUST-02" in out["fails"][0] and "not_charged" not in out


def test_one_old_unlinked_statement_beside_a_fresh_one_is_charged(rt, monkeypatch):
    gr._customer_ledger_refresh(rt, {"questions": [{"id": "q1", "status": "answered", "by": "oracle", "answer": ANSWER}]})
    _interview_gives(monkeypatch, ANSWER, ANSWER_2)
    out = _gate(rt, 2)
    assert len(out["fails"]) == 2 and "not_charged" not in out


def test_an_open_question_left_over_is_charged(rt, monkeypatch):
    _interview_gives(monkeypatch, ANSWER, open_questions=[{"question": "Which way?", "default": "d", "reason": "r"}])
    out = _gate(rt, 1)
    assert out["fails"] and "not_charged" not in out


def test_a_from_that_names_no_ledger_entry_is_another_failure(rt, monkeypatch):
    spec = _spec()
    spec["requirements"][0]["from"] = ["CUST-01", "CUST-77"]
    (rt.design / "spec.yaml").write_text(yaml.safe_dump(spec))
    _interview_gives(monkeypatch, ANSWER)
    out = _gate(rt, 1)
    assert any("CUST-77" in f for f in out["fails"]) and "not_charged" not in out


def test_a_fresh_statement_declined_without_a_reason_is_charged(rt, monkeypatch):
    spec = {**_spec(), "declined_customer_requirements": [{"id": "CUST-02", "reason": "no"}]}
    (rt.design / "spec.yaml").write_text(yaml.safe_dump(spec))
    _interview_gives(monkeypatch, ANSWER)
    out = _gate(rt, 1)
    assert out["fails"] and "not_charged" not in out


def test_a_passing_visit_records_nothing(rt, monkeypatch):
    _interview_gives(monkeypatch)
    out = _gate(rt, 1)
    assert out["fails"] == [] and "not_charged" not in out


def test_the_third_fresh_visit_of_a_run_is_charged(rt, monkeypatch):
    _interview_gives(monkeypatch, ANSWER)
    out = _gate(rt, 3, _records(1, 2))
    assert out["fails"] and "not_charged" not in out
    assert not _events(rt, "visit_not_charged")


def test_the_cap_counts_records_that_a_reset_no_longer_subtracts(rt, monkeypatch):
    _interview_gives(monkeypatch, ANSWER)
    records = [{**r, "reset": True} for r in _records(1, 2)]
    assert "not_charged" not in _gate(rt, 1, records)


def test_a_gate_run_again_for_the_same_visit_is_judged_again(rt, monkeypatch):
    """A reviewer's hand edit runs the gate again with no new visit: the statement is old by then, so the visit is charged, and the mark goes."""
    _interview_gives(monkeypatch, ANSWER)
    first = _gate(rt, 1)
    again = _gate(rt, 1, first["not_charged"])
    assert again["fails"] and again["not_charged"] == []


# --- the limit --------------------------------------------------------------------------------------------------------

@pytest.fixture
def quiet_work(monkeypatch):
    calls = []
    monkeypatch.setattr(gr, "run_role", lambda *a, **k: calls.append(a[1]))
    return calls


def _work(rt, visits, records=(), **state):
    return gr.node_work({"run_id": rt.run_id, "stage": 0, "visits": dict(visits), "not_charged": list(records), **state})


def test_uncharged_visits_do_not_use_up_the_limit(rt, quiet_work):
    out = _work(rt, {"0": 5}, _records(1, 2))                        # the sixth entry is the fourth charged one
    assert out["visits"]["0"] == 6 and "stop" not in out and quiet_work == ["clarify"]


def test_without_uncharged_visits_the_limit_is_as_before(rt, quiet_work):
    out = _work(rt, {"0": 4})
    assert out["stop"].startswith("stage 0 visited more than 4 times; last failing gate") and "not charged" not in out["stop"]
    assert "visits_not_charged" not in out["stop_detail"]


def test_the_stop_states_both_numbers(rt, quiet_work):
    out = _work(rt, {"0": 6}, _records(1, 2), fails=["customer requirement CUST-09 has no spec requirement"], fail_stage=0, fail_gates=["spec_signed"])
    assert out["stop"].startswith("stage 0 visited more than 4 times (plus 2 not charged, 6 visits made in all)")
    assert out["stop_detail"]["limit"] == 4 and out["stop_detail"]["visits_not_charged"] == 2 and out["stop_detail"]["visits_made"] == 6
    assert quiet_work == []


def test_stage_2_sending_the_run_back_to_stage_0_counts_charged_visits(rt, quiet_work):
    fails = ['customer requirement CUST-05 has no spec requirement and is not declined: "x" (add a requirement with from: [CUST-05], or list it in declined_customer_requirements with a reason)']
    history = [{"n": 2, "stage": MACHINE[2].name, "passed": False, "gated": True}]
    state = {"run_id": rt.run_id, "stage": 2, "visits": {"0": 6, "2": 1}, "not_charged": _records(1, 2), "fails": fails, "fail_gates": ["customer_reqs"], "history": history}
    upd = gr._advance_core(rt, 2, state)
    assert upd["stage"] == 0 and "stop" not in upd                     # four charged visits of five: the reserved one is there
    out = _work(rt, upd["visits"], state["not_charged"], history=upd["history"])
    assert "stop" not in out and out["visits"]["0"] == 7
    refused = gr._advance_core(rt, 2, {**state, "visits": {"0": 7, "2": 1}})
    assert "no visits left (5 of 5 used; 2 more not charged)" in refused["stop"]
    assert refused["stop_detail"]["visits_used"] == 5 and refused["stop_detail"]["visits_not_charged"] == 2


def test_a_return_to_stage_0_that_restarts_its_count_drops_the_allowance_but_not_the_cap():
    records = _records(1, 2)
    after = stages.reset_not_charged(records, 0)
    assert stages.free_visits(after, 0) == 0 and len(after) == 2
    assert stages.free_visits(records, 0) == 2 and stages.free_visits(records, 2) == 0


# --- the record -------------------------------------------------------------------------------------------------------

def test_the_visit_stays_in_the_record_as_failed_and_marked(rt, monkeypatch):
    _interview_gives(monkeypatch, ANSWER)
    state = {"run_id": rt.run_id, "stage": 0, "visits": {"0": 1}}
    state.update(_gate(rt, 1))
    state.update(gr.node_review(state))
    (row,) = state["history"]
    assert row["passed"] is False and row["visit"] == 1 and row["charged"] is False and row["not_charged_ids"] == ["CUST-02"]
    gr.node_advance(state)
    ends = [json.loads(x) for x in (rt.run_dir / "trace.jsonl").read_text().splitlines() if '"stage_end"' in x]
    assert ends[-1]["passed"] is False and ends[-1]["charged"] is False
    assert gr.summary(rt, state)["visits_not_charged"] == [{"stage": 0, "visit": 1, "ids": ["CUST-02"]}]


def test_a_run_resumed_between_visits_keeps_its_count(rt, monkeypatch, quiet_work, tmp_path):
    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.graph import END, START, StateGraph
    _interview_gives(monkeypatch, ANSWER)
    db = str(tmp_path / "cp.sqlite")
    cfg = {"configurable": {"thread_id": "t"}}

    def graph(saver):
        g = StateGraph(gr.State)
        g.add_node("gate", gr.node_gate)
        g.add_node("work", gr.node_work)
        g.add_edge(START, "gate")
        g.add_edge("gate", "work")
        g.add_edge("work", END)
        return g.compile(checkpointer=saver, interrupt_before=["work"])

    with SqliteSaver.from_conn_string(db) as saver:
        graph(saver).invoke({"run_id": rt.run_id, "stage": 0, "visits": {"0": 4}}, cfg)           # the fourth visit fails on the fresh answer
    with SqliteSaver.from_conn_string(db) as saver:                                               # a new process picks the run up
        out = graph(saver).invoke(None, cfg)
    assert out["not_charged"] == [{"stage": 0, "visit": 4, "ids": ["CUST-02"]}]
    assert out["visits"]["0"] == 5 and not out.get("stop") and quiet_work == ["clarify"]


def test_the_navigator_limit_includes_the_visits_not_charged(tmp_path):
    from navigator import stagemap
    rd = tmp_path / "20260101-000000-abcd"
    rd.mkdir()
    (rd / "config.json").write_text(json.dumps({"name": "d", "run_limits": dict(RUN_LIMITS)}))
    name = MACHINE[0].name
    (rd / "trace.jsonl").write_text("".join(json.dumps({"kind": "event", "event": e, "stage": name, "t": float(i), "visit": 1, **kw}) + "\n"
                                            for i, (e, kw) in enumerate([("stage_start", {}), ("stage_end", {"passed": False, "charged": False})])))
    (rd / "routing_events.jsonl").write_text(json.dumps({"event": "visit_not_charged", "n": 0, "visit": 1, "ids": ["CUST-02"]}) + "\n")
    m = stagemap.stage_map(tmp_path, rd.name)
    assert m["machine"][0]["limit"] == stages.visit_limit(0, RUN_LIMITS) + 1 and m["machine"][2]["limit"] == stages.visit_limit(2, RUN_LIMITS)
