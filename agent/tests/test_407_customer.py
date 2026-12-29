"""Brief 407: the mends of the simulated customer (``--customer quote_mend|partial``; since brief 472 ``quote_mend`` is on by default) and the count of high-risk assumptions.
Every planted fault has a clean twin. No model is called: the customer's model is a stub."""

import pytest

from agent.graph import customer, requirement_record as RR
from agent.graph.interview import NOT_SPECIFIED, Interview, Question, SpecOracle, file_lines, quote_found

SPEC = """parameters:
  TIMEOUT_CYCLES: 100000
  PERIOD_CYCLES: 25000000       # a reading every quarter second
behaviour:
  frame:
    - FRAME (32 bits) increments at every frame wrap; reset 0; read only.
    - "A write to PEAK sets PEAK and the hold counter to 0."
"""
LONG = "FRAME (32 bits) increments at every frame wrap"


def _oracle(tmp_path, reply, **kw):
    (tmp_path / "spec.yaml").write_text(SPEC)
    seen = []
    o = SpecOracle(tmp_path / "spec.yaml", lambda system, user: (seen.append(system), dict(reply))[1], **kw)
    return o, seen


def _q(text="Does the frame counter stop when the output is off?"):
    return Question(id="q1", text=text, default="it stops", reason="a reason")


@pytest.mark.parametrize("quote", [
    f"TIMEOUT_CYCLES: 100000\n{LONG}",                                                             # a short whole line beside a long one
    ["A write to PEAK sets PEAK and the hold counter to 0.", "FRAME (32 bits) increments at every frame wrap; reset 0; read only."],   # a list
    f"TIMEOUT_CYCLES: 100000 / {LONG}",                                                            # places joined by a slash
])
def test_a_right_quote_in_these_shapes_is_taken_only_with_quote_mend(tmp_path, quote):
    reply = {"answer": "yes", "quote": quote}
    assert _oracle(tmp_path, reply, quote_mend=True)[0].answer(_q())[0] == "yes"
    assert _oracle(tmp_path, reply, quote_mend=False)[0].answer(_q())[0] == NOT_SPECIFIED           # without it: as before


@pytest.mark.parametrize("quote", [
    f"TIMEOUT_CYCLES: 200000\n{LONG}",                             # an invented short line
    f"reset 1;\n{LONG}",                                            # an invented fragment
    f"every frame\n{LONG}",                                         # a fragment that is in the file but is not a whole line
    ["A write to PEAK clears the frame counter as well.", "FRAME (32 bits) increments at every frame wrap; reset 0; read only."],
    f"the counter stops when the output is off / {LONG}",
    "TIMEOUT_CYCLES: 100000\nbehaviour:",                           # only short parts: still refused
    [], ["", ""], "   ", [LONG, 3],
])
def test_an_invented_or_bare_quote_stays_refused_with_quote_mend(tmp_path, quote):
    assert _oracle(tmp_path, {"answer": "yes", "quote": quote}, quote_mend=True)[0].answer(_q())[0] == NOT_SPECIFIED


def test_without_whole_lines_the_check_is_the_old_one():
    flat = " ".join(SPEC.split())
    assert not quote_found(f"TIMEOUT_CYCLES: 100000\n{LONG}", [flat])
    assert quote_found(f"TIMEOUT_CYCLES: 100000\n{LONG}", [flat], file_lines(SPEC))


STUB = "STUB PARTIAL INSTRUCTION"      # stands for the private prompt, which the pin does not hold yet (set on the instance)


def test_a_part_answer_is_given_with_what_is_not_settled(tmp_path):
    reply = {"answer": "The counter increments at every frame wrap.", "quote": LONG, "unsettled": "whether switching off stops it"}
    o, seen = _oracle(tmp_path, reply, partial=True)
    o.PARTIAL = STUB
    iv = Interview()
    q = iv.ask(_q("How wide is the frame counter, and is the reset pin active low?"), o)
    assert "STUB PARTIAL INSTRUCTION" in seen[0]
    assert q.status == "answered" and q.unsettled == "whether switching off stops it"
    assert "Not settled by the specification: whether switching off stops it" in q.answer
    assert iv.summary()["questions"][0]["unsettled"] == q.unsettled
    assert iv.resolve_into({})["resolved_questions"][0]["unsettled"] == q.unsettled


def test_without_partial_nothing_changes(tmp_path):
    reply = {"answer": "It increments.", "quote": LONG, "unsettled": "something"}
    o, seen = _oracle(tmp_path, reply)
    iv = Interview()
    q = iv.ask(_q(), o)
    assert q.answer == "It increments." and "PARTIAL" not in seen[0]
    assert "unsettled" not in iv.summary()["questions"][0] and "unsettled" not in iv.resolve_into({})["resolved_questions"][0]


def test_not_specified_stays_the_default_even_with_an_unsettled_note(tmp_path):
    o, _ = _oracle(tmp_path, {"answer": NOT_SPECIFIED, "quote": None, "unsettled": "all of it"}, partial=True)
    o.PARTIAL = STUB
    q = Interview().ask(_q(), o)
    assert (q.status, q.answer, q.unsettled) == ("defaulted", "it stops", None)


def test_high_risk_assumptions_are_listed_and_counted():
    rows = [{"text": "a", "risk": "high", "status": "defaulted", "answer": "d1", "default": "d1"},
            {"text": "b", "risk": "high", "status": "answered", "answer": "x"},                      # twin: the customer gave it
            {"text": "c", "risk": "medium", "status": "defaulted", "answer": "d3"},                  # twin: not high risk
            {"text": "d", "risk": "high", "status": "answered", "answer": "y", "default": "d4", "unsettled": "the rest"}]
    got = RR.assumption_count(rows)
    assert got["high_risk"] == 2
    assert [(r["question"], r["value"]) for r in got["questions"]] == [("a", "d1"), ("d", "d4")]
    assert RR.assumption_count(None) == {"high_risk": 0, "questions": []}


def test_the_requirements_record_holds_them(tmp_path):
    spec = {"resolved_questions": [{"question": "a", "risk": "high", "status": "defaulted", "answer": "d1"}]}
    rec = RR.write(tmp_path / "run", tmp_path, spec)
    assert rec["open_assumptions"] == [{"question": "a", "value": "d1"}]
    assert RR.open_counts(rec)["high_risk_assumptions"] == 1
    assert "1 high-risk question(s) rest on an assumption" in RR.section_html(tmp_path / "run")


def test_switches_are_off_unless_named_and_read_back_from_a_config():
    cfg = type("C", (), {"customer": ()})()
    assert not customer.on(cfg, "quote_mend") and not customer.on(cfg, "partial")
    assert customer.parse("('partial', 'quote_mend')") == ("partial", "quote_mend")
    assert customer.parse(None) == customer.parse("()") == ()
    with pytest.raises(ValueError):
        customer.parse(["volunteer"])


def test_a_blank_quote_is_refused_with_or_without_the_mend(tmp_path):
    """Found by brief 407; brief 472 refuses it always: blank text is a substring of every file."""
    for mend in (True, False):
        assert _oracle(tmp_path, {"answer": "yes", "quote": "   "}, quote_mend=mend)[0].answer(_q())[0] == NOT_SPECIFIED


def test_a_run_summary_holds_the_count_and_keeps_how_the_run_stopped(tmp_path):
    """The sorting of failures (flow/failure_kind.py) reads ``stop_detail`` from summary.json."""
    from types import SimpleNamespace as NS

    from agent.graph import run as gr
    (tmp_path / "claude_code_calls.jsonl").write_text("")
    rt = NS(run_id="r", run_dir=tmp_path, design=tmp_path, cfg=gr.Config(spec_md=tmp_path / "spec.md", name="d", cc_model="claude-haiku-5-5",
            harness="claude_code", review="off"), meter=NS(run={"tokens": 0, "usd": 0.0, "turns": 0, "seconds": 1.0}, unreported=0),
            resolver=NS(table=NS(hash="h")))
    detail = {"kind": "stage_limit", "stage": 2}
    asked = {"questions": [{"text": "Which edge?", "answer": "rising", "risk": "high", "status": "defaulted"},
                           {"text": "Which colour?", "answer": "red", "risk": "low", "status": "defaulted"}]}
    s = gr.summary(rt, {"history": [], "stop": "x", "stop_detail": detail, "interview": asked})
    assert s["stop"] == "x" and s["stop_detail"] == detail
    assert s["open_assumptions"]["high_risk"] == 1
