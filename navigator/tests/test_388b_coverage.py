"""Brief 388, part B: every subcommand and option is offered or listed with a reason, and the drawer's choices reach the command line."""

from pathlib import Path

import pytest

from navigator import coverage as C

README = Path(C.__file__).with_name("README.md")


@pytest.fixture(scope="module")
def found():
    return C.parsed()


def test_every_option_is_listed(found):
    assert C.missing(found) == [], "add the option to navigator/coverage.py (offered, or why not), then: python -m navigator.coverage --write"


def test_a_new_option_or_command_fails(found):
    assert C.missing({**found, "agent run": [*found["agent run"], "--brand-new"]}) == ["agent run --brand-new: not listed"]
    assert C.missing({**found, "agent status": [*found["agent status"], "--brand-new"]}) == ["agent status --brand-new: not listed"]
    assert C.missing({**found, "agent brandnew": ["(command)"]}) == ["agent brandnew: command not listed"]


def test_the_readme_table_is_current(found):
    assert C.readme_with(README.read_text(), C.markdown(found)) == README.read_text(), "run: python -m navigator.coverage --write"


def test_the_drawer_offers_only_real_values(found):
    from agent.__main__ import build_parser
    import argparse
    run = next(a for a in build_parser()._actions if isinstance(a, argparse._SubParsersAction)).choices["run"]
    by = {a.option_strings[-1]: a for a in run._actions if a.option_strings}
    for flag, (_, _, choices, _) in C.EXTRA.items():
        assert not by[flag].choices or set(filter(None, choices)) <= set(by[flag].choices), flag


def test_choices_become_words_and_refusals_are_the_command_lines():
    s: dict = {}
    assert C.extra_args({"--hdl": "vhdl", "--design-plan": "on", "--closure": "off"}, "nexys_a7_100t", s) == ["--hdl", "vhdl", "--design-plan"]
    assert s["choices"] == {"--hdl": "vhdl", "--design-plan": "on"}
    assert C.extra_args(None, "nexys_a7_100t", {}) == []
    with pytest.raises(ValueError, match="SystemVerilog only"):
        C.extra_args({"--hier": "on", "--hdl": "vhdl"}, "nexys_a7_100t", {})
    with pytest.raises(ValueError, match="Nexys A7 only"):
        C.extra_args({"--soc": "on"}, "kr260", {})
    with pytest.raises(ValueError):
        C.extra_args({"--allow-fable": "on"}, "nexys_a7_100t", {})
    with pytest.raises(ValueError):
        C.extra_args({"--hdl": "sv; rm -rf"}, "nexys_a7_100t", {})
