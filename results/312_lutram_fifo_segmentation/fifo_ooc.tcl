# fifo_ooc.tcl: brief 312 (309 item 2 again), out-of-context SYNTHESIS of fifo_top (an xpm_fifo_async) and flow/xpm_cdc.tcl's apply_xpm_cdc_constraints on it.
#   vivado -mode batch -source fifo_ooc.tcl -tclargs <repo root> <part> <block|distributed> <flow xpm_cdc.tcl to source> <out dir> [exc]
# [exc] "no" skips apply (the unconstrained baseline); anything else applies it. [grp] "nogrp" leaves out the asynchronous clock groups (so the FIFO exceptions are
# not overridden by them); anything else sets them, as the flow's own constraints do. Writes the apply result (or its error), the exception report and the
# methodology report to <out dir>.
set root [lindex $argv 0]; set part [lindex $argv 1]; set mem [lindex $argv 2]; set tclf [lindex $argv 3]; set out [lindex $argv 4]
set mode [expr {[llength $argv] > 5 ? [lindex $argv 5] : "yes"}]
set_param general.maxThreads 1
set_param synth.maxThreads 1
file mkdir $out
source $tclf
read_verilog -sv $root/results/309_pilot_stop_causes/xpm_fifo_ram/fifo_top.sv
if {$mem eq "block"} { set gen {-generic MEM=block -generic DEPTH=512} } else { set gen {-generic MEM=distributed -generic DEPTH=16} }
synth_design -top fifo_top -part $part -mode out_of_context {*}$gen
create_clock -name wr_clk -period 10.000 [get_ports wr_clk]
create_clock -name rd_clk -period 6.206 [get_ports rd_clk]
set grp [expr {[llength $argv] > 6 ? [lindex $argv 6] : "grp"}]
if {$grp ne "nogrp"} { set_clock_groups -asynchronous -group [get_clocks wr_clk] -group [get_clocks rd_clk] }
set fh [open $out/apply.txt w]
puts $fh "# fifo_ooc.tcl part=$part mem=$mem vivado=[version -short] mode=$mode"
puts $fh "ram cells: [llength [get_cells -quiet -hierarchical -filter {NAME =~ *xpm_fifo_base_inst/gen_sdpram.xpm_memory_base_inst/* && REF_NAME =~ RAM*}]] ([lsort -unique [get_property REF_NAME [get_cells -quiet -hierarchical -filter {NAME =~ *xpm_fifo_base_inst/gen_sdpram.xpm_memory_base_inst/* && REF_NAME =~ RAM*}]]])"
if {$mode ne "no"} {
    if {[catch {apply_xpm_cdc_constraints} msg]} { puts $fh "apply_xpm_cdc_constraints ERROR: $msg" } else { puts $fh "apply_xpm_cdc_constraints OK" }
}
close $fh
report_exceptions -file $out/exceptions.rpt
report_exceptions -ignored -file $out/exceptions_ignored.rpt
report_methodology -file $out/methodology.rpt
report_utilization -file $out/utilization.rpt
# brief 312 follow-up: the files flow/exceptions_check.py reads for stage "synth" (names as flow/build.tcl writes them), so it can be run on this folder
report_exceptions -file $out/exceptions_synth.rpt
report_exceptions -ignored -file $out/exceptions_ignored_synth.rpt
report_exceptions -coverage -file $out/exceptions_coverage_synth.rpt
report_methodology -file $out/methodology_synth.rpt
# brief 312: the timing of the paths through the RAM, so before and after can be compared. The paths end at the register behind the memory output (the FIFO's
# own read register); one path through a RAM output pin (a leaf O pin for distributed RAM, DOUTADOUT for block RAM) and the first path into that register.
set ramc [get_cells -quiet -hierarchical -filter {NAME =~ *xpm_fifo_base_inst/gen_sdpram.xpm_memory_base_inst/* && REF_NAME =~ RAM*}]
set rams [get_pins -quiet -of_objects $ramc -filter {DIRECTION == OUT && (REF_PIN_NAME == O || REF_PIN_NAME =~ DOUTADOUT*)}]
if {[llength $rams]} {
    set ends [get_pins -quiet -of_objects [get_cells -quiet -hierarchical -filter {NAME =~ *gen_rd_b*doutb_reg_reg*}] -filter {REF_PIN_NAME == D}]
    report_timing -through [lindex $rams 0] -to $ends -delay_type max -max_paths 1 -file $out/timing_through_ram.rpt
    report_timing -to $ends -delay_type max -max_paths 1 -file $out/timing_to_read_reg.rpt
}
