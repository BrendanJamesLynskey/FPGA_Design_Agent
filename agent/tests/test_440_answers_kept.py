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


def _rt(monkeypatch, off: bool, **more):
    runs = ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    cfg = gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", interview="oracle", review="off", docs="off", checks_off=("answers_kept",) if off else (), **more)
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
    rt, who, runs = _rt(monkeypatch, off=False, answers_note="on")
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


def _request_sent(rt, monkeypatch, role: str, stage: str) -> str:
    """The request ``run_role`` hands to the role, whole."""
    seen: list[str] = []
    monkeypatch.setattr(gr, "run_subagent", lambda rt_, role_, prompt, allowed, repair: seen.append(prompt) or {})
    rt.session.stage = stage
    gr.run_role(rt, role, "PROMPT")
    return seen[0]


def test_the_note_is_off_by_default_and_the_request_is_as_before(monkeypatch):
    """Brief 444: restoring the answers is on by default; adding them to four roles' requests is a setting of its own, off."""
    assert gr.Config(spec_md=T1 / "spec.md", name="x").answers_note == "off"
    rt, who, runs = _rt(monkeypatch, off=False)
    try:
        _two_visits(rt, who)
        assert ak.load(rt.run_dir)                                      # part A still records and puts back
        for role in ak.ROLES:
            assert ak.note(rt, role) == ""
        stage = gr.MACHINE[2].name
        default = _request_sent(rt, monkeypatch, "rtl", stage)
        rt.cfg.checks_off = ("answers_kept",)                           # nothing of brief 440 at all
        assert _request_sent(rt, monkeypatch, "rtl", stage) == default
        rt.cfg.checks_off, rt.cfg.answers_note = (), "on"
        with_note = _request_sent(rt, monkeypatch, "rtl", stage)
        assert with_note == default + ak.note(rt, "rtl") and ak.HEAD in with_note
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def test_the_setting_reaches_the_run_s_config_and_resume(monkeypatch):
    from agent.__main__ import config_from_json
    rt, _who, runs = _rt(monkeypatch, off=False, answers_note="on")
    try:
        c = json.loads((rt.run_dir / "config.json").read_text())
        assert c["answers_note"] == "on" and config_from_json(c).answers_note == "on"
        c.pop("answers_note")                                           # a run from before brief 444
        assert config_from_json(c).answers_note == "off"
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def test_the_answers_are_there_after_the_gate_s_own_writes(monkeypatch):
    """Brief 444: through ``_node_gate`` itself. The gate puts the answers back before its own questions and before the interview writes spec.yaml."""
    rt, who, runs = _rt(monkeypatch, off=False)
    try:
        monkeypatch.setattr(gr, "_rt", lambda state: rt)
        spec = yaml.safe_load((T1 / "spec.yaml").read_text())
        spec.pop("resolved_questions", None)
        spec["open_questions"] = _opened(ANSWERS)
        state = {"stage": 0, "visits": {"0": 1}, "design": str(rt.design)}
        for later in (spec, {**spec, "open_questions": _opened([LATER_Q])}):     # each time the Clarifier writes the file whole, without answers
            (rt.design / "spec.yaml").write_text(yaml.safe_dump(later, sort_keys=False))
            gr._node_gate(state)
        res = yaml.safe_load((rt.design / "spec.yaml").read_text())["resolved_questions"]
        assert {r["question"]: r["answer"] for r in res if r["question"] in ANSWERS} == ANSWERS
        assert len(res) == len({r["question"] for r in res})
        assert sorted(q for q in who.asked if q in ANSWERS) == sorted(ANSWERS)    # each asked once
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def test_the_later_writers_of_spec_yaml_keep_the_answers(tmp_path):
    """Brief 444: the two other writers of spec.yaml (the readiness rounds and a spec return) change requirement rows only."""
    from agent.graph import readiness as RD
    from agent.graph import specreturn as SR
    res = [{"question": q, "answer": a, "status": "answered", "by": "oracle"} for q, a in ANSWERS.items()]
    spec = {**yaml.safe_load((T1 / "spec.yaml").read_text()), "resolved_questions": res}
    am = {"upsert": [{"id": "REQ-99", "text": "RATE bits [31:16] read 0."}], "delete": []}
    after = RD.apply_amendment(spec, {"ids": {}}, am)[0]
    after = RD.apply_formalisation(after, {"rows": [{"id": "REQ-99", "kind": "behaviour"}]})[0]
    after = RD.mark_derived(after, REQUEST)
    RD.write_records(tmp_path, RD.Result(spec=after, frozen=True, stop=None, state={"rounds": []}))
    assert yaml.safe_load((tmp_path / "spec.yaml").read_text())["resolved_questions"] == res
    gap = SR.Gap(id="G1", stage=2, raised_by="rtl", kind="not_covered", ids=[], situation="bits [31:16] of RATE are written", why_blocks="no rule",
                 proposed="they are ignored", evidence="the request is silent")
    spec2, rec = SR.apply_answer(tmp_path, after, gap, "They are ignored.", lambda s, u: json.dumps(am | {"upsert": [{"id": "REQ-98", "text": "A write ignores bits [31:16] of RATE."}]}),
                                 by="user")
    assert not rec["problems"] and yaml.safe_load((tmp_path / "spec.yaml").read_text())["resolved_questions"] == res


def _map(rate_offset: int) -> dict:
    return {"map": [{"name": "ID", "offset": 0, "access": "RO", "reset": 0x47524159}, {"name": "RATE", "offset": rate_offset, "access": "RW", "reset": 250}]}


def test_a_later_write_that_drops_the_answers_and_moves_a_register_does_not_lose_the_visit(monkeypatch):
    """Review of 440, finding 1: through ``_node_gate``. The answered map is applied again after the answers are put back, before the map is checked."""
    rt, who, runs = _rt(monkeypatch, off=False)
    try:
        monkeypatch.setattr(gr, "_rt", lambda state: rt)
        (rt.design / "spec.md").write_text(REQUEST)
        spec = yaml.safe_load((T1 / "spec.yaml").read_text())
        spec.pop("resolved_questions", None)
        state = {"stage": 0, "visits": {"0": 1}, "design": str(rt.design)}
        (rt.design / "spec.yaml").write_text(yaml.safe_dump({**spec, "registers": _map(4), "open_questions": _opened(ANSWERS)}, sort_keys=False))
        gr._node_gate(state)
        (rt.design / "spec.yaml").write_text(yaml.safe_dump({**spec, "registers": _map(8), "open_questions": []}, sort_keys=False))
        out = gr._node_gate(state)
        assert not [e for e in out["evidence"]["spec_errors"] if "register" in e.lower() and not e.startswith("omission")], out["evidence"]["spec_errors"]
        doc = yaml.safe_load((rt.design / "spec.yaml").read_text())
        assert [(r["name"], r["offset"]) for r in doc["registers"]["map"]] == [("ID", 0), ("RATE", 4)]
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def test_a_default_nobody_answered_is_not_put_back():
    """Review of 440, finding 2: a default is the agent's own proposal; it behaves as before the mend."""
    rec = ak.merge([], [{"text": "Q1", "answer": "A1", "status": "answered"}, {"text": "Q2", "answer": "d", "status": "defaulted"},
                        {"text": "Q3", "answer": "w", "status": "waived"}])
    new, back = ak.restore({"open_questions": []}, rec)
    assert back == ["Q1", "Q3"] and [r["question"] for r in new["resolved_questions"]] == ["Q1", "Q3"]


@pytest.mark.parametrize("answered", [False, True])
def test_the_same_question_twice_in_one_interview_is_no_harness_fault(monkeypatch, answered):
    """Review of 440, finding 3: one entry per question and answer; two different answers to one text both stay."""
    rt, who, runs = _rt(monkeypatch, off=False)
    try:
        text = "Does the reset clear RATE?" if answered else "Which colour is the lamp?"
        spec = {**gr._spec(rt), "resolved_questions": [],
                "open_questions": [{"question": text, "default": d, "reason": "r"} for d in ("red", "green")]}
        _spec, summ = gr._interview(rt, spec, {})
        assert "requirements_stop" not in summ, summ["requirements_stop"]
        got = [r["answer"] for r in yaml.safe_load((rt.design / "spec.yaml").read_text())["resolved_questions"] if r["question"] == text]
        assert got == (["No. RATE resets to 250."] if answered else ["red", "green"])
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def test_once_leaves_entries_without_a_question_alone():
    class C:
        checks_off = ()
    res = [{"text": "a", "answer": 1}, {"text": "b", "answer": 2}, {"question": "Q", "answer": ["x"]}, {"question": "Q", "answer": ["x"]}]
    assert ak.once(C(), {"resolved_questions": res})["resolved_questions"] == res[:3]
