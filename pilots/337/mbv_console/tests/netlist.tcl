# The grader's own build of the design under test (brief 337B1): synthesise the design's sources with the supplied processor's
# black box, fill it with the synthesised system, load the program into its block RAM and write a netlist of primitives for xsim.
# The design's Verilog therefore never runs in the simulator: a netlist has no $display, $finish, plusargs or hierarchical names.
#   vivado -mode batch -source netlist.tcl -tclargs <repo>/flow/softcpu/load_bram.tcl <sources list> <soc.dcp> <fw.words> <part> <out dir> <name:HB> ...
lassign $argv load_tcl list dcp words part out
set_param general.maxThreads 1
set_param synth.maxThreads 1
source $load_tcl
source [file join [file dirname [file normalize [info script]]] wiring.tcl]
set f [open $list r]
set sources [split [string trim [read $f]] "\n"]
close $f
foreach snap [lrange $argv 6 end] {
    lassign [split $snap :] name hb
    set gen [expr {$hb ? [list -generic HEARTBEAT_MS=$hb] : {}}]
    # a fresh project each time: read_checkpoint -cell leaves the checkpoint in the project, and the next synthesis would take it
    foreach s $sources { read_verilog -sv $s }
    synth_design -top mbv_console_top -part $part {*}$gen
    set cells [get_cells -quiet -hier -filter {REF_NAME == fda_mbv_soc && IS_BLACKBOX}]
    if {[llength $cells] != 1} { error "netlist.tcl: the design must instantiate the supplied module fda_mbv_soc exactly once, found [llength $cells] black box(es)" }
    fda_check_wiring [lindex $cells 0]                 ;# brief 337B2: the processor drives the pins
    read_checkpoint -cell [lindex $cells 0] $dcp
    fda_load_bram $words
    write_verilog -mode funcsim -force $out/$name.v
    close_project
}
puts "NETLIST-DONE"
