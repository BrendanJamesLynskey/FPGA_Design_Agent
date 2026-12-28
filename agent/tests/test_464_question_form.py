"""Brief 464: the second form of an interview question (``--question-form on``, off by default). Made-up requests and stubs in place of the models."""

from __future__ import annotations

import hashlib
import json
import uuid
import xml.etree.ElementTree as ET

import pytest
import yaml

from agent.core import prompts as P
from agent.core.runner import RunResult
from agent.core.session import ROOT
from agent.graph import assurance, question_drawing as D, question_form as F
from agent.graph import run as gr
from agent.graph.interview import MTBF_SEEN, NOT_SPECIFIED, Interview, Question, is_register_question

REQ = "A door bell on the board. BTNC rings it for as long as the button is held. LED0 is lit while it rings.\n"
T1 = ROOT / "designs" / "t1_dimmer_counter"


def _point(**k):
    return {"ask": "The button is pressed again while the bell rings. What should happen?", "kind": "choices",
            "choices": [{"text": "Nothing changes", "see": "LED0 stays lit"}, {"text": "The bell starts again", "see": "LED0 goes dark for a moment"}],
            "suggested": 0, "reason": "the request ties the ring to the button", "states": [], "drawing": None, "part": 0, "harm": 2, "unsure": 2, "picture": "one lamp, lit", **k}


def _open(**k):
    return {"ask": "What should the bell be called?", "kind": "open", "why": "any name will do", "states": [], "part": 0, "harm": 1, "unsure": 2, "picture": "one lamp, lit", **k}


def _form(*pts, **k):
    return {"parts": ["what is asked"], "points": list(pts) or [_point()], **k}


def _say(ask="LED0 goes dark when BTNC is let go.", **k):
    return {"ask": ask, "kind": "statement", "part": 0, "harm": 2, "unsure": 2, "picture": "one lamp, lit", **k}


def _make(q, request, llm):
    return F.make_all([q], request, llm)[0]


def _made(*pts, default="Nothing changes", **k):
    return {**F.settle(_form(*pts, **k), REQ), "default": default}


def _q(text="What happens on a second press, and what is the name?", default="Nothing changes"):
    return Question(id="q1", text=text, default=default, reason="the request does not say")


@pytest.fixture
def prompt(tmp_path, monkeypatch):
    text = b"MADE-UP SYSTEM TEXT"
    f = tmp_path / "prompts" / f"{F.PROMPT}.txt"
    f.parent.mkdir(parents=True)
    f.write_bytes(text)
    (tmp_path / "prompts" / "MANIFEST.json").write_text(json.dumps({"prompts": {F.PROMPT: {"file": f"{F.PROMPT}.txt", "sha256": hashlib.sha256(text).hexdigest()}}}))
    monkeypatch.setenv(P.ENV_DIR, str(tmp_path / "prompts"))
    monkeypatch.setenv(P.ENV_UNPINNED, "1")
    return text.decode()


# ---- what code refuses ----
@pytest.mark.parametrize("bad, word", [
    (_point(ask="word " * 25 + "end?"), "at most 25"), (_point(ask="Is it on? Is it off?"), "one question"), (_point(ask="Say when it stops."), "one question"),
    (_point(choices=[{"text": "Yes", "see": "lit"}]), "2 to 4"), (_point(choices=[{"text": f"c{i}", "see": "lit"} for i in range(5)]), "2 to 4"),
    (_point(choices=[{"text": "Yes", "see": "lit"}, {"text": "No", "see": ""}]), "2 to 4"), (_point(choices=[{"text": "Yes", "see": "lit"}, {"text": "yes", "see": "dark"}]), "the same"),
    (_point(choices=[{"text": "Yes", "see": "w " * 31}, {"text": "No", "see": "dark"}]), "more than 30"),
    (_point(choices=[{"text": "Yes", "see": "lit"}, {"text": "None of these", "see": "?"}]), "added by code"),
    (_point(suggested=2), "suggested"), (_point(suggested=True), "suggested"), (_point(reason=""), "reason"), (_open(why=""), "why the choices"), (_open(choices=[{"text": "a", "see": "b"}]), "no choices"),
    (_point(kind="maybe"), "kind"), (_point(states=[{"source": "you said"}]), "states"),
])
def test_a_form_that_breaks_a_rule_is_refused_and_its_clean_twin_is_not(bad, word):
    assert any(word in p for p in F.check(_form(bad))), F.check(_form(bad))
    assert F.check(_form(_point(), _open())) == []


def test_nine_points_or_no_list_are_refused():
    assert F.check(_form(*[_say()] * 9)) and not F.check(_form(*[_say()] * 8)) and F.check({}) and F.check(None) and F.check({"points": ["x"]})


# ---- the statement: one small definite thing to confirm or deny ----
@pytest.mark.parametrize("bad, word", [
    ("Is LED0 lit?", "one sentence"), ("LED0 is lit. LED1 is dark.", "one sentence"), ("LED0 " + "is " * 21 + "lit.", "at most 22")])
def test_a_statement_is_one_short_sentence(bad, word):
    assert any(word in p for p in F.check(_form(_say(bad)))), F.check(_form(_say(bad)))
    assert F.check(_form(_say("After 0.5 s, LED[3:0] shows 4."))) == []


@pytest.mark.parametrize("t", ["The bell rings for a suitable time.", "The bell should ring.", "The bell rings; LED0 is lit.", "The bell rings unless BTNC is held.", "LED0 is lit (while it rings)."])
def test_a_statement_that_leaves_something_to_interpret_counts_as_demanding(t):
    assert "interpret" in F.settle(_form(_say(t)), REQ)["points"][0]["demanding"]
    assert F.settle(_form(_say("After 0.5 s, LED[3:0] shows 4.")), REQ)["points"][0]["demanding"] is None


def test_a_part_of_the_question_cannot_be_dropped_in_silence():
    two = {"parts": ["when it starts", "how loud it is"]}
    assert any("how loud it is" in p for p in F.check(_form(_say(), **two)))
    assert F.check(_form(_say(), _say("The bell reaches 70 dB.", part=1), **two)) == [] == F.check(_form(_say(), left_out="how loud it is", **two))
    assert F.check({"points": [_say()]}) and F.check(_form(_say(harm=4))) and F.check(_form(_say(unsure=None)))


@pytest.mark.parametrize("reply, want", [
    ("Yes", "LED0 goes dark when BTNC is let go."), ("yes.", "LED0 goes dark when BTNC is let go."), ("Yes, after 1 s", "LED0 goes dark when BTNC is let go. (after 1 s)"),
    ("Yes. LED0 goes dark when BTNC is let go.", "LED0 goes dark when BTNC is let go."),
    ("No, instead: it stays lit for 1 s", 'Not so: "LED0 goes dark when BTNC is let go." Instead: it stays lit for 1 s'), ("No", 'Not so: "LED0 goes dark when BTNC is let go." What is wanted instead was not said.'),
    ("Not sure: you decide", NOT_SPECIFIED), ("not sure", NOT_SPECIFIED), ("You decide.", NOT_SPECIFIED), (NOT_SPECIFIED, NOT_SPECIFIED),
    ("Nothing is said on this", 'On "LED0 goes dark when BTNC is let go.": Nothing is said on this')])
def test_a_reply_to_a_statement_is_recorded_in_full_words(reply, want):
    assert F.resolve(F.settle(_form(_say()), REQ)["points"][0], reply) == want


def test_a_statement_says_where_it_comes_from_and_how_to_answer():
    show = lambda **k: F.shown(F.settle(_form(_say(**k)), REQ)["points"][0]).splitlines()
    assert show() == ["LED0 goes dark when BTNC is let go. (our guess)", f"  {F.REPLIES}"]
    assert show(ask="LED0 is lit while it rings.", basis={"source": "you said", "quote": "LED0 is lit while it rings"})[:2] == [
        "LED0 is lit while it rings. (our reading of your words)", '  You wrote: "LED0 is lit while it rings"']
    assert "(our guess)" in show(basis={"source": "you said", "quote": "goes dark at once"})[0] and "not looked up" in show(basis={"source": "standard", "name": "EN 62080"})[0]


def test_you_decide_is_the_agents_assumption_and_never_the_customers_word():
    q = _q()
    q.form = _made(_say(), _say("The bell reaches 70 dB."))
    Interview().ask(q, _Who("No, instead: after 1 s", "Not sure: you decide"))
    assert q.answer.endswith("Not answered; still an assumption: The bell reaches 70 dB.") and q.unsettled == "The bell reaches 70 dB."
    q = _q()
    q.form = _made(_say())
    Interview().ask(q, _Who("Not sure: you decide"))
    assert q.status == "defaulted"


def test_at_most_ten_are_put_the_most_harmful_and_least_sure_first(prompt):
    qs = [_q("What happens first?"), _q("What happens next?")]
    forms = {"Q1": _form(*[_say(f"Press {i} rings once.", harm=1, unsure=1) for i in range(8)]), "Q2": _form(_say("The bell stops after 9 s.", harm=3, unsure=3), *[_say(f"Lamp {i} is red.") for i in range(6)])}
    got = [f for f, _ in F.make_all(qs, REQ, lambda s, u: json.dumps(forms))]
    pts = [p for f in got for p in f["points"]]
    assert sum(p["put"] for p in pts) == F.PAGE and got[1]["points"][0]["rank"] == 1 and all(p["put"] for p in got[1]["points"])
    seen = []
    a, left = F.ask_points(got[0], lambda p, t, d: seen.append(t) or "Yes")
    assert len(seen) == 3 and "Not answered; still an assumption: Press 7 rings once." in a and "Press 7" in left
    text, default, _r = assurance.profile_question({"summary": "a counter"})
    got = [f for f, _ in F.make_all([*qs, _q(text, default)], REQ, lambda s, u: json.dumps(forms))]
    assert sum(p["put"] for f in got[:2] for p in f["points"]) == F.PAGE - 1


def test_two_demanding_points_at_most_and_they_come_first(prompt):
    hard = [_say(f"Bell {i} rings once.", harm=1, unsure=1, picture=None, demanding="two clocks at once") for i in range(3)]
    f, _ = _make(_q(), REQ, lambda s, u: json.dumps({"Q1": _form(_say(harm=3, unsure=3), *hard)}))
    assert [(p["ask"][:6], p["put"]) for p in f["points"]] == [("Bell 0", True), ("Bell 1", True), ("LED0 g", True), ("Bell 2", False)]
    assert any("picture" in p for p in F.check(_form(_say(picture=" ")))) and F.check(_form(_say(picture=None, demanding="why"))) == []


def test_the_customers_own_words_stand_beside_the_statement_only_if_they_are_theirs():
    show = lambda w, **k: F.shown(F.settle(_form(_say(words=w, **k)), REQ)["points"][0])
    assert '\n  You wrote: "LED0 is lit while it rings."\n' in show("LED0 is lit while it rings.") and "You wrote" not in show("LED0 is dark at night") + show("LED0 is") + show(None)
    assert "You wrote" in F.shown(F.settle(_form(_point(words="for as long as the button is held")), REQ)["points"][0])


def test_the_most_important_question_is_put_first(monkeypatch, runs, prompt):
    who = _Who("Yes", "Yes")
    rt, _c = _run(monkeypatch, who, interview="oracle", question_form="on")
    rt.question_form_llm = lambda s, u: json.dumps({"Q1": _form(_say(harm=1)), "Q2": _form(_say("The bell stops after 9 s.", harm=3))})
    spec = {"name": "bell", "open_questions": [{"question": t, "default": "x", "reason": "y"} for t in ("What about the lamp?", "What about the bell?")]}
    _spec, summ = gr._interview(rt, spec, {})
    assert [q["id"] for q in summ["questions"]] == ["q2", "q1"] and who.seen[0][0].startswith("The bell stops")


def test_one_bad_form_costs_only_its_own_question(prompt):
    got = F.make_all([_q("First?"), _q("Second?")], REQ, lambda s, u: json.dumps({"Q1": _form(_say("Does it ring?")), "Q2": _form(_say())}))
    assert got[0][0] is None and got[0][1] and got[1][0]


def test_a_slip_in_the_json_of_one_form_leaves_the_others_readable(prompt):
    text = json.dumps({"Q1": _form(_say()), "Q2": _form(_say("The bell stops after 9 s."))}).replace("LED0 goes", 'LED0 "goes')
    got = F.make_all([_q("First?"), _q("Second?")], REQ, lambda s, u: text)
    assert got[0][0] is None and got[1][0]["points"][0]["ask"] == "The bell stops after 9 s."


def test_a_bracket_too_many_or_too_few_is_put_right_and_no_word_is_touched(prompt):
    good = json.dumps({"Q1": _form(_say("The bell plays ]} twice."), _say())})
    for text in (good.replace('"unsure": 2, "picture": "one lamp, lit"}', '"unsure": 2, "picture": "one lamp, lit"}}', 1), good.replace('lit"}]', 'lit"]')):
        assert text != good
        with pytest.raises(ValueError):
            json.loads(text)
        assert F._reply(text) == json.loads(good) and F._brackets(good) == good


# ---- where a stated fact comes from ----
def test_you_said_stands_only_on_words_of_the_request():
    st = [{"fact": "it rings while held", "source": "you said", "quote": "for as long as the button is held"},
          {"fact": "it rings twice", "source": "you said", "quote": "rings two times on each press"},
          {"fact": "short", "source": "you said", "quote": "LED0"}, {"fact": "no quote", "source": "you said"},
          {"fact": "clock stretching", "source": "standard", "name": "I2C-bus specification"}, {"fact": "nameless", "source": "standard"}, {"fact": "a hunch", "source": "somebody"}]
    got = F.sourced(_point(states=st), REQ)
    assert [g["source"] for g in got] == [F.YOU, F.GUESS, F.GUESS, F.GUESS, F.STANDARD, F.GUESS, F.GUESS]
    text = F.shown(F.settle(_form(_point(states=st)), REQ)["points"][0])
    assert 'you said: "for as long as the button is held"' in text and "not looked up" in text and text.count("you said") == 1


def test_a_number_or_name_nobody_gave_is_our_guess_and_one_from_the_request_is_not():
    p = _point(ask="Should LED0 blink every 250 ms while RING_COUNT rises after BTNC?")
    assert [(g["fact"], g["source"]) for g in F.sourced(p, REQ)] == [("250", F.GUESS), ("RING_COUNT", F.GUESS)]
    assert [g["fact"] for g in F.sourced(p | {"states": [{"fact": "it blinks every 250 ms", "source": "our guess"}]}, REQ)] == ["it blinks every 250 ms", "RING_COUNT"]


# ---- shown and answered ----
def test_the_last_line_is_always_none_of_these():
    assert F.shown(F.settle(_form(), REQ)["points"][0]).splitlines()[-1] == f"  C. {F.NONE}"
    assert F.NONE not in F.shown(F.settle(_form(_open()), REQ)["points"][0])


@pytest.mark.parametrize("reply, want", [
    ("B", "The bell starts again"), ("(b)", "The bell starts again"), ("B: The bell starts again.", "The bell starts again"), ("b.", "The bell starts again"),
    ("B - after a second", "The bell starts again (after a second)"), ("A press is ignored", "A press is ignored"), ("Beep once", "Beep once"),
    ("B, after a second", "The bell starts again (after a second)"), ("B (after a second)", "The bell starts again (after a second)"), ("A (short) press does nothing", "A (short) press does nothing"),
    ("A and B", "Nothing changes; also: The bell starts again"), ("B: LED0 goes dark for a moment", "The bell starts again"), ("C: beep once", "beep once"), ("C. None of these: beep once", "beep once"), ("D", "D"), (NOT_SPECIFIED, NOT_SPECIFIED), ("Nothing changes", "Nothing changes"),
])
def test_a_letter_counts_only_as_a_letter(reply, want):
    assert F.resolve(F.settle(_form(), REQ)["points"][0], reply) == want


def test_none_of_these_with_no_words_never_becomes_the_default():
    assert F.resolve(F.settle(_form(), REQ)["points"][0], "C: not specified").startswith("None of the choices")
    a = F.resolve(F.settle(_form(), REQ)["points"][0], "C")
    assert a.startswith("None of the choices") and "was not said" in a and a.lower() != NOT_SPECIFIED


def test_a_correction_after_the_letter_is_never_dropped():
    p = F.settle(_form(_point(choices=[{"text": "Ignore it", "see": "LED0 lit for 25 ms"}, {"text": "Ring again", "see": "dark"}])), REQ)["points"][0]
    assert F.resolve(p, "A: 5 ms") == "Ignore it (5 ms)" and F.resolve(p, "A: LED0 lit for 25 ms") == "Ignore it"


def test_you_said_does_not_cover_a_number_the_quote_does_not_hold():
    st = [{"fact": "it rings for 5 s then stops", "source": "you said", "quote": "for as long as the button is held"}]
    assert F.sourced(_point(states=st), REQ)[0]["source"] == F.GUESS
    assert [g["fact"] for g in F.sourced(_point(ask="Hold it for 250ms via tx_valid?"), REQ)] == ["250", "tx_valid"]
    assert F.sourced(_point(ask="Hold it for 250ms?"), "It is held for 250 ms.") == []


def test_a_number_in_the_reason_is_labelled_unless_it_is_the_choice_itself():
    two = [{"text": "8 bits", "see": "at most 255"}, {"text": "16 bits", "see": "at most 65535"}]
    assert F.sourced(_point(choices=two, reason="8 bits is one byte"), REQ) == []
    assert [g["fact"] for g in F.sourced(_point(choices=two, reason="the bell rings at most 90 times"), REQ)] == ["90"]


class _Who:
    name = "oracle"

    def __init__(self, *a):
        self.a, self.seen = list(a), []

    def answer(self, q):
        self.seen.append((q.text, q.default))
        return self.a.pop(0), None


def test_two_points_are_put_apart_and_one_left_open_is_an_assumption():
    q = _q()
    q.form = _made(_point(), _open())
    iv = Interview()
    who = _Who("B", NOT_SPECIFIED)
    iv.ask(q, who)
    assert [d for _t, d in who.seen] == ["Nothing changes", "as proposed for the whole question (Nothing changes)"] and who.seen[1][0].startswith("What should the bell be called?")
    assert (q.status, q.text) == ("answered", _q().text) and "The bell starts again" in q.answer and "still an assumption" in q.answer
    assert q.unsettled == "What should the bell be called?" and iv.summary()["questions"][0]["form"] == q.form


def test_a_suggestion_says_it_is_a_guess_or_where_it_comes_from():
    line = lambda **k: F.shown(F.settle(_form(_point(**k)), REQ)["points"][0]).splitlines()[1]
    assert "(our guess: " in line() and "suggested" not in line()
    assert 'because you said "for as long as the button is held"' in line(basis={"source": "you said", "quote": "for as long as the button is held"})
    assert "(our guess: " in line(basis={"source": "you said", "quote": "rings twice on every press"})
    assert "not looked up" in line(basis={"source": "standard", "name": "I2C-bus specification"})


@pytest.mark.parametrize("why, kept", [("the request does not say", False), ("You gave no value", False), ("not stated", False), ("The request gives no limit on the wait", False),
                                       ("The request does not say, and opposite presses naturally cancel", True), ("a stuck bus is then seen", True)])
def test_a_suggestion_with_no_reason_is_left_out(why, kept):
    q = _q(default="the Clarifier's default")
    q.form = _made(_point(reason=why), default=q.default)
    who = _Who("B")
    Interview().ask(q, who)
    assert (F.GUESS in who.seen[0][0], who.seen[0][1]) == ((True, "Nothing changes") if kept else (False, ""))


def test_nothing_suggested_and_nobody_answers_is_the_agents_assumption():
    q = _q()
    q.form = _made(_point(suggested=None, reason=None))
    assert F.check(_form(_point(suggested=None, reason=None))) == [] and F.standing(q.form) == "Nothing changes"
    assert F.ask_person(q, lambda *a, **k: "accept default") == (NOT_SPECIFIED, None)
    assert F.ask_person(q, lambda *a, **k: {"waive": True, "value": "ring twice", "why": "x"})[0] == {"waive": True, "value": "ring twice", "why": "x"}


def test_a_point_left_out_is_shown_and_recorded_as_an_assumption():
    q = _q()
    q.form = _made(left_out="the volume")
    who = _Who("B")
    Interview().ask(q, who)
    assert "Not asked here, the agent will assume it: the volume" in who.seen[0][0]
    assert q.answer == "The bell starts again\nNot asked, still an assumption: the volume" and q.unsettled == "the volume"


def test_the_part_a_customer_leaves_unsettled_is_kept():
    q = _q()
    q.form = _made()
    who = _Who("B")
    who.unsettled = "the delay"
    Interview().ask(q, who)
    assert q.unsettled == "the delay"


def test_no_answer_at_all_takes_the_default_as_before():
    q = _q()
    q.form = _made(_point(), _open())
    Interview().ask(q, _Who(NOT_SPECIFIED, NOT_SPECIFIED))
    assert (q.answer, q.status) == ("Nothing changes", "defaulted")


# ---- which questions are rewritten ----
def test_what_code_reads_back_is_put_as_written():
    from agent.graph import interview as I
    reg = "What is the register map (offset, width, reset value and access of every register)?"
    assert is_register_question(reg)
    for t in (reg, I.RESET_MODEL_QUESTION, I.ASYNC_RESET_QUESTION, I.TARGET_QUESTION, I.RESET_STYLE_QUESTION, I.PROTOCOL_QUESTIONS[0].text, I.DMA_QUESTIONS[0].text,
              "[lab:record] Which instruments?", "What value does TIMEOUT_CYCLES take?", "What MTBF is needed?"):
        assert not F.rewritable(t), t
        assert _make(_q(t), REQ, lambda s, u: pytest.fail("a call was made"))[0] is None
    assert F.rewritable(_q().text) and MTBF_SEEN


def test_the_two_standing_questions_have_a_fixed_form_that_their_readers_understand():
    text, default, _r = assurance.profile_question({"summary": "a counter"})
    f, _ = _make(_q(text, default), REQ, lambda s, u: pytest.fail("a call was made"))
    names = [F.ask_points(f, lambda p, t, d, c=c: c)[0] for c in "ABC"]
    assert names[0] == default and [assurance.profile_from_answer(n, "?") for n in names] == names
    sec, d, _r = assurance.security_question({"summary": "a counter"})
    f, _ = _make(_q(sec, d), REQ, lambda s, u: pytest.fail("a call was made"))
    assert [assurance.security_from_answer(F.ask_points(f, lambda p, t, _d, c=c: c)[0], d) for c in "AB"] == [False, True]
    # a refusal names no profile, so the reader keeps the proposal and does not pick the first name it finds
    text, default, _r = assurance.profile_question({"summary": "a counter"})
    f, _ = _make(_q(text, default), REQ, lambda s, u: pytest.fail("a call was made"))
    said = F.ask_points(f, lambda p, t, d: "D")[0]
    assert said.startswith("None of the choices") and assurance.profile_from_answer(said, default) == default


def test_the_model_is_given_the_prompt_and_only_the_request_and_the_question(prompt):
    seen = []
    form, why = _make(_q(), REQ, lambda s, u: seen.append((s, json.loads(u))) or json.dumps({"Q1": _form()}))
    assert form and not why and len(seen) == 1 and seen[0][0] == prompt and set(seen[0][1]) == {"request", "questions"} and set(seen[0][1]["questions"][0]) == {"id", "question", "default", "reason"}


@pytest.mark.parametrize("reply", ["I would keep the default.", "{not json}", json.dumps({"Q1": {"points": []}}), "{}", "[]"])
def test_a_bad_reply_leaves_the_question_as_written_without_a_second_call(prompt, reply):
    n = []
    form, why = _make(_q(), REQ, lambda s, u: n.append(1) or reply)
    assert form is None and why and len(n) == 1


def test_a_drawing_that_cannot_be_drawn_is_dropped_and_the_question_stays():
    assert F.settle(_form(_point(drawing={"type": "timing", "rows": [{"name": "a", "wave": "2"}]})), REQ)["points"][0]["drawing"] is None


# ---- the drawing ----
def test_timing_and_boxes_are_drawn_and_names_are_escaped():
    t = D.svg({"type": "timing", "rows": [{"name": "BTNC", "wave": "0011.00x"}, {"name": "A: <LED&0>", "wave": "00001111"}], "note": "a \"note\" <b>"})
    b = D.svg({"type": "boxes", "rows": [{"name": "first", "cells": ["ring", "stop"]}], "ordered": True})
    for s in (t, b):
        ET.fromstring(s)
    assert "<b>" not in t and "<LED" not in t and "stop" in b
    # a low step is drawn below a high one, and `.` keeps the level: one move, then steps right, up, right ...
    path = [e.get("d") for e in ET.fromstring(t).iter() if e.tag.endswith("path")][0]
    ys = [float(x.split("H")[0].split()[-1]) for x in path.replace("M", "V").split("V")[1:]]
    assert ys[0] == ys[1] > ys[2] == ys[3] == ys[4] < ys[5]


@pytest.mark.parametrize("d", [None, {"type": "svg"}, {"type": "timing", "rows": []}, {"type": "timing", "rows": [{"name": "a", "wave": ".1"}]},
                               {"type": "timing", "rows": [{"name": "a", "wave": "01"}, {"name": "b", "wave": "011"}]}, {"type": "boxes", "rows": [{"name": "a", "cells": ["x" * 15]}]},
                               {"type": "boxes", "rows": [{"name": "a", "cells": []}]}, {"type": "timing", "rows": [{"name": "a", "wave": "01"}], "note": 3}])
def test_a_bad_description_is_refused(d):
    assert D.problems(d)
    with pytest.raises(ValueError):
        D.svg(d)


# ---- in a run ----
class _Runner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "", "", 0.0)


@pytest.fixture
def runs(monkeypatch):
    import shutil
    r = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", r)
    yield r
    shutil.rmtree(r, ignore_errors=True)


SPEC = {"name": "bell", "open_questions": [{"question": _q().text, "default": "Nothing changes", "reason": "not said"}]}


def _run(monkeypatch, who, **cfg):
    rt = gr.new_runtime(gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", review="off", docs="off", **cfg), lambda *a, **k: None, runner=_Runner())
    monkeypatch.setattr(gr, "_spec_oracle", lambda rt: who)
    calls = []
    rt.question_form_llm = lambda s, u: calls.append(u) or json.dumps({"Q1": _form(_point(unsure=3), _open())})
    return rt, calls


def test_off_makes_no_call_and_leaves_no_trace(monkeypatch, runs):
    assert gr.Config(spec_md=T1 / "spec.md", name="x").question_form == "off"
    who = _Who("yes")
    rt, calls = _run(monkeypatch, who, interview="oracle")
    spec, summ = gr._interview(rt, dict(SPEC), {})
    assert not calls and who.seen == [(_q().text, "Nothing changes")] and not (rt.run_dir / F.RECORD).exists()
    assert "form" not in summ["questions"][0] and "question_form" not in (rt.run_dir / "config.json").read_text() and "form" not in json.dumps(spec)


def test_on_the_customer_sees_the_form_and_the_record_keeps_the_question(monkeypatch, runs, prompt):
    who = _Who("B", "Ding")
    rt, calls = _run(monkeypatch, who, interview="oracle", question_form="on")
    spec, summ = gr._interview(rt, dict(SPEC), {})
    assert len(calls) == 1 and "none of these" in who.seen[0][0]
    row = yaml.safe_load((rt.design / "spec.yaml").read_text())["resolved_questions"][0]
    assert row["question"] == _q().text and "The bell starts again" in row["answer"] and "Ding" in row["answer"] and summ["questions"][0]["form"]
    assert json.loads((rt.run_dir / "config.json").read_text())["question_form"] == "on"


def test_a_person_sees_the_same_form_when_the_interview_is_replayed(monkeypatch, runs, prompt):
    """The graph replays the node from its start after each answer: the form on file is shown again, not a new one."""
    import langgraph.types as lt
    rt, calls = _run(monkeypatch, None, interview="on", question_form="on")
    replies, shown = ["B", "Ding"], []

    class Pause(Exception):
        pass
    given: list = []

    def interrupt(v):
        shown.append(v)
        if len(turn) < len(given):
            turn.append(1)
            return given[len(turn) - 1]
        raise Pause
    monkeypatch.setattr(lt, "interrupt", interrupt)
    for _ in range(3):
        turn: list = []
        try:
            spec, _s = gr._interview(rt, dict(SPEC), {})
        except Pause:
            given.append(replies[len(given)])
    assert len(calls) == 1 and shown[0] == shown[1] == shown[3] and shown[0]["form"]["choices"] and "Ding" in spec["resolved_questions"][0]["answer"]


def test_a_question_with_nothing_put_is_the_agents_assumption_and_nobody_is_asked(monkeypatch, runs, prompt):
    import langgraph.types as lt
    monkeypatch.setattr(F, "PAGE", 0)
    monkeypatch.setattr(lt, "interrupt", lambda v: pytest.fail("somebody was asked"))
    for mode, who in (("on", None), ("oracle", _Who())):
        rt, _c = _run(monkeypatch, who, interview=mode, question_form="on")
        rt.question_form_llm = lambda s, u: json.dumps({"Q1": _form(_say())})
        _spec, summ = gr._interview(rt, dict(SPEC), {})
        q = summ["questions"][0]
        assert (q["answer"], q["status"], q["by"]) == ("LED0 goes dark when BTNC is let go.", "defaulted", "default")


@pytest.mark.parametrize("reply, pts, want", [("accept default", 1, "The bell starts again"), ({"waive": True, "why": "fine"}, 1, "The bell starts again"),
                                              ("not specified", 1, "The bell starts again"), ("accept default", 2, "again? The bell starts again")])
def test_the_default_a_person_accepts_is_the_one_shown(monkeypatch, runs, prompt, reply, pts, want):
    import langgraph.types as lt
    rt, _c = _run(monkeypatch, None, interview="on", question_form="on")
    ps = [_point(suggested=1, ask="Pressed again?" if pts == 1 else "And again?"), _open()][:pts]
    rt.question_form_llm = lambda s, u: json.dumps({"Q1": _form(*ps)})
    shown = []
    monkeypatch.setattr(lt, "interrupt", lambda v: shown.append(v) or reply)
    spec, summ = gr._interview(rt, dict(SPEC), {})
    assert shown[0]["default"] == "The bell starts again" and want in spec["resolved_questions"][0]["answer"] and summ["questions"][0]["status"] == "defaulted"


def test_a_failed_call_puts_the_question_as_written_and_a_missing_prompt_stops(monkeypatch, runs, prompt, tmp_path):
    who = _Who("yes")
    rt, _c = _run(monkeypatch, who, interview="oracle", question_form="on")

    def fail(s, u):
        raise TimeoutError("late")
    rt.question_form_llm = fail
    gr._interview(rt, dict(SPEC), {})
    assert who.seen[0][0] == _q().text and "TimeoutError" in (rt.run_dir / F.RECORD).read_text()
    monkeypatch.setenv(P.ENV_DIR, str(tmp_path / "nowhere"))
    (rt.run_dir / F.RECORD).unlink()
    (rt.run_dir / "answers_kept.json").unlink(missing_ok=True)
    with pytest.raises(P.PromptUnavailable):
        gr._interview(rt, dict(SPEC), {})
