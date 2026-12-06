# Brief 289 diagnosis: what HD.CLK_SRC does on a 7-series part and on the K26, block crc32_step, clock 4 ns. Batch:
#   vivado -mode batch -source diagnose.tcl -tclargs <part> <clk_src or none> <outdir> [place|route (default route)]
# Prints "diag:" lines: the property read back, the clock buffer cells, the insertion (STARTPOINT_CLOCK_DELAY) and the BUFG sites of the part.
set_param general.maxThreads 1
set_param synth.maxThreads 1
lassign $argv part clk_src outdir stage
if {$stage eq ""} { set stage route }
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
# the boundary budget as the flows set it (briefs 274 and 276): without it no path ends at an output port and the insertion cannot be read
source [file join [file dirname [info script]] ../../flow/ooc_boundary.tcl]
set ins0 [ooc_boundary clk 4.0 0.25 insertion]
opt_design
place_design
ooc_refine clk insertion
if {$stage eq "route"} { route_design; ooc_refine clk insertion }
puts "diag: clock buffer cells in design: [get_cells -quiet -hier -filter {REF_NAME =~ BUFG*}]"
puts "diag: clk port HD.CLK_SRC at the end = '[get_property HD.CLK_SRC [get_ports clk]]'"
puts "diag: insertion (ooc_insertion, as the flow reads it) [ooc_insertion clk] ns"
set p [lindex [get_timing_paths -quiet -delay_type max -max_paths 1] 0]
puts "diag: worst path SLACK [get_property SLACK $p] STARTPOINT_CLOCK_DELAY [get_property STARTPOINT_CLOCK_DELAY $p] ENDPOINT_CLOCK_DELAY [get_property ENDPOINT_CLOCK_DELAY $p]"
report_clock_networks -file $outdir/clock_networks.rpt
report_timing -delay_type max -max_paths 1 -file $outdir/worst.rpt
