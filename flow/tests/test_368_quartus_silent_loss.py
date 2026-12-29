"""Brief 368: the Quartus flow stops when a constraint or an attribute is silently lost.

The property the gates stand for: what the SDC and the RTL asked for is either honoured and judged, or the build fails and says which command or attribute.
The report extracts below are SYNTHETIC, in Quartus's layout, with typed numbers (the licence does not allow publishing real ones). The seeded faults
they stand for are ``flow/quartus/proof/faults/f4`` to ``f19``; the last test judges their local builds where they exist.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from agent.graph import stages as ST  # noqa: E402
from flow.quartus import gates as QG  # noqa: E402
from flow.quartus import reports as QR  # noqa: E402
from flow.quartus import structure as QS  # noqa: E402

PASS = ROOT / "flow" / "tests" / "fixtures" / "quartus_351" / "pass"
FAULTS = ROOT / "flow" / "quartus" / "proof" / "faults"


def _table(title: str, head: list[str], *rows: list[str]) -> str:
    return "\n".join(["+---+", f"; {title} ;", "+---+", "; " + " ; ".join(head) + " ;", "+---+", *("; " + " ; ".join(r) + " ;" for r in rows), "+---+"]) + "\n"


EXC_HEAD = ["Status", "Exception Command", "From", "To", "Value"]
SKEW_HEAD = ["Name", "Slack", "Required Skew", "Actual Skew", "From Node", "To Node"]
NET_HEAD = ["Name", "Slack", "Required", "Actual", "From", "To", "Type"]


def _build(tmp: Path, sdc: str = "", sta_extra: str = "", map_extra: str = "", **reports: str) -> dict:
    tmp.mkdir(exist_ok=True)
    d = tmp / "build"
    shutil.copytree(PASS, d)
    for name, text in reports.items():
        (d / f"{name}.rpt").write_text(text)
    for name, extra in (("top.sta.rpt", sta_extra), ("top.map.rpt", map_extra)):
        (d / name).write_text((d / name).read_text() + extra + "\n")
    prep = json.loads((d / "prepare.json").read_text())
    (tmp / "design.sdc").write_text(sdc)
    prep["sdc"] = [str(tmp / "design.sdc")]
    (d / "prepare.json").write_text(json.dumps(prep))
    return QG.evaluate(d)


def _failed(r: dict) -> set[str]:
    return {k for k, v in r["gates"].items() if not v}


def _text(r: dict, gate: str) -> str:
    return " ".join((r["stages"]["post_route"].get("findings") or {}).get(gate) or [])


def test_the_passing_build_passes_the_new_gates(tmp_path):
    r = _build(tmp_path)
    for g in (QG.ATTRS, QG.HONOURED, QG.BOUNDS_MET, QG.BOUNDS_KEPT):
        assert r["gates"][g] is True, g


@pytest.mark.parametrize("line", [
    'Warning (332174): Ignored filter at design.sdc(7): MAX10_CLK2_50 could not be matched with a port',
    'Warning (332049): Ignored create_clock at design.sdc(7): Argument <targets> is an empty collection',
])
def test_an_ignored_constraint_fails_and_names_the_line(tmp_path, line):
    r = _build(tmp_path, sta_extra=line)
    assert _failed(r) == {QG.HONOURED}
    assert "design.sdc(7)" in _text(r, QG.HONOURED)


@pytest.mark.parametrize("name", ["max_skew", "net_delay", "exceptions"])
@pytest.mark.parametrize("text", ["", "garbage\n", "; Report Max Skew ;\n", "+---+\n; Net Delay ;\n+---+\n; Name ; Slack ;\n"])
def test_an_empty_or_cut_off_report_is_not_a_pass(tmp_path, name, text):
    r = _build(tmp_path, **{name: text})
    assert {QG.BOUNDS_MET, QG.BOUNDS_KEPT} <= _failed(r)


def test_a_delay_bound_the_analyser_does_not_list_fails(tmp_path):
    r = _build(tmp_path, sdc="set_max_delay -from [get_registers {a}] -to [get_registers {b}] 5\n")
    assert _failed(r) == {QG.BOUNDS_KEPT}


def test_one_of_two_skew_bounds_cut_is_found_from_the_map_report(tmp_path):
    r = _build(tmp_path, sdc="set_max_skew -from [get_registers {a}] -to [get_registers {b}] 5\nset_max_skew -from [get_registers {c}] -to [get_registers {d}] 5\n",
               map_extra='Warning (332182): No path is found satisfying assignment "set_max_skew -from [get_registers {c}] -to [get_registers {d}] 5.000 ". This assignment will be ignored.',
               max_skew=_table("Report Max Skew", SKEW_HEAD, ["set_max_skew", "4.000", "5.000", "1.000", "[get_registers {a}]", "[get_registers {b}]"]))
    assert _failed(r) == {QG.BOUNDS_KEPT}


def test_the_repair_instruction_is_not_cut_off():
    long = "design.sdc: " + "x" * 330 + " delete the cut, or the bound"
    why = ST._quartus_why({}, {"findings": {QG.BOUNDS_KEPT: [long]}}, QG.BOUNDS_KEPT)
    assert "delete the cut, or the bound" in why


def test_a_violated_skew_bound_fails_and_names_the_crossing(tmp_path):
    r = _build(tmp_path, sdc="set_max_skew -from [get_registers {a}] -to [get_registers {b}] 0.1\n",
               max_skew=_table("Report Max Skew", SKEW_HEAD, ["set_max_skew", "-0.500", "0.100", "0.600", "[get_registers {a}]", "[get_registers {b}]"]))
    assert _failed(r) == {QG.BOUNDS_MET}
    assert "set_max_skew from [get_registers {a}]" in _text(r, QG.BOUNDS_MET)


def test_a_violated_net_delay_fails(tmp_path):
    r = _build(tmp_path, sdc="set_net_delay -max -from [get_registers {a}] -to [get_registers {b}] 0.1\n",
               net_delay=_table("Net Delay", NET_HEAD, ["set_net_delay", "-0.400", "0.100", "0.500", "[get_registers {a}]", "[get_registers {b}]", "max"],
                                [" --", "-0.400", "0.100", "0.500", "a[0]", "b[0]", "max"]))
    assert _failed(r) == {QG.BOUNDS_MET} and "set_net_delay" in _text(r, QG.BOUNDS_MET)


def test_a_met_bound_passes(tmp_path):
    r = _build(tmp_path, sdc="set_max_skew -from [get_registers {a}] -to [get_registers {b}] 5\n",
               max_skew=_table("Report Max Skew", SKEW_HEAD, ["set_max_skew", "4.000", "5.000", "1.000", "[get_registers {a}]", "[get_registers {b}]"]))
    assert not _failed(r)


def test_a_bound_the_analyser_reports_nothing_for_fails(tmp_path):
    r = _build(tmp_path, sdc="set_net_delay -max -from [get_registers {a}] 1.0\n")
    assert _failed(r) == {QG.BOUNDS_MET}


@pytest.mark.parametrize("status,sdc,fails", [
    ("Fully overridden", "set_clock_groups -asynchronous -group {a} -group {b}\n", True),
    ("Invalid", "", True),
    ("Partially overridden", "set_false_path -from [get_registers {g[0]}] -to [get_registers {s[0]}]\n", True),
    ("Partially overridden", "set_clock_groups -asynchronous -group {a} -group {b}\n", True),
    ("Partially overridden", "set_false_path -to [get_ports {LEDR[*]}]\n", False),   # a tighter bound on some bits: not a cut
    ("Complete", "set_clock_groups -asynchronous -group {a} -group {b}\n", False),
])
def test_a_cut_delay_bound(tmp_path, status, sdc, fails):
    r = _build(tmp_path, sdc=sdc, exceptions=_table("Report Exceptions Summary", EXC_HEAD, [status, "set_max_delay", "[get_registers {g}]", "[get_registers {s}]", "10.0"]))
    assert _failed(r) == ({QG.BOUNDS_KEPT} if fails else set())
    if fails:
        assert "set_max_delay 10.0" in _text(r, QG.BOUNDS_KEPT)


def test_a_cut_skew_bound_fails_on_the_analysers_own_warning(tmp_path):
    r = _build(tmp_path, sta_extra='Warning (332182): No path is found satisfying assignment "set_max_skew -from a -to b 5.000 ". This assignment will be ignored.')
    assert _failed(r) == {QG.BOUNDS_KEPT}


@pytest.mark.parametrize("gone", ["constraint_checks.txt", "max_skew.rpt", "net_delay.rpt", "exceptions.rpt"])
def test_a_missing_constraint_report_is_a_failed_gate(tmp_path, gone):
    d = tmp_path / "build"
    shutil.copytree(PASS, d)
    (d / gone).unlink()
    r = QG.evaluate(d)
    assert {QG.BOUNDS_MET, QG.BOUNDS_KEPT} <= _failed(r)


def test_an_incomplete_report_set_is_a_failed_gate(tmp_path):
    d = tmp_path / "build"
    shutil.copytree(PASS, d)
    (d / "constraint_checks.txt").write_text("corners 3\n")
    assert QG.BOUNDS_MET in _failed(QG.evaluate(d))


def test_a_lost_attribute_fails_after_synthesis_and_async_reg_does_not(tmp_path):
    r = _build(tmp_path, map_extra='Warning (10335): Unrecognized synthesis attribute "ASYNC_REG" at ../shell/rtl/sync2.sv(14)')
    assert r["gates"][QG.ATTRS] is True
    r = _build(tmp_path / "b", map_extra='Warning (10335): Unrecognized synthesis attribute "DONT_TOUCH" at ../../rtl/x.sv(6)')
    assert _failed(r) == {QG.ATTRS}
    assert "DONT_TOUCH at x.sv line 6" in " ".join(r["stages"]["post_synth"]["structure"]["findings"][QG.ATTRS])


def test_design_assistant_rules_a102_and_a105_are_judged():
    log = "".join(f"Critical Warning (308019): (Critical) Rule {x}: text. Found 1 node(s) related to this rule.\n    Info (308011): Node \"q\"\n" for x in ("A102", "A105", "A106"))
    res = QS.judge(log + "Info (308006): finished\n", None, [])
    assert res["gates"][QS.STRUCTURE] is False
    assert [a["rule"] for a in res["advisories"]] == ["A106"]


def test_metastability_with_a_missing_figure_is_recorded_and_not_a_failure(tmp_path):
    # brief 458: whole sections, one per operating condition; the gate on the chains' MTBF is tested in test_458_quartus_crossings.py
    section = ("; Metastability Summary ;\nNumber of Synchronizer Chains Found: 2\nFraction of Chains for which MTBFs Could Not be Calculated: 0.500\n"
               "; Synchronizer Summary ;\n+---+\n; Source Node ; Synchronization Node ; Worst-Case MTBF (Years) ; Typical MTBF (Years) ; Included in Design MTBF ;\n+---+\n"
               "; a ; b ; Not Calculated ; Not Calculated ; No ;\n; c ; d ; Greater than 1 Billion ; Greater than 1 Billion ; Yes ;\n+---+\n"
               "Synchronizer Chain #1: typed\nSynchronizer Chain #2: typed\n")
    r = _build(tmp_path, metastability=section * 3)
    assert not _failed(r)
    assert r["stages"]["post_route"]["metastability"] == {"chains": 2, "uncomputed_fraction": 0.5}
    assert any(w["name"] == "synchroniser_mtbf_not_computed" for w in r["warnings"])


def test_the_new_gates_are_in_the_mapping():
    have = {m["quartus"] for m in QG.MAPPING}
    assert {QG.ATTRS, QG.HONOURED, QG.BOUNDS_MET, QG.BOUNDS_KEPT} <= have
    doc = (ROOT / "docs" / "quartus_back_end.md").read_text()
    for g in (QG.ATTRS, QG.HONOURED, QG.BOUNDS_MET, QG.BOUNDS_KEPT):
        assert g in doc, g


def test_the_repair_loop_gets_the_finding_and_the_right_role(tmp_path):
    r = _build(tmp_path, sta_extra="Warning (332174): Ignored filter at design.sdc(7): x could not be matched with a port")
    ok, why = ST._stage_pass(r, "post_route")
    assert not ok and "design.sdc(7)" in why[0]
    timing = next(s for s in ST.MACHINE if s.n == 6)
    assert ST.classify(timing, why) == "constraints"                           # stage 3, the constraints role
    r = _build(tmp_path / "a", map_extra='Warning (10335): Unrecognized synthesis attribute "fsm_safe_state" at ../x.sv(7)')
    ok, why = ST._stage_pass(r, "post_synth")
    assert not ok and "syn_encoding" in why[0]
    assert ST.classify(next(s for s in ST.MACHINE if s.n == 4), why) == "rtl"  # stage 2, the RTL role


def test_the_runner_makes_the_reports_after_the_timing_analyser():
    steps = (ROOT / "flow" / "quartus" / "steps.sh").read_text()
    assert steps.index('"$B/quartus_fit" "$top"') < steps.index('-t "$HERE/constraint_checks.tcl"')


#: seeded fault -> the gate that must fail (None: must pass)
EXPECT = {"f4_bound_cut_by_group": "delay_bounds_not_cut", "f5_skew_tight": "skew_and_net_delay_met", "f6_net_delay_tight": "skew_and_net_delay_met",
          "f7_sync_marking": "crossings_have_synchronisers", "f8_sync_stage_timing": "setup", "f9_sync_second_load": "crossings_have_synchronisers", "f10_clock_no_port": "constraints_honoured",
          "f11_ignored_names": "constraints_honoured", "f12_amd_attributes": "post_synth_attributes_honoured", "f13_init_async_clear": "no_critical_warnings",
          "f14_ram_read_init": None, "f15_da_self_clear": "post_synth_structure_rules_clean", "f16_da_async_pulse": "post_synth_structure_rules_clean",
          "f17_da_multi_pulse": "post_synth_structure_rules_clean", "f18_bound_cut_partly": "delay_bounds_not_cut", "f19_bound_refined": None}


def test_every_seeded_fault_has_a_directory():
    for name in EXPECT:
        assert (FAULTS / name / "build.yaml").is_file(), name


@pytest.mark.parametrize("name", sorted(EXPECT))
def test_local_fault_builds_meet_their_expectation(name):
    d = FAULTS / name / "build" / "base"
    if not (d / "constraint_checks.txt").is_file():
        pytest.skip("no local build")
    r = QG.evaluate(d)
    gate = EXPECT[name]
    if gate is None:
        assert r["pass"], _failed(r)
    else:
        assert gate in _failed(r)
