# placement_id.tcl: dump the placement (and, when asked, the routing) of the open design for flow/placement_id.py (brief 284).
#
#   source flow/placement_id.tcl; placement_fingerprint <file> [routed 0|1]
#
# Writes "M <key> <value>" header lines (setup WNS of the worst path, whether routing follows, milliseconds spent writing), then one
# line per placed primitive cell ("C <cell> <LOC> <BEL>") and, with routed 1, one per routed net ("N <net> <ROUTE>", top segment only,
# as result_hash.tcl). flow/placement_id.py hashes the lines independently of their order (the same line hash as flow/result_hash.py),
# records the hashes, the cell count and the WNS, and then removes the dump. Reads properties only; changes nothing in the design.
# Call it after place_design (and phys_opt_design) and again after route_design: the closure search and the placement-setting
# comparisons (248, 178) use the hash to tell whether two "placements" are the same placement.

proc placement_fingerprint {file {routed 0}} {
    set t0 [clock milliseconds]
    set wns NA
    if {![catch {set p [get_timing_paths -quiet -max_paths 1 -delay_type max]}] && [llength $p]} {
        set s [get_property SLACK [lindex $p 0]]
        if {$s ne ""} { set wns $s }
    }
    set fh [open $file w]
    puts $fh "M wns_ns $wns"
    puts $fh "M routed $routed"
    set cells [get_cells -hierarchical -quiet -filter {IS_PRIMITIVE && STATUS != UNPLACED}]
    for {set i 0} {$i < [llength $cells]} {incr i 5000} {
        set chunk [lrange $cells $i [expr {$i + 4999}]]
        foreach c $chunk loc [get_property LOC $chunk] bel [get_property BEL $chunk] {
            puts $fh "C $c $loc $bel"
        }
    }
    if {$routed} {
        set nets [get_nets -hierarchical -quiet -filter {ROUTE_STATUS != NOLOADS}]
        for {set i 0} {$i < [llength $nets]} {incr i 2000} {
            set top {}
            foreach n [lrange $nets $i [expr {$i + 1999}]] p [get_property PARENT [lrange $nets $i [expr {$i + 1999}]]] {
                if {$n eq $p} { lappend top $n }
            }
            if {[llength $top]} {
                foreach n $top r [get_property ROUTE $top] { puts $fh "N $n $r" }
            }
        }
    }
    puts $fh "M dump_ms [expr {[clock milliseconds] - $t0}]"
    close $fh
}
