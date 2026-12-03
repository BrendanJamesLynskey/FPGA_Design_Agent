"""Brief 269: the REQ-STYLE rules and the EARS classifier, with no model call. One fixture per rule, a clean statement that passes every rule, and the rules file."""
from __future__ import annotations

import pytest

from flow import req_style as S

RULES = S.load_rules()
CLEAN = "When the button is released after at least 10 ms of stable input, the debouncer shall raise PRESS for exactly one clock cycle."


def codes(text: str, **kw) -> list[str]:
    return [f.rule for f in S.check_text("REQ-1", text, **kw)]


def test_the_rules_file_has_every_code_with_ask_fix_and_a_skill() -> None:
    assert tuple(RULES) == S.CODES
    for c, r in RULES.items():
        assert r["title"] and r["rationale"] and r["fix"] and r["skill"] and "{id}" in r["ask"], c


def test_a_clean_statement_passes_every_rule() -> None:
    assert codes(CLEAN, method_stated=True) == []


@pytest.mark.parametrize("code,text,match", [
    ("REQ-STYLE-01", "The decoder shall respond quickly to every frame.", "quickly"),
    ("REQ-STYLE-01", "The decoder should drop a bad frame.", "should"),
    ("REQ-STYLE-02", "The core shall flag an error where possible.", "where possible"),
    ("REQ-STYLE-02", "The core shall count frames, errors, etc.", "etc"),
    ("REQ-STYLE-03", "The core shall assert DONE on a stall and/or a flush.", "and/or"),
    ("REQ-STYLE-04", "The core shall latch the address and drive the bus with the data.", "and"),
    ("REQ-STYLE-04", "The core shall latch the address; the core shall drive the bus.", ";"),
    ("REQ-STYLE-05", "The core shall hold the output for 20 after the trigger.", "20"),
    ("REQ-STYLE-06", "The core shall run from a 100 MHz clock.", "100 MHz"),
    ("REQ-STYLE-07", "The core shall latch the address and it shall drive the bus.", "it"),
    ("REQ-STYLE-08", "The core shall not drop a valid frame.", "shall not"),
    ("REQ-STYLE-08", "A glitch never makes a press.", "never"),
    ("REQ-STYLE-09", "The core shall answer as described in section 4.2.", "as described in"),
    ("REQ-STYLE-09", "The core shall behave as REQ-07 and then stop.", "REQ-07"),
])
def test_each_rule_finds_its_fixture(code: str, text: str, match: str) -> None:
    got = [f for f in S.check_text("REQ-1", text, method_stated=True) if f.rule == code]
    assert got and match in got[0].match.lower() or got and match in got[0].message, (code, text, [f.as_dict() for f in got])


def test_a_missing_verification_method_is_rule_10_and_only_when_the_row_says_so() -> None:
    assert "REQ-STYLE-10" in codes(CLEAN, method_stated=False)
    assert "REQ-STYLE-10" not in codes(CLEAN, method_stated=True)
    assert "REQ-STYLE-10" not in codes(CLEAN)                                   # a bare statement has no method field
    rows = S.check_rows([{"id": "A", "text": CLEAN, "proof": []}, {"id": "B", "text": CLEAN, "proof": ["simulation"]}])["rows"]
    assert [bool([f for f in r["findings"] if f["rule"] == "REQ-STYLE-10"]) for r in rows] == [True, False]


def test_quantities_names_and_parameters_are_not_flagged() -> None:
    ok = ["The block shall use 3 pipeline stages.", "The block shall return all ones for d = 0.", "The counter shall wrap modulo 65536 at W = 16.",
          "REQ-02 shall read a 32-bit word at 0x40.", "The latency shall be exactly 4 clock cycles.", "The clock shall be at least 99 MHz and at most 101 MHz."]
    for t in ok:
        bad = [c for c in codes(t) if c in ("REQ-STYLE-05", "REQ-STYLE-06")]
        assert not bad, (t, bad)
    assert "REQ-STYLE-06" not in codes("The clock shall be 100 MHz within 50 ppm.")


def test_quoted_names_are_not_words() -> None:
    assert codes('The register named "fast_mode" shall read as 0x1 after reset.') == []
    assert codes("The `it_done` flag shall read 0x1 after reset.") == []


def test_may_not_is_a_negative_not_a_vague_word() -> None:
    c = codes("The consumer may not read the register while BUSY is high.")
    assert "REQ-STYLE-08" in c and "REQ-STYLE-01" not in c


def test_doubtful_words_go_to_the_reviewer_not_the_code() -> None:
    assert S.doubtful_words("The core shall support a valid frame.") == ["support", "valid"]
    assert "REQ-STYLE-01" not in codes("The core shall support a valid frame.")
    assert S.doubtful_words("The core shall respond quickly to a valid frame.") == ["valid"]     # a word already flagged as vague is not asked again


@pytest.mark.parametrize("text,pattern,form", [
    ("The core shall reset every register to 0.", "ubiquitous", True),
    ("While BUSY is high, the core shall hold READY low.", "state", True),
    ("When a frame ends, the core shall pulse DONE for one clock.", "event", True),
    ("Where the debug port is built, the core shall expose TRACE.", "option", True),
    ("If the FIFO is full, then the core shall assert STALL.", "unwanted", True),
    ("While BUSY is high, when a frame ends, the core shall queue it.", "complex", True),
    ("The core shall pulse DONE when a frame ends.", "event", False),
    ("The core shall hold READY low while BUSY is high.", "state", False),
])
def test_ears_pattern(text: str, pattern: str, form: bool) -> None:
    e = S.classify_ears(text)
    assert (e.pattern, e.form) == (pattern, form), e


def test_a_trailing_condition_gets_an_offered_rewrite_and_nothing_is_changed() -> None:
    e = S.classify_ears("The core shall pulse DONE when a frame ends.")
    assert e.rewrite == "When a frame ends, the core shall pulse DONE."
    rows = [{"id": "R1", "text": "The core shall pulse DONE when a frame ends.", "proof": ["simulation"]}]
    qs = S.questions(rows)
    offer = [q for q in qs if q["kind"] == "ears_offer"]
    assert len(offer) == 1 and offer[0]["proposal"] == e.rewrite and "yes" in offer[0]["text"]
    assert rows[0]["text"] == "The core shall pulse DONE when a frame ends."


def test_no_rewrite_when_it_is_not_safe() -> None:
    assert S.classify_ears("The core shall pulse DONE when a frame ends, while BUSY is low.").rewrite == ""
    assert S.classify_ears("Not when").rewrite == ""


def test_counts_and_questions_shape() -> None:
    rows = [{"id": "A", "text": CLEAN, "proof": ["simulation"]}, {"id": "B", "text": "The core shall be fast and/or small.", "proof": []}]
    res = S.check_rows(rows)
    c = res["counts"]
    assert c["requirements"] == 2 and c["with_a_finding"] == 1 and c["rows_per_rule"]["REQ-STYLE-03"] == 1 and c["rows_per_rule"]["REQ-STYLE-10"] == 1
    qs = S.questions(rows)
    assert {q["id"] for q in qs} == {"B"} and all(q["code"].startswith("REQ-STYLE") for q in qs)
    assert len([q for q in qs if q["id"] == "B"]) <= 3
