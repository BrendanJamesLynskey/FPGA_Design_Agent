"""Brief 308: report_synchronizer_mtbf writes a very large MTBF as ``> 1.8e+308 years``; the parser must read it as a lower bound.

Fixture: the real mtbf_route.rpt of brief 307's p5_async_fifo run 1 (Vivado 2026.1, xck26): 150 chains, 122 of them ``> 1.8e+308 years``, some
UNDEFINED (static data: INFINITE settling, ZERO toggle rate, or an ASYNC sending domain). Before the fix every such chain read as None, so the
spec's MTBF gate (CDCM-MTBF-LOW, level gate) failed the post-route gate ``post_route_bus_skew_met`` on a report that only said "at least 1.8e+308 years".
"""
from __future__ import annotations

from pathlib import Path

from flow import cdc_margin as CM

FIX = Path(__file__).parent / "fixtures" / "mtbf_308" / "p5_async_fifo_r1_mtbf_route.rpt"
ROOT = Path(__file__).resolve().parents[2]
REQ = {"years": 1e9, "scope": "per_chain"}


def test_greater_than_bound_is_read_as_at_least_that_value() -> None:
    m = CM.parse_mtbf(FIX.read_text())
    big = [c for c in m["chains"] if c["mtbf_text"].startswith(">")]
    assert len(big) == 122
    assert all(c["mtbf_years"] == float("1.8e+308") for c in big)
    assert all(c["mtbf_bound"] == ">" for c in big)


def test_plain_numbers_and_units_keep_their_value_and_have_no_bound() -> None:
    assert CM._years("6.18e+124 years") == 6.18e124
    assert CM._years("  3 days") == 3 / 365.25
    assert CM._years("12 hours") == 12 / 8766.0
    assert CM._years("UNDEFINED") is None
    assert CM._years("---") is None
    m = CM.parse_mtbf(FIX.read_text())
    plain = [c for c in m["chains"] if c["mtbf_text"].endswith("years") and not c["mtbf_text"].startswith(">")]
    assert plain and all(c["mtbf_bound"] == "" and c["mtbf_years"] is not None for c in plain)
    und = [c for c in m["chains"] if c["mtbf_text"] == "UNDEFINED"]
    assert und and all(c["mtbf_years"] is None and c["mtbf_bound"] == "" for c in und)


def test_less_than_bound_is_an_upper_bound_and_never_counts_as_met() -> None:
    assert CM._years("< 5 years") == 5.0
    assert CM._bound("< 5 years") == "<"
    assert CM._bound("> 1.8e+308 years") == ">"
    assert CM._bound("2 years") == ""


def test_overall_row_with_a_bound() -> None:
    t = ("| Structure Type | Total in Design | MTBF            |\n"
         "| Synchronizers  | 150             | > 1.8e+308 years |\n")
    m = CM.parse_mtbf(t)
    assert m["overall_years"] == float("1.8e+308") and m["overall_bound"] == ">"


def _build(tmp_path: Path) -> Path:
    d = tmp_path / "b"
    d.mkdir()
    (d / "bus_skew_route.rpt").write_text("")
    (d / "mtbf_route.rpt").write_text(FIX.read_text())
    return d


def test_no_chain_with_a_lower_bound_above_the_target_is_a_gate_failure(tmp_path: Path) -> None:
    rep = CM.evaluate(_build(tmp_path), part="xck26-sfvc784-2LV-c", mtbf_requirement=REQ)
    low = [f for f in rep["findings"] if f["code"] == "CDCM-MTBF-LOW" and f["level"] == "gate"]
    assert not [f for f in low if f["mtbf"].startswith(">")], low[:2]
    assert rep["pass"], low[:3]


def test_a_lower_bound_below_the_target_still_fails(tmp_path: Path) -> None:
    d = _build(tmp_path)
    t = (d / "mtbf_route.rpt").read_text().replace("> 1.8e+308 years", "> 1.8e+3   years", 1)
    (d / "mtbf_route.rpt").write_text(t)
    rep = CM.evaluate(d, part="xck26-sfvc784-2LV-c", mtbf_requirement=REQ)
    low = [f for f in rep["findings"] if f["code"] == "CDCM-MTBF-LOW" and f["level"] == "gate"]
    assert len(low) == 1 and low[0]["mtbf"].startswith("> 1.8e+3 ") and low[0].get("bound") == ">"
    assert not rep["pass"]
