"""Brief 487: ``--ask-form choices``: at most eight short questions with choices, a short second round, "Don't care", for every answerer. The question writer
and the simulated customer are stand-ins; the pause and the restart go through LangGraph with the run's own checkpoint file."""

from __future__ import annotations

import json
import re
import shutil
import uuid
from types import SimpleNamespace

import pytest
import yaml

pytest.importorskip("langgraph")

from agent.core.runner import RunResult
from agent.core.session import ROOT
from agent.graph import answers_kept as ak
from agent.graph import ask_form as af
from agent.graph import interview as IV
from agent.graph import run as gr
from flow import customer_ledger as CL

CLASSIFY = CL.classify_statement         # before the conftest makes every statement a context statement

T1 = ROOT / "designs" / "t1_dimmer_counter"
REQUEST = ("I need a garden watering controller for my Basys 3. When btnC is pressed the design must open `valve` once more. The valve opens for 30 seconds every 6 hours. "
           "A leak alarm switches everything off. Switch sw3 is holiday, which stops automatic watering.\n")
POINTS = [{"question": "Does btnC work in holiday? And what about run off?", "default": "No; btnC is ignored in both.", "reason": "not said"},
          {"question": "Is the alarm latched?", "default": "Yes, until reset.", "reason": "not said"},
          {"question": "Which FSM encoding?", "default": "One-hot.", "reason": "free"}]


def q(ask="After the alarm, how should the watering start again?", place="leak alarm switches everything off", choices=None, **kw):
    return {"ask": ask, "place": place, "why": "The request says what starts the alarm, not what ends it.",
            "choices": choices if choices is not None else [{"text": "By itself, once dry", "see": "Watering resumes as soon as it is dry."},
                                                            {"text": "Only when I reset it", "see": "Everything stays off until you switch it off and on."}],
            "likely": None, "ours": 1, "demanding": False, "risk": "high", "points": [], **kw}


LOCK = q("On holiday, should button btnC still open the valve?", "must open `valve` once more",
         [{"text": "No, block the button", "see": "Pressing btnC does nothing while sw3 is on."}, {"text": "Yes, it still works", "see": "Pressing btnC opens the valve."}], points=[1])
ALARM = q(points=[2])


def part(words, text, question=None, said="", **kw):
    """One decision in a point, as the model gives it: ours, or settled by a short question."""
    return {"from": words, "part": text, "state": "ours" if question is None else "answered", "question": question, "words": said, "value": "", "notice": "medium", **kw}


class Runner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "", "", 0.0)


class Writer:
    """The question writer: the replies in order; every call is kept. The call that splits the points into decisions (brief 501) is kept apart and answered from
    ``parts``; without them it says that each question settled the whole of the points it took up."""

    def __init__(self, *replies, parts=None):
        self.replies, self.calls, self.parts, self.split_calls, self.wrote = list(replies), [], parts, [], []

    def __call__(self, system, user):
        if system == "[graph/ask_form/parts_system]":
            self.split_calls.append(user)
            return json.dumps({"questions": [], "points": self.all_settled(user) if self.parts is None else self.parts})
        self.calls.append((system, user))
        r = self.replies.pop(0) if self.replies else {"questions": []}
        self.wrote += [x for x in r.get("questions") or [] if isinstance(x, dict) and x.get("ask") and isinstance(x.get("points", []), list)] if isinstance(r, dict) and isinstance(r.get("questions"), list) else []
        return r if isinstance(r, str) else json.dumps(r)

    def all_settled(self, user):
        put, points = user.split("customer's answers:\n")[1].split("\n\nPoints:\n")
        said = {m[1]: (int(m[0]), re.sub(r"^(?:choice \(\d+\)|none of these; in the customer's own words:) ", "", m[2])) for m in re.findall(r"(?m)^(\d+)\. (.*)\n(?:   \(.*\n)*   Answer: (.*)$", put)}
        out = []
        for n, text in re.findall(r"(?m)^(\d+)\. (.*?) \| proposed: ", points):
            for w in [*self.wrote, af.REGISTER_FORM]:
                if w["ask"] in said and (int(n) in (w.get("points") or []) or w is af.REGISTER_FORM and IV.is_register_question(text)):
                    k, words = said[w["ask"]]
                    out.append({"point": int(n), "parts": [{"from": text, "part": w["ask"], "state": "answered", "question": k, "words": words, "value": "As answered."}]})
        return out


@pytest.fixture()
def world(monkeypatch):
    """make(writer, points=..., request=..., **config) -> (rt, spec). The private prompts are stand-ins."""
    monkeypatch.setattr(af, "_p", lambda name: f"[{name}]")
    real = IV._prompts.load
    monkeypatch.setattr(IV._prompts, "load", lambda name, **k: {"graph/ask_form/customer": "[choices]"}.get(name, f"[{name}]") if name.startswith(("graph/ask_form/", "graph/interview/")) else real(name, **k))
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)

    def make(writer, points=POINTS, request=REQUEST, **cfg):
        c = gr.Config(**{"spec_md": T1 / "spec.md", "name": "t1_dimmer_counter", "interview": "on", "review": "off", "docs": "off", "ask_form": "choices", **cfg})
        rt = gr.new_runtime(c, lambda *a, **k: None, runner=Runner())
        (rt.design / "spec.md").write_text(request)
        rt.ask_llm = writer
        return rt, {**gr._spec(rt), "open_questions": [dict(p) for p in points], "resolved_questions": []}
    yield make
    shutil.rmtree(runs, ignore_errors=True)


def graph_of(rt, spec):
    """The interview alone as a one-node graph on the run's own checkpoint file: a new object is a new process."""
    from langgraph.graph import END, START, StateGraph
    from agent.graph.run import checkpointer_for

    def node(state):
        s, summary = gr._interview(rt, json.loads(json.dumps(spec)), {})
        return {"out": {"spec": s, "summary": summary}}
    g = StateGraph(dict)
    g.add_node("ask", node)
    g.add_edge(START, "ask")
    g.add_edge("ask", END)
    return g.compile(checkpointer=checkpointer_for(rt.run_dir)), {"configurable": {"thread_id": rt.run_id}}


def step(rt, spec, reply=None):
    """One process: start the run, or resume it with a reply. (the pause or None, the result or None)"""
    from langgraph.types import Command
    g, c = graph_of(rt, spec)
    g.invoke(Command(resume=reply) if reply is not None else {"x": 1}, c)
    snap = g.get_state(c)
    waiting = [i.value for t in snap.tasks for i in (t.interrupts or [])]
    return (waiting[0], None) if waiting else (None, snap.values["out"])


def by_text(out):
    return {r["question"]: r for r in out["spec"]["resolved_questions"]}


# ---- a person ------------------------------------------------------------------------------------------------------------------------------

def test_a_person_answers_a_round_in_one_pause_and_only_what_was_opened_is_asked_again(world):
    second = {"questions": [q("How long should an extra watering on holiday last?", "only for two seconds then", [{"text": "Two seconds", "see": "A short watering."}, {"text": "Eight seconds", "see": "As usual."}], opened_by=2),
                            q("Which colour should the lamp have?", "alarm", opened_by=9)],
              "settle": [{"point": 1, "value": "With run off btnC does nothing."}, {"point": 3, "value": "Binary."}, {"point": 77, "value": "x"}], "free": []}
    w = Writer({"questions": [ALARM, LOCK]}, second, parts=[
        {"point": 1, "parts": [part(POINTS[0]["question"], "Whether btnC works in holiday or run off")]}, {"point": 3, "parts": [part(POINTS[2]["question"], "The FSM encoding")]},
        {"point": 2, "parts": [part(POINTS[1]["question"], "Whether the alarm stays latched", 1, "Only when I reset it")]}])
    rt, spec = world(w)
    p, _ = step(rt, spec)
    assert (p["kind"], p["form"], p["round"], p["total"], len(p["questions"])) == ("question", "choices", 1, 2, 2)
    assert p["request"] == REQUEST and p["questions"][0]["place"] in REQUEST
    assert "none of these" not in json.dumps(p).lower()                          # the page adds it
    p2, _ = step(rt, spec, {"answers": {"1": 2, "2": "Yes, but only for two seconds then"}})
    assert p2["round"] == 2 and [x["ask"] for x in p2["questions"]] == ["How long should an extra watering on holiday last?"]       # the one no answer opened is not put
    _, out = step(rt, spec, {"answers": {"1": {"pick": 1}}})
    r = by_text(out)
    assert r[ALARM["ask"]]["answer"] == "Only when I reset it: Everything stays off until you switch it off and on." and r[ALARM["ask"]]["by"] == "human"
    assert r[LOCK["ask"]]["answer"] == "Yes, but only for two seconds then"         # his own words, unchanged
    assert r["How long should an extra watering on holiday last?"]["status"] == "answered"
    # what stays open is ours, and agrees with the answers: point 2 was answered, point 1 in part, point 3 got a better value
    assert POINTS[1]["question"] not in r
    assert (r[POINTS[0]["question"]]["answer"], r[POINTS[0]["question"]]["status"], r[POINTS[0]["question"]]["by"]) == ("With run off btnC does nothing.", "defaulted", "limit")
    assert r[POINTS[2]["question"]]["answer"] == "Binary." and r[POINTS[2]["question"]]["invented"]
    assert not out["spec"]["open_questions"] and "requirements_stop" not in out["summary"]
    assert len(w.calls) == 2                                                     # each process read the stored questions
    assert "Yes, but only for two seconds then" in w.calls[1][1] and "in the customer's own words" in w.calls[1][1]


def test_a_restart_in_the_middle_of_the_round_shows_the_same_questions_and_keeps_the_answers(world):
    w = Writer({"questions": [ALARM, LOCK]})
    rt, spec = world(w)
    first, _ = step(rt, spec)
    left, _ = step(rt, spec, {"answers": {"2": 1, "1": 7}})                       # one answered, one with a choice that is not there; the process ends
    assert [x["n"] for x in left["questions"]] == [1] and left["questions"][0]["note"] == "There is no choice 7." and left["total"] == 2
    assert {k: v for k, v in left["questions"][0].items() if k != "note"} == first["questions"][0] and len(w.calls) == 1
    _, out = step(rt, spec, {"answer": "2"})                                      # a single answer is for the first that is left
    r = by_text(out)
    assert r[LOCK["ask"]]["answer"].startswith("No, block the button") and r[ALARM["ask"]]["answer"].startswith("Only when I reset it")


def test_the_terminal_shows_every_question_and_how_to_answer(world):
    rt, spec = world(Writer({"questions": [{**ALARM, "likely": {"choice": 2, "reason": "water does damage"}}]}))
    p, _ = step(rt, spec)
    t = af.as_text(p)
    assert "1. After the alarm" in t and "2  Only when I reset it" in t and "[most likely: water does damage]" in t and "don't care" in t
    import shlex
    argv = shlex.split(p["how"].split(" (the number")[0])
    assert argv[3:5] == ["resume", rt.run_id] and json.loads(argv[-1])["answers"]["3"] == "don't care"


def test_nine_questions_eight_are_put_the_riskiest_and_the_demanding_first(world):
    nine = [q(f"Question number {n} for the customer of this design?", choices=None, risk="low" if n == 2 else "high" if n < 6 else "medium", demanding=n == 5) for n in range(1, 10)]
    rt, spec = world(Writer({"questions": nine}))
    p, _ = step(rt, spec)
    asks = [int(re.search(r"number (\d)", x["ask"]).group(1)) for x in p["questions"]]
    assert len(asks) == 8 and asks[0] == 5 and asks[-1] == 2                       # the writer gave nine: the ninth, which it called least important, is cut
    log = json.loads((rt.run_dir / af.RECORD).read_text())["first"]["log"]
    assert log["cut"] == 1


def test_our_own_questions_count_and_the_rest_take_todays_route(world):
    """Eight from the writer, a protocol request's six and an asynchronous reset's: the riskiest eight are put; nobody is asked twice; the rest are ours."""
    request = REQUEST + "It also decodes a market-data feed of binary messages. Use an asynchronous reset.\n"
    eight = [q(f"Question number {n} for the customer of this design?", risk="high" if n < 4 else "medium") for n in range(1, 9)]
    rt, spec = world(Writer({"questions": eight}, {"questions": []}), points=[], request=request)
    spec, topics = IV.ensure_protocol_questions(request, spec)
    spec, asked = IV.ensure_async_reset_question(request, spec)
    assert len(topics) == 6 and asked
    p, _ = step(rt, spec)
    asks = [x["ask"] for x in p["questions"]]
    assert len(asks) == 8 and sum(a.startswith("Question number") for a in asks) == 4 and af.ASYNC_FORM["ask"] in asks
    _, out = step(rt, spec, {"answers": {str(n): 1 for n in range(1, 9)}})
    r = by_text(out)
    ours = [r[x.text] for x in IV.PROTOCOL_QUESTIONS if x.text in r]
    assert ours and all(o["status"] == "defaulted" and o["by"] == "limit" for o in ours)
    assert "requirements_stop" not in out["summary"]                               # a question that was not put does not stop the run
    again, topics = IV.ensure_protocol_questions(request, out["spec"])
    assert topics == [] and IV.ensure_async_reset_question(request, again)[1] is False


def test_strictness_asked_for_by_the_user_still_stops(world):
    rt, spec = world(Writer({"questions": [ALARM]}), requirements="strict")
    step(rt, spec)
    _, out = step(rt, spec, {"answers": {"1": 1}})
    assert out["summary"]["requirements_stop"].startswith("requirements:")


def test_a_later_visit_asks_nothing_more(world):
    w = Writer({"questions": [ALARM]}, {"questions": []})
    rt, spec = world(w)
    step(rt, spec)
    _, out = step(rt, spec, {"answers": {"1": 1}})
    later = {**out["spec"], "open_questions": [{"question": "Is the alarm shown on a lamp?", "default": "Yes, LED 0.", "reason": "r"}]}
    s, summary = gr._interview(rt, later, {})                                     # no pause: a person is asked twice at the most
    assert {r["question"]: r["status"] for r in s["resolved_questions"]}["Is the alarm shown on a lamp?"] == "defaulted" and len(w.calls) == 2


def test_when_the_writer_gives_nothing_usable_todays_form_is_used(world):
    rt, spec = world(Writer("sorry", "still no"))
    p, _ = step(rt, spec)
    assert "form" not in p and p["question"] == POINTS[0]["question"] and p["default"] == POINTS[0]["default"]
    p, _ = step(rt, spec, {"answer": "Yes"})
    assert p["question"] == POINTS[1]["question"]


# ---- planted faults of the writer -------------------------------------------------------------------------------------------------------------

def test_two_most_likely_are_none(world):
    for bad in ({"likely": [{"choice": 1, "reason": "a"}, {"choice": 2, "reason": "b"}]},
                {"choices": [{"text": "One (most likely)", "see": "x"}, {"text": "Two", "see": "y", "likely": True, "reason": "z"}]}):
        x = af.read_question({**ALARM, **bad})
        assert x["likely"] is None and x["marks_dropped"] == 2 and "more than one choice is marked as likely; at most one" in af.faults(x, REQUEST)
        assert not any("likely" in c["text"] for c in x["choices"])
    assert af.read_question({**ALARM, "likely": {"choice": 1, "reason": ""}})["likely"] is None                      # a mark needs its reason
    assert af.read_question({**ALARM, "likely": {"choice": 3, "reason": "r"}})["likely"] is None
    assert af.read_question({**ALARM, "likely": {"choice": 2, "reason": "r"}})["likely"] == {"choice": 2, "reason": "r"}


def test_a_question_with_two_points_goes_back_once_and_is_then_left_out(world):
    two = q("How should the alarm end, and what should the lamp show?")
    w = Writer({"questions": [two, LOCK]}, {"questions": [ALARM, LOCK]})
    rt, spec = world(w)
    p, _ = step(rt, spec)
    assert [x["ask"] for x in p["questions"]] == [ALARM["ask"], LOCK["ask"]] and "asks two things" in w.calls[1][1]
    w = Writer({"questions": [two, LOCK]}, {"questions": [two, LOCK]})
    rt, spec = world(w)
    p, _ = step(rt, spec)
    assert [x["ask"] for x in p["questions"]] == [LOCK["ask"]] and len(w.calls) == 2


@pytest.mark.parametrize("ask, two", [("How should it end? What does the lamp show?", True), ("Should it stop; should it beep?", True), ("Tell me the time. When does it start?", True),
                                      ("How long is it on and when does it stop?", True), ("Should the lamp be red or should it be green?", False),
                                      ("When both buttons are pressed at once, which one wins?", False), ("Should 37.5 and 38.0 both be offered?", False)])
def test_what_counts_as_two_points(ask, two):
    assert any("two things" in f for f in af.hard_faults(af.read_question({**ALARM, "ask": ask}))) is two


def test_choices_are_as_many_as_there_are_and_the_pages_own_are_taken_out():
    x = af.read_question({**ALARM, "choices": [*ALARM["choices"], {"text": "None of these", "see": ""}, {"text": "Don't care", "see": ""}, {"text": "Other", "see": ""}]})
    assert [c["text"] for c in x["choices"]] == [c["text"] for c in ALARM["choices"]] and not af.hard_faults(x)
    assert not af.hard_faults(af.read_question({**ALARM, "choices": []}))                                              # answered in words
    assert af.hard_faults(af.read_question({**ALARM, "choices": ALARM["choices"][:1]}))
    assert af.hard_faults(af.read_question({**ALARM, "choices": [{"text": str(n), "see": "x"} for n in range(7)]}))


def test_a_place_that_is_not_in_the_request_is_not_shown(world):
    rt, spec = world(Writer({"questions": [{**ALARM, "place": "words nobody wrote"}]}, "no json"))
    p, _ = step(rt, spec)
    assert p["questions"][0]["place"] == ""


# ---- don't care -----------------------------------------------------------------------------------------------------------------------------------

def test_dont_care_is_an_answer_no_requirement_rests_on_it_and_it_is_not_asked_again(world, monkeypatch):
    monkeypatch.setattr(CL, "classify_statement", CLASSIFY)
    w = Writer({"questions": [LOCK, ALARM]}, {"questions": [q("Should the lamp blink in holiday?", "no preference", opened_by=1)], "settle": [],
                                             "free": [{"requirement": "REQ-91", "question": 1}, {"requirement": "REQ-90", "question": 1}, {"requirement": "REQ-92", "question": 2}]})
    rt, spec = world(w)
    CL.write_ledger(rt.design, REQUEST)
    turn = next(e["id"] for e in CL.load_ledger(rt.design)["entries"] if e["kind"] == "requirement")
    extra = [{"id": "REQ-90", "text": "btnC opens the valve for 30 s.", "proof": ["simulation"], "from": [turn]},                 # the request's own: stays
             {"id": "REQ-91", "text": "btnC is ignored while sw3 is 1.", "proof": ["simulation"]},                          # rests on our proposal alone
             {"id": "REQ-92", "text": "The alarm is latched.", "proof": ["simulation"]}]                                      # that question was answered
    spec["requirements"] = [{"id": "REQ-01", "text": "The LED blinks.", "proof": ["simulation"]}, *extra]
    step(rt, spec)
    _, out = step(rt, spec, {"answers": {"1": "don't care", "2": 2}})
    r = by_text(out)[LOCK["ask"]]
    assert (r["status"], r["by"], r["dont_care"], r["answer"]) == ("answered", "human", True, af.DONT_CARE_ANSWER) and "invented" not in r
    have = {x["id"] for x in out["spec"]["requirements"]}
    assert "REQ-91" not in have and {"REQ-90", "REQ-92"} <= have and [f["id"] for f in out["spec"]["free_choices"]] == ["REQ-91"]      # what a check would test is no requirement
    gr.validate(out["spec"])
    assert POINTS[0]["question"] not in by_text(out)                             # settled: any behaviour will do
    # the ledger owes nothing for it, and every writing role is told
    CL.write_ledger(rt.design, REQUEST, [{"id": "a1", "status": "answered", "by": "human", "answer": r["answer"]}])
    assert {e["kind"] for e in CL.load_ledger(rt.design)["entries"] if e["source"].startswith("answer")} == {"context"}
    for role in ("clarify", "model", "tests", "rtl"):
        assert af.note(rt, role).endswith(f"- {LOCK['ask']}\n")
    # the Clarifier writes the requirement again and asks again: neither takes effect
    later = {**out["spec"], "free_choices": [], "requirements": [*out["spec"]["requirements"], {**extra[1], "id": "REQ-99"}], "open_questions": [{"question": LOCK["ask"], "default": "d", "reason": "r"}]}
    kept = af.keep_free(rt, later)
    assert "REQ-99" not in {x["id"] for x in kept["requirements"]} and kept["free_choices"]
    s, _ = gr._interview(rt, kept, {})
    assert {x["question"]: x.get("dont_care") for x in s["resolved_questions"]}[LOCK["ask"]] is True


def test_dont_care_on_our_own_questions_leaves_the_safe_default():
    spec = {"resolved_questions": [{"question": f["ask"], "answer": af.DONT_CARE_ANSWER, "status": "answered", "by": "human"} for f in (af.MTBF_FORM, af.PULSE_FORM, af.TARGET_FORM, af.ASYNC_FORM)]}
    assert IV.apply_mtbf_answer(spec)["mtbf_requirement"]["source"] == "default" and IV.apply_pulse_spacing_answer(spec)["pulse_spacing"]["unknown"]
    assert IV.apply_target_answer(spec) == spec and IV.apply_async_reset_answer(spec) == spec


# ---- our own questions ------------------------------------------------------------------------------------------------------------------------------

def every_form():
    two = {"clocks": [{"name": "clk_a", "freq_hz": 1}, {"name": "clk_b", "freq_hz": 2}]}
    return [*af.PROTOCOL_FORMS.values(), *af.DMA_FORMS.values(), af.REGISTER_FORM, af.RESET_FORM, af.ASYNC_FORM, af.MTBF_FORM, af.PULSE_FORM, af.TARGET_FORM, af.STYLE_FORM,
            af._clock_form(two), af._clock_form({"clocks": [*two["clocks"], {"name": "clk_c", "freq_hz": 3}]})]


def test_our_own_questions_pass_the_check_every_question_passes():
    assert set(af.PROTOCOL_FORMS) == {x.topic for x in IV.PROTOCOL_QUESTIONS} and set(af.DMA_FORMS) == {x.topic for x in IV.DMA_QUESTIONS}
    for f in every_form():
        assert not af.hard_faults(f, af.MAX_WORDS), f["ask"]
        assert all(c["see"] and len(c["see"].split()) <= 20 for c in f["choices"]) and len(f["why"].split()) <= af.WHY_WORDS and 1 <= f["ours"] <= len(f["choices"]), f["ask"]


def test_our_short_questions_are_found_again_so_none_is_added_twice():
    seen = [*((x.seen, af.PROTOCOL_FORMS[x.topic]) for x in IV.PROTOCOL_QUESTIONS), *((x.seen, af.DMA_FORMS[x.topic]) for x in IV.DMA_QUESTIONS), (IV.RESET_MODEL_SEEN, af.RESET_FORM),
            (IV.ASYNC_RESET_SEEN, af.ASYNC_FORM), (IV.MTBF_SEEN, af.MTBF_FORM), (IV.PULSE_SEEN, af.PULSE_FORM), (IV.TARGET_SEEN, af.TARGET_FORM), (IV.RESET_STYLE_SEEN, af.STYLE_FORM),
            *((IV.CLOCK_RELATION_SEEN, f) for f in every_form()[-2:])]
    for rx, f in seen:
        assert re.search(rx, f["ask"]), f["ask"]
    assert IV.is_register_question(af.REGISTER_FORM["ask"])


@pytest.mark.parametrize("form, pick, words, apply, want", [
    (af.MTBF_FORM, 2, "", IV.apply_mtbf_answer, lambda s: (s["mtbf_requirement"]["years"], s["mtbf_requirement"]["scope"], s["mtbf_requirement"]["source"]) == (100.0, "system", "stated")),
    (af.PULSE_FORM, 2, "5 us", IV.apply_pulse_spacing_answer, lambda s: s["pulse_spacing"]["min_spacing_ns"] == 5000.0 and s["pulse_spacing"]["source"] == "stated"),
    (af.PULSE_FORM, 1, "", IV.apply_pulse_spacing_answer, lambda s: s["pulse_spacing"]["unknown"]),
    (af.TARGET_FORM, 1, "", IV.apply_target_answer, lambda s: s["rtl"]["target"] == "portable"),
    (af.TARGET_FORM, 2, "", IV.apply_target_answer, lambda s: s["rtl"]["target"] == "fpga"),
    (af.STYLE_FORM, 2, "", IV.apply_target_answer, lambda s: s["rtl"]["reset_style"] == "async_assert_sync_release"),
    (af.ASYNC_FORM, 1, "", IV.apply_async_reset_answer, lambda s: "reset" not in s),
    (af.ASYNC_FORM, 2, "yes please", IV.apply_async_reset_answer, lambda s: "reset" not in s),                              # not emphatic: the rule stands
    (af.ASYNC_FORM, 2, "CONFIRM ASYNC RESET: led_q, cnt - the lamp must go out without a clock", IV.apply_async_reset_answer,
     lambda s: s["reset"]["async_waivers"][0]["registers"] == ["led_q", "cnt"] and "CONFIRM ASYNC RESET: led_q" in s["reset"]["async_waivers"][0]["confirmation"])])
def test_a_choice_of_ours_does_what_the_long_answer_did(form, pick, words, apply, want):
    a, n, means = af.taken(form["choices"], pick, words)
    assert n == pick and a.startswith(form["choices"][pick - 1]["text"])
    assert want(apply({"resolved_questions": [{"question": form["ask"], "answer": a, "status": "answered", "by": "human", **({"means": means} if means else {})}]}))


def test_every_open_question_of_our_code_has_a_form():
    spec = {"summary": "", "clocks": [{"name": "a", "freq_hz": 1}, {"name": "b", "freq_hz": 2}]}
    request = "A trigger pulse crosses between clocks through an async fifo, DMA into DDR, a market-data feed, an ASIC block, an asynchronous reset, registers on a UART."
    for step_ in (lambda s: IV.ensure_protocol_questions(request, s)[0], lambda s: IV.ensure_dma_questions(request, s)[0], lambda s: IV.ensure_reset_model_question(s, "")[0],
                  lambda s: IV.ensure_clock_relation_question(s)[0], lambda s: IV.ensure_mtbf_question(request, s)[0], lambda s: IV.ensure_pulse_spacing_question(request, s)[0],
                  lambda s: IV.ensure_target_question(request, s)[0], lambda s: IV.ensure_async_reset_question(request, s)[0]):
        spec = step_(spec)
    assert len(spec["open_questions"]) >= 16
    assert all(af.code_form(o, spec) for o in spec["open_questions"]) and af.code_form(POINTS[0], spec) is None


# ---- the simulated customer, and nobody ----------------------------------------------------------------------------------------------------------------

def oracle_world(world, tmp_path, monkeypatch, replies, writer, **cfg):
    f = tmp_path / "hidden.yaml"
    f.write_text("behaviour:\n  - The alarm holds until the switch is turned off and on again.\n  - On holiday btnC opens the valve for two seconds only.\n")
    rt, spec = world(writer, interview="oracle", hidden_spec=f, **cfg)
    seen = []

    def llm(system, user):
        seen.append((system, json.loads(user)))
        return replies.pop(0)
    rt.oracle_llm = llm
    return rt, spec, seen


HOLDS, LOCKED = "The alarm holds until the switch is turned off and on again.", "On holiday btnC opens the valve for two seconds only."


def test_the_simulated_customer_picks_or_answers_from_its_file_with_a_quote(world, tmp_path, monkeypatch):
    marked = {**ALARM, "likely": {"choice": 1, "reason": "usual"}}
    rt, spec, seen = oracle_world(world, tmp_path, monkeypatch, [{"pick": 2, "answer": "", "quote": HOLDS}, {"pick": 0, "answer": "It opens, for two seconds only.", "quote": LOCKED}],
                                  Writer({"questions": [marked, LOCK]}, {"questions": []}))
    s, summary = gr._interview(rt, spec, {})
    r = {x["question"]: x for x in s["resolved_questions"]}
    assert r[ALARM["ask"]]["answer"].startswith("Only when I reset it: ") and r[LOCK["ask"]]["answer"] == "It opens, for two seconds only."
    row = {x["text"]: x for x in summary["questions"]}
    assert row[ALARM["ask"]]["evidence"] == HOLDS and row[ALARM["ask"]]["pick"] == 2 and row[ALARM["ask"]]["by"] == "oracle"
    system, asked = seen[0]
    assert "[choices]" in system and [c["pick"] for c in asked["choices"]] == [1, 2] and "usual" not in json.dumps(asked) and "proposed_default" not in asked      # no hint of ours


def test_a_pick_without_its_quote_is_refused_as_any_answer_is(world, tmp_path, monkeypatch):
    rt, spec, seen = oracle_world(world, tmp_path, monkeypatch,
                                  [{"pick": 1, "answer": "", "quote": "nowhere in the file at all"}, {"pick": 2, "answer": "", "quote": HOLDS},           # another pick the second time: neither
                                   {"pick": 2, "answer": "", "quote": "opens two seconds, I think"}, {"pick": 2, "answer": "", "quote": LOCKED}],          # the same pick, now quoted
                                  Writer({"questions": [ALARM, LOCK]}, {"questions": []}))
    s, summary = gr._interview(rt, spec, {})
    r = {x["question"]: x for x in s["resolved_questions"]}
    assert r[ALARM["ask"]]["status"] == "defaulted" and r[ALARM["ask"]]["quote_refused"] and summary["quote_refused"] == [ALARM["ask"]]
    assert r[LOCK["ask"]]["status"] == "answered" and r[LOCK["ask"]]["answer"].startswith("Yes, it still works")


def test_not_specified_takes_the_choice_the_engineer_would_build(world, tmp_path, monkeypatch):
    rt, spec, _ = oracle_world(world, tmp_path, monkeypatch, [{"pick": 0, "answer": "not specified", "quote": None}] * 2, w := Writer({"questions": [{**ALARM, "ours": 2}, LOCK]}))
    s, _ = gr._interview(rt, spec, {})
    r = {x["question"]: x for x in s["resolved_questions"]}[ALARM["ask"]]
    assert (r["status"], r["by"]) == ("defaulted", "oracle") and r["answer"].startswith("Only when I reset it") and r["invented"]
    assert len(w.calls) == 1                                                     # nothing was answered, so nothing was opened


def test_nobody_is_todays_route(world):
    w = Writer()
    rt, spec = world(w, interview="off")
    s, _ = gr._interview(rt, spec, {})
    assert w.calls == [] and {x["question"] for x in s["resolved_questions"]} >= {p["question"] for p in POINTS} and all(x["status"] == "defaulted" for x in s["resolved_questions"] if x["question"] in {p["question"] for p in POINTS})


# ---- off by default, and the prompts -------------------------------------------------------------------------------------------------------------------------

def test_with_the_switch_off_nothing_of_this_runs(world, monkeypatch):
    w = Writer()
    rt, spec = world(w, ask_form="proposed")
    assert gr.Config(spec_md=T1 / "spec.md", name="x").ask_form == "proposed"
    p, _ = step(rt, spec)
    assert set(p) == {"kind", "id", "question", "default", "reason", "risk", "requirements"} and w.calls == [] and not (rt.run_dir / af.RECORD).exists()
    (rt.run_dir / ak.RECORD).write_text(json.dumps({"answers": [{"question": "Q", "answer": "a", "status": "answered", "dont_care": True}]}))
    assert af.note(rt, "tests") == "" and af.keep_free(rt, spec) is spec
    row = IV.Interview(questions=[IV.Question(id="q1", text="Q", default="d", reason="r", answer="a", status="answered", by="human")])
    assert not set(row.summary()["questions"][0]) & set(IV.WHEN_SET) and not set(row.resolve_into({})["resolved_questions"][0]) & set(IV.WHEN_SET)


def test_the_run_is_refused_when_the_pinned_prompts_lack_the_forms(monkeypatch):
    def missing(name):
        raise RuntimeError(f"prompt {name!r} is not in the manifest")
    monkeypatch.setattr(af, "_p", missing)
    assert "private prompts" in af.refusals(SimpleNamespace(ask_form="choices", interview="on"))[0]
    assert af.refusals(SimpleNamespace(ask_form="choices", interview="off")) == [] == af.refusals(SimpleNamespace(ask_form="proposed", interview="on"))


def test_the_private_prompts_give_the_form_the_code_reads():
    if why := af.missing_prompts():
        pytest.skip(f"no knowledge checkout with the form's prompts: {why[:160]}")
    from agent.core.prompts import load
    first, second = load("graph/ask_form/first_system"), load("graph/ask_form/second_system")
    assert f"at most {af.FIRST}," in first and f"at most {af.SECOND}," in second and f"at most {af.MAX_WORDS} plain words" in first
    for key in ("ask", "place", "why", "choices", "likely", "ours", "demanding", "risk", "points"):
        assert f'"{key}"' in first
    for key in ("opened_by", "settle", "free"):
        assert f'"{key}"' in second
    assert '"pick"' in load("graph/ask_form/customer")


def test_the_command_line_has_the_switch_and_a_resumed_run_keeps_it():
    import argparse
    from agent import __main__ as M
    src = (ROOT / "agent" / "__main__.py").read_text()
    assert '"--ask-form", choices=["proposed", "choices"], default="proposed"' in src and 'ask_form=c.get("ask_form", "proposed")' in src
    assert argparse and M and yaml


# ---- found by the review -------------------------------------------------------------------------------------------------------------------------------------

def test_a_point_answered_under_the_short_question_is_closed_when_a_later_visit_lists_it_again(world):
    w = Writer({"questions": [LOCK]}, {"questions": [], "settle": []})
    rt, spec = world(w)
    step(rt, spec)
    _, out = step(rt, spec, {"answers": {"1": 2}})
    ak.keep(rt, out["summary"]["questions"])
    s, summary = gr._interview(rt, json.loads(json.dumps(spec)), {})               # the Clarifier wrote its specification anew, the same points in it; no pause
    r = {x["question"]: x for x in s["resolved_questions"]}
    assert r[LOCK["ask"]]["answer"].startswith("Yes, it still works") and POINTS[0]["question"] not in r and not s["open_questions"]
    assert len(w.calls) == 2 and "requirements_stop" not in summary


def test_a_bench_question_keeps_its_tag_and_is_not_one_of_the_eight(world):
    lab = {"question": "[lab:connect:scope_1:REQ-03] Is it connected?", "default": "not connected", "reason": "r"}
    w = Writer({"questions": [ALARM]})
    rt, spec = world(w, points=[*POINTS, lab])
    p, _ = step(rt, spec)
    assert len(p["questions"]) == 1 and "[lab:" not in w.calls[0][1]
    _, out = step(rt, spec, {"answers": {"1": 1}})
    assert by_text(out)[lab["question"]]["answer"] == "not connected"


def test_several_points_in_a_question_nobody_answered_each_keep_an_entry(world, tmp_path, monkeypatch):
    rt, spec, _ = oracle_world(world, tmp_path, monkeypatch, [{"pick": 0, "answer": "not specified", "quote": None}], Writer({"questions": [{**ALARM, "points": [1, 2]}]}, parts=[
        {"point": 1, "parts": [part(POINTS[0]["question"], "Whether btnC works in holiday or run off", 1)]},
        {"point": 2, "parts": [part(POINTS[1]["question"], "How the alarm is latched", 1)]}, {"point": 3, "parts": [part(POINTS[2]["question"], "The FSM encoding")]}]))
    s, _ = gr._interview(rt, spec, {})
    assert {POINTS[0]["question"], POINTS[1]["question"], ALARM["ask"]} <= {x["question"] for x in s["resolved_questions"]}      # its line does not speak of either


def test_an_empty_answer_is_no_answer_and_a_pick_in_quotes_is_a_pick(world, tmp_path, monkeypatch):
    rt, spec, _ = oracle_world(world, tmp_path, monkeypatch, [{"pick": 9, "answer": "", "quote": HOLDS}, {"pick": "1", "answer": "", "quote": LOCKED}], Writer({"questions": [ALARM, LOCK]}, {"questions": []}))
    s, _ = gr._interview(rt, spec, {})
    r = {x["question"]: x for x in s["resolved_questions"]}
    assert r[ALARM["ask"]]["status"] == "defaulted" and r[LOCK["ask"]]["answer"].startswith("No, block the button")


@pytest.mark.parametrize("odd", [{"risk": ["high"]}, {"choices": {"a": 1}}, {"likely": "2"}, {"points": "1"}, {"points": [[1]]}, {"ask": None}, {"place": 3}, {"ours": "1"}, {"choices": [None, 4]}])
def test_a_reply_of_an_odd_shape_never_ends_the_run(world, odd):
    w = Writer(*[{"questions": [{**ALARM, **odd}, LOCK, "text"]}] * 2, {"questions": [], "settle": 1, "free": {"a": 1}})
    rt, spec = world(w)
    p, _ = step(rt, spec)
    assert LOCK["ask"] in [x["ask"] for x in p["questions"]]
    _, out = step(rt, spec, {"answers": {str(x["n"]): "don't care" for x in p["questions"]}})
    assert out["spec"]["resolved_questions"]


def test_a_requirement_linked_to_the_customers_words_is_never_set_free():
    spec = {"requirements": [{"id": "A", "text": "a", "from": ["CUST-01"]}, {"id": "B", "text": "b"}, {"id": "C", "text": "c", "from": ["CUST-01"]}]}
    out, gone = af.set_free(spec, {"A": "q", "B": "q"})
    assert gone == ["B"] and [r["id"] for r in out["requirements"]] == ["A", "C"]
