# paths.tcl: the pad path of a routed build (brief 304, analysis only: no new run of the design). Reports, for the routed checkpoint:
#   <out_prefix>_out.rpt / _in.rpt            setup, slow corner (report_timing -corner Slow), the paths to and from port JA1, full clock expanded
#   <out_prefix>_out_fast.rpt / _in_fast.rpt  the same at the fast corner (information only: the loop figure is a slow-corner figure on both sides)
#   <out_prefix>_hold_out.rpt / _hold_in.rpt  hold (min), slow corner
#   <out_prefix>.txt                          design-wide worst setup slack (the corner Vivado reports)
#   vivado -mode batch -source paths.tcl -tclargs <post_route.dcp> <out_prefix>
set dcp [lindex $argv 0]
set pre [lindex $argv 1]
open_checkpoint $dcp
set pad [get_ports JA1]
set wall [get_timing_paths -delay_type max -max_paths 1 -nworst 1 -sort_by slack]
set fh [open "${pre}.txt" w]
puts $fh "wns_all [get_property SLACK $wall]"
close $fh
report_timing -to $pad -delay_type max -corner Slow -path_type full_clock_expanded -max_paths 1 -nworst 1 -file "${pre}_out.rpt"
report_timing -from $pad -delay_type max -corner Slow -path_type full_clock_expanded -max_paths 1 -nworst 1 -file "${pre}_in.rpt"
report_timing -to $pad -delay_type max -corner Fast -path_type full_clock_expanded -max_paths 1 -nworst 1 -file "${pre}_out_fast.rpt"
report_timing -from $pad -delay_type max -corner Fast -path_type full_clock_expanded -max_paths 1 -nworst 1 -file "${pre}_in_fast.rpt"
report_timing -to $pad -delay_type min -corner Slow -path_type full_clock_expanded -max_paths 1 -nworst 1 -file "${pre}_hold_out.rpt"
report_timing -from $pad -delay_type min -corner Slow -path_type full_clock_expanded -max_paths 1 -nworst 1 -file "${pre}_hold_in.rpt"
close_design
