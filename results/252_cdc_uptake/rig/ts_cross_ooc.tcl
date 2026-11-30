# ts_cross_ooc.tcl: brief 252, out-of-context SYNTHESIS of ip_lib/ts_cross on the xck26 (light synthesis: no place and route).
#   vivado -mode batch -source ts_cross_ooc.tcl -tclargs <repo root> <part> <STAGES> <W> <out dir>
set root [lindex $argv 0]; set part [lindex $argv 1]; set st [lindex $argv 2]; set w [lindex $argv 3]; set out [lindex $argv 4]
set_param general.maxThreads 1
set_param synth.maxThreads 1
file mkdir $out
source $root/flow/cdc_paths.tcl
source $root/ip_lib/ts_cross/constraints/ts_cross.tcl
read_verilog -sv $root/ip_lib/ts_cross/rtl/ts_cross.sv
synth_design -top ts_cross -part $part -mode out_of_context -generic STAGES=$st -generic W=$w
create_clock -name src_clk -period 10.000 [get_ports src_clk]
create_clock -name dst_clk -period 6.206 [get_ports dst_clk]
set fh [open $out/metrics.txt w]
puts $fh "# ts_cross_ooc.tcl v1 part=$part vivado=[version -short] STAGES=$st W=$w"
puts $fh "TS_CROSS data registers after synthesis: [llength [get_cells -quiet -hierarchical -filter {NAME =~ *data_reg* && TS_CROSS == data}]]"
puts $fh "ts_cross instances constrained: [apply_ts_cross_constraints]"
report_exceptions -file $out/exceptions_synth.rpt
report_cdc -details -file $out/cdc_synth.rpt
cdc_dump_paths $out/cdc_paths_synth.rpt
report_utilization -file $out/utilization.rpt
report_timing_summary -file $out/timing_summary.rpt
report_timing -from [get_cells -hierarchical -filter {NAME =~ *data_reg*}] -to [get_cells -hierarchical -filter {NAME =~ *acc_reg*}] -max_paths 1 -file $out/data_to_acc.rpt
report_timing -from [get_clocks dst_clk] -to [get_clocks dst_clk] -max_paths 1 -file $out/dst_internal.rpt
close $fh
