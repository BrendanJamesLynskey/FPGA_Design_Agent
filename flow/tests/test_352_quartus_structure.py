"""Brief 352, item 4: clock-crossing, reset and structure rules on a Quartus build, and what stays not judged. Written before the code.

Two sources, both from the design's own synthesis: Design Assistant, which refuses the MAX 10 family and is therefore run on the same sources mapped
to a family it supports (``flow/quartus/structure.py``), and the register fan-outs of the input pins on the real netlist. The texts below are
SYNTHETIC, in the tools' layout (the Quartus licence does not allow publishing test results)."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from flow.quartus import gates as QG
from flow.quartus import structure as S

ROOT = Path(__file__).resolve().parents[2]
PASS = ROOT / "flow" / "tests" / "fixtures" / "quartus_351" / "pass"
DONE = "Info (308006): Design Assistant information: finished post-synthesis analysis of current design -- generated 3 information messages and 0 warning messages\n"


def da(*rules: tuple[str, str, str]) -> str:
    out = ["Info: Running Quartus Prime Design Assistant"]
    for sev, rule, node in rules:
        out += [f"Warning (308000): ({sev}) Rule {rule}: a sentence about it. Found 1 node(s) related to this rule.", f'    Warning (308010): Node  "{node}" File: /x/a.sv Line: 3']
    return "\n".join(out) + "\nInfo (308044): (Information) Rule T102: Top nodes with the highest number of fan-outs.\n    Info (308011): Node  \"n\" File: /x/a.sv Line: 1\n" + DONE


def net(pins: dict[str, list[str]], regs: dict[str, list[str]], clears: dict[str, list[str]] | None = None) -> str:
    return "".join("\t".join([k, n, *v]) + "\n" for k, d in (("PIN", {**{p: [] for p in clears or {}}, **pins}), ("CLR", clears or {}), ("REG", regs)) for n, v in d.items()) + "END\n"


# ---- Design Assistant -----------------------------------------------------------------------------------------------------

def test_a_clean_run_has_no_violation_and_the_fan_out_listing_is_not_one():
    r = S.parse_design_assistant(da())
    assert r["analysed"] and r["violations"] == []


def test_a_refusal_is_not_a_clean_run():
    r = S.parse_design_assistant("Error (12595): Design Assistant information: Design Assistant does not support current family.\n")
    assert not r["analysed"] and "12595" in r["why"]


@pytest.mark.parametrize("sev, rule, gate", [("High", "D101", S.CDC), ("High", "D103", S.CDC), ("Medium", "R105", S.RESET), ("High", "R103", S.RESET),
                                             ("Critical", "C101", S.STRUCTURE), ("Critical", "A101", S.STRUCTURE), ("High", "A108", S.STRUCTURE)])
def test_each_judged_rule_fails_its_own_gate_only(sev, rule, gate):
    g = S.judge(da((sev, rule, "u_a|q")), net({}, {}), [])
    assert {k for k, ok in g["gates"].items() if not ok} == {gate}
    assert "u_a|q" in json.dumps(g["findings"][gate])


@pytest.mark.parametrize("rule", ["D102", "C103", "C104", "C106"])
def test_an_advisory_rule_is_recorded_and_fails_nothing(rule):
    g = S.judge(da(("Medium", rule, "n")), net({}, {}), [])
    assert all(g["gates"].values()) and g["advisories"][0]["rule"] == rule


# ---- R102 against what the netlist shows ------------------------------------------

CHAIN = {"ra[0]": ["ra[1]"], "ra[1]": ["c[0]", "c[1]"]}


def test_r102_is_recorded_only_when_the_netlist_shows_a_synchroniser():
    g = S.judge(da(("Medium", "R102", "KEY[0]")), net({}, CHAIN, {"KEY[0]": ["ra[1]", "ra[0]"]}), ["KEY[0]"])
    assert g["gates"][S.RESET] and g["advisories"][0]["rule"] == "R102"


def test_r102_fails_when_the_pin_clears_the_design_directly():
    regs = {f"c[{i}]": [f"c[{j}]" for j in range(i, 6)] for i in range(6)}
    g = S.judge(da(("Medium", "R102", "KEY[0]")), net({}, regs, {"KEY[0]": list(regs)}), ["KEY[0]"])
    assert not g["gates"][S.RESET] and not g["gates"][S.INPUTS]


def test_r102_fails_on_a_shift_register_cleared_by_the_pin():       # every register feeds one other, but no reset synchroniser is that long
    regs = {f"s[{i}]": [f"s[{i + 1}]"] for i in range(8)}
    g = S.judge(da(("Medium", "R102", "KEY[0]")), net({}, regs, {"KEY[0]": list(regs)}), ["KEY[0]"])
    assert not g["gates"][S.RESET]


# ---- asynchronous inputs on the real netlist ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("clears, regs, ok", [
    (["ra[0]", "ra[1]", "rb[0]", "rb[1]"], {**CHAIN, "rb[0]": ["rb[1]"], "rb[1]": ["d"]}, True),          # one reset chain per domain
    (["ra[0]", "ra[1]", "q"], {**CHAIN, "q": ["x"]}, False),                                             # and one register beside it, cleared by the raw pin
    (["q"], {"q": ["q", "LEDR[0]"]}, False),
])
def test_a_pin_that_clears_registers_must_meet_a_reset_synchroniser(clears, regs, ok):
    assert S.judge(da(), net({}, regs, {"KEY[0]": clears}), ["KEY[0]"], outputs=["LEDR[0]"])["gates"][S.INPUTS] is ok


@pytest.mark.parametrize("pins, regs, ok", [
    ({"SW[0]": ["s[0]"]}, {"s[0]": ["s[1]"], "s[1]": ["a", "b"]}, True),                                  # two flip-flops
    ({"SW[0]": []}, {}, True),                                                                          # wired to an output, nothing samples it
    ({"SW[0]": ["s[0]"]}, {"s[0]": ["s[0]", "s[1]"], "s[1]": ["a"]}, True),                                # a first stage with an enable holds itself
    ({"SW[0]": ["st[0]", "st[1]"]}, {"st[0]": ["st[0]", "st[1]"], "st[1]": ["st[1]", "LEDR[0]"]}, False),       # used as an enable, unsynchronised
    ({"SW[0]": ["s"]}, {"s": ["a", "b"]}, False),                                                          # one flip-flop, then two users
    ({"SW[0]": ["s"]}, {"s": ["LEDR[0]"]}, False),                                                         # one flip-flop, then a pin
    ({"SW[0]": ["s", "t"]}, {"s": ["x"], "t": ["t", "s", "u"]}, False),
])
def test_an_asynchronous_input_must_meet_a_two_register_chain(pins, regs, ok):
    g = S.judge(da(), net(pins, regs), list(pins), outputs=["LEDR[0]"])
    assert g["gates"][S.INPUTS] is ok
    if not ok:
        assert next(iter(pins)) in g["findings"][S.INPUTS][0]


def test_an_input_the_design_times_against_a_clock_is_not_an_asynchronous_input():
    assert S.async_ports("set_false_path -from [get_ports {KEY[*]}]\nset_input_delay -clock c 3 [get_ports {GPIO[1]}]\n", ["KEY[0]", "GPIO[1]", "SW[0]"], [r"SW\[\d+\]"]) == ["KEY[0]", "SW[0]"]


# ---- in gates.json ------------------------------------------------------------------------------------------------------------------

def build(tmp_path: Path) -> Path:
    d = tmp_path / "b"
    shutil.copytree(PASS, d)
    return d


def test_without_the_extra_reports_the_checks_are_not_judged_and_say_so(tmp_path):
    r = QG.evaluate(build(tmp_path))
    for g in S.GATES:
        assert g not in r["gates"] and g in r["not_judged"] and g in r["stages"]["post_synth"]["not_judged"]


def test_with_them_they_are_judged_and_the_vivado_names_stay_not_judged(tmp_path):
    d = build(tmp_path)
    (d / S.DA_LOG).write_text(da(("High", "D101", "lvl")))
    (d / S.NET_FILE).write_text(net({}, {}))
    r = QG.evaluate(d)
    assert r["gates"][S.CDC] is False and r["gates"][S.RESET] and r["first_failed_stage"] == "post_synth" and not r["pass"]
    assert "cdc_no_critical" in r["not_judged"] and S.CDC in r["not_judged"]["cdc_no_critical"]
    assert r["stages"]["post_synth"]["structure"]["findings"][S.CDC]


def test_a_refused_design_assistant_run_is_not_judged_with_its_reason(tmp_path):
    d = build(tmp_path)
    (d / S.DA_LOG).write_text("Error (12006): Node instance \"u\" instantiates undefined entity \"altpll\".\n")
    (d / S.NET_FILE).write_text(net({}, {}))
    r = QG.evaluate(d)
    assert S.CDC not in r["gates"] and "12006" in r["not_judged"][S.CDC] and r["gates"][S.INPUTS]


def test_the_supported_family_project_keeps_the_sources_and_drops_the_pins():
    qsf = ('set_global_assignment -name FAMILY "MAX 10"\nset_global_assignment -name DEVICE 10M50DAF484C7G\nset_global_assignment -name SYSTEMVERILOG_FILE /d/a.sv\n'
           "set_global_assignment -name SDC_FILE /d/a.sdc\nset_location_assignment PIN_P11 -to CLK\nset_instance_assignment -name IO_STANDARD \"3.3-V LVTTL\" -to CLK\n"
           'set_global_assignment -name INTERNAL_FLASH_UPDATE_MODE "SINGLE IMAGE WITH ERAM"\nset_parameter -name N 4\n')
    out = S.stand_in_qsf(qsf)
    assert f'FAMILY "{S.STAND_IN}"' in out and "10M50" not in out and "PIN_" not in out and "IO_STANDARD" not in out and "FLASH" not in out
    assert "/d/a.sv" in out and "/d/a.sdc" in out and "set_parameter -name N 4" in out


# ---- builds that stop early -----------------------------------------------------------------------------------------------------------

def test_a_build_stopped_after_synthesis_has_no_failed_later_stage(tmp_path):
    d = build(tmp_path)
    run = json.loads((d / "run.json").read_text())
    (d / "run.json").write_text(json.dumps({**run, "stop_after": "synth"}))
    for f in d.glob("top.*"):
        if not f.name.startswith("top.map"):
            f.unlink()
    shutil.copy(PASS / "top.sta.rpt", d / S.POST_MAP_STA)
    r = QG.evaluate(d)
    assert r["pass"] and not r["stages"]["post_route"]["ran"] and r["gates"]["post_synth_no_unconstrained_endpoints"]


def test_an_elaboration_is_the_rtl_stage(tmp_path):
    d = tmp_path / "b"
    d.mkdir()
    shutil.copy(PASS / "prepare.json", d)
    (d / "run.json").write_text(json.dumps({"exit_code": 0, "stop_after": "rtl"}))
    (d / S.ELAB_RPT).write_text("; Analysis & Elaboration Status ; Successful - Tue Dec 22 11:00:00 2026 ;\n")
    r = QG.evaluate(d)
    assert r["stages"]["rtl"]["ran"] and r["gates"] == {"rtl_elaboration_ok": True} and r["pass"] and not r["stages"]["post_synth"]["ran"]
    (d / S.ELAB_RPT).write_text("Error (10170): Verilog HDL syntax error at a.sv(21) near text: \"for\"\n; Analysis & Elaboration Status ; Failed - Tue Dec 22 11:00:00 2026 ;\n")
    r = QG.evaluate(d)
    assert not r["pass"] and r["first_failed_stage"] == "rtl" and r["errors"][0]["id"] == "10170"


# ---- the review's findings: evidence that is not whole is no pass ---------------------------------------------------------------------

@pytest.mark.parametrize("text", ["", "OUT\tLEDR[0]\n", "PIN\tSW[0]\n", "PIN\tSW[0]\nERR\tSW[0]\tno such port\nEND\n"])
def test_an_incomplete_fan_out_file_is_not_judged(text):
    g = S.judge(None, text, ["SW[0]"])
    assert S.INPUTS not in g["gates"] and g["not_judged"][S.INPUTS]


def test_the_query_script_writes_the_end_mark_last():
    tcl = (Path(S.__file__).parent / "async_inputs.tcl").read_text()
    assert tcl.index('puts $fh "END"') > tcl.rindex("REG $r") and tcl.index("ERR\\t$n") > 0


def test_a_false_path_through_a_variable_still_marks_the_input_asynchronous():
    sdc = "set x [get_ports {GPIO[0]}]\nset_false_path -from $x\n"
    assert S.async_ports(sdc, ["GPIO[0]", "GPIO[1]"], []) == ["GPIO[0]"]
