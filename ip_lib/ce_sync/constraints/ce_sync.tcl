# ce_sync.tcl: the timing exceptions of every ce_sync instance, written by the block (brief 251), applied by cell name after synth_design the same way
# flow/xpm_cdc.tcl applies AMD's XPM rules (the non-project flow does not apply scoped constraint files, QR1 2026-11-10).
#   source ip_lib/ce_sync/constraints/ce_sync.tcl; apply_ce_sync_constraints
# Per instance (its stages are the cells <inst>/gen_stage[i].g_first|g_next.st_reg[b], carrying the property CE_SYNC_M = M from the RTL):
#   * set_false_path to the D pin of stage 0: the asynchronous input, exactly as AMD's XPM single-bit synchroniser does. The crossing is bounded by
#     nothing else; the block's contract (level stable for M x (STAGES + 1) clocks) is what makes that safe.
#   * set_multicycle_path M -setup and M-1 -hold from every stage but the last to every stage but the first: the enable lets a stage change once every
#     M clocks, so the path from one stage to the next has M periods (setup M, hold M-1 puts the hold check back at the launching edge).
# Both are scoped to the chain's own cells: nothing else in the design gets a multicycle path. The enable counter's own paths (counter to the
# clock-enable pins) stay single-cycle. Everything is -quiet: a design with no ce_sync gets no exception. Returns the number of instances found.
proc ce_sync_instances {} {
    set inst [dict create]
    foreach c [get_cells -quiet -hierarchical -filter {IS_PRIMITIVE && NAME =~ *gen_stage*st_reg*}] {
        set n [get_property NAME $c]
        if {![regexp {^(.*)gen_stage\[(\d+)\]\.\w+\.st_reg} $n -> pre idx]} { continue }
        dict lappend inst $pre [list $idx $c]
    }
    return $inst
}

proc apply_ce_sync_constraints {} {
    set count 0
    dict for {pre stages} [ce_sync_instances] {
        set m ""
        foreach s $stages { set v [get_property -quiet CE_SYNC_M [lindex $s 1]]; if {$v ne ""} { set m $v; break } }
        if {$m eq ""} { puts "CE_SYNC no CE_SYNC_M property on the stages of '$pre': no exception written"; continue }
        set last 0
        foreach s $stages { if {[lindex $s 0] > $last} { set last [lindex $s 0] } }
        set from {}; set to {}; set first {}
        foreach s $stages {
            lassign $s idx c
            if {$idx < $last} { lappend from $c }
            if {$idx > 0} { lappend to $c } else { lappend first $c }
        }
        set_false_path -to [get_pins -quiet -of_objects $first -filter {REF_PIN_NAME == D}]
        if {$m > 1 && [llength $from] && [llength $to]} {
            set_multicycle_path $m -setup -from $from -to $to
            set_multicycle_path [expr {$m - 1}] -hold -from $from -to $to
        }
        puts "CE_SYNC instance '$pre': [llength $stages] stage registers, M=$m"
        incr count
    }
    return $count
}
