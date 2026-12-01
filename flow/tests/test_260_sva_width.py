"""Brief 260: the deterministic width check on a generated assertion (flow/sva_width.py, called from flow/sva_req.expr_problems).

Each rule has a case that passed silently before the change and is now refused with a reason; the constructs the rules do not reason about are
skipped, not guessed; and every property that the committed brief 218 runs proved or bounded-checked (and the brief 227 fixture's replies) still
passes the check."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from flow import sva_req as S
from flow import sva_width as W

ROOT = Path(__file__).resolve().parents[2]
SPEC = {"name": "wide", "top": "wide", "clocks": [{"name": "clk", "port": "clk"}], "reset": {"port": "rst"},
        "ports": [{"name": "clk", "dir": "in", "width": 1}, {"name": "rst", "dir": "in", "width": 1},
                  {"name": "h_addr", "dir": "in", "width": 12}, {"name": "h_re", "dir": "in", "width": 1},
                  {"name": "h_rdata", "dir": "out", "width": 32}, {"name": "led", "dir": "out", "width": 2},
                  {"name": "odd", "dir": "out", "width": "WIDTH"}]}
WIDTHS = {p["name"]: p["width"] for p in S.ports_of(SPEC)}
ALLOWED = set(WIDTHS)


def refused(ante: str, cons: str) -> str:
    g, why = S.parse_generation(json.dumps({"kind": "same", "ante": ante, "cons": cons, "why": "w"}), SPEC)
    assert g is None
    return why


def accepted(ante: str, cons: str) -> dict:
    g, why = S.parse_generation(json.dumps({"kind": "same", "ante": ante, "cons": cons, "why": "w"}), SPEC)
    assert g is not None, why
    return g


# ---- rule 1: selects --------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("expr,word", [("h_rdata[40]", "outside"), ("h_rdata[32]", "outside"), ("h_addr[15:8]", "outside"), ("led[2:1]", "outside"),
                                       ("h_rdata[3:7]", "wrong way round")])
def test_a_select_outside_the_port_is_refused(expr, word):
    assert word in refused("h_re", expr)
    assert any(word in p for p in S.expr_problems(expr, ALLOWED, WIDTHS))
    assert not any(word in p for p in S.expr_problems(expr, ALLOWED))      # without the widths nothing is said: what the check adds


@pytest.mark.parametrize("expr", ["h_rdata[31]", "h_rdata[31:0]", "h_addr[11:4]", "led[0]", "led[1:0]"])
def test_a_select_inside_the_port_passes(expr):
    assert accepted("h_re", expr)


# ---- rule 2: a sized literal that does not fit its size -----------------------------------------------------------------------------------
@pytest.mark.parametrize("lit", ["4'hFF", "8'd300", "2'b111", "3'o10", "1'b10", "12'h1000"])
def test_a_sized_literal_that_does_not_fit_is_refused(lit):
    probs = S.expr_problems(f"h_re && ({lit} != 0)", ALLOWED, WIDTHS)
    assert any("needs" in p and "but is sized" in p for p in probs), probs
    assert not any("but is sized" in p for p in S.expr_problems(f"h_re && ({lit} != 0)", ALLOWED))


@pytest.mark.parametrize("lit", ["4'hF", "8'd255", "2'b11", "3'o7", "1'b1", "12'h0FF", "32'h0", "12'hxxx", "8'b0000_0001"])
def test_a_sized_literal_that_fits_passes(lit):
    assert not [p for p in W.width_problems(f"h_re && ({lit} != 0)", WIDTHS) if "but is sized" in p]


# ---- rule 3: a bare port against a literal ------------------------------------------------------------------------------------------------
def test_a_bare_port_against_a_literal_of_another_size_is_refused():
    assert "12 bits wide but is compared with the 8-bit literal" in refused("h_re && h_addr == 8'h08", "h_rdata == 32'h0")
    assert "2 bits wide but is compared with the 4-bit literal" in refused("h_re", "4'b0001 == led")
    assert "32 bits wide but is compared with the 12-bit literal" in refused("h_re", "h_rdata == 12'hABC")
    assert "12 bits wide but is compared with the 8-bit literal" in refused("h_re", "$past(h_addr, 2) != 8'hFF")


@pytest.mark.parametrize("cmp", ["h_addr == 5000", "h_addr < 4096", "h_addr >= 'h1000", "led != 4", "led > 7"])
def test_a_literal_that_cannot_fit_the_port_makes_the_comparison_constant(cmp):
    assert "comparison is constant" in refused("h_re", cmp)


@pytest.mark.parametrize("cmp", ["h_addr == 12'h008", "h_addr < 1024", "h_addr <= 4095", "led == 2'b00", "led == 3", "h_rdata == 32'hC0DE0000",
                                 "$past(h_addr) == 12'hFFF", "h_re == 1'b1"])
def test_a_matching_comparison_passes(cmp):
    assert accepted("h_re", cmp)


def test_a_flagged_property_takes_the_unknown_name_path():
    """Refused by parse_generation (so ``process`` records the row ``unusable`` with the reason), exactly as a name that is not a port is."""
    g, why = S.parse_generation(json.dumps({"kind": "same", "ante": "h_re", "cons": "h_rdata[40]", "why": "w"}), SPEC)
    g2, why2 = S.parse_generation(json.dumps({"kind": "same", "ante": "h_re", "cons": "nonesuch"}), SPEC)
    assert g is None and g2 is None and "outside" in why and "not a port" in why2


# ---- what is not reasoned about ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("expr,note", [("h_rdata == 32'hC0DE0000 + $past(h_addr, 1)", "expression"), ("h_rdata == {h_addr, h_addr, 8'h0}", "concatenation"),
                                       ("$past(h_addr + 1) == 12'h5", "expression"), ("h_rdata[h_addr] == 1'b1", "variable"),
                                       ("h_rdata[h_addr +: 4] == 4'h1", "variable"), ("odd == 3", "no numeric width")])
def test_unreasoned_constructs_are_skipped_not_guessed(expr, note):
    problems, skipped = W.width_check(expr, WIDTHS)
    assert problems == [] and any(note in s for s in skipped), (problems, skipped)


def test_an_expression_operand_is_never_taken_for_a_bare_port():
    assert W.width_problems("(h_addr & 8'h0F) == 8'h05", WIDTHS) == []
    assert W.width_problems("h_addr + 1 == 8'h05", WIDTHS) == []
    assert W.width_problems("!h_addr == 8'h05", WIDTHS) == []


# ---- no false alarms on known-good properties ------------------------------------------------------------------------------------------
PILOT = {"p1_clkmeter": "run1", "p2_bram_rom": "run1", "p3_crc_engine": "run2"}


def _pilot_spec(design: str) -> dict:
    d = ROOT / "pilots" / "209" / design / PILOT[design] / "design"
    return S.effective_spec(d, S.spec_of(d))[0]


def test_every_committed_property_that_proved_or_bounded_ok_still_passes():
    n = 0
    for f in sorted((ROOT / "results" / "218_coverage_sva" / "partA").glob("*/*_evidence.json")):
        spec = _pilot_spec(f.name.rsplit("_", 2)[0])
        for rid, r in json.loads(f.read_text())["requirements"].items():
            if r["status"] in ("proved", "bounded") and r.get("property"):
                p = r["property"]
                g, why = S.parse_generation(json.dumps({"kind": p["kind"], "ante": p["ante"], "cons": p["cons"], "why": p["why"]}), spec)
                assert g is not None, (f.name, rid, why)
                n += 1
    assert n == 13


def test_the_whole_committed_corpus_is_unflagged_and_the_backtest_files_say_so():
    rows = (ROOT / "results" / "260_sva_width_check" / "backtest_rows.csv").read_text().splitlines()[1:]
    assert len(rows) == 39
    summary = (ROOT / "results" / "260_sva_width_check" / "backtest_summary.md").read_text()
    assert "properties flagged by any rule: 0" in summary


def test_an_unsized_based_literal_is_counted_against_the_port():
    assert W.width_problems("h_addr == 'hFFF", WIDTHS) == []
    assert "cannot fit" in W.width_problems("h_addr == 'h1000", WIDTHS)[0]
