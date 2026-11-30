# ts_cross.tcl: the timing exceptions of every ts_cross instance, written by the block (brief 252), applied by cell name after synth_design the same way flow/xpm_cdc.tcl
# applies AMD's XPM rules (the non-project flow does not apply scoped constraint files).
#   source ip_lib/ts_cross/constraints/ts_cross.tcl; apply_ts_cross_constraints ?<destination clock period ns> <STAGES>?
# With no arguments the period is read from the clock on the destination counter (create_clock must come first) and STAGES is counted from the request chain.
# Per instance (found by the property TS_CROSS = "data" the RTL puts on the data register; the other cells are named from the same prefix):
#   * set_false_path to the D pin of stage 0 of the request chain (rq_reg[0]) and of the acknowledge chain (ak_reg[0]): the asynchronous toggle, exactly as AMD's
#     XPM single-bit synchroniser does. Nothing else bounds it; the toggle is one bit, so skew does not apply.
#   * set_max_delay -datapath_only <STAGES x destination period> from the data register to the destination counter: the destination reads the data STAGES
#     destination clocks or more after it changed (the request has to cross first), so the data, with the adder in front of the counter, must be there by then. The block's
#     own default window is the lowest the load edge can come after the source edge (STAGES periods), which is the bound; the data is stable for many clocks before it is
#     read, so no bus skew is asked (the bits are never read at different times).
# Everything is -quiet: a design with no ts_cross gets no exception. Returns the number of instances found.
proc ts_cross_prefixes {} {
    set out {}
    foreach c [get_cells -quiet -hierarchical -filter {IS_PRIMITIVE && NAME =~ *data_reg*}] {
        if {[get_property -quiet TS_CROSS $c] eq "data"} {
            regexp {^(.*)data_reg} [get_property NAME $c] -> pre
            if {[lsearch -exact $out $pre] < 0} { lappend out $pre }
        }
    }
    return $out
}

proc apply_ts_cross_constraints {{dst_period ""} {stages ""}} {
    set count 0
    foreach pre [ts_cross_prefixes] {
        set nst $stages
        set per $dst_period
        if {$nst eq ""} { set nst [llength [get_cells -quiet -hierarchical -filter "IS_PRIMITIVE && NAME =~ ${pre}rq_reg*"]] }
        if {$per eq ""} {
            set clk [get_clocks -quiet -of_objects [get_pins -quiet -of_objects [get_cells -quiet -hierarchical -filter "IS_PRIMITIVE && NAME =~ ${pre}acc_reg*"] -filter {IS_CLOCK}]]
            if {[llength $clk]} { set per [get_property PERIOD [lindex $clk 0]] }
        }
        set rq0 [get_cells -quiet -hierarchical -filter "IS_PRIMITIVE && NAME == ${pre}rq_reg\[0\]"]
        set ak0 [get_cells -quiet -hierarchical -filter "IS_PRIMITIVE && NAME == ${pre}ak_reg\[0\]"]
        set data [get_cells -quiet -hierarchical -filter "IS_PRIMITIVE && NAME =~ ${pre}data_reg*"]
        set acc [get_cells -quiet -hierarchical -filter "IS_PRIMITIVE && NAME =~ ${pre}acc_reg*"]
        foreach f [list $rq0 $ak0] {
            if {[llength $f]} { set_false_path -to [get_pins -quiet -of_objects $f -filter {REF_PIN_NAME == D}] }
        }
        if {[llength $data] && [llength $acc] && $per ne "" && $nst > 0} {
            set_max_delay -datapath_only -from $data -to $acc [expr {$nst * $per}]
        } else {
            puts "TS_CROSS '$pre': destination clock period or chain length unknown, no max delay written"
        }
        puts "TS_CROSS instance '$pre': request chain [llength $rq0], acknowledge chain [llength $ak0], data [llength $data] registers, counter [llength $acc] registers"
        incr count
    }
    return $count
}
