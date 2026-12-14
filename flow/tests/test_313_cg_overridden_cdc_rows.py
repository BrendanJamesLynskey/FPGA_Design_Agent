"""Brief 313: the flow's own synchroniser and Gray-pointer exceptions (flow/xpm_cdc.tcl) must not be written when set_clock_groups already makes the two clocks asynchronous.

312 did this for the FIFO-memory exception. In the same real-Vivado runs (results/312_lutram_fifo_segmentation/records_followup) report_exceptions -ignored still listed five
rows the flow wrote itself, "Totally overridden path by CG": row 4 (set_false_path to the first synchroniser stage of an xpm_cdc_single / sync_rst) and rows 5, 7, 9, 11
(set_max_delay -datapath_only of the xpm_cdc_gray pointer crossings). flow/exceptions_check.py fails such a row (EXC-IGNORED). Run under tclsh with stubbed Vivado
commands (no Vivado): one synchroniser cell and one Gray instance, each with a source clock and a destination clock."""
import shutil
import subprocess
from pathlib import Path

import pytest

FLOW = Path(__file__).resolve().parents[1]

STUB = r"""
set ::exc_report {%(exc)s}
array set ::clk {%(clk)s}
proc get_property {prop obj} {
    if {$prop eq "NAME"} { return $obj }
    if {$prop eq "PERIOD"} { return [expr {$obj eq "clkw" ? 10.000 : 6.206}] }
    return {}
}
proc _iscell {x} { return [expr {![regexp {/(D|C|Q)$} $x]}] }
proc _cellof {x} { return [expr {[_iscell $x] ? $x : [file dirname $x]}] }
proc get_cells {args} {
    set i [lsearch $args -of_objects]
    if {$i >= 0} {
        set out {}
        foreach x [lindex $args [expr {$i + 1}]] { if {[info exists ::clk([_cellof $x])]} { lappend out [_cellof $x] } }
        return $out
    }
    set f [lindex $args end]
    if {[string match {*syncstages_ff_reg?0?*} $f]} { return {s/syncstages_ff_reg[0]} }
    if {[string match {*dest_graysync_ff_reg?0?*} $f]} { return {g/dest_graysync_ff_reg[0][0]} }
    return {}
}
proc get_pins {args} {
    set i [lsearch $args -of_objects]
    set f [lindex $args end]
    set out {}
    foreach c [lindex $args [expr {$i + 1}]] {
        set c [_cellof $c]
        if {[string match {*REF_PIN_NAME == D*} $f]} { lappend out $c/D }
        if {[string match {*REF_PIN_NAME == C*} $f]} { lappend out $c/C }
    }
    return $out
}
proc get_clocks {args} {
    set i [lsearch $args -of_objects]
    if {$i < 0} { return {} }
    set out {}
    foreach p [lindex $args [expr {$i + 1}]] { if {[info exists ::clk([_cellof $p])] && $::clk([_cellof $p]) ne ""} { lappend out $::clk([_cellof $p]) } }
    return $out
}
proc all_fanin {args} { return [expr {[lsearch $args {s/syncstages_ff_reg[0]/D}] >= 0 ? {src_s/Q} : {src_g/Q}}] }
proc all_fanout {args} { return {} }
proc report_exceptions {args} { return $::exc_report }
proc set_max_delay {args} { puts "SET set_max_delay $args" }
proc set_false_path {args} { puts "SET set_false_path $args" }
proc set_bus_skew {args} { puts "SET set_bus_skew $args" }
source %(tcl)s
apply_xpm_cdc_constraints
"""

# report_exceptions as Vivado 2026.1 prints the flow's asynchronous clock groups (two rows from the 312 records)
GROUP_ROWS = """Position  From                     Through         To                       Setup           Hold            Status
--------  -----------------------  --------------  -----------------------  --------------  --------------  -----------------
3         [get_clocks { clkw }]                  [get_clocks { clkr }]  clock_group     clock_group     
4         [get_clocks { clkr }]                  [get_clocks { clkw }]  clock_group     clock_group     
"""

# source cells in clkw, destination cells in clkr (the clocks the groups cover)
SAME = {"s/syncstages_ff_reg[0]": "clkr", "src_s": "clkw", "g/dest_graysync_ff_reg[0][0]": "clkr", "src_g": "clkw"}
# the destination clock is in no group with the source clock (a third clock)
OTHER = {"s/syncstages_ff_reg[0]": "clkx", "src_s": "clkw", "g/dest_graysync_ff_reg[0][0]": "clkx", "src_g": "clkw"}
# a source that has no clock (an input port): the pair cannot be shown to be grouped
PORT = {"s/syncstages_ff_reg[0]": "clkr", "src_s": "", "g/dest_graysync_ff_reg[0][0]": "clkr", "src_g": ""}


def _run(tmp_path, clk, exc=""):
    tclsh = shutil.which("tclsh")
    if tclsh is None:
        pytest.skip("tclsh not installed")
    stub = tmp_path / "stub.tcl"
    stub.write_text(STUB % {"exc": exc, "tcl": FLOW / "xpm_cdc.tcl", "clk": " ".join(f"{{{k}}} {{{v}}}" for k, v in clk.items())})
    r = subprocess.run([tclsh, str(stub)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr + r.stdout
    return r.stdout


def test_no_synchroniser_false_path_and_no_gray_max_delay_when_the_clocks_are_already_in_async_groups(tmp_path):
    out = _run(tmp_path, SAME, GROUP_ROWS)
    assert "SET set_false_path" not in out, out
    assert "SET set_max_delay" not in out, out


def test_the_skips_are_logged_on_the_xpm_cdc_line(tmp_path):
    out = _run(tmp_path, SAME, GROUP_ROWS)
    line = next(x for x in out.splitlines() if x.startswith("xpm_cdc: false path to"))
    assert "skipped" in line and "set_clock_groups" in line
    assert "false path to 0 first stages, 0 Gray instances" in line, line


def test_the_gray_bus_skew_bound_is_kept_because_a_clock_group_does_not_bound_skew(tmp_path):
    out = _run(tmp_path, SAME, GROUP_ROWS)
    assert "SET set_bus_skew" in out, out


def test_both_exceptions_are_written_when_there_are_no_clock_groups(tmp_path):
    out = _run(tmp_path, SAME, "")
    assert "SET set_false_path" in out and "SET set_max_delay -datapath_only" in out, out
    assert "false path to 1 first stages, 1 Gray instances" in out


def test_both_exceptions_are_written_when_the_destination_clock_is_not_in_a_group_with_the_source_clock(tmp_path):
    out = _run(tmp_path, OTHER, GROUP_ROWS)
    assert "SET set_false_path" in out and "SET set_max_delay -datapath_only" in out, out


def test_both_exceptions_are_written_when_a_source_has_no_clock(tmp_path):
    out = _run(tmp_path, PORT, GROUP_ROWS)
    assert "SET set_false_path" in out and "SET set_max_delay -datapath_only" in out, out
