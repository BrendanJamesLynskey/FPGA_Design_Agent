"""Brief 309 item 2 (t7): flow/xpm_cdc.tcl finds the clock and output pins of a block-RAM or distributed-RAM FIFO memory.

307 (p5 run 3, p4 run 2) met ``xpm_cdc: FIFO ...: no RAM clock or output pins found`` for an xpm_fifo_async in block RAM: the proc looked
for pins named CLK or WCLK, and a RAMB18/RAMB36 names its clocks CLKARDCLK and CLKBWRCLK. Run under tclsh with stubbed Vivado commands (no Vivado);
the Vivado measurement is in results/309_pilot_stop_causes."""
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
proc all_fanout {args} { return {dst_reg/D} }
proc all_fanin {args} { return {} }
proc report_exceptions {args} { return {} }
proc set_max_delay {args} { puts "SET set_max_delay $args" }
proc set_false_path {args} { puts "SET set_false_path $args" }
proc set_bus_skew {args} { puts "SET set_bus_skew $args" }
source %(tcl)s
apply_xpm_cdc_constraints
"""


def _run(tmp_path, key):
    tclsh = shutil.which("tclsh")
    if tclsh is None:
        pytest.skip("tclsh not installed")
    name, ref, pins = CELLS[key]
    # get_cells is asked twice (the REF_NAME filter selects RAM cells): the stub returns the cell for any xpm_fifo_base_inst query
    stub = tmp_path / "stub.tcl"
    stub.write_text(STUB % {"name": name, "ref": ref, "tcl": FLOW / "xpm_cdc.tcl",
                            "pinref": " ".join(f"{{{p}}} {{{r}}}" for p, (r, _d) in pins.items()),
                            "pindir": " ".join(f"{{{p}}} {{{d}}}" for p, (_r, d) in pins.items())})
    return subprocess.run([tclsh, str(stub)], capture_output=True, text=True)


@pytest.mark.parametrize("key", ["bram", "bram7", "lutram", "lutram1"])
def test_a_fifo_memory_in_block_or_distributed_ram_gets_its_clock_and_output_pins_found(tmp_path, key):
    p = _run(tmp_path, key)
    assert p.returncode == 0, p.stderr + p.stdout
    assert "no RAM clock or output pins found" not in p.stdout + p.stderr
    assert ("1 FIFO memories" in p.stdout) == key.startswith("lutram")
    assert ("1 block-RAM FIFO memories" in p.stdout) == key.startswith("bram")


def test_a_block_ram_gets_no_exception_because_no_path_crosses_it_and_distributed_ram_does(tmp_path):
    """Measured in Vivado 2026.1 (results/309_pilot_stop_causes): a set_max_delay from CLKBWRCLK is "Non-existent path" (ignored, which the exception gate
    reports) because a block RAM has no write-clock to output arc; report_methodology shows no TIMING-7 without it. Distributed RAM keeps its exception."""
    assert "SET set_max_delay" not in _run(tmp_path, "bram").stdout
    assert "SET set_max_delay" not in _run(tmp_path, "bram7").stdout
    out = _run(tmp_path, "lutram").stdout
    assert "WCLK" in next(x for x in out.splitlines() if x.startswith("SET set_max_delay"))
