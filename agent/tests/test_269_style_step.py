"""Brief 269: the advisory writing-style pass of stage 0 (agent/graph/readiness.py ``style_step``), with scripted replies. No model is called.

Findings are questions and never refusals; an EARS rewrite is offered and applied only on a yes; a doubtful word reaches the reviewer's model only when the prompt is at the
pinned knowledge commit (here a stand-in prompt is patched in; no real prompt text is in this repository)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent.core import prompts as P
from agent.graph import readiness as G
from flow import readiness as R

ROWS = [
    {"id": "R1", "text": "The core shall pulse DONE when a frame ends.", "proof": ["simulation"]},
    {"id": "R2", "text": "The core shall respond quickly to every frame.", "proof": ["simulation"]},
    {"id": "R3", "text": "When a frame ends, the core shall pulse DONE for exactly 1 clock cycle.", "proof": ["simulation"]},
    {"id": "R4", "text": "The core shall support a valid frame.", "proof": ["simulation"]},
]


def spec() -> dict:
    return {"name": "x", "requirements": json.loads(json.dumps(ROWS))}


class Answers:
    name = "tester"

    def __init__(self, fn):
        self.fn, self.asked = fn, []

    def answer(self, q):
        self.asked.append(q)
        return self.fn(q), None


def run(tmp_path: Path, answerer, llms=None, sp=None):
    rnd: dict = {}
    llms = llms or G.LLMs(review=lambda s, u: "{}", reader=lambda s, u: "{}")
    out, n = G.style_step(tmp_path, sp or spec(), llms, answerer, G.Budget(R.Limits()), rnd, 0)
    return out, rnd, n


def test_without_an_answerer_every_finding_is_recorded_and_nothing_changes(tmp_path):
    sp = spec()
    out, rnd, n = run(tmp_path, None, sp=sp)
    assert out["requirements"] == ROWS
    st = rnd["style"]
    codes = {q["code"] for q in st["questions"]}
    assert {"REQ-STYLE-01", "REQ-STYLE-EARS"} <= codes and st["unanswered"] == len(st["questions"]) and st["accepted"] == [] and n == len(st["questions"])
    assert all(q["blocking"] is False for q in st["questions"])


def test_a_yes_to_an_ears_offer_applies_the_offered_text_and_a_no_does_not(tmp_path):
    def yes(q):
        return "yes" if q.code == "REQ-STYLE-EARS" else "not specified"
    out, rnd, _ = run(tmp_path, Answers(yes))
    by = {r["id"]: r for r in out["requirements"]}
    assert by["R1"]["text"] == "When a frame ends, the core shall pulse DONE." and by["R1"]["style_rewrite"]["accepted_by"] == "tester"
    assert by["R2"]["text"] == ROWS[1]["text"] and rnd["style"]["accepted"] == ["R1"]

    def no(q):
        return "no" if q.code == "REQ-STYLE-EARS" else "not specified"
    out, rnd, _ = run(tmp_path, Answers(no))
    assert out["requirements"][0]["text"] == ROWS[0]["text"] and rnd["style"]["refused"] == ["R1"]


def test_a_free_text_answer_goes_to_the_amender_like_any_answer(tmp_path):
    calls = []

    def amender(system, user):
        calls.append(user)
        return json.dumps({"upsert": [{"id": "R2", "text": "The core shall raise DONE within 4 clock cycles of the frame end.", "proof": ["simulation"]}], "delete": []})
    answer = lambda q: "within 4 clock cycles" if q.ids == ["R2"] and q.code == "REQ-STYLE-01" else "not specified"      # noqa: E731
    out, rnd, _ = run(tmp_path, Answers(answer), G.LLMs(review=amender, reader=amender))
    assert len(calls) == 1 and "within 4 clock cycles" in calls[0]
    assert out["requirements"][1]["text"].startswith("The core shall raise DONE within 4") and rnd["style"]["amended"] == ["R2"]


def test_a_clean_set_asks_nothing(tmp_path):
    sp = {"name": "x", "requirements": [ROWS[2]]}
    out, rnd, n = run(tmp_path, Answers(lambda q: "x"), sp=sp)
    assert rnd["style"]["questions"] == [] and n == 0


def test_the_questions_are_capped(tmp_path):
    sp = {"name": "x", "requirements": [{"id": f"Q{i}", "text": "The core shall be fast and/or small, etc.", "proof": ["simulation"]} for i in range(10)]}
    _, rnd, _ = run(tmp_path, None, sp=sp)
    assert len(rnd["style"]["questions"]) == G.STYLE_MAX


# ---- the doubtful words ------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def prompt_here(monkeypatch):
    real = P.load
    monkeypatch.setattr(P, "load", lambda name, **kw: {"graph/readiness/style_judge_system": "stand-in system", "graph/readiness/style_judge_user": "stand-in {rows}"}.get(name) or real(name, **kw))


def test_the_judge_is_asked_only_about_doubtful_words_and_only_when_the_prompt_is_here(tmp_path, prompt_here):
    seen = []

    def judge(system, user):
        seen.append(user)
        return json.dumps({"judgements": [{"id": "R4", "word": "valid", "vague": True, "why": "no rule says what valid means", "question": "What makes a frame valid?"},
                                          {"id": "R4", "word": "support", "vague": False, "why": "", "question": ""},
                                          {"id": "R9", "word": "valid", "vague": True, "why": "an id nobody asked about", "question": "x"},
                                          {"id": "R4", "word": "handle", "vague": True, "why": "a word nobody asked about", "question": "x"}]})
    llms = G.LLMs(review=judge, reader=judge, style=judge)
    _, rnd, _ = run(tmp_path, None, llms)
    assert len(seen) == 1 and '"words"' in seen[0] and "R4" in seen[0] and "R2" not in seen[0]
    qs = [q for q in rnd["style"]["questions"] if q["source"] == "reviewer"]
    assert len(qs) == 1 and "What makes a frame valid?" in qs[0]["text"] and rnd["style"]["judge"] == "2 judgement(s)"


def test_without_the_prompt_the_judge_is_not_called_and_no_call_is_spent(tmp_path, monkeypatch):
    def refuse(name, **kw):
        raise P.PromptUnavailable("not at the pinned commit")
    monkeypatch.setattr(P, "load", refuse)
    called = []
    llm = lambda s, u: called.append(1) or "{}"      # noqa: E731
    rnd: dict = {}
    b = G.Budget(R.Limits())
    G.style_step(tmp_path, spec(), G.LLMs(review=llm, reader=llm, style=llm), None, b, rnd, 0)
    assert not called and b.calls == 0 and "pinned knowledge commit" in rnd["style"]["judge"]


def test_without_a_style_model_the_judge_is_left_out(tmp_path, prompt_here):
    _, rnd, _ = run(tmp_path, None, G.LLMs(review=lambda s, u: "{}", reader=lambda s, u: "{}"))
    assert "no model given" in rnd["style"]["judge"]


def test_an_unusable_judge_reply_is_recorded_not_guessed(tmp_path, prompt_here):
    llm = lambda s, u: "not json"      # noqa: E731
    _, rnd, _ = run(tmp_path, None, G.LLMs(review=llm, reader=llm, style=llm))
    assert "no usable reply" in rnd["style"]["judge"] and not [q for q in rnd["style"]["questions"] if q["source"] == "reviewer"]


# ---- through run_stage0: the stop file, the answers file, a declined offer ------------------------------------------------------------------
def _fixture_with_a_trailing_condition():
    from agent.tests.test_227_readiness_rounds import spec_of_fixture
    sp = spec_of_fixture()
    sp["requirements"].append({"id": "REQ-90", "text": "The core shall pulse valid when busy falls.", "modal": "shall", "kind": "timing", "proof": ["simulation"], "source": "the request"})
    return sp


def test_a_run_with_nobody_answering_lists_the_advisory_questions_and_changes_nothing(tmp_path):
    from agent.tests.test_227_readiness_rounds import REQUEST, Fake, fresh
    d, f = fresh(tmp_path), Fake()
    res = G.run_stage0(d, _fixture_with_a_trailing_condition(), REQUEST, level="standard", llms=f.llms())
    offer = [q for q in res.advisory if q.code == "REQ-STYLE-EARS"]
    assert len(offer) == 1 and offer[0].reason == "When busy falls, the core shall pulse valid." and offer[0].ids == ["REQ-90"]
    assert next(r for r in res.spec["requirements"] if r["id"] == "REQ-90")["text"] == "The core shall pulse valid when busy falls."
    G.write_records(d, res)
    open_doc = yaml_load(d / "build" / "requirements" / "readiness_open.yaml")
    assert [q["id"] for q in open_doc["advisory"]] == [q.id for q in res.advisory]
    assert any(q.get("reason") == "When busy falls, the core shall pulse valid." for q in open_doc["advisory"])
    needed = G.needed_markdown(res)
    assert "Advisory: how the requirements are written" in needed and offer[0].id in needed


def yaml_load(p):
    import yaml
    return yaml.safe_load(Path(p).read_text())


def test_an_answers_file_applies_a_yes_by_code_and_a_no_is_not_asked_again(tmp_path):
    from agent.tests.test_227_readiness_rounds import REQUEST, Fake, fresh
    d = fresh(tmp_path)
    res = G.run_stage0(d, _fixture_with_a_trailing_condition(), REQUEST, level="standard", llms=Fake().llms())
    G.write_records(d, res)
    offer = next(q for q in res.advisory if q.code == "REQ-STYLE-EARS")
    f2 = Fake()
    res2 = G.run_stage0(d, res.spec, REQUEST, level="standard", llms=f2.llms(), answers={offer.id: "yes"})
    row = next(r for r in res2.spec["requirements"] if r["id"] == "REQ-90")
    assert row["text"] == "When busy falls, the core shall pulse valid." and row["style_rewrite"]["accepted_by"] == "user" and not any(q.code == "REQ-STYLE-EARS" for q in res2.advisory)
    assert f2.n["amend"] == 0                                              # code applied it: no amender call

    (tmp_path / "x").mkdir()
    d3 = fresh(tmp_path / "x")
    res3 = G.run_stage0(d3, _fixture_with_a_trailing_condition(), REQUEST, level="standard", llms=Fake().llms())
    G.write_records(d3, res3)
    res4 = G.run_stage0(d3, res3.spec, REQUEST, level="standard", llms=Fake().llms(), answers={offer.id: "no"})
    assert next(r for r in res4.spec["requirements"] if r["id"] == "REQ-90")["text"] == "The core shall pulse valid when busy falls."
    assert [list(x) for x in res4.state["style_declined"]] == [["REQ-90", "REQ-STYLE-EARS"]]
    G.write_records(d3, res4)
    res5 = G.run_stage0(d3, res4.spec, REQUEST, level="standard", llms=Fake().llms(), answers={"nothing": "x"})
    assert not any(q.code == "REQ-STYLE-EARS" for q in res5.advisory)
