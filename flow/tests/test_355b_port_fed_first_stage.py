"""Brief 355 B: a synchroniser whose first stage is fed only by ports the flow has already false-pathed gets no second false path from flow/xpm_cdc.tcl.

A switch debouncer built in December failed ``constraints_post_synth`` on a row the flow wrote itself: every xpm_cdc_single in it is fed by a switch or button,
known_post.xdc has ``set_false_path -from`` those ports, and the flow's own ``set_false_path -to`` the first stages was then "Totally overridden path by FP". Run under
tclsh with stubbed Vivado commands (no Vivado). What must still fail is here too: a design's own false path over a synchroniser keeps the rule in place, so the row
still reaches the exception gate."""
import shutil
import subprocess
from pathlib import Path

import pytest

from flow import exceptions_check as EC
from flow import known_constraints as KC

FLOW = Path(__file__).resolve().parents[1]
POST = ("# SW: slow\nset_input_delay -clock [get_clocks -of_objects [get_ports {CLK}]] 0.000 [get_ports {SW[*] BTNC}]\n"
        "set_false_path -from [get_ports {SW[*] BTNC}]\nset_false_path -to [get_ports {LED[*]}]\n")

STUB = r"""
array set ::starts {%(starts)s}
set ::ports {SW[0] SW[1] BTNC RX}
proc report_exceptions {args} { return {} }
proc get_property {prop obj} {
    if {$prop eq "CLASS"} { return [expr {[lsearch -exact $::ports $obj] >= 0 ? "port" : "pin"}] }
    if {$prop eq "PERIOD"} { return 10.000 }
    return $obj
}
proc get_ports {args} {
    set out {}
    foreach p $::ports { foreach pat [lindex $args end] { if {[string match [string map {[ \\[ ] \\]} $pat] $p]} { lappend out $p; break } } }
    return $out
}
proc get_cells {args} {
    if {[lsearch $args -of_objects] >= 0} { return {} }
    if {[string match {*syncstages_ff_reg?0?*} [lindex $args end]]} { return [lsort [array names ::starts]] }
    return {}
}
proc get_pins {args} {
    set out {}
    foreach c [lindex $args [expr {[lsearch $args -of_objects] + 1}]] { lappend out $c/D }
    return $out
}
proc get_clocks {args} { return {} }
proc all_fanin {args} { return $::starts([file dirname [lindex [lindex $args end] 0]]) }
proc all_fanout {args} { return {} }
foreach c {set_max_delay set_false_path set_bus_skew} { proc $c {args} "puts \"SET $c \$args\"" }
%(ports)s
source %(tcl)s
apply_xpm_cdc_constraints
"""


def _run(tmp_path, starts, ports):
    tclsh = shutil.which("tclsh")
    if tclsh is None:
        pytest.skip("tclsh not installed")
    f = tmp_path / "stub.tcl"
    f.write_text(STUB % {"starts": " ".join(f"{{{k}}} {{{v}}}" for k, v in starts.items()), "tcl": FLOW / "xpm_cdc.tcl",
                         "ports": "set flow_false_from [list " + " ".join(f"{{{p}}}" for p in ports) + "]" if ports is not None else ""})
    r = subprocess.run([tclsh, str(f)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
    return r.stdout


def _false_paths_to(out):
    return [x.split(" -to ", 1)[1].strip("{} ") for x in out.splitlines() if x.startswith("SET set_false_path -to ")]


A, B = "a/syncstages_ff_reg[0]", "b/syncstages_ff_reg[0]"
OURS = ["SW[*]", "BTNC"]


def test_a_first_stage_fed_only_by_false_pathed_ports_gets_no_second_false_path(tmp_path):
    out = _run(tmp_path, {A: "SW[0]", B: "SW[1] BTNC"}, OURS)
    assert "SET set_false_path" not in out
    assert "false path to 0 first stages" in out and "2 first stages skipped" in out


def test_a_first_stage_fed_by_a_register_keeps_its_false_path_beside_a_skipped_one(tmp_path):
    out = _run(tmp_path, {A: "SW[0]", B: "src_reg/C"}, OURS)
    assert _false_paths_to(out) == [f"{B}/D"]
    assert "false path to 1 first stages" in out and "1 first stages skipped" in out


@pytest.mark.parametrize("starts", ["SW[0] src_reg/C", "RX", "SW[0] RX", ""], ids=["port and register", "a port that is not false-pathed", "two ports, one not", "no start point"])
def test_a_first_stage_with_any_other_start_point_keeps_its_false_path(tmp_path, starts):
    assert _false_paths_to(_run(tmp_path, {A: starts}, OURS)) == [f"{A}/D"]


@pytest.mark.parametrize("ports", [None, []])
def test_with_no_list_the_rule_is_written_as_before(tmp_path, ports):
    assert _false_paths_to(_run(tmp_path, {A: "SW[0]"}, ports)) == [f"{A}/D"]


@pytest.mark.parametrize("line", ["", "set_false_path -from [get_ports {UART_RX}]", "set_false_path -to [get_ports {LED[*]}]", "set_false_path -from [get_ports SW[*]] -to [get_ports LED[0]]",
                                  "set_false_path -from [get_cells cfg_reg*] -to [get_cells x_reg*]", "# set_false_path -from [get_ports SW[*]]"])
def test_the_list_is_the_flows_own_input_ports(line):
    assert KC.flow_false_from(POST, [("design.xdc", "create_clock -period 10 [get_ports CLK]\n" + line + "\n")]) == ["SW[*]", "BTNC"]


@pytest.mark.parametrize("line", ["set_false_path -from [get_ports {SW[*]}]", "set_false_path -from [get_ports SW*]", "set_false_path -from [get_ports {RX BTNC}]",
                                  "set_false_path -to [get_pins u_sync/syncstages_ff_reg[0]/D]", "set_false_path -to [get_cells -hier *syncstages_ff_reg[0]*]",
                                  "set_false_path -from [all_inputs]", "set_false_path -from $async_in", "set_false_path -from [get_ports $p]",
                                  "set_false_path -from [get_ports -filter {DIRECTION == IN}]", "set_false_path -through [get_nets sw_i]", "set_false_path -from [get_clocks a] -to [get_clocks b]",
                                  "foreach p {SW[0] SW[1]} { set_false_path -from [get_ports $p] }", "source more.tcl", "set_false_path -setup"])
def test_a_false_path_of_the_design_that_could_reach_a_synchroniser_keeps_the_rule(line):
    assert KC.flow_false_from(POST, [("design.xdc", line + "\n")]) == []


def test_with_no_port_false_path_of_the_flow_there_is_no_list():
    assert KC.flow_false_from("", []) == [] and KC.flow_false_from("set_false_path -to [get_ports {LED[*]}]\n", []) == []


def test_the_exception_gate_is_unchanged_a_flow_rule_overridden_by_a_false_path_still_fails(tmp_path):
    """The gate was not relaxed: the December row, judged as it was."""
    head = "Position  From                     Through         To                       Setup           Hold            Status\n" + \
           "--------  -----------------------  --------------  -----------------------  --------------  --------------  -------------------------------\n"
    row = '10        *                        *               [get_pins { a/D }]       false           false           Totally overridden path by FP 8\n'
    rows = EC.parse_exceptions("Exceptions Report\n" + head + row)
    assert rows[0]["position"] == 10 and not EC.is_xpm_scoped_exception(rows[0], 9, {10})
