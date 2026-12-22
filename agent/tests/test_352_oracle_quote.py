"""Brief 352: the spec oracle's evidence may be more than one sentence of the hidden spec. Written before the code.

The oracle answered a question correctly and quoted two sentences that stand in different places. The quote is not one stretch of the file, so the answer was
refused and the Clarifier's own default, which said the opposite, was recorded as the customer's word. Every sentence must still be there word for word."""
from __future__ import annotations

import pytest

from agent.graph.interview import NOT_SPECIFIED, quote_found

HAY = ["Start - a write while stopped begins at entry 0. A write while running only updates the mode. A write of 0 stops. "
       "A press while running toggles the pause. A press while stopped does nothing."]


@pytest.mark.parametrize("quote", [
    "A write while running only updates the mode.",
    "A write while running only updates the mode. A press while stopped does nothing.",
    "A write while running only updates the mode.\nA press while stopped does nothing.",
])
def test_sentences_that_are_all_there_are_evidence(quote):
    assert quote_found(quote, HAY)


@pytest.mark.parametrize("quote", [
    "", "   ",
    "A write while running restarts the show.",
    "A write while running only updates the mode. A press while stopped restarts the show.",     # one of the two is invented
    "A write while running only updates the mode. Yes.",                                         # too short to be evidence
    "A write. The mode. A press.",                                                              # fragments
])
def test_a_quote_with_any_part_that_is_not_there_is_refused(quote):
    assert not quote_found(quote, HAY)


def test_not_specified_is_unchanged():
    assert NOT_SPECIFIED == "not specified"
