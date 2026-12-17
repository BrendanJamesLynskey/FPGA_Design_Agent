# Brief 325: elaborate p325_gen (synth_design -rtl, as flow/build.tcl does for the rtl stage) and print the names Vivado gives the BUFG_GT in a labelled generate block.
set_param general.maxThreads 1
set_param synth.maxThreads 1
read_verilog -sv [lindex $argv 0]
synth_design -rtl -rtl_skip_ip -top p325_gen -part xck26-sfvc784-2LV-c
foreach c [get_cells -hierarchical *u_bufg_gt*] { puts "NAMED cell [get_property NAME $c] ref=[get_property REF_NAME $c]" }
foreach p [get_pins -hierarchical *u_bufg_gt/*] { puts "NAMED pin [get_property NAME $p]" }
foreach o {{u_clk_rd_buf.u_bufg_gt/O} {u_clk_rd_buf/u_bufg_gt/O}} {
  puts "NAMED lookup $o count=[llength [get_pins -quiet $o]]"
}
