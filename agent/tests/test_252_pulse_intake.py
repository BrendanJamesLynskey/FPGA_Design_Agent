"""Brief 252: the pulse-spacing question (agent/graph/interview.py): asked for a design with an asynchronous crossing and a pulse-like event, default unknown."""
from __future__ import annotations

import re

from agent.graph.interview import (PULSE_DEFAULT, PULSE_QUESTION, PULSE_SEEN, Question, apply_pulse_spacing_answer, ensure_pulse_spacing_question,
                                   parse_pulse_spacing_answer, request_has_pulse_crossing)

TWO = {"clocks": [{"name": "clk_a"}, {"name": "clk_b"}], "open_questions": []}


def test_question_is_well_formed_and_the_default_is_unknown():
    Question(id="x", text=PULSE_QUESTION, default=PULSE_DEFAULT, reason="r")
    assert re.search(PULSE_SEEN, PULSE_QUESTION) and parse_pulse_spacing_answer(PULSE_DEFAULT) == {"unknown": True}


def test_asked_for_a_pulse_across_unrelated_clocks_only():
    spec, added = ensure_pulse_spacing_question("A trigger pulse from the bus clock starts a capture in the sample clock.", dict(TWO))
    assert added and spec["open_questions"][0]["default"] == PULSE_DEFAULT
    for plain in ("A FIR filter with 16 taps and two clocks.", "Blink an LED."):
        assert not ensure_pulse_spacing_question(plain, dict(TWO))[1], plain                      # no pulse-like event named
    assert not ensure_pulse_spacing_question("A start pulse.", {"clocks": [{"name": "clk"}], "open_questions": []})[1]   # one clock: no crossing
    assert request_has_pulse_crossing("a strobe crosses clocks", dict(TWO))


def test_not_asked_twice_or_when_stated():
    spec, _ = ensure_pulse_spacing_question("A command pulse crosses.", dict(TWO))
    assert not ensure_pulse_spacing_question("A command pulse crosses.", spec)[1]
    assert not ensure_pulse_spacing_question("A command pulse crosses.", {**TWO, "pulse_spacing": {"min_spacing_ns": 100}})[1]
    assert not ensure_pulse_spacing_question("A command pulse crosses.", {**TWO, "resolved_questions": [{"question": "What is the closest spacing of pulses?", "answer": "1 us"}]})[1]


def test_answers_parse_with_unit():
    assert parse_pulse_spacing_answer("200 ns") == {"min_spacing_ns": 200.0}
    assert parse_pulse_spacing_answer("5 us") == {"min_spacing_ns": 5000.0}
    assert parse_pulse_spacing_answer("2 ms") == {"min_spacing_ns": 2e6}
    assert parse_pulse_spacing_answer("16 source clock cycles") == {"min_spacing_src_cycles": 16.0}
    assert parse_pulse_spacing_answer("not sure, they might come back to back") == {"unknown": True}
    assert parse_pulse_spacing_answer("soon") is None


def test_apply_records_stated_and_default_sources():
    q = {"question": PULSE_QUESTION, "answer": "5 us", "status": "answered", "by": "human"}
    s = apply_pulse_spacing_answer({"resolved_questions": [q]})
    assert s["pulse_spacing"] == {"min_spacing_ns": 5000.0, "source": "stated", "answer": "5 us"}
    d = apply_pulse_spacing_answer({"resolved_questions": [{**q, "answer": PULSE_DEFAULT, "status": "defaulted", "by": "default"}]})
    assert d["pulse_spacing"]["unknown"] is True and d["pulse_spacing"]["source"] == "default"
    vague = apply_pulse_spacing_answer({"resolved_questions": [{**q, "answer": "soon"}]})
    assert vague["pulse_spacing"]["unknown"] is True and vague["pulse_spacing"]["source"] == "default"      # an unparseable answer is the default, not a guess
    assert "pulse_spacing" not in apply_pulse_spacing_answer({"resolved_questions": [{"question": "Which board?", "answer": "kr260"}]})
    keep = {"pulse_spacing": {"unknown": True}, "resolved_questions": [q]}
    assert apply_pulse_spacing_answer(keep)["pulse_spacing"] == {"unknown": True}
