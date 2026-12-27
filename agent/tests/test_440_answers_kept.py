"""Brief 440 (fault P): the customer's answers survive a later write of spec.yaml, are not asked twice and reach every role.

The sequence is the one of the kept live checks (gray stepper r3 to r6): the interview writes the answers into spec.yaml; the Clarifier's next visit writes
the file whole without ``resolved_questions`` and with one new question; the gate runs the interview again. With the switch off the test shows the loss."""

from __future__ import annotations

import json
import shutil
import uuid

import pytest
import yaml

from agent.core.runner import RunResult
from agent.core.session import ROOT
from agent.graph import answers_kept as ak
from agent.graph import run as gr
from agent.graph.interview import Interview, Question, ensure_register_question, is_register_question

T1 = ROOT / "designs" / "t1_dimmer_counter"
REQUEST = "A counter with a rate register, read and written over the test shell (UART). Which register does what is up to you.\n"
REG_Q = "Which address does each register have, and which can be written?"            # the Clarifier's own wording of the register-map question
ANSWERS = {REG_Q: "ID: offset 0x00, RO, reset 0x47524159: [31:0] the design ID\nRATE: offset 0x04, RW, reset 250: [15:0] rate",
           "Does the reset clear RATE?": "No. RATE resets to 250.",
           "Does the step counter wrap or saturate?": "It wraps at 16 bits; bits [31:16] read 0.",
           "Does a shell write count as a step?": "No. Only button presses and automatic steps count."}
LATER_Q = "What happens when a shell write sets bits [31:16] of RATE?"


class _Runner:
    def run(self, kind, argv, cwd, env=None, timeout=600):
        return RunResult(0, "", "", 0.0)


class _Customer:
    name = "oracle"

    def __init__(self):
        self.asked: list[str] = []

    def answer(self, q):
        self.asked.append(q.text)
        return ANSWERS.get(q.text, "not specified"), None


def _rt(monkeypatch, off: bool):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="oracle", review="off", docs="off", checks_off=("answers_kept",) if off else ())
    rt = gr.new_runtime(cfg, lambda *a, **k: None, runner=_Runner())
    who = _Customer()
    monkeypatch.setattr(gr, "_spec_oracle", lambda rt: who)
    return rt, who, runs


def _opened(texts):
    return [{"question": t, "default": "as the Clarifier proposed", "reason": "the request does not say"} for t in texts]


def _two_visits(rt, who):
    """Interview, then the Clarifier's write that drops the answers, then the gate's steps up to and including the second interview."""
    spec = {**gr._spec(rt), "open_questions": _opened(ANSWERS), "resolved_questions": []}
    gr._interview(rt, spec, {})
    first = len(who.asked)
    doc = yaml.safe_load((rt.design / "spec.yaml").read_text())
    assert {r["question"]: r["answer"] for r in doc["resolved_questions"] if r["question"] in ANSWERS} == ANSWERS
    doc.pop("resolved_questions")                                      # the Clarifier's later write: the file whole, without the answers
    doc["open_questions"] = _opened([LATER_Q])
    (rt.design / "spec.yaml").write_text(yaml.safe_dump(doc, sort_keys=False))
    spec = ak.put_back(rt, gr._spec(rt))                               # the clarify gate, as in run.py
    spec, added = ensure_register_question(REQUEST, spec)
    gr._interview(rt, spec, {})
    return yaml.safe_load((rt.design / "spec.yaml").read_text()), added, who.asked[first:]


def test_the_loss_with_the_switch_off(monkeypatch):
    rt, who, runs = _rt(monkeypatch, off=True)
    try:
        doc, added, asked_again = _two_visits(rt, who)
        have = {r["question"] for r in doc["resolved_questions"]}
        assert not have & set(ANSWERS)                                 # fault P: none of the customer's four answers is left
        assert added and any(is_register_question(t) for t in asked_again)     # the register map is asked again, in the words of the harness
        assert not (rt.run_dir / ak.RECORD).exists() and ak.note(rt, "tests") == ""       # off: nothing written, nothing added
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def test_the_answers_are_put_back_and_not_asked_again(monkeypatch):
    rt, who, runs = _rt(monkeypatch, off=False)
    try:
        doc, added, asked_again = _two_visits(rt, who)
        res = doc["resolved_questions"]
        assert {r["question"]: r["answer"] for r in res if r["question"] in ANSWERS} == ANSWERS       # every answer, word for word
        assert len([r["question"] for r in res]) == len({r["question"] for r in res})                 # once each
        assert not added and not set(asked_again) & set(ANSWERS) and LATER_Q in asked_again          # only the new question went to the customer
        ev = [json.loads(x) for x in (rt.run_dir / gr.ROUTING_EVENTS).read_text().splitlines()]
        assert [e["count"] for e in ev if e["event"] == "answers_put_back"] == [4]
        for role in ak.ROLES:
            n = ak.note(rt, role)
            assert (rt.design / "spec.md").read_text().rstrip("\n") in n and all(q in n and a in n for q, a in ANSWERS.items())
        assert ak.note(rt, "firmware") == ""
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def test_a_changed_answer_is_put_back_and_an_unchanged_spec_is_left_alone():
    rec = ak.merge([], [{"text": "Q1", "answer": "A1", "status": "answered", "by": "oracle", "reason": "r", "risk": "low"},
                        {"text": "Q2", "answer": "d", "status": "defaulted", "by": "oracle", "reason": "r", "risk": "low"},
                        {"text": "Q3", "answer": None, "status": "unresolved"}])
    assert [r["question"] for r in rec] == ["Q1", "Q2"]
    spec = {"resolved_questions": [{"question": "Q1", "answer": "something else", "status": "answered"}, {"question": "Q1", "answer": "A1", "status": "answered"}],
            "open_questions": [{"question": "Q2"}]}
    new, back = ak.restore(spec, rec)
    assert back == ["Q1"] and [(r["question"], r["answer"]) for r in new["resolved_questions"]] == [("Q1", "A1")]     # changed and repeated: once, as recorded
    again, back = ak.restore(new, rec)
    assert again is new and back == []                                  # nothing to do: the same object, no write
    assert ak.merge(rec, [{"text": "Q1", "answer": "d", "status": "defaulted"}])[0]["answer"] == "A1"      # a default never replaces an answer
    assert ak.merge(rec, [{"text": "Q2", "answer": "A2", "status": "answered"}])[1]["answer"] == "A2"      # an answer replaces a default


def test_the_interview_takes_a_kept_answer_without_asking():
    who = _Customer()
    iv = Interview(kept={"Q1": {"answer": "A1", "status": "answered", "by": "oracle"}})
    q = iv.ask(Question(id="q1", text="Q1", default="d", reason="r"), who)
    assert (q.answer, q.status, q.by) == ("A1", "answered", "oracle") and who.asked == []
    assert ak.text("the request", [{"question": "Q2", "answer": "d", "status": "defaulted"}]) == ""       # a default is not the customer's answer
