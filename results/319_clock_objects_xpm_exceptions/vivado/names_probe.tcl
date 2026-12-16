# Brief 319: do the objects the flow writes resolve to clocks? Arguments: <dcp> (a post-synthesis checkpoint of p319_mux)
open_checkpoint [lindex $argv 0]
foreach {label obj} {mmcm_clkout0 {get_clocks -of_objects [get_pins {u_mmcm/CLKOUT0}]} mux_O {get_clocks -of_objects [get_pins {u_mux/O}]} mux_I1 {get_clocks -of_objects [get_pins {u_mux/I1}]}} {
  set r [eval $obj]
  puts "NAMED [lindex $argv 0] $label count=[llength $r] clocks=[lsort $r]"
}
