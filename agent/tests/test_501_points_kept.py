"""Brief 501: with ``--ask-form choices`` no decision is lost when a long question is made short. Each planted loss has a clean twin. The cases are invented, after losses
found in stored interviews."""

from __future__ import annotations

import json

import pytest
import yaml

pytest.importorskip("langgraph")

from agent.graph import answers_kept as ak
from agent.graph import ask_form as af
from agent.graph import interview as IV
from agent.tests.test_487_ask_form import REQUEST, Writer, by_text, part, q, step, world  # noqa: F401 (world is the fixture)

GATE = {"question": "Which pin is the flow meter on, and which level means water is flowing?", "default": "JB1, high while it flows.", "reason": "not said", "risk": "medium"}
VALVE = {"question": "How long may the valve stay open, and what is the shortest time between two openings?", "default": "60 s, and 1 s between openings.", "reason": "not said", "risk": "low"}
PIN = q("Which JB pin did you wire the flow meter to?", "garden watering controller", [{"text": "JB1", "see": "The first pin."}, {"text": "JB2", "see": "The second pin."}], points=[1])
LONG = q("What is the longest time the valve may stay open?", "The valve opens for 30 seconds", [{"text": "One minute", "see": "It closes after a minute."}, {"text": "Two", "see": "Later."}], points=[2])
IS_PIN = part("Which pin is the flow meter on", "Which pin the flow meter is on", 1, "JB1", value="JB1.")
LEVEL = part("which level means water is flowing", "Which level the meter gives while water flows", value="High while it flows.", notice="high")
IS_LONG = part("How long may the valve stay open", "How long the valve may stay open", 2, "One minute", value="60 s.")
SHORTEST = part("what is the shortest time between two openings", "The shortest time between two openings of the valve", value="1 s.", notice="low")
ALL = [{"point": 1, "parts": [IS_PIN, LEVEL]}, {"point": 2, "parts": [IS_LONG, SHORTEST]}]


def interview(world, parts, second=None, answers=("1", "1"), points=(GATE, VALVE), first=(PIN, LONG), request=REQUEST, spec_also=None, **cfg):
    """Both rounds; (the rows of the specification, the specification, the run, the writer). Everything put in the second round takes its first choice."""
    w = Writer({"questions": list(first)}, second or {"questions": []}, parts=parts)
    rt, spec = world(w, points=list(points), request=request, **cfg)
    spec = {**spec, **(spec_also or {})}
    p, out = step(rt, spec)
    p, out = step(rt, spec, {"answers": {str(n): int(a) if a.isdigit() else a for n, a in enumerate(answers, 1)}})
    if p:
        p, out = step(rt, spec, {"answers": {str(x["n"]): 1 for x in p["questions"]}})
    return by_text(out), out["spec"], rt, w


def ledger(rt):
    return {x["part"]: x for x in json.loads((rt.run_dir / af.RECORD).read_text())["ledger"]}


def ours(rows):
    return {k: r["answer"] for k, r in rows.items() if r["status"] == "defaulted"}


# ---- planted losses ------------------------------------------------------------------------------------------------------------------------

def test_the_half_that_a_short_question_leaves_out_is_listed_as_ours(world):
    rows, spec, rt, _ = interview(world, ALL)
    assert ours(rows) == {LEVEL["part"]: "High while it flows.", SHORTEST["part"]: "1 s."} and not spec["open_questions"]
    assert rows[LEVEL["part"]]["replaces"] == [GATE["question"]]
    got = ledger(rt)
    assert (got[IS_PIN["part"]]["state"], got[IS_PIN["part"]]["words"]) == ("answered", "JB1") and got[LEVEL["part"]]["state"] == "own choice"


def test_clean_twin_a_point_the_answers_settle_whole_is_not_listed(world):
    short = {**VALVE, "question": "How long may the valve stay open?"}
    rows, spec, _, _ = interview(world, [{"point": 1, "parts": [IS_PIN, LEVEL]}, {"point": 2, "parts": [IS_LONG]}], points=(GATE, short))
    assert ours(rows) == {LEVEL["part"]: "High while it flows."} and not spec["open_questions"]


@pytest.mark.parametrize("false", [
    {"state": "answered", "question": 1, "words": "it is high while water flows"},                              # words that no answer holds
    {"state": "answered", "question": 1, "words": "JB1: The first pin."},                                       # words of the answer, on something else
    {"state": "answered", "question": 0, "words": "Switch sw3 is holiday"},                                     # words of the request, on something else
    {"state": "answered", "question": 0, "words": "water flows on a high level"},
    {"state": "answered", "question": 7, "words": "JB1"}, {"state": "answered", "question": None, "words": ""}, {"state": "answered", "question": True, "words": "JB1"}])
def test_a_false_answered_is_refused_and_the_decision_is_listed(world, false):
    rows, _, rt, w = interview(world, [{"point": 1, "parts": [IS_PIN, {**LEVEL, **false}]}, ALL[1]])
    assert ours(rows)[LEVEL["part"]] == "High while it flows." and ledger(rt)[LEVEL["part"]]["state"] == "own choice"
    assert len(w.split_calls) == 2 and "Faults:" in w.split_calls[1]                                             # it went back once
    assert ("Read from the answer to" in rows[LEVEL["part"]]["default_reason"]) == (false["words"] == "JB1: The first pin.")


@pytest.mark.parametrize("words", ["JB1", "JB1: The first pin."])
def test_clean_twin_a_true_answered_is_taken(world, words):
    rows, _, rt, w = interview(world, [{"point": 1, "parts": [{**IS_PIN, "words": words}, LEVEL]}, ALL[1]])
    assert IS_PIN["part"] not in rows and ledger(rt)[IS_PIN["part"]]["words"] == words and len(w.split_calls) == 1


def test_a_point_or_a_clause_that_the_reply_drops_is_put_back(world):
    rows, _, rt, _ = interview(world, [{"point": 1, "parts": [IS_PIN]}])
    assert "which level means water is flowing" in ours(rows) and ours(rows)[VALVE["question"]] == VALVE["default"]


@pytest.mark.parametrize("reply", [[], "x", [{"point": "1", "parts": 3}], [{"point": 1, "parts": [None, {"part": 4}]}]])
def test_without_a_usable_reply_every_point_stays_whole(world, reply):
    rows, spec, _, _ = interview(world, reply)
    assert ours(rows) == {GATE["question"]: GATE["default"], VALVE["question"]: VALVE["default"]} and not spec["open_questions"]


def test_a_question_that_is_written_and_not_put_is_listed(world):
    many = [PIN, LONG, *(q(f"Matter number {n} of the garden, one or two?", "garden", risk="medium") for n in range(1, 7)), q("Should the pump beep at night?", "every 6 hours", risk="low")]
    rows, _, _, _ = interview(world, ALL, first=many, answers=["1"] * 8)
    assert ours(rows)["Should the pump beep at night?"].startswith("By itself, once dry")
    assert "Matter number 6 of the garden, one or two?" in rows and rows["Matter number 6 of the garden, one or two?"]["status"] == "answered"


def test_what_our_short_question_on_registers_leaves_out_is_listed(world):
    where = {"question": "Which registers are there, at which offsets, and who may write them?", "default": "VALVE_S at 0x00, read and write.", "reason": "no addresses"}
    parts = [{"point": 1, "parts": [part("Which registers are there, at which offsets", "At which address each register sits", 1, "Don't care"), part("who may write them", "Who may write the registers", value="The PC.")]}]
    rows, spec, _, _ = interview(world, parts, points=[where], first=[], answers=["don't care"], request=REQUEST + "Software reads and writes the registers over the UART.\n",
                                 spec_also={"registers": {"map": [{"name": "VALVE_S", "offset": 0, "access": "RW"}]}})
    assert ours(rows) == {"Who may write the registers": "The PC."} and not spec["open_questions"]


def test_dont_care_closes_only_what_its_question_asks(world):
    says = {"question": 1, "state": "answered", "words": ""}
    rows, _, _, _ = interview(world, [{"point": 1, "parts": [IS_PIN, {**LEVEL, **says}]}, ALL[1]], answers=["don't care", "1"])
    assert LEVEL["part"] in ours(rows) and IS_PIN["part"] not in rows and rows[PIN["ask"]]["status"] == "answered"


def test_a_later_write_of_the_specification_does_not_lose_our_own_choices(world):
    _, spec, rt, _ = interview(world, ALL)
    lost = {**spec, "resolved_questions": []}
    back = {r["question"]: r for r in ak.put_back(rt, lost)["resolved_questions"]}
    assert back[LEVEL["part"]]["answer"] == "High while it flows." and back[LEVEL["part"]]["status"] == "defaulted" and back[PIN["ask"]]["status"] == "answered"
    assert LEVEL["part"] in (rt.design / "spec.yaml").read_text()
    again = {**lost, "open_questions": [{"question": LEVEL["part"], "default": "Low.", "reason": "r"}]}            # clean twin: open again, so not settled behind it
    assert LEVEL["part"] not in {r["question"] for r in ak.put_back(rt, again)["resolved_questions"]}
    whole = ak.put_back(rt, spec)
    assert len(whole["resolved_questions"]) == len(spec["resolved_questions"])                                    # nothing lost: nothing added


def test_at_a_strictness_that_takes_no_default_what_is_left_over_stays_open(world):
    rows, spec, rt, _ = interview(world, ALL, requirements="strict")
    assert {LEVEL["part"], SHORTEST["part"]} <= {o["question"] for o in spec["open_questions"]} and ledger(rt)[LEVEL["part"]]["state"] == "open"
    assert GATE["question"] not in {o["question"] for o in spec["open_questions"]}                               # the answered half is not open


def test_at_that_strictness_a_whole_point_and_a_question_not_put_stay_open_too(world):
    many = [PIN, LONG, *(q(f"Matter number {n} of the garden, one or two?", "garden", risk="medium") for n in range(1, 7)), q("Should the pump beep at night?", "every 6 hours", risk="low")]
    _, spec, rt, _ = interview(world, [{"point": 1, "parts": [{**IS_PIN, "state": "ours"}, LEVEL]}, ALL[1]], first=many, answers=["1"] * 8, requirements="strict")
    assert {GATE["question"], "Should the pump beep at night?", SHORTEST["part"]} <= {o["question"] for o in spec["open_questions"]}


def test_an_unreadable_reply_is_asked_for_once_more_and_a_question_list_is_not_needed(world):
    class Odd(Writer):
        def __call__(self, system, user):
            r = super().__call__(system, user)
            return r if "parts_system" not in system else "no" if len(self.split_calls) == 1 else json.dumps({"points": self.parts})
    w = Odd({"questions": [PIN, LONG]}, {"questions": []}, parts=ALL)
    rt, spec = world(w, points=[GATE, VALVE])
    step(rt, spec)
    _, out = step(rt, spec, {"answers": {"1": 1, "2": 1}})
    assert set(ours(by_text(out))) == {LEVEL["part"], SHORTEST["part"]} and len(w.split_calls) == 2


def test_what_a_mended_reply_drops_is_listed(world):
    beep, bad = q("Should the pump beep at night?", "every 6 hours"), q("Lamp? Or two lamps?", "garden", points=[1])
    w = Writer({"questions": [PIN, beep, bad]}, {"questions": [PIN]}, {"questions": []}, parts=ALL)
    rt, spec = world(w, points=[GATE])
    step(rt, spec)
    _, out = step(rt, spec, {"answers": {"1": 1}})
    assert beep["ask"] in ours(by_text(out))


# ---- the second round ------------------------------------------------------------------------------------------------------------------------

def test_what_is_left_goes_to_the_second_round_the_one_noticed_first_in_front(world):
    """The points of the second call are the decisions: 1 the pin, 2 the level, 3 the longest time, 4 the shortest time."""
    ask = lambda text, n: q(text, "garden", [{"text": "The first", "see": "A."}, {"text": "The second", "see": "B."}], points=[n])      # noqa: E731
    level, shortest = ask("Which level does the meter give while water flows?", 2), ask("What is the shortest time between two openings?", 4)
    second = {"questions": [shortest, level]}
    w = Writer({"questions": [PIN, LONG]}, second, parts=ALL)
    rt, spec = world(w, points=[GATE, VALVE])
    step(rt, spec)
    p, _ = step(rt, spec, {"answers": {"1": 1, "2": 1}})
    assert [x["ask"] for x in p["questions"]] == [level["ask"], shortest["ask"]]
    assert "Remaining, not taken up by any question: 2, 4\n" in w.calls[1][1] and f"4. {SHORTEST['part']}" in w.calls[1][1]
    _, out = step(rt, spec, {"answers": {"1": 2, "2": "accept default"}})
    rows = by_text(out)
    assert LEVEL["part"] not in rows and not out["spec"]["open_questions"]                                       # answered, so not listed as ours
    assert rows[level["ask"]]["status"] == "answered" and rows[level["ask"]]["replaces"] == [GATE["question"]]
    assert ledger(rt)[LEVEL["part"]]["state"] == "answered" and ledger(rt)[SHORTEST["part"]]["state"] != "answered"


def test_a_second_question_beside_the_decision_does_not_close_it(world):
    beside = q("Should the lamp blink during holiday?", "Switch sw3 is holiday", points=[2])
    rows, _, rt, _ = interview(world, ALL, {"questions": [beside]})
    assert LEVEL["part"] in ours(rows) and ledger(rt)[LEVEL["part"]]["state"] == "own choice"


def test_an_answer_in_other_words_is_carried_by_the_line(world):
    other = q("When wet, is the output of the sensor 0 V or 3.3 V?", "garden", [{"text": "0 V", "see": "Low when wet."}, {"text": "3.3 V", "see": "High when wet."}], points=[2])
    rows, _, _, _ = interview(world, ALL, {"questions": [other]})
    assert "0 V: Low when wet" in ours(rows)[LEVEL["part"]] and rows[other["ask"]]["status"] == "answered"


def test_every_new_decision_that_finds_no_place_in_the_second_round_is_listed(world):
    new = [q(t, "garden", [], opened_by=1) for t in ("What name should the pump log carry?", "Which colour should the lamp glow?", "How loud must the buzzer sound?", "Where should the float report go?")]
    new[3]["points"] = [1]                                                                                       # a decision that is answered already
    rows, _, _, _ = interview(world, ALL, {"questions": new})
    assert rows[new[3]["ask"]]["answer"] == af.NO_VALUE and rows[new[0]["ask"]]["status"] == "answered"


def test_an_answered_decision_is_not_settled_again(world):
    rows, _, _, _ = interview(world, ALL, {"questions": [], "settle": [{"point": 1, "value": "JB4."}, {"point": 2, "value": "Low while it flows."}]})
    assert ours(rows) == {LEVEL["part"]: "Low while it flows.", SHORTEST["part"]: "1 s."}


# ---- the list --------------------------------------------------------------------------------------------------------------------------------

def test_values_after_power_up_share_one_line_and_what_the_request_settles_shows_its_words(world):
    a = {"question": "What do the lamps show after reset?", "default": "Dark.", "reason": "not said", "risk": "low"}
    b = {"question": "What is the count after power-up?", "default": "Zero.", "reason": "not said", "risk": "medium"}
    c = {"question": "What does a leak alarm do to the valve?", "default": "It closes the valve.", "reason": "not said"}
    parts = [{"point": 1, "parts": [IS_PIN, LEVEL]}, {"point": 2, "parts": [part(a["question"][:-1], "What the lamps show after reset", value="All dark.")]},
             {"point": 3, "parts": [part(b["question"][:-1], "The count after power-up", value="0.")]},
             {"point": 4, "parts": [part(c["question"][:-1], "What a leak alarm does to everything", 0, "A leak alarm switches everything off", value="The valve closes.")]}]
    rows, spec, _, _ = interview(world, parts, points=[GATE, a, b, c], first=[PIN], answers=["1"])
    assert rows[af.AT_START]["answer"] == "What the lamps show after reset: All dark. The count after power-up: 0." and rows[af.AT_START]["replaces"] == [a["question"], b["question"]]
    assert "switches everything off" in rows[c["question"]]["default_reason"] and not spec["open_questions"]


def test_clauses_that_only_name_a_case_are_not_decisions():
    x = [part("what does the pump do", "What the pump does while the float is stuck")]
    assert af.left_out("If the float is stuck, for example by dirt, what does the pump do?", x) == []
    assert af.left_out("If the float is stuck, what does the pump do, and which lamp lights?", x) == ["which lamp lights"]
