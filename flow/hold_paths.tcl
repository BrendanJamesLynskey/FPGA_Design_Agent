# hold_paths.tcl (brief 531): every path that fails hold in the open, placed design, for flow/gates.py (gate post_place_hold).
#   source flow/hold_paths.tcl; hold_dump_paths <out file>
# PATH|<pin/inside>|<slack>|<from>|<to>     pin: the path starts or ends at a port of the device
# CAP|<n>                                   the list is longer than <n> and was cut
# ERROR|<message>
# The header is "# hold_paths v1" and the last line "# end". Written in full only when the worst hold slack is at or under the gate's limit (-0.5 ns): else
# there is no question to answer. One path is listed for each endpoint; a worse path from a pin would hide one from a register to the same
# endpoint, so the paths between registers, RAMs and DSPs are asked for by themselves as well.

proc hold__class {p} {
    foreach prop {STARTPOINT_PIN ENDPOINT_PIN} {
        set o [get_property -quiet $prop $p]
        if {$o ne "" && [get_property -quiet CLASS $o] eq "port"} { return pin }
    }
    return inside
}

proc hold__put {f p seen_} {
    upvar 1 $seen_ seen
    set line "PATH|[hold__class $p]|[get_property SLACK $p]|[get_property STARTPOINT_PIN $p]|[get_property ENDPOINT_PIN $p]"
    if {![info exists seen($line)]} { puts $f $line; set seen($line) 1 }
}

proc hold_dump_paths {out {limit -0.5} {cap 20000}} {
    set f [open $out w]
    puts $f "# hold_paths v1"
    if {[catch {
        set worst [lindex [get_timing_paths -quiet -delay_type min -max_paths 1 -nworst 1] 0]
        if {$worst ne "" && [get_property SLACK $worst] ne "" && [get_property SLACK $worst] <= $limit} {
            array set seen {}
            set all [get_timing_paths -quiet -delay_type min -slack_lesser_than 0 -max_paths $cap -nworst 1]
            if {[llength $all] >= $cap} { puts $f "CAP|$cap" }
            foreach p $all { hold__put $f $p seen }
            set cells [all_registers -quiet]
            if {[llength $cells]} {
                set inner [get_timing_paths -quiet -delay_type min -slack_lesser_than 0 -from $cells -to $cells -max_paths 10 -nworst 1]
                foreach p $inner { hold__put $f $p seen }
            }
        }
    } err opts]} { puts $f "ERROR|[string map {| / \n { }} "$err [dict get $opts -errorinfo]"]" }
    puts $f "# end"
    close $f
}
