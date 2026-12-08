# paths.tcl: the 40 worst setup endpoints of a routed build (slack, start pin, end pin, logic levels), one line each (brief 296, analysis only: no new run of the design).
#   vivado -mode batch -source paths.tcl -tclargs <post_route.dcp> <out.txt>
set dcp [lindex $argv 0]
set out [lindex $argv 1]
open_checkpoint $dcp
set fh [open $out w]
puts $fh "# [file tail [file dirname [file dirname [file dirname $dcp]]]]: worst setup path per endpoint (slow corner), slack_ns start end levels"
foreach p [get_timing_paths -delay_type max -max_paths 40 -nworst 1 -unique_endpoints -sort_by slack] {
    puts $fh [format "%.3f %s %s %s" [get_property SLACK $p] [get_property STARTPOINT_PIN $p] [get_property ENDPOINT_PIN $p] [get_property LOGIC_LEVELS $p]]
}
close $fh
close_design
