"""Brief 251: the MTBF requirement question (agent/graph/interview.py): asked for a design with an asynchronous crossing, with a default in years."""
from __future__ import annotations

import re

from agent.graph.interview import (MTBF_DEFAULT, MTBF_QUESTION, MTBF_SEEN, Question, apply_mtbf_answer, ensure_mtbf_question, parse_mtbf_answer,
                                   spec_has_async_crossing)

TWO = {"clocks": [{"name": "clk_a"}, {"name": "clk_b"}], "open_questions": []}


def test_question_is_well_formed_and_names_the_unit():
    Question(id="x", text=MTBF_QUESTION, default=MTBF_DEFAULT, reason="r")
    assert "YEARS" in MTBF_QUESTION and "years" in MTBF_DEFAULT and re.search(MTBF_SEEN, MTBF_QUESTION)


def test_asked_for_two_unrelated_clocks_and_for_a_cdc_request_not_for_a_plain_one():
    spec, added = ensure_mtbf_question("", dict(TWO))
    assert added and len(spec["open_questions"]) == 1 and spec["open_questions"][0]["default"] == MTBF_DEFAULT
    _, added = ensure_mtbf_question("A dual-clock FIFO with a synchroniser.", {"clocks": [{"name": "clk"}], "open_questions": []})
    assert added
    for plain in ("Blink an LED at 1 Hz.", "A FIR filter with 16 taps.", ""):
        same, added = ensure_mtbf_question(plain, {"clocks": [{"name": "clk"}], "open_questions": []})
        assert not added and same == {"clocks": [{"name": "clk"}], "open_questions": []}


def test_related_clocks_are_not_a_crossing():
    spec = {**TWO, "clock_relations": [{"between": ["clk_a", "clk_b"], "kind": "related"}]}
    assert not spec_has_async_crossing("", spec) and not ensure_mtbf_question("", spec)[1]
    spec["clock_relations"][0]["kind"] = "asynchronous"
    assert spec_has_async_crossing("", spec)


def test_not_asked_twice_or_when_stated():
    spec, _ = ensure_mtbf_question("", dict(TWO))
    assert not ensure_mtbf_question("", spec)[1]
    assert not ensure_mtbf_question("", {**TWO, "mtbf_requirement": {"years": 10}})[1]
    assert not ensure_mtbf_question("", {**TWO, "resolved_questions": [{"question": "What MTBF?", "answer": "1e6 years"}]})[1]


def test_answers_parse_with_unit_and_scope():
    assert parse_mtbf_answer("1e9 years per chain") == {"years": 1e9, "scope": "per_chain"}
    assert parse_mtbf_answer("100 years for the whole design") == {"years": 100.0, "scope": "system"}
    assert parse_mtbf_answer("10 x10^6 years")["years"] == 1e7
    d = parse_mtbf_answer("365.25 days")
    assert abs(d["years"] - 1.0) < 1e-9
    assert abs(parse_mtbf_answer("8766 hours")["years"] - 1.0) < 1e-9
    assert parse_mtbf_answer("long") is None


def test_apply_records_stated_and_default_sources():
    q = {"question": MTBF_QUESTION, "answer": "50 years for the whole design", "status": "answered", "by": "human"}
    s = apply_mtbf_answer({"resolved_questions": [q]})
    assert s["mtbf_requirement"] == {"years": 50.0, "scope": "system", "unit": "years", "source": "stated", "answer": q["answer"]}
    d = apply_mtbf_answer({"resolved_questions": [{**q, "answer": MTBF_DEFAULT, "status": "defaulted", "by": "default"}]})
    assert d["mtbf_requirement"]["source"] == "default" and d["mtbf_requirement"]["years"] == 1e9 and d["mtbf_requirement"]["scope"] == "per_chain"
    assert "mtbf_requirement" not in apply_mtbf_answer({"resolved_questions": [{"question": "Which board?", "answer": "kr260"}]})
    keep = {"mtbf_requirement": {"years": 3}, "resolved_questions": [q]}
    assert apply_mtbf_answer(keep)["mtbf_requirement"] == {"years": 3}
