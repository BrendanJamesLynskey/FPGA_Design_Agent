# power_levers.tcl (brief 266): write which low-power levers the open design uses, one line per item, for flow/power_levers.py:
#   source flow/power_levers.tcl; fda_power_levers <file>        (flow/build.tcl does this after report_power when FDA_POWER_LEVERS=1)
#   BUF  <cell> <ref> CE=<const1|const0|signal|none>             BUFGCE / BUFHCE / BUFGCE_DIV clock buffers with an enable
#   BRAM <cell> <ref> ENA=<..> ENB=<..> DOA_REG=<n> DOB_REG=<n>   RAMB18/36 enables (const1 = the RAM is read or written every clock)
#   FF   <block> total=<n> ce_signal=<n> ce_const1=<n>            registers per first-level block, by what drives their CE pin
# DSP register properties are already written by flow/dsp_cells.tcl (dsp_cells.txt).
proc fda_pl_net_kind {pin} {
    if {[llength $pin] == 0} { return none }
    set n [get_nets -quiet -of_objects $pin]
    if {[llength $n] == 0} { return none }
    set t [get_property TYPE $n]
    if {$t eq "POWER"} { return const1 }
    if {$t eq "GROUND"} { return const0 }
    return signal
}
proc fda_power_levers {file} {
    set f [open $file w]
    foreach c [lsort [get_cells -quiet -hier -filter {REF_NAME =~ BUFGCE* || REF_NAME =~ BUFHCE*}]] {
        puts $f "BUF $c [get_property REF_NAME $c] CE=[fda_pl_net_kind [get_pins -quiet $c/CE]]"
    }
    # 7-series: Vivado turns a BUFGCE into a BUFGCTRL (XILINX_LEGACY_PRIM = BUFGCE) whose enable is CE0 (measured, brief 266)
    foreach c [lsort [get_cells -quiet -hier -filter {REF_NAME == BUFGCTRL}]] {
        if {![catch {set lp [get_property XILINX_LEGACY_PRIM $c]}] && $lp eq "BUFGCE"} {
            puts $f "BUF $c BUFGCE CE=[fda_pl_net_kind [get_pins -quiet $c/CE0]]"
        }
    }
    foreach c [lsort [get_cells -quiet -hier -filter {REF_NAME =~ RAMB18* || REF_NAME =~ RAMB36*}]] {
        set line "BRAM $c [get_property REF_NAME $c] ENA=[fda_pl_net_kind [get_pins -quiet $c/ENARDEN]] ENB=[fda_pl_net_kind [get_pins -quiet $c/ENBWREN]]"
        foreach p {DOA_REG DOB_REG} { if {![catch {set v [get_property $p $c]}]} { append line " $p=$v" } }
        puts $f $line
    }
    array set tot {}
    array set sig {}
    array set one {}
    foreach c [get_cells -quiet -hier -filter {REF_NAME =~ FDRE || REF_NAME =~ FDSE || REF_NAME =~ FDCE || REF_NAME =~ FDPE}] {
        set blk [lindex [split $c /] 0]
        if {[llength [split $c /]] == 1} { set blk (top) }
        if {![info exists tot($blk)]} { set tot($blk) 0; set sig($blk) 0; set one($blk) 0 }
        incr tot($blk)
        set k [fda_pl_net_kind [get_pins -quiet $c/CE]]
        if {$k eq "signal"} { incr sig($blk) } elseif {$k eq "const1"} { incr one($blk) }
    }
    foreach b [lsort [array names tot]] { puts $f "FF $b total=$tot($b) ce_signal=$sig($b) ce_const1=$one($b)" }
    close $f
}
