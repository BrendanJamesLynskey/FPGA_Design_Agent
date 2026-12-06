"""Brief 281: the REQ-STYLE rework (rules 1.2) for rules 01 (vague), 07 (pronoun) and 05 (unit): one hit and one clean fixture for each change, and each false-alarm pattern from the 277 second reader. No model call."""
from __future__ import annotations

import pytest

from flow import req_style as S


def hits(code: str, text: str) -> list[str]:
    return [f.match for f in S.check_text("REQ-1", text) if f.rule == code]


# ---- 01: the words readers marked, the patterns, the weak-modal false alarm ----------------------------------------------------------------
@pytest.mark.parametrize("text,word", [
    ("Both sinks are driven at light load.", "light load"),
    ("The checker presents the next frame at once.", "at once"),
    ("Unsafe actions are refused without the lock.", "unsafe"),
    ("A stale counter fails the run.", "stale"),
    ("The bound is neither false nor loose.", "loose"),
    ("Heartbeats and runts are handled as the datasheet states.", "handled"),
    ("It is driven with a loud input.", "loud"),
    ("A sink so slow that the controller waits.", "so slow"),
    ("Wider points are covered by simulation.", "wider"),
    ("The wrapper is checked at smaller sizes.", "smaller"),
    ("The core could be faster.", "could"),
    ("The core should respond.", "should"),
])
def test_reader_marked_vague_words_and_patterns_are_found(text: str, word: str) -> None:
    assert word in hits("REQ-STYLE-01", text), text


@pytest.mark.parametrize("text", [
    "The conventions that a user could guess wrong are pinned by examples.",          # 277's false alarm: "could" in a description
    "A reader who could be misled by the table gets a note.",
    "Each output is narrower, equal or wider than the rounded value.",                # a comparison with its reference
    "Latency two clocks shorter fails the bench.",                                    # a number beside the comparative
    "The core is no longer idle after reset.",                                         # "no longer" is a negative, not a comparative
    "It runs for 3 clocks longer than the model.",
    "A light is lit.",                                                                # "light" alone is not a load
    "The word is 32 bits wide.",
])
def test_vague_false_alarms_stay_quiet(text: str) -> None:
    assert hits("REQ-STYLE-01", text) == [], text


def test_the_weak_modal_still_counts_when_it_is_the_requirement() -> None:
    assert hits("REQ-STYLE-01", "The device might drop a frame.") == ["might"]
    assert hits("REQ-STYLE-01", "The core may not drop a frame.") == []


# ---- 07: the pronoun rule flags a pronoun that stands for a noun --------------------------------------------------------------------------
@pytest.mark.parametrize("text,word", [
    ("The model agrees on every input and it is exact.", "it"),
    ("The proof is shown, and this is the arithmetic the design relies on.", "this"),
    ("They are measured at the board.", "they"),
    ("The variant is delayed by its latency.", "its"),
    ("The checks prove the latency rather than assume it.", "it"),
])
def test_pronouns_are_found(text: str, word: str) -> None:
    assert word in hits("REQ-STYLE-07", text), text


@pytest.mark.parametrize("text", [
    "This requirement states only that the measurement exists.",                      # 277's false alarms: "this requirement" is a determiner
    "These widths are covered by simulation.",
    "Those points are exhaustive.",
    "The divider runs for IT iterations at the given A.",                              # all-caps identifier
    "The register `IT` and the field `its` are named.",                                # backticked names are blanked
    "The core makes it possible to stall the sink.",                                   # fixed phrase
    "It is possible that a frame is lost.",                                            # expletive it
    "It takes 3 clocks to fill the table.",
    "It follows that the sum is exact.",
])
def test_pronoun_false_alarms_stay_quiet(text: str) -> None:
    assert hits("REQ-STYLE-07", text) == [], text


# ---- 05: numbers that are not a quantity missing a unit ----------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "Brief 191 adds the arbiter.", "The brief 160 records show the area.", "Standalone runner: owner decision 24 applies.", "Simulation with Icarus 14 passes.",
    "The frame follows SoupBinTCP 3.00 and OUCH 5.0.", "The 99.9th percentile stays within the median.", "There are 28 in all.", "The denominator reaches 1.0.",
    "See PR 410 and issue 12.", "RFC 1624 equation 3 is correct.", "For every x, S and W_IN up to 9 the carry-in is exact.", "Section 4 lists the cases.",
    "The third request waits.", "The 3rd request waits.",
])
def test_numbers_that_name_something_are_not_unitless_quantities(text: str) -> None:
    assert hits("REQ-STYLE-05", text) == [], text


@pytest.mark.parametrize("text,num", [
    ("An order is refused when the segment size is below 59.", "59"),
    ("The delay is 12.", "12"),
    ("The core waits 7 before it answers.", "7"),
])
def test_a_bare_quantity_is_still_flagged(text: str, num: str) -> None:
    assert num in hits("REQ-STYLE-05", text), text


def test_rules_file_version_and_reader_words() -> None:
    import yaml
    d = yaml.safe_load(S.RULES_FILE.read_text())
    assert d["version"] == "1.3"   # brief 288 raised it; the 1.2 word list is unchanged
    assert tuple(d["vague_reader_words"]) == S.VAGUE_READER
