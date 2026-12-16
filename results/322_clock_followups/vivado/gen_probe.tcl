# Brief 322: synthesise p322_gen out of context and print the names Vivado gives the mux in a generate block.
set_param general.maxThreads 1
set_param synth.maxThreads 1
read_verilog [lindex $argv 0]
synth_design -top p322_gen -part xc7a35tcpg236-1 -mode out_of_context
foreach c [get_cells -hierarchical *u_mux*] { puts "NAMED cell [get_property NAME $c] ref=[get_property REF_NAME $c]" }
foreach p [get_pins -hierarchical *u_mux/*] { puts "NAMED pin [get_property NAME $p]" }
foreach o {{g_mux[0].u_mux/O} {g_mux[0].u_mux/I0} {g_mux[0].u_mux/I1}} {
  puts "NAMED lookup $o count=[llength [get_pins -quiet $o]]"
}
puts "NAMED lookup_slash g_mux\[0\].u_mux count=[llength [get_cells -quiet {g_mux[0].u_mux}]]"
