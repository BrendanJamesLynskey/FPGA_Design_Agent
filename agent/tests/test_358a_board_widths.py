"""Brief 358 A: the width of every multi-bit board port is a fact of the board's pin file, and every role that writes the specification, the model, the tests or the
RTL is given it. A specification once gave a digit port 7 bits where the board's has 8 (the eighth is the decimal point), so one pin of each digit was never driven.
Offline: no model is called."""
from __future__ import annotations

import re

import pytest
import yaml

from agent.core import boards
from agent.core.session import ROOT
from agent.tests.test_356b_board_order import CAT, requests, runtime  # noqa: F401  (runtime is a fixture)


def pin_file_buses(b: str) -> dict[str, set[int]]:
    """Read here, apart from the code under test: ``{bus: {indices}}`` of the ports of the board's pin file that have more than one bit."""
    y = yaml.safe_load((ROOT / "boards" / b / "board.yaml").read_text())
    if y.get("master_pins"):
        pins = yaml.safe_load((ROOT / "boards" / b / y["master_pins"]).read_text())
        names = [p for g in pins["groups"] for p in g["pins"]]
    elif y.get("master_xdc"):
        names = re.findall(r"get_ports\s*\{\s*([^\s}]+)\s*\}", (ROOT / "boards" / b / y["master_xdc"]).read_text())
    else:
        return {}
    out: dict[str, set[int]] = {}
    for n in names:
        m = re.fullmatch(r"(.*)\[(\d+)\]", n)
        if m:
            out.setdefault(m[1], set()).add(int(m[2]))
    return {k: v for k, v in out.items() if len(v) > 1}


def stated(text: str) -> dict[str, set[int]]:
    """``{bus: {indices}}`` the note states: lines ``- [hi:lo]: A, B`` and ``- [1-4,7-10]: C``."""
    out: dict[str, set[int]] = {}
    for spec, names in re.findall(r"(?m)^- \[([0-9:,\-]+)\](?: \([^)]*\))?: ([^.\n]+)", text):
        if ":" in spec:
            hi, lo = map(int, spec.split(":"))
            bits = set(range(lo, hi + 1))
        else:
            bits = {i for part in spec.split(",") for a, _, z in [part.partition("-")] for i in range(int(a), int(z or a) + 1)}
        for n in names.split(","):
            out[n.strip()] = bits
    return out


@pytest.mark.parametrize("b", list(CAT))
def test_the_note_states_every_multi_bit_port_of_the_pin_file_and_no_other(b: str) -> None:
    assert stated(boards.widths_note(b)) == pin_file_buses(b)


def test_every_roles_request_has_the_width_of_every_multi_bit_port(runtime, monkeypatch) -> None:  # noqa: F811
    for board in ("de10_lite", "nexys_a7_100t"):
        gr, rt = runtime(board)
        seen = requests(gr, rt, monkeypatch)
        assert set(seen) == {"clarify", "model", "tests", "rtl"}
        for role, prompts in seen.items():
            for p in prompts:
                assert stated(p) == pin_file_buses(board), (board, role)
                assert p.count("WIDTHS OF THE BOARD'S MULTI-BIT PORTS") == 1


def test_a_bit_is_named_only_where_the_board_data_names_it() -> None:
    de10 = boards.widths_note("de10_lite")
    assert "Bit 7 of HEX0, HEX1, HEX2, HEX3, HEX4, HEX5 is the decimal point" in de10 and "Table 3-6" in de10
    assert "decimal point" not in boards.widths_note("basys3")
    # the Nexys A7's cathodes are single-bit ports; the board file groups them, so the group and its order are stated
    assert "seg: 8 pins, bit 0 first: CA, CB, CC, CD, CE, CF, CG, DP" in boards.widths_note("nexys_a7_100t")


@pytest.mark.parametrize("b", list(CAT))
def test_the_note_states_facts_and_does_not_ask_for_every_pin_to_be_used(b: str) -> None:
    n = boards.widths_note(b)
    if n:
        assert "A design need not use every port, or every bit of one." in n
        assert not re.search(r"(?i)\b(must|should|always|make sure|drive)\b", n)


def test_a_board_with_no_pin_file_adds_nothing() -> None:
    assert boards.widths_note("kv260") == "" and boards.widths_note("no_such_board") == "" and boards.widths_note(None) == ""
