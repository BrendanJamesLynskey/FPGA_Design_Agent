"""Brief 288: fewer wrong flags from REQ-STYLE-01 (a vague word inside a fixed term; a hypothetical modal in a relative clause) and REQ-STYLE-05 (a parameter name before a number). No model call.

Each change has the backlog example, a clean case and near-misses that must still flag."""
from __future__ import annotations

import pytest

from flow import req_style as S


def hits(code: str, text: str) -> list[str]:
    return [f.match for f in S.check_text("REQ-1", text) if f.rule == code]


# ---- 01: a vague word inside a fixed technical term ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "This is the arithmetic the fast path's template-plus-fields form relies on.",
    "Frames that miss the table take the slow path.",
    "The fast Fourier transform of the block equals the model.",
    "A fast convolution of two blocks equals the direct sum.",
    "The sender enters fast retransmit after three duplicate acknowledgements.",
    "Each order frame with a good FCS equals the reference frame.",
    "A frame with a bad CRC is dropped.",
    "A packet with a good checksum is forwarded.",
])
def test_a_vague_word_inside_a_fixed_term_is_not_read(text: str) -> None:
    assert hits("REQ-STYLE-01", text) == []


@pytest.mark.parametrize("text,word", [
    ("The core is fast enough for the bus.", "fast"),
    ("The core is fast.", "fast"),
    ("The path is fast.", "fast"),
    ("The design has a good margin.", "good"),
    ("The reset is good.", "good"),
    ("A good design closes timing.", "good"),
    ("The fast clock drives the counter.", "fast"),
    ("The fast pathway is shorter.", "fast"),
    ("A good frame rate is needed.", "good"),
    ("A good packet size is chosen.", "good"),
])
def test_the_same_words_outside_a_term_still_flag(text: str, word: str) -> None:
    assert word in hits("REQ-STYLE-01", text), text


# ---- 01: a hypothetical modal in a contact relative clause ---------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "Table mode never admits an order the multiply would refuse.",
    "The sink never loses a frame the source could send.",
    "No packet the filter might pass is altered.",
])
def test_a_modal_in_a_relative_clause_is_not_read(text: str) -> None:
    assert hits("REQ-STYLE-01", text) == []


@pytest.mark.parametrize("text,word", [
    ("The device would drop a frame.", "would"),
    ("The sink might drop a frame.", "might"),
    ("The core could stall.", "could"),
    ("The checker should report a mismatch.", "should"),
])
def test_a_modal_as_the_main_verb_still_flags(text: str, word: str) -> None:
    assert word in hits("REQ-STYLE-01", text), text


# ---- 05: a parameter name before a number --------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [
    "The lint is clean at the corner configurations (S = 0, 1, W_IN - 1; W_OUT 2, narrower, equal and wider).",
    "With N_STAGES 4 the pipe has a latency in clocks.",
    "The core is built with W 8 and NB 3.",
    "W_OUT of 2 mm needs nothing here.",
])
def test_a_parameter_name_and_value_is_not_a_unitless_quantity(text: str) -> None:
    assert hits("REQ-STYLE-05", text) == [], text


@pytest.mark.parametrize("text,num", [
    ("The delay is 2 after the strobe.", "2"),
    ("Wait delay 2 before the next beat.", "2"),
    ("The output settles after 12.", "12"),
    ("The latency is within 1 clock of 12.", "12"),
])
def test_a_bare_quantity_still_needs_a_unit(text: str, num: str) -> None:
    assert num in hits("REQ-STYLE-05", text), text


def test_rules_file_lists_match_the_code() -> None:
    import yaml
    d = yaml.safe_load(S.RULES_FILE.read_text())
    assert d["version"] == "1.3"
    assert tuple(w.lower() for w in d["vague_compound_terms"]) == S.VAGUE_COMPOUNDS
    assert tuple(d["vague_state_terms"]["words"]) == S.VAGUE_STATE_WORDS
    assert tuple(o.lower() for o in d["vague_state_terms"]["objects"]) == S.VAGUE_STATE_OBJECTS
