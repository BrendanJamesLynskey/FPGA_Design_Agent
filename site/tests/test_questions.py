"""Brief 402: the "Have you tried ...?" page."""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SITE))
import questions  # noqa: E402

C = json.loads((SITE / "data/questions.json").read_text())["content"]
ROWS = {r["id"]: r for g in C["groups"] for r in g["rows"]}


def test_the_data_is_current_and_every_question_shows_its_state_and_answer():
    assert questions.build()["content"] == C
    page = html.unescape((SITE / "public/questions.html").read_text())
    for r in ROWS.values():
        assert r["q"] in page and f'{r["label"]}.</strong> {r["a"]}' in page


def test_the_figures_are_those_of_the_records():
    recs = [json.loads(p.read_text()) for p in sorted((SITE.parent / "results/361_rate_round2/records").glob("t*_r1/run_record.json"))]
    own = [r for r in recs if r["reached_stage9_pause"] and r["all_stage_gates_pass"]]
    wrong = [r for r in own if r["grader"]["tests_passed"] < r["grader"]["tests"]]
    v = questions.values()
    assert (len(recs), len(own), len(wrong)) == (v["dev_n"], v["r2_own"], v["r2_wrong"])


def test_a_typed_number_and_an_unknown_value_stop_the_build():
    for bad in ("It passed 12 of them.", "It passed {nothing}."):
        with pytest.raises(questions.ContractError):
            questions.fill("x", bad, {})
    assert questions.fill("x", "Opus 5.6 is being run.", {}) == "Opus 5.6 is being run."


def test_the_home_page_links_to_it():
    assert 'href="questions.html">Have you tried' in (SITE / "public/index.html").read_text()
