# pin_delays.tcl (brief 515): the FPGA's own delay to and from every pin of the routed design, for flow/pin_checks.py (gate serial_reads_in_time).
#   source flow/pin_delays.tcl; pin_delays_dump <out file>
# PIN <port> <out|in> <data path delay> <clock skew> <clock> <register or pin at the other end>, tab-separated; the last line is END.
# A read that is sampled by the FPGA's own clock has a false path on its pins, so the ordinary timing reports leave it out: get_timing_paths -user_ignored gives the same path
# with its delays (measured, 2026.1). The skew is the endpoint's clock arrival less the startpoint's. A pin has no clock of its own, so "delay less skew" is
#   out: from the edge at the clock's source to the pin (the clock's way to the register, the register, the output buffer);
#   in:  from the pin to the register (the input buffer and the route) less the clock's way to that register.
# Their sum is what the FPGA itself takes of a read's round trip. The slowest corner is used for both.
# Brief 518, three cases where Vivado's path has no usable skew (measured, 2026.1):
#   a pin that carries a generated clock: the path to it is not timed and has no clock arrival. What that clock launches (the read's own data pin) starts at the pin's
#     arrival, which is this same delay, exactly; without such a path the register's own clock arrival is estimated (below);
#   an input under set_max_delay -datapath_only: the skew is left out by definition, so the register's clock arrival is estimated;
#   an input timed against such a generated clock: its skew holds the clock's way out of the FPGA too, which the out line has already, so only the register's arrival counts.
# The estimate is the arrival on another path of the same register, corrected by that path's pessimism; it was within 0.07 ns of the exact figure on three pins, and
# 0.1 ns is added on the late side.
proc pin__arrival {reg late} {
    # the clock's arrival at a register (ns), the latest or the earliest; "" when no timed path shows it
    set got {}
    foreach {side dly sign} {-to ENDPOINT_CLOCK_DELAY 1 -from STARTPOINT_CLOCK_DELAY -1} {
        foreach t [get_timing_paths -quiet $side $reg -delay_type max -max_paths 20 -nworst 1] {
            set a [get_property -quiet $dly $t]; set c [get_property -quiet CLOCK_PESSIMISM $t]
            if {[get_property -quiet SKEW $t] eq "" || $a eq "" || $a == 0} { continue }
            if {$c eq ""} { set c 0 }
            if {$late == ($sign == 1)} { set a [expr {$a + $sign * abs($c)}] }
            lappend got $a
        }
    }
    if {![llength $got]} { return "" }
    set got [lsort -real $got]
    return [expr {$late ? [lindex $got end] + 0.1 : [lindex $got 0] - 0.1}]
}

proc pin_delays_dump {out} {
    set f [open $out w]
    foreach p [lsort [get_ports -quiet]] {
        set gen [get_clocks -quiet -of_objects $p -filter {IS_GENERATED}]
        foreach dir {out in} {
            set d [get_property DIRECTION $p]
            if {($dir eq "out" && $d eq "IN") || ($dir eq "in" && $d eq "OUT")} { continue }
            set best ""
            foreach extra {{} {-user_ignored}} {
                set args [expr {$dir eq "out" ? [list -to $p] : [list -from $p]}]
                foreach t [get_timing_paths -quiet {*}$extra {*}$args -delay_type max -max_paths 1 -nworst 1] {
                    set dly [get_property -quiet DATAPATH_DELAY $t]
                    set skw [get_property -quiet SKEW $t]
                    set reg [get_property -quiet [expr {$dir eq "out" ? "STARTPOINT_PIN" : "ENDPOINT_PIN"}] $t]
                    if {$dly eq ""} { continue }
                    if {$skw ne "" && $dir eq "in" && [get_clocks -quiet -filter {IS_GENERATED} [get_property -quiet STARTPOINT_CLOCK $t]] ne ""} {
                        set skw [get_property -quiet ENDPOINT_CLOCK_DELAY $t]
                    }
                    if {$skw eq "" && $dir eq "out" && $gen ne ""} {
                        foreach g [get_timing_paths -quiet -from $gen -delay_type max -max_paths 1 -nworst 1] {
                            set a [get_property -quiet STARTPOINT_CLOCK_DELAY $g]
                            if {$a ne "" && $a != 0 && [get_ports -quiet [get_property -quiet STARTPOINT_PIN $g]] ne ""} { set skw [format %.3f [expr {$dly - $a}]] }
                        }
                    }
                    if {$skw eq ""} {
                        set c [get_cells -quiet -of_objects [get_pins -quiet $reg] -filter {IS_SEQUENTIAL}]
                        set a [expr {$c eq "" ? "" : [pin__arrival $c [expr {$dir eq "out"}]]}]
                        if {$a eq ""} { continue }
                        set skw [format %.3f [expr {$dir eq "out" ? -$a : $a}]]
                    }
                    if {$best eq "" || $dly - $skw > [lindex $best 0] - [lindex $best 1]} {
                        set best [list $dly $skw [get_property -quiet [expr {$dir eq "out" ? "STARTPOINT_CLOCK" : "ENDPOINT_CLOCK"}] $t] $reg]
                    }
                }
            }
            if {$best ne ""} { puts $f [join [list PIN $p $dir {*}$best] "\t"] }
        }
    }
    puts $f END
    close $f
}
