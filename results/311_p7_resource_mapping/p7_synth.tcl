# p7_synth.tcl (brief 311): out-of-context SYNTHESIS only (no placement, no routing) of one design; used for the UltraRAM question when no implementation slot was admitted.
#   vivado -mode batch -source p7_synth.tcl -tclargs <part> <top> <workdir> <clock_ns> <source.sv>...
set_param general.maxThreads 1
set_param synth.maxThreads 1
set_param chipscope.maxJobs 1
lassign $argv part top wd clock_ns
set srcs [lrange $argv 4 end]
file mkdir $wd
create_project -in_memory -part $part
read_verilog -sv $srcs
set f [open $wd/clock.xdc w]; puts $f "create_clock -period $clock_ns -name clk \[get_ports clk\]"; close $f
read_xdc -mode out_of_context $wd/clock.xdc
synth_design -top $top -part $part -mode out_of_context
report_utilization -file $wd/utilization_synth.rpt
set f [open $wd/done.txt w]; puts $f ok; close $f
