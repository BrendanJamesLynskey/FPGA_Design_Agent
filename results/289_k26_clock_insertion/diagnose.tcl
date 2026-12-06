# Brief 289 diagnosis: what HD.CLK_SRC does on a 7-series part and on the K26, block crc32_step, clock 4 ns. Batch:
#   vivado -mode batch -source diagnose.tcl -tclargs <part> <clk_src or none> <outdir>
# Prints "diag:" lines: the property read back, the clock buffer cells, the insertion (STARTPOINT_CLOCK_DELAY) and the BUFG sites of the part.
set_param general.maxThreads 1
set_param synth.maxThreads 1
lassign $argv part clk_src outdir
file mkdir $outdir
create_project -in_memory -part $part
read_verilog -sv [glob [file normalize [file dirname [info script]]/../../ip_lib/crc32_step/rtl/*.sv]]
set f [open $outdir/clock.xdc w]; puts $f {create_clock -period 4.0 -name clk [get_ports clk]}; close $f
read_xdc -mode out_of_context $outdir/clock.xdc
synth_design -top crc32_step -part $part -mode out_of_context
puts "diag: part $part"
puts "diag: HD.CLK_SRC after synth = '[get_property HD.CLK_SRC [get_ports clk]]'"
set bs [lsort -dictionary [get_sites -quiet -filter {SITE_TYPE == BUFGCE}]]
if {[llength $bs]} { puts "diag: BUFGCE sites [lindex $bs 0] .. [lindex $bs end]; regions of a few: [lmap s [list [lindex $bs 0] [lindex $bs 24] [lindex $bs 48] [lindex $bs end]] {list $s [get_property CLOCK_REGION [get_sites $s]]}]" }
foreach t {BUFGCE BUFGCTRL BUFG} { puts "diag: sites of type $t: [llength [get_sites -quiet -filter "SITE_TYPE == $t"]] first [lrange [get_sites -quiet -filter "SITE_TYPE == $t"] 0 3]" }
if {$clk_src ne "none"} {
    if {[catch {set_property HD.CLK_SRC $clk_src [get_ports clk]} e]} { puts "diag: set_property refused: $e" }
    puts "diag: HD.CLK_SRC after set = '[get_property HD.CLK_SRC [get_ports clk]]'"
}
opt_design
place_design
route_design
puts "diag: clock buffer cells in design: [get_cells -quiet -hier -filter {REF_NAME =~ BUFG*}]"
puts "diag: clk port HD.CLK_SRC after route = '[get_property HD.CLK_SRC [get_ports clk]]'"
set p [lindex [get_timing_paths -quiet -delay_type max -max_paths 1 -from [get_pins -quiet -leaf -of_objects [get_nets clk] -filter {REF_PIN_NAME == C}] -to [all_registers -edge_triggered]] 0]
if {$p eq ""} { set p [lindex [get_timing_paths -quiet -delay_type max -max_paths 1 -from [get_pins -quiet -leaf -of_objects [get_nets clk] -filter {REF_PIN_NAME == C}]] 0] }
if {$p ne ""} {
    puts "diag: STARTPOINT_CLOCK_DELAY [get_property STARTPOINT_CLOCK_DELAY $p] ENDPOINT_CLOCK_DELAY [get_property ENDPOINT_CLOCK_DELAY $p] SLACK [get_property SLACK $p]"
} else { puts "diag: no reg-to-reg path" }
report_clock_networks -file $outdir/clock_networks.rpt
report_timing -delay_type max -max_paths 1 -file $outdir/worst.rpt
