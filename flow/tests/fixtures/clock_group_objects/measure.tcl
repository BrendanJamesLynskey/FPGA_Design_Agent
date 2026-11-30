# brief 250: one clock-group naming fixture, out of context on xc7a100tcsg324-1.
#   vivado -mode batch -source measure.tcl -tclargs <flow dir> <fixture dir> <name> <out dir>
set_param general.maxThreads 1
set_param synth.maxThreads 1
lassign $argv flow_dir fx_dir name out
file mkdir $out
read_verilog -sv $fx_dir/rtl/cgo.sv
read_xdc $fx_dir/xdc/cgo.clocks.xdc
synth_design -top cgo -part xc7a100tcsg324-1 -mode out_of_context
read_xdc $fx_dir/xdc/$name.xdc
report_exceptions -file $out/exceptions_synth.rpt
report_exceptions -ignored -file $out/exceptions_ignored_synth.rpt
report_exceptions -coverage -file $out/exceptions_coverage_synth.rpt
report_clock_interaction -delay_type min_max -file $out/clock_interaction_synth.rpt
report_methodology -file $out/methodology_synth.rpt
report_timing_summary -max_paths 5 -file $out/timing_summary_synth.rpt
report_clocks -file $out/clocks_synth.rpt
puts "MEASURE-DONE $name"
