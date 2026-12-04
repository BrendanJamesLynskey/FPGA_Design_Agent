"""Brief 277: the REQ-STYLE rule changes (rules 1.1), one statement that hits and one that stays clean for each change. No model call."""
from __future__ import annotations

import pytest

from flow import req_style as S


def hits(code: str, text: str) -> list[str]:
    return [f.match for f in S.check_text("REQ-1", text) if f.rule == code]


@pytest.mark.parametrize("text,match", [
    ("The checker reports nothing for any variant.", "nothing"),
    ("The core has no shared code with the RTL.", "no"),
    ("Widths beyond the listed ones are covered by simulation, not by proof.", "not"),
    ("None of the counters wraps.", "none"),
])
def test_negatives_that_were_missed_are_found(text: str, match: str) -> None:
    assert match in hits("REQ-STYLE-08", text)


@pytest.mark.parametrize("text", [
    "The error is no more than 3 LSB.", "The error is not more than 3 LSB.", "The delay is not less than 2 clocks.", "Use the default if not stated otherwise.",
    "The core shall report the count, not only the sum.", "The count is checked, or not, by the bench.", "Table no. 3 lists the widths.",
])
def test_bounds_and_abbreviations_are_not_negatives(text: str) -> None:
    assert hits("REQ-STYLE-08", text) == [], text


def test_a_prohibition_is_still_a_negative() -> None:
    assert hits("REQ-STYLE-08", "The error is not above 3 LSB.") == ["is not"]
    assert hits("REQ-STYLE-08", "The core shall not drop a frame.") == ["shall not"]


@pytest.mark.parametrize("word", list(S.VAGUE_SIZE))
def test_every_closed_list_word_is_vague(word: str) -> None:
    assert word in hits("REQ-STYLE-01", f"Every input is driven at the {word} points.")


def test_the_closed_list_leaves_out_words_that_are_exact_in_their_use() -> None:
    for t in ["The bus is 32 bits wide and active high.", "The word is 16 bits long.", "A low-power mode.", "The signal is high for one clock."]:
        assert hits("REQ-STYLE-01", t) == [], t
    assert "small" not in S.DOUBTFUL and "large" not in S.DOUBTFUL and "short" not in S.DOUBTFUL


def test_the_rules_file_lists_the_same_size_words() -> None:
    import yaml
    assert tuple(yaml.safe_load(S.RULES_FILE.read_text())["vague_size_words"]) == S.VAGUE_SIZE


def test_all_caps_identifier_is_not_a_pronoun() -> None:
    assert hits("REQ-STYLE-07", "The divider runs for IT iterations at the given A.") == []
    assert hits("REQ-STYLE-07", "The divider runs for it iterations.") == ["it"]
    assert hits("REQ-STYLE-07", "THIS block and this block.") == []                      # brief 281: "this block" is a determiner, not a pronoun
    assert hits("REQ-STYLE-07", "THIS is exact and this is exact.") == ["this"]


def test_rather_than_is_not_vague_but_rather_alone_is() -> None:
    assert hits("REQ-STYLE-01", "The bench proves the latency rather than assuming a latency.") == []
    assert hits("REQ-STYLE-01", "The core shall be rather fast.") == ["rather", "fast"]


def test_about_is_vague_only_before_a_number() -> None:
    assert hits("REQ-STYLE-01", "The wrapper says what to do about the clock.") == []
    assert hits("REQ-STYLE-01", "The output settles in about 10 ns.") == ["about"]
    assert hits("REQ-STYLE-01", "The output settles in about five clocks.") == ["about"]


@pytest.mark.parametrize("text", [
    "The latency in clocks is the expression in spec.yaml (table: REG; lerp: 2; poly2: 3).",
    "The block holds for W in 8, 12 and 16 ns.", "The block holds at 8, 12, 16 bits.", "The widths are in {8, 16}.", "The bound holds at W ∈ 8.",
])
def test_list_values_that_are_settings_are_not_quantities(text: str) -> None:
    assert hits("REQ-STYLE-05", text) == [], text


def test_a_bare_number_outside_a_list_is_still_a_quantity() -> None:
    assert hits("REQ-STYLE-05", "The core shall hold the output for 20 after the trigger.") == ["20"]
