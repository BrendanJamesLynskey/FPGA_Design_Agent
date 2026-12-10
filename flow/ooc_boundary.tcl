# ooc_boundary.tcl: boundary delays for a block-alone out-of-context run (briefs 274 and 276). Sourced by flow/ipchar.tcl and by the run.tcl that
# flow/arith_pareto.py writes; never by a board flow. Call it after synth_design and after HD.CLK_SRC is set:
#   ooc_boundary <clock port> <clock ns> <fraction of the period, 0: none> <reference: insertion | clk | <ns>> [<pad ports>]
# Brief 306 (opt-in, default empty): <pad ports> is a list of {port direction delay_ns}; each named port (a bus name matches its bits) gets that absolute delay (ns, slow
# corner, from flow/pad_charge.py) instead of the period fraction, because a pad's buffer delay is fixed in nanoseconds. With the list empty the commands are exactly the
# ones issued before brief 306.
# Reference "clk" (brief 274): the delays are relative to the port clock, which carries no insertion delay, so every output path reads about the
# clock's insertion (1.6 ns on 7-series) pessimistic and every input path optimistic by the same amount.
# Reference "insertion" (brief 276, default) or a number of ns: the delays are relative to a virtual clock of the same period whose source latency
# equals the insertion delay the tool puts on the block's own flip-flops (the HD.CLK_SRC buffer), so a parent's flip-flop is modelled with the same
# clock arrival as the block's. set_clock_latency -source is the documented way to state an off-block clock arrival (UG903, "Clock Latency");
# HD.CLK_SRC and the out-of-context flow are in UG905. The insertion is read from the worst path launched by a register clocked directly from the port (see ooc_insertion)
# (STARTPOINT_CLOCK_DELAY); with no such path 0 is used (reported as none-found). Prints one "ooc_boundary:" line with what it set.
# Measured insertion of the clock on the block's own registers, in ns; -1 when there is none. Only registers whose clock pin sits on the clock port's own net
# count: a register behind a clock gate sees the gate's delay on top (3.6 ns against 1.6 ns on the fixtures) and a parent's flip-flop on the free-running clock
# does not. The start-point clock delay of the worst path from those registers is the insertion.
proc ooc_insertion {clkport} {
    set pins [get_pins -quiet -leaf -of_objects [get_nets -quiet $clkport] -filter {REF_PIN_NAME == C || REF_PIN_NAME == CLK}]
    if {[llength $pins]} {
        # register-to-register first: a path to an output port is timed against the virtual clock, whose latency this call is about to set
        set p [lindex [get_timing_paths -quiet -delay_type max -max_paths 1 -from $pins -to [all_registers -edge_triggered]] 0]
        if {$p eq ""} { set p [lindex [get_timing_paths -quiet -delay_type max -max_paths 1 -from $pins] 0] }
        if {$p ne ""} { return [get_property STARTPOINT_CLOCK_DELAY $p] }
    }
    return -1
}

proc ooc_boundary {clkport clock_ns io_frac ref {pad {}}} {
    if {$io_frac <= 0} { return 0.0 }
    set clk [get_clocks -quiet -of_objects [get_ports $clkport]]
    if {$clk eq ""} { puts "ooc_boundary: no clock on port $clkport, no boundary delays"; return 0.0 }
    set io_d [expr {$io_frac * $clock_ns}]
    set ins 0.0
    set how clk
    if {$ref ne "clk"} {
        if {[string is double -strict $ref]} {
            set ins $ref
            set how "given"
        } else {
            set how "none-found"
            set m [ooc_insertion $clkport]
            if {$m >= 0} { set ins $m; set how "measured" }
        }
        set refclk fda_io_ref
        create_clock -name $refclk -period $clock_ns
        set_clock_latency -source $ins [get_clocks $refclk]
    } else {
        set refclk $clk
    }
    set io_in [get_ports -quiet -filter "DIRECTION == IN && NAME != $clkport" *]
    set io_out [get_ports -quiet -filter "DIRECTION == OUT" *]
    set npad 0
    foreach pp $pad {
        lassign $pp pname pdir pdelay
        set want [expr {$pdir eq "in" ? "IN" : "OUT"}]
        set found [get_ports -quiet -filter "DIRECTION == $want" [list $pname "${pname}\[*\]"]]
        if {![llength $found]} { puts "ooc_boundary: pad port $pname ($pdir) not found"; continue }
        if {$pdir eq "in"} {
            if {[catch {set_input_delay -clock $refclk $pdelay $found} e]} { puts "ooc_boundary: $e" }
        } else {
            if {[catch {set_output_delay -clock $refclk $pdelay $found} e]} { puts "ooc_boundary: $e" }
        }
        set names {}
        foreach f $found { lappend names [get_property NAME $f] }
        set keep {}
        foreach x $io_in { if {[lsearch -exact $names [get_property NAME $x]] < 0} { lappend keep $x } }
        set io_in $keep
        set keep {}
        foreach x $io_out { if {[lsearch -exact $names [get_property NAME $x]] < 0} { lappend keep $x } }
        set io_out $keep
        incr npad [llength $found]
        puts "ooc_boundary: pad port $pname ($pdir): $pdelay ns absolute (flow/pad_charge.py), [llength $found] bit(s)"
    }
    if {[llength $io_in]} { if {[catch {set_input_delay -clock $refclk $io_d $io_in} e]} { puts "ooc_boundary: $e" } }
    if {[llength $io_out]} { if {[catch {set_output_delay -clock $refclk $io_d $io_out} e]} { puts "ooc_boundary: $e" } }
    puts "ooc_boundary: delay $io_d ns on [llength $io_in] inputs and [llength $io_out] outputs, reference $refclk, insertion $ins ns ($how)"
    return $ins
}

# Brief 276: call after place_design and again after route_design. Before placement the tool estimates the clock insertion without routing
# (0.97 ns on the fixtures, against 1.61 ns placed), so the value set by ooc_boundary is re-measured here and the virtual clock's latency updated. A no-op when
# the reference is not the virtual clock. With a given latency (a number) nothing is changed. Prints one "ooc_boundary_refine:" line.
proc ooc_refine {clkport ref} {
    if {$ref eq "clk" || [string is double -strict $ref] || [get_clocks -quiet fda_io_ref] eq ""} { return }
    set clk [get_clocks -quiet -of_objects [get_ports $clkport]]
    set m [ooc_insertion $clkport]
    if {$m <= 0} { puts "ooc_boundary_refine: insertion $m ns, not applied"; return }
    set_clock_latency -source $m [get_clocks fda_io_ref]
    puts "ooc_boundary_refine: insertion $m ns"
}
