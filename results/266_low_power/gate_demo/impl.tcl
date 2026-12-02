# Out-of-context build of pwr_demo for one MODE (0 free-running, 1 clock enable, 2 BUFGCE), xc7a100tcsg324-1, 50 MHz.
# usage: vivado -mode batch -nojournal -source impl.tcl -tclargs <MODE> <outdir>
set mode [lindex $argv 0]
set out [lindex $argv 1]
file mkdir $out
set_param general.maxThreads 1
set_param synth.maxThreads 1
read_verilog [file join [file dirname [info script]] pwr_demo.v]
synth_design -top pwr_demo -part xc7a100tcsg324-1 -mode out_of_context -generic MODE=$mode
create_clock -name clk -period 20.0 [get_ports clk]
opt_design
place_design
route_design
write_checkpoint -force $out/post_route.dcp
report_utilization -file $out/utilization.rpt
report_timing_summary -file $out/timing.rpt
exit
