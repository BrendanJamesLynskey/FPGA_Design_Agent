"""Brief 532: a finished run says first how many choices nobody confirmed, with one count in the result page, the handover, the command line and the run summary.
No model, no Vivado."""
from __future__ import annotations

import json
import shutil
import uuid

import pytest
import yaml

from agent import __main__ as M
from agent.graph import document as D
from agent.graph import requirement_record as RQ
from flow import handover as H
from navigator import result as RS


def q(text, status="defaulted", by="default", risk="medium", **more):
    return {"text": text, "answer": f"value of {text}", "default": f"value of {text}", "reason": "r", "status": status, "by": by, "risk": risk, **more}


WAIVED = q("Waived?", "waived", "oracle", "high", waiver={"who": "Alex", "why": "accepted"})
ROWS = [q("Reset?", risk="low"), q("Debounce?", risk="high"), q("Form's own?", by="limit"),
        q("Part?", "answered", "oracle", "high", unsettled="the other half", answer="10 ms. Not settled by the specification: the other half."),
        q("Answered?", "answered", "human"), q("Either?", "answered", "human", dont_care=True), WAIVED]
UNCONFIRMED = ["Debounce?", "Part?", "Form's own?", "Reset?"]            # high risk first


def test_which_points_count():
    u = RQ.unconfirmed(ROWS)
    assert (u["known"], u["count"], u["high_risk"], u["asked"]) == (True, 4, 2, 7)
    assert [p["question"] for p in u["points"]] == UNCONFIRMED
    part = u["points"][1]
    assert part["used"] == "value of Part?" and part["how"] == "answered in part; not settled: the other half"      # the default stands for the rest
    assert RQ.unconfirmed([q("W?", "waived")])["count"] == 1                     # a waiver with no name accepts nothing
    assert RQ.unconfirmed([q("U?", "unresolved")])["count"] == 0                 # no value was taken


def test_all_answered_claims_no_completeness():
    u = RQ.unconfirmed([q("A?", "answered", "oracle"), WAIVED])
    assert u["count"] == 0 and RQ.first_line(u) == "Every point that was asked was answered or accepted."
    assert RQ.first_line(RQ.unconfirmed([])) == ""                               # nothing asked: nothing said
    assert "you" not in RQ.first_line(u).split()


@pytest.mark.parametrize("rows, spec", [(None, None), ("broken", None), (None, "broken"), (["broken"], None), ([{"text": "no status"}], None),
                                        ([{"status": "defaulted"}], [])])
def test_no_record_or_a_broken_one_is_not_known_never_0(rows, spec):
    u = RQ.unconfirmed(rows, spec)
    assert u["known"] is False and u["count"] is None and RQ.first_line(u) == RQ.NOT_KNOWN and "0" not in RQ.first_line(u)
    assert RQ.of_run({"questions": {}})["known"] is False and RQ.of_run({"questions": "x"})["known"] is False and RQ.of_run(None)["known"] is False


def test_the_same_point_in_two_records_counts_once(tmp_path):
    spec = [{"question": "Debounce?", "answer": "10 ms", "status": "defaulted", "by": "default"},
            {"question": "Older?", "answer": "1", "status": "defaulted", "by": "default"}]
    u = RQ.unconfirmed([q("Debounce?"), q("Debounce?")], spec, resumed=True)
    assert u["count"] == 2 and sorted(p["question"] for p in u["points"]) == ["Debounce?", "Older?"]
    assert RQ.unconfirmed([q("Debounce?")], spec)["count"] == 1                  # not resumed: spec.yaml may reword a point, so it is not added
    assert RQ.unconfirmed([], spec)["count"] == 2                                # the interview holds none: spec.yaml is the record
    assert RQ.unconfirmed([q("Debounce?")], [{**spec[0], "status": "answered"}], resumed=True)["count"] == 0      # a default never replaces an answer
    (tmp_path / "spec.yaml").write_text(yaml.safe_dump({"resolved_questions": spec}))
    assert RQ.of_run({"questions": {}}, tmp_path)["count"] == 2
    (tmp_path / "spec.yaml").write_text("resolved_questions: [")
    assert RQ.of_run({"questions": {}}, tmp_path)["known"] is False


# ---- one number in four places ------------------------------------------------------------------------------------------------------------
@pytest.fixture
def ended(monkeypatch):
    """A run that ended at stage 2, made by the real ``summary``: its run folder, its summary and its design."""
    from agent.graph import run as gr
    from agent.tests.request_golden import T1, _Ok
    runs = H.ROOT / "runs" / f"_pytest_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(gr, "RUNS", runs)
    try:
        rt = gr.new_runtime(gr.Config(spec_md=T1 / "spec.md", name="t1_dimmer_counter", docs="off"), lambda *a, **k: None, runner=_Ok())
        shutil.copytree(H.ROOT / "designs" / "t1_dimmer_counter", rt.design, dirs_exist_ok=True)
        for n in ("handover.yaml", "README.md", "AGENT.md"):
            (rt.design / n).unlink(missing_ok=True)
        spec = yaml.safe_load((rt.design / "spec.yaml").read_text())
        spec["resolved_questions"] = [{**r, "question": r["text"]} for r in ROWS]
        (rt.design / "spec.yaml").write_text(yaml.safe_dump(spec))
        s = gr.summary(rt, {"run_id": rt.run_id, "stop": "done", "interview": {"questions": ROWS}, "history": []})
        (rt.run_dir / "summary.json").write_text(json.dumps(s))
        (rt.run_dir / "config.json").write_text(json.dumps({"name": "t1_dimmer_counter"}))
        yield rt, s
    finally:
        shutil.rmtree(runs, ignore_errors=True)


def _headline_says(rt, u):
    v = RS.view(rt.run_dir.parent, rt.run_id)
    assert v["headline"].startswith(f"Built on {u['count']} choices that nobody confirmed ({u['high_risk']} of them high risk): see the list. "), v["headline"]
    assert [p["question"] for p in v["unconfirmed"]["points"]] == [p["question"] for p in u["points"]]
    return v


def test_the_number_is_the_same_in_all_four_places(ended, capsys):
    rt, s = ended
    u = s["unconfirmed"]                                                          # 1: the run summary
    assert u["count"] == 4 and u["high_risk"] == 2
    v = _headline_says(rt, u)                                                     # 2: the result page
    assert v["unconfirmed"]["note"] == RQ.ONLY_ASKED
    capsys.readouterr()
    M.say_unconfirmed(s, rt.run_dir)                                              # 3: the command line
    out = capsys.readouterr()
    assert out.out == "" and out.err.startswith("Built on 4 choices that nobody confirmed (2 of them high risk)")
    assert [x.split("] ", 1)[1].split(" -> ")[0] for x in out.err.splitlines() if x.startswith("  [")] == UNCONFIRMED
    D.partial_handover(rt.design, rt.run_dir, run_id=rt.run_id, board="nexys_a7_100t", gates_last={"clarify": True}, stop="done")     # 4: the handover
    h = H.load(rt.design)
    assert h["unconfirmed"]["count"] == 4 and [a["question"] for a in h["assumptions"]] == UNCONFIRMED
    assert [a["question"] for a in h["accepted_defaults"]] == ["Waived?"]
    readme, agent = (rt.design / "README.md").read_text(), (rt.design / "AGENT.md").read_text()
    line = h["unconfirmed"]["line"]
    assert line == RQ.first_line(u) and f"**{line}**" in readme and readme.index(line) < readme.index(h["summary"][:40])
    assert f"## summary\n{line}\n" in agent and "## Defaults a named person accepted" in readme
    table = readme.split("## Assumptions you did not confirm")[1].split("\n## ")[0]
    assert [x.split(" | ")[1] for x in table.splitlines() if x.startswith(("| high", "| medium", "| low"))] == UNCONFIRMED
    assert H.problems(rt.design, h)[0] == []


def test_the_headline_follows_the_summary_field_and_a_cut_link_fails(ended, monkeypatch):
    rt, s = ended
    u = s["unconfirmed"]
    (rt.run_dir / "summary.json").write_text(json.dumps({**s, "unconfirmed": {**u, "count": 9}}))
    assert RS.view(rt.run_dir.parent, rt.run_id)["headline"].startswith("Built on 9 choices")
    (rt.run_dir / "summary.json").write_text(json.dumps(s))
    monkeypatch.setattr(RQ, "first_line", lambda *a: "")                          # the link between the count and the headline, cut
    with pytest.raises(AssertionError):
        _headline_says(rt, u)


def test_an_older_summary_is_counted_from_its_questions_and_one_without_a_record_says_not_known(ended):
    rt, s = ended
    old = {k: v for k, v in s.items() if k != "unconfirmed"}
    (rt.run_dir / "summary.json").write_text(json.dumps(old))
    _headline_says(rt, s["unconfirmed"])
    (rt.design / "spec.yaml").unlink()
    (rt.run_dir / "summary.json").write_text(json.dumps({**old, "questions": {}}))
    v = RS.view(rt.run_dir.parent, rt.run_id)
    assert v["headline"].startswith(RQ.NOT_KNOWN) and v["unconfirmed"]["count"] is None
