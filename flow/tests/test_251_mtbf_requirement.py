"""Brief 251: the synchroniser MTBF requirement as a checked gate (flow/cdc_margin.py ``mtbf_requirement``, spec.yaml ``mtbf_requirement``).

Property: a spec that states an MTBF requirement gets a gate, never an advisory. Met -> pass; missed -> fail; a requirement that cannot be checked (no
report) -> fail; no requirement -> the old advisory behaviour, unchanged. On UltraScale+ the figure is Vivado's; on 7-series Vivado gives none and AMD
publishes no device constants, so the gate is the settling slack of each stage and the result says it computed no MTBF.
Fixtures: brief 105's recorded UltraScale+ report (results/105_constraints_survey/raw/m1_k26_attr) and a hand-written 7-series settling report in the format
``report_timing`` prints.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from flow import cdc_margin as CM
from flow import gates

ROOT = Path(__file__).resolve().parents[2]
R105 = ROOT / "results" / "105_constraints_survey" / "raw"
NOBUS = "Bus Skew Report\n\nNo bus skew constraints\n"
SETTLE = """Timing Report

Slack (MET) :             {a}ns  (required time - arrival time)
  Source:                 u/s1_reg[0]/C
                            (rising edge-triggered cell FDRE clocked by clk_b  {{rise@0.000ns fall@3.200ns period=6.400ns}})
  Destination:            u/s2_reg[0]/D
                            (rising edge-triggered cell FDRE clocked by clk_b  {{rise@0.000ns fall@3.200ns period=6.400ns}})
  Path Group:             clk_b
  Requirement:            6.400ns  (clk_b rise@6.400ns - clk_b rise@0.000ns)

Slack ({m}) :             {b}ns  (required time - arrival time)
  Source:                 u/t1_reg/C
  Destination:            u/t2_reg/D
  Requirement:            6.400ns  (clk_b rise@6.400ns - clk_b rise@0.000ns)
"""


def _us(tmp: Path) -> Path:
    d = tmp / "build"
    d.mkdir(parents=True)
    shutil.copy(R105 / "m1_k26_attr" / "mtbf.rpt", d / "mtbf_route.rpt")
    (d / "bus_skew_route.rpt").write_text(NOBUS)
    return d


def _a7(tmp: Path, a: str = "5.100", b: str = "4.800", m: str = "MET") -> Path:
    d = tmp / "build"
    d.mkdir(parents=True)
    (d / "bus_skew_route.rpt").write_text(NOBUS)
    (d / "sync_settling_route.rpt").write_text(SETTLE.format(a=a, b=b, m=m))
    return d


def _codes(r, level=None):
    return {f["code"] for f in r["findings"] if level is None or f["level"] == level}


US = "xck26-sfvc784-2LV-c"
A7 = "xc7a100tcsg324-1"


def test_usplus_requirement_met_passes(tmp_path):
    r = CM.evaluate(_us(tmp_path), part=US, mtbf_requirement={"years": 1e9, "scope": "per_chain", "source": "stated"})
    assert r["pass"] and "CDCM-MTBF-LOW" not in _codes(r) and r["mtbf_basis"] == "vivado_report_synchronizer_mtbf"


def test_usplus_requirement_missed_is_a_gate(tmp_path):
    r = CM.evaluate(_us(tmp_path), part=US, mtbf_requirement={"years": 1e300, "scope": "per_chain", "source": "stated"})
    assert not r["pass"] and "CDCM-MTBF-LOW" in _codes(r, "gate") and r["mtbf_target_years"] == 1e300


def test_usplus_system_scope_checks_the_overall_figure(tmp_path):
    d = _us(tmp_path)
    overall = CM.parse_mtbf((d / "mtbf_route.rpt").read_text())["overall_years"]
    assert overall is not None
    ok = CM.evaluate(d, part=US, mtbf_requirement={"years": overall / 10, "scope": "system"})
    bad = CM.evaluate(d, part=US, mtbf_requirement={"years": overall * 10, "scope": "system"})
    assert ok["pass"] and not bad["pass"] and {f["net"] for f in bad["findings"] if f["code"] == "CDCM-MTBF-LOW"} == {"overall"}


def test_usplus_requirement_with_no_report_cannot_pass(tmp_path):
    d = _us(tmp_path)
    (d / "mtbf_route.rpt").unlink()
    r = CM.evaluate(d, part=US, mtbf_requirement={"years": 1e9})
    assert not r["pass"] and "CDCM-MTBF-MISSING" in _codes(r, "gate")


def test_no_requirement_keeps_the_advisory_behaviour(tmp_path):
    r = CM.evaluate(_us(tmp_path), part=US, mtbf_target_years=1e300)
    assert r["pass"] and "CDCM-MTBF-LOW" in _codes(r, "advisory") and r["mtbf_requirement"] is None
    d = tmp_path / "nb"
    d.mkdir()
    (d / "bus_skew_route.rpt").write_text(NOBUS)
    r7 = CM.evaluate(d, part=A7)
    assert r7["pass"] and r7["mtbf_basis"] == "none"           # 7-series, no requirement: nothing to gate on


def test_7series_gates_on_settling_slack_and_says_there_is_no_mtbf(tmp_path):
    ok = CM.evaluate(_a7(tmp_path / "a"), part=A7, mtbf_requirement={"years": 1e9, "min_settling_ns": 4.0})
    assert ok["pass"] and ok["mtbf_basis"] == "settling_slack_per_stage" and ok["mtbf"] is None
    assert [s["slack_ns"] for s in ok["settling"]["stages"]] == [5.1, 4.8] and ok["settling"]["stages"][0]["requirement_ns"] == 6.4
    low = CM.evaluate(_a7(tmp_path / "b", b="3.100"), part=A7, mtbf_requirement={"years": 1e9, "min_settling_ns": 4.0})
    assert not low["pass"] and _codes(low, "gate") == {"CDCM-SETTLE-LOW"}
    viol = CM.evaluate(_a7(tmp_path / "c", b="-0.200", m="VIOLATED"), part=A7, mtbf_requirement={"years": 1e9})
    assert not viol["pass"]                                    # default floor 0: a violated stage fails


def test_7series_requirement_without_a_settling_report_cannot_pass(tmp_path):
    d = _a7(tmp_path)
    (d / "sync_settling_route.rpt").unlink()
    r = CM.evaluate(d, part=A7, mtbf_requirement={"years": 1e9})
    assert not r["pass"] and "CDCM-MTBF-MISSING" in _codes(r, "gate")


def test_7series_design_without_synchronisers_passes(tmp_path):
    d = _a7(tmp_path)
    (d / "sync_settling_route.rpt").write_text("FLOW-SETTLING no ASYNC_REG cells\n")
    r = CM.evaluate(d, part=A7, mtbf_requirement={"years": 1e9})
    assert r["pass"] and r["settling"]["none"] and r["settling"]["stages"] == []


def test_gate_reads_the_requirement_from_the_design_spec(tmp_path):
    design = tmp_path / "design"
    (design / "build" / "v").mkdir(parents=True)
    (design / "spec.yaml").write_text("mtbf_requirement: {years: 1.0e300, scope: per_chain, source: stated}\n")
    d = design / "build" / "v"
    shutil.copy(R105 / "m1_k26_attr" / "mtbf.rpt", d / "mtbf_route.rpt")
    (d / "bus_skew_route.rpt").write_text(NOBUS)
    r = gates._cdc_margin(d, None, {"part": US})
    assert r is not None and not r["pass"] and r["mtbf_requirement"]["years"] == 1e300
    (design / "spec.yaml").write_text("summary: none\n")
    assert gates._cdc_margin(d, None, {"part": US})["pass"]


# ---- recorded Vivado 2026.1 output on xck26 (results/251_ce_sync/raw): the same files the flow reads --------------------------------------------
REC = Path(__file__).parent / "fixtures" / "ce_sync_251"


def _rec(tmp: Path, cfg: str, *, a7: bool = False) -> Path:
    d = tmp / "build"
    d.mkdir(parents=True)
    (d / "bus_skew_route.rpt").write_text(NOBUS)
    shutil.copy(REC / cfg / "sync_settling_route.rpt", d / "sync_settling_route.rpt")
    if not a7:
        shutil.copy(REC / cfg / "mtbf.rpt", d / "mtbf_route.rpt")
    return d


def test_the_settling_parser_reads_a_real_report_timing_file():
    s = CM.parse_settling((REC / "ce_2_2_2.000" / "sync_settling_route.rpt").read_text())
    assert s["ok"] and not s["none"] and len(s["stages"]) == 1
    st = s["stages"][0]
    assert st["slack_ns"] == 3.598 and st["requirement_ns"] == 4.0 and "gen_stage[0]" in st["source"] and "gen_stage[1]" in st["dest"]
    x = CM.parse_settling((REC / "xpm_2_1_2.000" / "sync_settling_route.rpt").read_text())
    assert [(t["slack_ns"], t["requirement_ns"]) for t in x["stages"]] == [(1.48, 2.0)]


def test_vivado_credits_the_multicycle_so_the_gate_uses_its_figure(tmp_path):
    """Measured (results/251_ce_sync): the report's settling time for the clock-enabled chain (M = 2, 2 stages) is 5.15 ns against 2.92 ns for a 2-stage XPM chain at the same
    clock, and its MTBF 2.06e29 against 1.73e13 years; so the requirement gate reads Vivado's own figure for this block."""
    ce = CM.parse_mtbf((REC / "ce_2_2_2.000" / "mtbf.rpt").read_text())["chains"][0]
    xp = CM.parse_mtbf((REC / "xpm_2_1_2.000" / "mtbf.rpt").read_text())["chains"][0]
    assert (ce["settling_ns"], xp["settling_ns"]) == ("5.15", "2.92") and ce["mtbf_years"] == 2.06e29 and xp["mtbf_years"] == 1.73e13
    ok = CM.evaluate(_rec(tmp_path / "a", "ce_2_2_2.000"), part=US, mtbf_requirement={"years": 1e20, "scope": "per_chain"})
    assert ok["pass"] and ok["mtbf_basis"] == "vivado_report_synchronizer_mtbf"
    miss = CM.evaluate(_rec(tmp_path / "b", "ce_2_2_2.000"), part=US, mtbf_requirement={"years": 1e30, "scope": "per_chain"})
    assert not miss["pass"] and "CDCM-MTBF-LOW" in _codes(miss, "gate")
    # the same requirement, 1e20 years, that the 2-stage XPM chain misses and the clock-enabled chain meets
    assert not CM.evaluate(_rec(tmp_path / "c", "xpm_2_1_2.000"), part=US, mtbf_requirement={"years": 1e20})["pass"]


def test_the_7series_gate_on_a_real_settling_file(tmp_path):
    d = _rec(tmp_path, "ce_2_2_2.000", a7=True)
    assert CM.evaluate(d, part=A7, mtbf_requirement={"years": 1e9, "min_settling_ns": 3.0})["pass"]
    r = CM.evaluate(d, part=A7, mtbf_requirement={"years": 1e9, "min_settling_ns": 3.7})
    assert not r["pass"] and _codes(r, "gate") == {"CDCM-SETTLE-LOW"}
