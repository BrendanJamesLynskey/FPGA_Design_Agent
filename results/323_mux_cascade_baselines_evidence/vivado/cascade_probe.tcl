# Brief 323: synthesise p323_cascade out of context, read the flow-written constraints, and show that the crossings through the cascade stay visible and that no generated clock lacks a master.
# usage: vivado -mode batch -source cascade_probe.tcl -tclargs <p323_cascade.v> <p323_cascade.xdc>
set_param general.maxThreads 1
set_param synth.maxThreads 1
read_verilog [lindex $argv 0]
synth_design -top p323_cascade -part xc7a35tcpg236-1 -mode out_of_context
read_xdc -unmanaged [lindex $argv 1]
puts "SECTION report_clocks"
report_clocks
puts "SECTION report_clock_interaction"
report_clock_interaction -delay_type min_max
puts "SECTION report_cdc"
report_cdc -details
puts "SECTION check_timing"
check_timing -verbose
puts "SECTION generated clocks and masters"
foreach c [get_clocks -filter {IS_GENERATED}] { puts "GEN [get_property NAME $c] master=[get_property MASTER_CLOCK $c] source_pin=[get_property SOURCE_PINS $c] period=[get_property PERIOD $c]" }
puts "SECTION report_exceptions"
report_exceptions -ignored
