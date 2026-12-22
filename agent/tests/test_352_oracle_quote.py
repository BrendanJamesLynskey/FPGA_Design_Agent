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


# ---- whole lines of the file, joined by a line break or a bar (invented text) --------------------------------------------------------------

LINES = ["Lamp - the lamp is lit while the door is open (a or b); then dark; it goes out 3 s after both are shut.",
         "Bell - rings once per visit; a second push within 2 s is ignored [see timing].",
         "COUNT | offset 0x07, RO, reset 0: [7:0] visits since reset"]
FILE = [" ".join(["Porch controller."] + LINES + ["End of the text."])]


@pytest.mark.parametrize("quote", [
    f"- {LINES[0]}\n- {LINES[1]}",                              # bullets; cut at ';' these would leave pieces under four words
    f"{LINES[1]} | {LINES[0]}",
    f"{LINES[2]}\n{LINES[0]}",                                  # a line that holds a bar of its own
    f"- {LINES[1]}\n- the lamp is lit while the door is open (a or b); rings once per visit;",       # one whole line, one made of sentences
])
def test_whole_lines_from_different_places_are_evidence(quote):
    assert quote_found(quote, FILE)


def test_a_line_with_its_own_bar_joined_by_a_bar_is_still_refused():
    """A known limit, on the safe side: which bar is the join cannot be told, and "COUNT" alone is no evidence."""
    assert not quote_found(f"{LINES[2]} | {LINES[1]}", FILE)


@pytest.mark.parametrize("join", ["\n- ", " | "])
@pytest.mark.parametrize("change", [
    lambda a, b, j: a + j + b + j + "The horn sounds at every visit.",         # an invented line
    lambda a, b, j: a + j + b + " The horn sounds at every visit.",            # an invented sentence on a real line
    lambda a, b, j: a + j + b.rsplit(" ", 1)[0] + " tomorrow.",                # the last word changed
    lambda a, b, j: a.replace("out", "on") + j + b,                            # a word inside changed
    lambda a, b, j: a + j + "reset 0",                                         # a true fragment, too short to be evidence
])
def test_whole_lines_with_anything_invented_are_refused(join, change):
    assert not quote_found(change(LINES[0], LINES[1], join), FILE)


def test_not_specified_is_unchanged():
    assert NOT_SPECIFIED == "not specified"
