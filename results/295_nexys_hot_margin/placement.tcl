# Where the placer put the circuit under test and the heater (brief 295): clock regions of the cells of each, from the routed checkpoint.
#   vivado -mode batch -source results/295_nexys_hot_margin/placement.tcl -tclargs <post_route.dcp> <out.txt>
open_checkpoint [lindex $argv 0]
set f [open [lindex $argv 1] w]
proc regions {pat} {
    array set n {}
    foreach c [get_cells -hierarchical -filter "NAME =~ $pat && IS_PRIMITIVE && REF_NAME != BUFGCTRL"] {
        set s [get_sites -quiet -of_objects $c]
        if {$s eq ""} continue
        set r [get_property CLOCK_REGION $s]
        if {![info exists n($r)]} {set n($r) 0}
        incr n($r)
    }
    set out {}
    foreach r [lsort [array names n]] {lappend out "$r=$n($r)"}
    return $out
}
puts $f "heater_ff [regions u_heater/*]"
puts $f "core_adder [regions u_core/*]"
puts $f "regs_drp_xadc [regions u_regs/*]"
close $f
