"""Brief 487: a round of short questions with choices on the Live page, and the choice of the form where a run is started. No model, no Vivado, no network."""

from __future__ import annotations

import json

import pytest

from agent.graph import ask_form as af
from navigator import redact, server as SV, summary
from navigator.tests import test_103s2_navigator as T
from navigator.tests.test_103s2_navigator import make_rc, env   # noqa: F401  (env is a fixture)

OWN = {"kind": "own", "name": "garden", "request": "A push button toggles an LED on each press; the button is debounced for 10 ms.", "board": "nexys_a7_100t", "model": "claude-haiku-5-5",
       "harness": "claude_code", "max_usd": 2}
RID = "20261229-120000-abcd"
QS = [{"ask": "Should button btnC still open the valve on holiday?", "place": "btnC opens the valve", "why": "Two parts of the request meet.", "likely": {"choice": 2, "reason": "plants come first"},
       "choices": [{"text": "No", "see": "Nothing opens."}, {"text": "Yes", "see": "It opens."}]},
      {"ask": "Does anything restart the running design?", "place": "", "why": "No reset is named.", "likely": None, "choices": [{"text": "No", "see": "Only power."}, {"text": "Yes, a button", "see": "Write which.", "write": True}]},
      {"ask": "What is the machine called?", "place": "", "why": "The name is shown.", "likely": None, "choices": []}]


def plant(runs):
    p = af.payload(RID, 1, list(enumerate(QS, 1)), 3, "On holiday nothing opens. btnC opens the valve.", {})
    (runs / RID).mkdir(parents=True, exist_ok=True)
    (runs / RID / "pending.json").write_text(json.dumps({"paused": p}))


@pytest.fixture(autouse=True)
def requests_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FDA_REQUESTS_DIR", str(tmp_path / "private_requests"))
    monkeypatch.setattr(af, "missing_prompts", lambda: "")


def runctl_with_round(env):
    rc, _, sp = make_rc(env)
    T.make_run(rc.runs_dir, RID)
    plant(rc.runs_dir)
    return rc, sp


def test_the_page_gets_the_whole_round_past_the_filter_of_field_names(env):
    rc, _ = runctl_with_round(env)
    r = redact.scrub(summary._pending(rc.runs_dir / RID))["round"]
    assert (r["no"], r["total"], len(r["items"])) == (1, 3, 3) and r["req"].endswith("btnC opens the valve.")
    one = r["items"][0]
    assert one["ask"] == QS[0]["ask"] and one["place"] == QS[0]["place"] and one["likely"] == {"n": 2, "because": "plants come first"}
    assert one["opts"] == [{"label": "No", "see": "Nothing opens.", "own": False}, {"label": "Yes", "see": "It opens.", "own": False}]
    assert r["items"][1]["opts"][1]["own"] is True and r["items"][2]["opts"] == []


def test_a_round_is_sent_in_one_reply_the_run_can_read(env):
    rc, _ = runctl_with_round(env)
    argv, rec = rc.build_answer({"run": RID, "answers": {"1": {"dont_care": True}, "2": {"pick": 2, "words": "btnU\nplease"}, "3": {"words": "Bed 1"}}})
    assert argv[1:5] == ["-m", "agent", "resume", RID] and rec["kind"] == "answer"
    got, why = af.read_reply(json.loads(argv[argv.index("--reply") + 1]), list(enumerate(QS, 1)))
    assert not why and got == {1: {"dont_care": True}, 2: {"pick": 2, "words": "btnU please"}, 3: {"words": "Bed 1"}}


@pytest.mark.parametrize("bad", [None, {}, {"9": {"words": "x"}}, {"1": 2}, {"1": {"pick": 3}}, {"1": {"pick": True}}, {"1": {"words": " "}}, {"1": {"words": "x" * 401}}, {"1": {"words": 4}}, {"1": {"run": "x"}},
                                 {"3": {"pick": 1}}])
def test_an_answer_that_fits_no_question_is_refused(env, bad):
    rc, _ = runctl_with_round(env)
    with pytest.raises(Exception, match="question|answer"):
        rc.build_answer({"run": RID, "answers": bad})


def test_the_form_is_sent_when_the_page_asks_for_it_and_never_otherwise(env, monkeypatch):
    rc, _, _ = make_rc(env)
    argv, rec = rc.build({**OWN, "ask_form": "choices"})
    assert argv[argv.index("--ask-form") + 1] == "choices" and rec["ask_form"] == "choices"
    assert "--ask-form" not in rc.build(OWN)[0] and "--ask-form" not in rc.build({**OWN, "ask_form": "proposed"})[0]
    with pytest.raises(Exception, match="ask_form must be"):
        rc.build({**OWN, "ask_form": "--model"})
    assert rc.options()["ask_form"] == {"on": True, "why_not": ""}                # what the page ticks for a new design
    monkeypatch.setattr(af, "missing_prompts", lambda: "not in the pin")
    assert rc.options()["ask_form"]["on"] is False
    with pytest.raises(Exception, match="cannot be used here"):
        rc.build({**OWN, "ask_form": "choices"})


def test_both_start_pages_send_it_and_the_route_takes_the_answers():
    js = (SV.STATIC / "app.js").read_text() if hasattr(SV, "STATIC") else (SV.Path(SV.__file__).parent / "static" / "app.js").read_text()
    assert js.count('ask_form: f.shortForm ? "choices" : "proposed"') == 1 and js.count('body.ask_form = f.shortForm ? "choices" : "proposed"') == 1
    assert "f.shortForm = o.ask_form.on" in js
