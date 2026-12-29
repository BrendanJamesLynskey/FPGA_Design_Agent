"""Brief 472: a customer answer with a refused quote is asked for once more, and if still refused is recorded as that, never as "not specified" and
never as the customer's answer. No model is called: the customer's model is a stub."""

import json
from types import SimpleNamespace

import pytest

from agent.graph import customer, requirement_record as RR, requirements as RQ
from agent.graph.interview import ASK_AGAIN, NOT_SPECIFIED, Interview, Question, SpecOracle, merge_summaries

SPEC = """behaviour:
  lamp:
    - The blue lamp stays lit while the door is open.
    - The buzzer is silent at night.
"""
LINE = "The blue lamp stays lit while the door is open."
WRONG = {"answer": "It stays lit", "quote": "lamp -> stays lit"}


def _oracle(tmp_path, *replies, **kw):
    (tmp_path / "spec.yaml").write_text(SPEC)
    left, seen = list(replies), []
    o = SpecOracle(tmp_path / "spec.yaml", lambda system, user: (seen.append((system, user)), left.pop(0))[1], **kw)
    return o, seen


def _q(**kw):
    return Question(**{"id": "q1", "text": "What does the lamp do while the door is open?", "default": "It blinks", "reason": "a reason", **kw})


def test_the_second_quote_is_taken_when_it_is_in_the_file(tmp_path):
    o, seen = _oracle(tmp_path, WRONG, {"answer": "it  stays lit.", "quote": LINE})       # a closing stop does not change an answer
    iv = Interview()
    q = iv.ask(_q(), o)
    assert (q.status, q.answer, q.evidence, q.quote_refused) == ("answered", "It stays lit", LINE, False)
    assert len(seen) == 2 and seen[1][0] == seen[0][0]                              # the same instructions and file
    said = json.loads(seen[1][1])
    assert said["note"] == ASK_AGAIN and said["your_answer"] == "It stays lit" and said["your_quote"] == WRONG["quote"]
    assert "quote_refused" not in iv.summary() and "quote_refused" not in iv.summary()["questions"][0]


def test_a_right_first_quote_is_asked_once(tmp_path):
    o, seen = _oracle(tmp_path, {"answer": "It stays lit", "quote": LINE})
    assert Interview().ask(_q(), o).status == "answered" and len(seen) == 1
    o, seen = _oracle(tmp_path, {"answer": NOT_SPECIFIED, "quote": None})
    q = Interview().ask(_q(), o)
    assert (q.status, q.quote_refused) == ("defaulted", False) and len(seen) == 1     # silence is not asked again


@pytest.mark.parametrize("second", [
    {"answer": "It stays lit", "quote": "An open door keeps the lamp lit."},      # invented again
    {"answer": "It stays lit", "quote": "   "},                                  # blank
    {"answer": "It stays lit", "quote": None},
    {"answer": "It blinks", "quote": LINE},                                   # the answer changed, on a real line
    {"answer": "It stays lit and the buzzer sounds", "quote": LINE},                       # the answer grew
    {"answer": NOT_SPECIFIED, "quote": None},
])
def test_neither_is_taken_and_the_point_is_recorded_as_refused(tmp_path, second):
    o, seen = _oracle(tmp_path, WRONG, second)
    iv = Interview()
    q = iv.ask(_q(), o)
    assert (q.status, q.answer, q.evidence, q.quote_refused) == ("defaulted", "It blinks", None, True) and len(seen) == 2
    s = iv.summary()
    assert s["quote_refused"] == [q.text] and s["answered"] == 0 and s["questions"][0]["quote_refused"]
    assert merge_summaries(s, Interview().summary())["quote_refused"] == [q.text]
    row = iv.resolve_into({})["resolved_questions"][0]
    assert row["quote_refused"] and row["status"] == "defaulted" and row["answer"] == "It blinks"


def test_the_open_points_say_that_the_customer_answered(tmp_path):
    spec = {"resolved_questions": [{"question": "a", "risk": "high", "status": "defaulted", "answer": "d1", "by": "oracle", "quote_refused": True},
                                   {"question": "b", "risk": "high", "status": "defaulted", "answer": "d2", "by": "oracle"}]}
    rec = RR.write(tmp_path / "run", tmp_path, spec)
    assert [r.get("quote_refused") for r in rec["open_assumptions"]] == [True, None]
    assert [r.get("quote_refused") for r in rec["invented_defaults"]] == [True, None]
    assert "customer answered, quote refused" in (tmp_path / "run" / "requirements" / "record.html").read_text()
    how = {a["question"]: a["how"] for a in RQ.assumptions_of(spec)}
    assert how == {"a": "defaulted: the customer answered, the quote was refused", "b": "defaulted: the oracle did not know"}


def test_at_standard_a_refused_high_risk_point_stops_the_run_and_says_why(tmp_path):
    o, _ = _oracle(tmp_path, WRONG, WRONG)
    iv = Interview(level="standard")
    q = iv.ask(_q(clarifier_risk="high"), o)
    assert q.status == "unresolved" and iv.summary()["quote_refused"] == [q.text]
    assert "customer answered, quote refused" in RQ.needed_markdown("standard", "test", [q])


def test_as_before_asks_once_and_records_not_specified(tmp_path):
    o, seen = _oracle(tmp_path, WRONG, quote_mend=False, ask_again=False)
    iv = Interview()
    q = iv.ask(_q(), o)
    assert (q.status, q.answer, q.quote_refused) == ("defaulted", "It blinks", False) and len(seen) == 1
    assert "quote_refused" not in iv.summary() and "quote_refused" not in iv.summary()["questions"][0]
    assert "quote_refused" not in iv.resolve_into({})["resolved_questions"][0]


@pytest.mark.parametrize("names, mend, again", [((), True, True), (("as_before",), False, False), (("as_before", "quote_mend"), True, False),
                                                (("quote_mend",), True, True)])
def test_the_run_builds_the_customer_from_the_switches(tmp_path, names, mend, again):
    from agent.graph import run as gr
    (tmp_path / "spec.yaml").write_text(SPEC)
    rt = SimpleNamespace(cfg=SimpleNamespace(customer=names, soc="off", hidden_spec=tmp_path / "spec.yaml"), oracle_llm=lambda s, u: {})
    o = gr._spec_oracle(rt)
    assert (o._quote_mend, o._ask_again) == (mend, again)
    assert customer.parse(list(names)) == tuple(sorted(names))


def test_stage_0_readiness_lists_a_refused_answer(tmp_path):
    from agent.graph import readiness as RD
    rnd = {"n": 1}
    RD._note_refused(rnd, SimpleNamespace(id="Q1", text="Which lamp?"), SimpleNamespace(refused=True))
    RD._note_refused(rnd, SimpleNamespace(id="Q2", text="Which edge?"), SimpleNamespace(refused=False))
    res = SimpleNamespace(state={"level": "standard", "rounds": [rnd], "model_calls": 1}, stop=None, frozen=False, open_questions=[], advisory=[], spec={})
    assert rnd["quote_refused"] == [{"id": "Q1", "question": "Which lamp?"}]
    assert "- Q1: Which lamp?" in RD.report_markdown(res)
