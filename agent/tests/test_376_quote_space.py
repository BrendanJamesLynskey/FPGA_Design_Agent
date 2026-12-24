"""Brief 376: the simulated customer's quote may differ from the file in white space only. A word or a number that is changed, missing or added is still
refused. The first case is the one run 1b lost: the model left out one space."""
from __future__ import annotations

import pytest

from agent.graph.interview import NOT_SPECIFIED, Question, SpecOracle, quote_found

LINE = """- {id: H8, point: "the unit of 'no single interval is off by more than 2' (heartbeat timing)", answer: "2 microseconds"}"""
FILE = "open_points:\n  " + LINE + "\nheartbeat:\n  HEARTBEAT_MS: 500   # one toggle every 500 ms, 1,000 per step\n"
REFUSED_IN_RUN_1B = """- {id: H8, point: "the unit of 'no single interval is off by more than 2'(heartbeat timing)", answer: "2 microseconds"}"""


def _answer(tmp_path, quote: str) -> str:
    f = tmp_path / "spec.yaml"
    f.write_text(FILE)
    oracle = SpecOracle(f, lambda system, user: {"answer": "2 microseconds", "quote": quote})
    q = Question("Q1", "In which unit is the interval?", "2 clock cycles", "it is not said")
    return oracle.answer(q)[0]


@pytest.mark.parametrize("quote", [
    REFUSED_IN_RUN_1B,
    LINE.replace("off by more", "off  by\\tmore"),
    LINE.replace('answer: "2', 'answer:"2'),
    LINE.replace(" (heartbeat timing)", " ( heartbeat timing )"),
    "one toggle every 500ms, 1,000 per step",
])
def test_a_quote_that_differs_in_white_space_only_is_taken(tmp_path, quote):
    assert _answer(tmp_path, quote) == "2 microseconds"


@pytest.mark.parametrize("quote", [
    REFUSED_IN_RUN_1B.replace('"2 microseconds"', '"3 microseconds"'),          # a number changed
    REFUSED_IN_RUN_1B.replace("microseconds", "milliseconds"),                   # a word changed
    REFUSED_IN_RUN_1B.replace("single ", ""),                                    # a word missing
    REFUSED_IN_RUN_1B.replace("off by", "off by far"),                           # a word added
    REFUSED_IN_RUN_1B.replace("than 2'", "than 2 3'"),                           # a number added
    "one toggle every 50 ms, 1,000 per step",                                    # part of a number
    "one toggle every 5 00 ms, 1,000 per step",                                  # a number split in two
    "one toggle every 500 ms, 1000 per step",                                    # punctuation is not white space
    "onetoggle every 500 ms, 1,000 per step",                                    # two words run into one
    "one tog gle every 500 ms, 1,000 per step",                                  # one word split in two
])
def test_a_quote_with_a_changed_missing_or_added_word_or_number_is_refused(tmp_path, quote):
    assert _answer(tmp_path, quote) == NOT_SPECIFIED


def test_a_part_of_a_word_is_not_found_by_the_space_blind_comparison():
    assert not quote_found("the lamp is lit for 3 s after' the door", ["the lamp is lit for 3 s after the doors shut"])
