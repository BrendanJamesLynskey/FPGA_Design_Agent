# measure.tcl: brief 251. One configuration, out of context: synthesise, apply the flow's XPM rules and the block's own ce_sync rules, place, route, and
# write the reports the comparison needs.
#   vivado -mode batch -source measure.tcl -tclargs <repo root> <part> <kind: xpm|ce> <N> <M> <clk_b period ns> <out dir>
set root [lindex $argv 0]; set part [lindex $argv 1]; set kind [lindex $argv 2]; set n [lindex $argv 3]; set m [lindex $argv 4]
set pb [lindex $argv 5]; set out [lindex $argv 6]
set thr 1; if {[info exists ::env(FDA_VIVADO_THREADS)]} { set thr $::env(FDA_VIVADO_THREADS) }
set_param general.maxThreads $thr
set_param synth.maxThreads 1
file mkdir $out
source $root/flow/xpm_cdc.tcl
source $root/flow/cdc_paths.tcl
source $root/ip_lib/ce_sync/constraints/ce_sync.tcl
read_verilog $root/results/251_ce_sync/rig/mtbf251_top.v
read_verilog -sv $root/ip_lib/ce_sync/rtl/ce_sync.sv
synth_design -top mtbf251_top -part $part -mode out_of_context -generic KIND=$kind -generic N=$n -generic M=$m
create_clock -name clk_a -period 10.000 [get_ports clk_a]
create_clock -name clk_b -period $pb [get_ports clk_b]
set fh [open $out/metrics.txt w]
puts $fh "# measure.tcl v1 part=$part vivado=[version -short] kind=$kind N=$n M=$m clk_b=$pb"
set cem [get_property -quiet CE_SYNC_M [get_cells -quiet -hierarchical -filter {NAME =~ *gen_stage*st_reg*}]]
puts $fh "CE_SYNC_M property on stage cells after synthesis: '$cem'"
puts $fh "xpm rules: [apply_xpm_cdc_constraints]"
puts $fh "ce_sync instances constrained: [apply_ce_sync_constraints]"
report_exceptions -file $out/exceptions_synth.rpt
report_cdc -details -file $out/cdc_synth.rpt
cdc_dump_paths $out/cdc_paths_synth.rpt
opt_design
place_design
route_design
report_exceptions -file $out/exceptions_route.rpt
report_utilization -file $out/utilization.rpt
report_timing_summary -file $out/timing_summary.rpt
report_cdc -details -file $out/cdc.rpt
report_methodology -file $out/methodology.rpt
if {[catch {report_synchronizer_mtbf -file $out/mtbf.rpt} e]} { puts $fh "mtbf failed: $e" }
if {[catch {report_synchronizer_mtbf -verbose -file $out/mtbf_verbose.rpt} e]} { puts $fh "mtbf verbose failed: $e" }
set sync [get_cells -quiet -hierarchical -filter {ASYNC_REG == TRUE}]
puts $fh "ASYNC_REG cells: [llength $sync]"
if {[llength $sync] > 0} {
    report_timing -from $sync -to $sync -max_paths 2000 -nworst 1 -unique_pins -file $out/sync_settling_route.rpt
    report_timing -from $sync -to $sync -max_paths 2000 -nworst 1 -unique_pins -sort_by slack -file $out/sync_settling_sorted.rpt
}
write_checkpoint -force $out/routed.dcp
close $fh
