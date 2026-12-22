"""Brief 351: the Quartus back end, part 2: report parsing and the gates. Written before the code (committed failing first).

The fixtures in ``flow/tests/fixtures/quartus_351/`` are SYNTHETIC (hand-written in Quartus's report layout; see their README): the
Quartus licence does not allow publishing real test results. The parsers were checked against real reports locally.

What the gates must do (the property they stand for: a Quartus build passes only when the same things a Vivado build is judged on hold,
and a check Quartus cannot make is shown as not judged, never as a pass):
* write ``gates.json`` in flow/gates.py's schema (``pass``, ``first_failed_stage``, ``gates``, ``warnings``, ``stages`` with ``ran``,
  ``gates``, ``pass``; ``timing``, ``utilization``, ``bitstream``), plus ``vendor: quartus`` and a ``not_judged`` map;
* keep the Vivado gate names where the meaning is the same (``setup``, ``hold``, ``pulse_width``, ``no_unconstrained_endpoints``,
  ``bitstream_present``) and add Quartus ones (``post_route_clocks_defined``, ``pins_assigned``, ``utilisation_within_device``,
  ``no_critical_warnings``, ``post_synth_analysis_ok``);
* fail each seeded fault on the named gate: a clock with no constraint, an impossible period, an unassigned top-level pin.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from flow.quartus import gates as QG  # noqa: E402
from flow.quartus import reports as QR  # noqa: E402

FIX = ROOT / "flow" / "tests" / "fixtures" / "quartus_351"
PASS = FIX / "pass"


def _copy(tmp: Path) -> Path:
    d = tmp / "build"
    shutil.copytree(PASS, d)
    return d


def _edit(f: Path, old: str, new: str) -> None:
    t = f.read_text()
    assert old in t, (f.name, old)
    f.write_text(t.replace(old, new))


# ---- parsers ----------------------------------------------------------------------------------------------------------------

def test_sta_summary_rows_by_corner_check_and_clock():
    rows = QR.parse_sta_summary((PASS / "top.sta.summary").read_text())
    assert len(rows) == 11
    r = rows[0]
    assert (r["corner"], r["check"], r["clock"], r["slack"], r["tns"]) == ("Slow 1200mV 85C Model", "Setup", "clk50", 11.0, 0.0)
    assert {x["check"] for x in rows} == {"Setup", "Hold", "Recovery", "Removal", "Minimum Pulse Width"}


def test_timing_worst_over_corners_in_the_vivado_keys():
    t = QR.timing_summary(QR.parse_sta_summary((PASS / "top.sta.summary").read_text()))
    assert t["wns_ns"] == 11.0 and t["tns_ns"] == 0.0          # setup and recovery together, worst corner
    assert t["whs_ns"] == 0.15 and t["ths_ns"] == 0.0          # hold and removal together, worst corner (fast 0 C here)
    assert t["wpws_ns"] == 9.0 and t["tpws_ns"] == 0.0
    assert t["timing_met"] is True


def test_fit_summary_used_and_available():
    f = QR.parse_fit_summary((PASS / "top.fit.summary").read_text())
    assert f["status"].startswith("Successful") and f["device"] == "10M50DAF484C7G" and f["family"] == "MAX 10"
    assert f["resources"]["Total logic elements"] == {"used": 1100, "available": 49760}
    assert f["resources"]["Total pins"] == {"used": 25, "available": 360}
    assert f["resources"]["Total memory bits"] == {"used": 0, "available": 1677312}
    assert "Total registers" not in f["resources"]            # no "/ available": not a device resource row
    u = QR.utilization(f)
    assert (u["le"], u["le_available"], u["ff"], u["iob"], u["iob_available"]) == (1100, 49760, 500, 25, 360)


def test_unconstrained_paths_summary():
    u = QR.parse_unconstrained((PASS / "top.sta.rpt").read_text())
    assert u["Unconstrained Clocks"] == (0, 0) and u["Unconstrained Output Port Paths"] == (0, 0) and len(u) == 6


def test_clocks_table():
    assert QR.parse_clocks((PASS / "top.sta.rpt").read_text()) == [{"name": "clk50", "type": "Base", "period_ns": 20.0, "targets": "MAX10_CLK1_50"}]


def test_messages_by_severity_and_id():
    text = ("Info: x\nWarning (10230): w\nCritical Warning (332012): Synopsys Design Constraints File file not found: 'a.sdc'.\n"
            "Critical Warning (169085): No exact pin location assignment(s) for 1 pins of 26 total pins. For the list of pins please refer to the I/O Assignment Warnings table in the fitter report\n"
            "    Info (169086): Pin DEBUG_OUT not assigned to an exact location on the device\n"
            "Error (12007): Top-level design entity \"x\" is undefined\n")
    cw = QR.messages(text, "Critical Warning")
    assert [m["id"] for m in cw] == ["332012", "169085"]
    assert [m["id"] for m in QR.messages(text, "Error")] == ["12007"]
    assert QR.unplaced_pins(text) == ["DEBUG_OUT"]


# ---- the gates ----------------------------------------------------------------------------------------------------------------

def test_a_clean_build_passes_in_the_vivado_schema(tmp_path):
    r = QG.evaluate(_copy(tmp_path))
    assert r["vendor"] == "quartus" and r["pass"] is True and r["first_failed_stage"] is None, r["gates"]
    for k in ("pass", "first_failed_stage", "gates", "warnings", "stages", "timing", "utilization", "bitstream", "top", "variant",
              "build_stamp", "sources_sha256", "not_judged", "quartus_version"):
        assert k in r, k
    assert set(r["stages"]) == {"rtl", "post_synth", "post_place", "post_route", "bitstream"}
    for name in ("setup", "hold", "pulse_width", "no_unconstrained_endpoints", "post_route_clocks_defined", "pins_assigned",
                 "utilisation_within_device", "no_critical_warnings", "post_synth_analysis_ok", "bitstream_present", "io_rules_clean",
                 "assembler_ok"):
        assert r["gates"][name] is True, name
    assert r["bitstream"]["file"] == "top.sof" and len(r["bitstream"]["sha256"]) == 64
    assert r["timing"]["wns_ns"] == 11.0 and r["utilization"]["le"] == 1100


def test_checks_quartus_cannot_make_are_listed_as_not_judged_never_as_passes(tmp_path):
    r = QG.evaluate(_copy(tmp_path))
    for name in ("drc_clean", "methodology_no_critical", "cdc_no_critical", "post_route_qor_assessment", "power_junction_ok",
                 "rtl_methodology_no_critical", "post_place_hold", "exceptions_clean", "io_timing_clean"):
        assert name in r["not_judged"] and r["not_judged"][name], name
        assert name not in r["gates"], name
    assert r["stages"]["rtl"]["ran"] is False and r["stages"]["post_place"]["ran"] is False
    assert r["stages"]["rtl"]["not_judged"]


def test_impossible_period_fails_setup(tmp_path):
    d = _copy(tmp_path)
    _edit(d / "top.sta.summary", "Type  : Slow 1200mV 85C Model Setup 'clk50'\nSlack : 11.000\nTNS   : 0.000",
          "Type  : Slow 1200mV 85C Model Setup 'clk50'\nSlack : -9.000\nTNS   : -400.000")
    _edit(d / "top.sta.rpt", "Info: Quartus Prime Timing Analyzer was successful",
          "Critical Warning (332148): Timing requirements not met\nInfo: Quartus Prime Timing Analyzer was successful")
    r = QG.evaluate(d)
    assert r["gates"]["setup"] is False and r["first_failed_stage"] == "post_route" and r["pass"] is False
    assert r["gates"]["hold"] is True
    assert r["timing"]["wns_ns"] == -9.0 and r["timing"]["timing_met"] is False


def test_a_clock_without_constraint_fails_clocks_defined_and_unconstrained(tmp_path):
    d = _copy(tmp_path)
    _edit(d / "top.sta.rpt", "; Unconstrained Clocks                              ; 0     ; 0    ;",
          "; Unconstrained Clocks                              ; 1     ; 1    ;")
    _edit(d / "top.sta.rpt", "Info: Quartus Prime Timing Analyzer was successful",
          "Warning (332060): Node: MAX10_CLK2_50 was determined to be a clock but was found without an associated clock assignment.\n"
          "Info: Quartus Prime Timing Analyzer was successful")
    r = QG.evaluate(d)
    assert r["gates"]["post_route_clocks_defined"] is False and r["gates"]["no_unconstrained_endpoints"] is False
    assert "MAX10_CLK2_50" in json.dumps(r["stages"]["post_route"]["clocks"]["undefined"])


def test_no_user_clock_at_all_fails_clocks_defined(tmp_path):
    d = _copy(tmp_path)
    _edit(d / "top.sta.rpt", "Info: Quartus Prime Timing Analyzer was successful",
          "Critical Warning (332012): Synopsys Design Constraints File file not found: 'top.sdc'. A Synopsys Design Constraints File is required by the Timing Analyzer to get proper timing constraints. Without it, the Compiler will not properly optimize the design.\n"
          "Info (332142): No user constrained base clocks found in the design. Calling \"derive_clocks -period 1.0\"\n"
          "Info: Quartus Prime Timing Analyzer was successful")
    r = QG.evaluate(d)
    assert r["gates"]["post_route_clocks_defined"] is False and r["gates"]["no_critical_warnings"] is False


def test_an_unassigned_pin_fails_pins_assigned(tmp_path):
    d = _copy(tmp_path)
    _edit(d / "top.fit.rpt", "Info: Quartus Prime Fitter was successful",
          "Critical Warning (169085): No exact pin location assignment(s) for 1 pins of 26 total pins. For the list of pins please refer to the I/O Assignment Warnings table in the fitter report\n"
          "    Info (169086): Pin DEBUG_OUT not assigned to an exact location on the device\n"
          "Info: Quartus Prime Fitter was successful")
    r = QG.evaluate(d)
    assert r["gates"]["pins_assigned"] is False and r["stages"]["post_route"]["pins"]["unplaced"] == ["DEBUG_OUT"]
    # the generator's own list is a second, independent witness
    d2 = _copy(tmp_path / "two")
    p = json.loads((d2 / "prepare.json").read_text())
    (d2 / "prepare.json").write_text(json.dumps({**p, "unassigned_ports": ["DEBUG_OUT"]}))
    assert QG.evaluate(d2)["gates"]["pins_assigned"] is False


def test_an_unplaced_pin_is_read_from_the_io_assignment_warnings_table(tmp_path):
    """Quartus 25.1std names the pin in the I/O Assignment Warnings table ("Missing location assignment"), not in a 169086 message."""
    d = _copy(tmp_path)
    _edit(d / "top.fit.rpt", "; LEDR[0]       ; Missing drive strength ;",
          "; LEDR[0]       ; Missing drive strength ;\n; DEBUG_OUT     ; Missing location assignment ;")
    r = QG.evaluate(d)
    assert r["stages"]["post_route"]["pins"]["unplaced"] == ["DEBUG_OUT"] and r["gates"]["pins_assigned"] is False


def test_utilisation_over_the_device_fails(tmp_path):
    d = _copy(tmp_path)
    _edit(d / "top.fit.summary", "Total pins : 25 / 360 ( 7 % )", "Total pins : 361 / 360 ( 100 % )")
    assert QG.evaluate(d)["gates"]["utilisation_within_device"] is False


def test_io_rules_summary_and_assignment_warnings():
    text = (PASS / "top.fit.rpt").read_text()
    assert QR.parse_io_rules(text) == {"Total I/O Rules": 30, "Number of I/O Rules Passed": 10, "Number of I/O Rules Failed": 0,
                                       "Number of I/O Rules Unchecked": 0, "Number of I/O Rules Inapplicable": 20}
    assert QR.io_assignment_warnings(text) == [{"pin": "LEDR[0]", "reason": "Missing drive strength"}]


def test_a_failed_io_rule_fails_io_rules_clean_and_assignment_warnings_are_recorded(tmp_path):
    d = _copy(tmp_path)
    r = QG.evaluate(d)
    assert r["gates"]["io_rules_clean"] is True
    assert any(w["name"] == "io_assignment_incomplete" and "LEDR[0]" in w["note"] for w in r["warnings"])   # recorded, not a gate
    _edit(d / "top.fit.rpt", "; Number of I/O Rules Failed       ; 0     ;", "; Number of I/O Rules Failed       ; 1     ;")
    assert QG.evaluate(d)["gates"]["io_rules_clean"] is False


def test_failed_synthesis_fails_its_stage_and_later_stages_did_not_run(tmp_path):
    d = _copy(tmp_path)
    _edit(d / "top.map.rpt", "Successful - Mon Jan  1 00:00:00 2001", "Failed - Mon Jan  1 00:00:00 2001")
    for f in ("top.fit.summary", "top.fit.rpt", "top.sta.summary", "top.sta.rpt", "top.asm.rpt", "top.sof"):
        (d / f).unlink()
    r = QG.evaluate(d)
    assert r["gates"]["post_synth_analysis_ok"] is False and r["first_failed_stage"] == "post_synth" and r["pass"] is False
    assert r["stages"]["post_route"]["ran"] is False


def test_a_missing_report_of_a_finished_build_fails_its_gate(tmp_path):
    d = _copy(tmp_path)
    (d / "top.sta.summary").unlink()                  # the fitter ran (fit.summary exists) but no timing summary: a gate that vanished
    r = QG.evaluate(d)
    assert r["pass"] is False and r["gates"]["setup"] is False


def test_an_assembler_error_is_named_and_fails_the_bitstream_stage(tmp_path):
    """The flow stops after a failed assembler, before the timing analyser: the gates name the error, not only the missing reports."""
    d = _copy(tmp_path)
    for f in ("top.sta.summary", "top.sta.rpt", "top.sof"):
        (d / f).unlink()
    _edit(d / "top.asm.rpt", "; Assembler Status      ; Successful - Mon Jan  1 00:00:00 2001 ;",
          "; Assembler Status      ; Failed - Mon Jan  1 00:00:00 2001     ;")
    _edit(d / "top.asm.rpt", "Info: Quartus Prime Assembler was successful. 0 errors, 0 warnings",
          "Error (14703): Invalid internal configuration mode for design with memory initialization\nError: Quartus Prime Assembler was unsuccessful. 1 error, 0 warnings")
    r = QG.evaluate(d)
    assert r["gates"]["assembler_ok"] is False and r["gates"]["bitstream_present"] is False
    assert any(e["id"] == "14703" for e in r["errors"])
    assert r["pass"] is False


def test_missing_sof_fails_bitstream_present(tmp_path):
    d = _copy(tmp_path)
    (d / "top.sof").unlink()
    r = QG.evaluate(d)
    assert r["gates"]["bitstream_present"] is False and r["first_failed_stage"] == "bitstream"


def test_cli_writes_gates_json_and_exit_status(tmp_path):
    d = _copy(tmp_path)
    assert QG.main([str(d), "--json", str(d / "gates.json")]) == 0
    assert json.loads((d / "gates.json").read_text())["pass"] is True
    (d / "top.sof").unlink()
    assert QG.main([str(d), "--json", str(d / "gates.json")]) == 1


def test_gate_mapping_table_covers_every_vivado_route_gate():
    """docs/quartus_back_end.md's mapping (QG.MAPPING) names every gate flow/gates.py can write at post_route, with its Quartus source
    or why it is not judged."""
    vivado_route = {"setup", "hold", "pulse_width", "no_unconstrained_endpoints", "drc_clean", "methodology_no_critical", "cdc_no_critical",
                    "post_route_qor_assessment", "power_junction_ok", "exceptions_clean", "io_timing_clean", "bitstream_present"}
    names = {m["vivado"] for m in QG.MAPPING if m["vivado"]}
    assert vivado_route <= names, vivado_route - names
    for m in QG.MAPPING:
        assert m["same_meaning"] in ("yes", "no", "partly", "n/a") and m["quartus_source"], m


# ---- real builds (local only: skipped without Quartus and a build of the proof designs) ---------------------------------------

QSH = Path.home() / "altera_lite" / "25.1std" / "quartus" / "bin" / "quartus_sh"
PROOF = ROOT / "flow" / "quartus" / "proof"


@pytest.mark.skipif(not QSH.is_file(), reason="Quartus Prime Lite is not installed on this machine")
@pytest.mark.parametrize("design,expect", [("de10_t1_dimmer_counter", None), ("de10_t1_gray_stepper", None), ("de10_t1_pattern_sequencer", None),
                                           ("de10_t1_debounce_bank", None),
                                           ("de10_t1_elevator_fsm", None), ("faults/f1_unconstrained_clock", "post_route_clocks_defined"),
                                           ("faults/f2_impossible_period", "setup"), ("faults/f3_unassigned_pin", "pins_assigned")])
def test_real_builds_meet_their_expectation(design, expect):
    g = PROOF / design / "build" / "base" / "gates.json"
    if not g.is_file():
        pytest.skip(f"{design} has not been built here (flow/run_vivado.sh {PROOF / design})")
    r = json.loads(g.read_text())
    if expect is None:
        assert r["pass"] is True, {k: v for k, v in r["gates"].items() if not v}
    else:
        assert r["pass"] is False and r["gates"][expect] is False
