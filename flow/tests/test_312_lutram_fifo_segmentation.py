"""Brief 312: the distributed-RAM FIFO exception in flow/xpm_cdc.tcl must not segment a path (Constraints 18-514).

309 measured (Vivado 2026.1, results/309_pilot_stop_causes) 8 critical warnings on xck26 and 12 on xc7a100t for a distributed-RAM xpm_fifo_async. Cause
(results/312_lutram_fifo_segmentation): ``all_fanout -from <RAM output pins> -endpoints_only`` also returns the RAM's own output pins that drive nothing (the
RAMS32 write-port read-back, an unused RAMD32 spare); as -to pins of a set_max_delay each is forced to be a timing endpoint, which segments the path.
The -to list must hold register pins only, none of the RAM cells' own pins. Run under tclsh with stubbed Vivado commands (no Vivado)."""
import shutil
import subprocess
from pathlib import Path

import pytest

FLOW = Path(__file__).resolve().parents[1]

# a stub netlist: one FIFO memory cell with its pins (name -> REF_PIN_NAME, DIRECTION)
CELLS = {
    "bram": ("f/xpm_fifo_base_inst/gen_sdpram.xpm_memory_base_inst/gen_wr_a.gen_word_narrow.mem_reg_bram_0", "RAMB36E2",
             {"CLKARDCLK": ("CLKARDCLK", "IN"), "CLKBWRCLK": ("CLKBWRCLK", "IN"), "DOUTADOUT[0]": ("DOUTADOUT[0]", "OUT"), "DINBDIN[0]": ("DINBDIN[0]", "IN")}),
    "bram7": ("f/xpm_fifo_base_inst/gen_sdpram.xpm_memory_base_inst/mem_reg", "RAMB36E1",
              {"CLKARDCLK": ("CLKARDCLK", "IN"), "CLKBWRCLK": ("CLKBWRCLK", "IN"), "DOUTADOUT[0]": ("DOUTADOUT[0]", "OUT")}),
    "lutram": ("f/xpm_fifo_base_inst/gen_sdpram.xpm_memory_base_inst/gen_wr_a.gen_word_narrow.mem_reg_0_15_0_5", "RAM32M16",
               {"WCLK": ("WCLK", "IN"), "DOUTA[0]": ("DOUTA[0]", "OUT"), "ADDRA[0]": ("ADDRA[0]", "IN")}),
    "lutram1": ("f/xpm_fifo_base_inst/gen_sdpram.xpm_memory_base_inst/mem_reg_0_63_0_0", "RAM64X1D",
                {"WCLK": ("WCLK", "IN"), "DPO": ("DPO", "OUT"), "A[0]": ("A[0]", "IN")}),
}

STUB = r"""
set ::exc_report {%(exc)s}
set ::cell_name {%(name)s}
set ::cell_ref %(ref)s
array set ::pinref {%(pinref)s}
array set ::pindir {%(pindir)s}
proc get_property {prop obj} { if {$prop eq "NAME"} { return $obj }; if {$prop eq "PERIOD"} { return 10.000 }; return {} }
proc get_cells {args} {
    if {[lsearch $args -hierarchical] >= 0 && [string match *xpm_fifo_base_inst* $args]} { return [list $::cell_name] }
    return {}
}
proc _pass {filter pin} {
    foreach alt [split $filter |] {
        set alt [string trim $alt "| "]
        if {$alt eq ""} continue
        if {[regexp {(\w+) == (\S+)} $alt -> prop val]} {
            if {$prop eq "REF_PIN_NAME" && $::pinref($pin) eq $val} { return 1 }
            if {$prop eq "DIRECTION" && $::pindir($pin) eq $val} { return 1 }
        }
    }
    return 0
}
proc get_pins {args} {
    set i [lsearch $args -filter]
    if {[lsearch $args -of_objects] < 0 || $i < 0} { return {} }
    set f [lindex $args [expr {$i + 1}]]
    set out {}
    foreach p [array names ::pinref] { if {[_pass $f $p]} { lappend out $p } }
    return [lsort $out]
}
proc get_clocks {args} { return clkw }
proc all_fanout {args} { return [list dst_reg/D ${::cell_name}/RAMH/O ${::cell_name}/RAMC_D1/O] }
proc all_fanin {args} { return {} }
proc report_exceptions {args} { return $::exc_report }
proc set_max_delay {args} { puts "SET set_max_delay $args" }
proc set_false_path {args} { puts "SET set_false_path $args" }
proc set_bus_skew {args} { puts "SET set_bus_skew $args" }
source %(tcl)s
apply_xpm_cdc_constraints
"""


def _run(tmp_path, key, exc=""):
    tclsh = shutil.which("tclsh")
    if tclsh is None:
        pytest.skip("tclsh not installed")
    name, ref, pins = CELLS[key]
    # get_cells is asked twice (the REF_NAME filter selects RAM cells): the stub returns the cell for any xpm_fifo_base_inst query
    stub = tmp_path / "stub.tcl"
    stub.write_text(STUB % {"exc": exc, "name": name, "ref": ref, "tcl": FLOW / "xpm_cdc.tcl",
                            "pinref": " ".join(f"{{{p}}} {{{r}}}" for p, (r, _d) in pins.items()),
                            "pindir": " ".join(f"{{{p}}} {{{d}}}" for p, (_r, d) in pins.items())})
    return subprocess.run([tclsh, str(stub)], capture_output=True, text=True)



def _max_delay_line(tmp_path, key):
    return next(x for x in _run(tmp_path, key).stdout.splitlines() if x.startswith("SET set_max_delay"))


@pytest.mark.parametrize("key", ["lutram", "lutram1"])
def test_the_distributed_ram_exception_ends_on_registers_only_not_on_the_rams_own_dangling_output_pins(tmp_path, key):
    line = _max_delay_line(tmp_path, key)
    assert "dst_reg/D" in line
    assert "RAMH/O" not in line and "RAMC_D1/O" not in line, line


@pytest.mark.parametrize("key", ["lutram", "lutram1"])
def test_the_distributed_ram_exception_is_still_written_from_the_write_clock_pins_with_the_write_clock_period(tmp_path, key):
    line = _max_delay_line(tmp_path, key)
    assert "-datapath_only" in line and "WCLK" in line and "10.000" in line


# report_exceptions as Vivado 2026.1 prints the flow's asynchronous clock groups (a row from the 312 records, results/312_lutram_fifo_segmentation)
GROUP_ROW = """Position  From                     Through         To                       Setup           Hold            Status
--------  -----------------------  --------------  -----------------------  --------------  --------------  -----------------
3         [get_clocks { clkw }]                  [get_clocks { clkw }]  clock_group     clock_group     
"""


@pytest.mark.parametrize("key", ["lutram", "lutram1"])
def test_no_fifo_memory_exception_when_set_clock_groups_already_makes_the_write_and_read_clocks_asynchronous(tmp_path, key):
    """With set_clock_groups the FIFO exception shows as "Totally overridden path by CG" in report_exceptions -ignored; flow/exceptions_check.py fails a row the flow
    wrote itself (EXC-IGNORED), so the exception is not written and the skip is logged on the xpm_cdc line."""
    out = _run(tmp_path, key, GROUP_ROW).stdout
    assert "SET set_max_delay" not in out, out
    assert "FIFO memories skipped" in out and "set_clock_groups" in out


@pytest.mark.parametrize("key", ["lutram", "lutram1"])
def test_the_fifo_memory_exception_is_kept_when_there_are_no_clock_groups(tmp_path, key):
    out = _run(tmp_path, key, "").stdout
    assert "SET set_max_delay" in out and "1 FIFO memories" in out


REC = FLOW.parent / "results" / "312_lutram_fifo_segmentation" / "records_followup"


@pytest.mark.parametrize("part", ["xck26-sfvc784-2LV-c", "xc7a100tcsg324-1"])
def test_recorded_real_vivado_reports_the_fifo_row_is_ignored_before_and_absent_after_with_clock_groups(part):
    """Real Vivado 2026.1 report_exceptions -ignored of the distributed-RAM FIFO with set_clock_groups, before (PR 441's file) and after the skip. The gate does not
    excuse the flow's own row, so before the skip it is a failing EXC-IGNORED; after, the row is not written."""
    import json
    import sys
    sys.path.insert(0, str(FLOW.parent))
    from flow import exceptions_check as ec

    def rows(tag):
        return ec.parse_exceptions((REC / f"{part}_distributed_{tag}_grp" / "exceptions_ignored_synth.rpt").read_text())
    fifo = lambda rs: [r for r in rs if "xpm_memory_base_inst" in json.dumps(r)]
    before, after = rows("before"), rows("after")
    assert len(fifo(before)) == 1 and not fifo(after)
    assert not ec.is_xpm_scoped_exception(fifo(before)[0], 0, {r["position"] for r in before})
    v = json.loads((REC / "gate_verdicts.json").read_text())
    assert v[f"{part}_distributed_before_grp"]["fifo_memory_row_failed"] and not v[f"{part}_distributed_after_grp"]["fifo_memory_row_failed"]
