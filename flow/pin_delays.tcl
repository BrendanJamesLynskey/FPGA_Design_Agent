# pin_delays.tcl (brief 515): the FPGA's own delay to and from every pin of the routed design, for flow/pin_checks.py (gate serial_reads_in_time).
#   source flow/pin_delays.tcl; pin_delays_dump <out file>
# PIN <port> <out|in> <data path delay> <clock skew> <clock> <register or pin at the other end>, tab-separated; the last line is END.
# A read that is sampled by the FPGA's own clock has a false path on its pins, so the ordinary timing reports leave it out: get_timing_paths -user_ignored gives the same path
# with its delays (measured, 2026.1). The skew is the endpoint's clock arrival less the startpoint's. A pin has no clock of its own, so "delay less skew" is
#   out: from the edge at the clock's source to the pin (the clock's way to the register, the register, the output buffer);
#   in:  from the pin to the register (the input buffer and the route) less the clock's way to that register.
# Their sum is what the FPGA itself takes of a read's round trip. The slowest corner is used for both.
proc pin_delays_dump {out} {
    set f [open $out w]
    foreach p [lsort [get_ports -quiet]] {
        foreach dir {out in} {
            set d [get_property DIRECTION $p]
            if {($dir eq "out" && $d eq "IN") || ($dir eq "in" && $d eq "OUT")} { continue }
            set best ""
            foreach extra {{} {-user_ignored}} {
                set args [expr {$dir eq "out" ? [list -to $p] : [list -from $p]}]
                foreach t [get_timing_paths -quiet {*}$extra {*}$args -delay_type max -max_paths 1 -nworst 1] {
                    set dly [get_property -quiet DATAPATH_DELAY $t]
                    set skw [get_property -quiet SKEW $t]
                    if {$dly eq "" || $skw eq ""} { continue }
                    if {$best eq "" || $dly - $skw > [lindex $best 0] - [lindex $best 1]} {
                        set best [list $dly $skw [get_property -quiet [expr {$dir eq "out" ? "STARTPOINT_CLOCK" : "ENDPOINT_CLOCK"}] $t] \
                            [get_property -quiet [expr {$dir eq "out" ? "STARTPOINT_PIN" : "ENDPOINT_PIN"}] $t]]
                    }
                }
            }
            if {$best ne ""} { puts $f [join [list PIN $p $dir {*}$best] "\t"] }
        }
    }
    puts $f END
    close $f
}
