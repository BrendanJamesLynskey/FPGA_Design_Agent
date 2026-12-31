# vivado_checks.tcl: the Vivado side of the check suite (brief 71, flow/checks).
#
#   vivado -mode batch -source flow/checks/vivado_checks.tcl -tclargs <checkpoint.dcp> <out_dir> <report,report,...>
#
# Opens ONE checkpoint (post_synth.dcp or post_route.dcp) once and runs every requested report in it, in sequence,
# writing <out_dir>/<name>.rpt (or reset_scan.tsv). A report the licence tier or the tool refuses writes
# <out_dir>/<name>.not_run.txt with Vivado's message instead, so the Python side can say why it did not run.
# AMD's own reports come first (report_methodology, report_drc, report_cdc, report_control_sets, ...); our own
# reports are reset_scan (one row per register whose reset pin is not tied to a constant, with the reset's root driver
# traced through buffers and LUT1 inverters; flow/checks/resets.py classifies the rows) and init_scan (brief 206: one
# row per INIT = 1 register wired straight to a DSP, RAM or FIFO; flow/checks/init_values.py classifies them).
#
# Sourced with ::fda_checks_lib set (the seeded-fault runner), it only defines the procs.

set ::fda_checks_dir [file dirname [file normalize [info script]]]

proc fda_hier_refs {cell} {
    # the hierarchical parents' module names, innermost first ("/"-joined): ORIG_REF_NAME when set, else REF_NAME
    global fda_hcache
    set parent [get_property -quiet PARENT $cell]
    if {$parent eq ""} { return "" }
    if {[info exists fda_hcache($parent)]} { return $fda_hcache($parent) }
    set pc [get_cells -quiet $parent]
    set name ""
    if {$pc ne ""} {
        set name [get_property -quiet ORIG_REF_NAME $pc]
        if {$name eq ""} { set name [get_property -quiet REF_NAME $pc] }
        set up [fda_hier_refs $pc]
        if {$up ne ""} { set name "$name/$up" }
    }
    set fda_hcache($parent) $name
    return $name
}

proc fda_sync_struct {cell} {
    # brief 71B: the parents (module names, "/"-joined like fda_hier_refs) that look like a reset synchroniser: they contain an
    # xpm_cdc_async_rst or xpm_cdc_sync_rst instance, or a register with ASYNC_REG. A module is exempt from the reset rules by its
    # name only if it also has this structure, so a user module called reset_sync is not exempt.
    global fda_scache
    set parent [get_property -quiet PARENT $cell]
    if {$parent eq ""} { return "" }
    if {[info exists fda_scache($parent)]} { return $fda_scache($parent) }
    set pc [get_cells -quiet $parent]
    set res ""
    if {$pc ne ""} {
        set name [get_property -quiet ORIG_REF_NAME $pc]
        if {$name eq ""} { set name [get_property -quiet REF_NAME $pc] }
        set kids [get_cells -quiet -hierarchical -filter "NAME =~ $parent/* && (ASYNC_REG == TRUE || REF_NAME == xpm_cdc_async_rst || ORIG_REF_NAME == xpm_cdc_async_rst || REF_NAME == xpm_cdc_sync_rst || ORIG_REF_NAME == xpm_cdc_sync_rst)"]
        set res [expr {[llength $kids] ? $name : ""}]
        set up [fda_sync_struct $pc]
        if {$up ne ""} { set res [expr {$res eq "" ? $up : "$res/$up"}] }
    }
    set fda_scache($parent) $res
    return $res
}

proc fda_walk {net} {
    # {kind root root_ref inverted path}: the reset net's root driver, through buffers and LUT1 cells
    set inv 0
    set path {}
    for {set i 0} {$i < 16} {incr i} {
        if {$net eq ""} { return [list none "" "" $inv $path] }
        set drv [get_pins -quiet -leaf -of_objects $net -filter {DIRECTION == OUT}]
        if {[llength $drv] == 0} {
            set p [get_ports -quiet -of_objects [get_nets -quiet -segments $net]]
            if {[llength $p]} { return [list port [lindex $p 0] "" $inv $path] }
            return [list none "" "" $inv $path]
        }
        set c [get_cells -of_objects [lindex $drv 0]]
        set ref [get_property REF_NAME $c]
        if {$ref eq "GND" || $ref eq "VCC"} { return [list const $ref $ref $inv $path] }
        if {[regexp {^(IBUF|IBUF_IBUFDISABLE|IBUF_INTERMDISABLE|IBUFDS|IBUFG|BUFG|BUFGCE|BUFGCE_DIV|BUFH|BUFHCE|BUFR|BUFG_GT|BUFGCTRL|BUFGMUX|BUF)$} $ref]} {
            lappend path $ref
            set net [get_nets -quiet -of_objects [get_pins -quiet -filter {DIRECTION == IN && REF_PIN_NAME =~ I*} -of_objects $c]]
            set net [lindex $net 0]
            continue
        }
        if {$ref eq "LUT1"} {
            lappend path LUT1
            if {[regexp {1$} [get_property INIT $c]]} { set inv [expr {!$inv}] }
            set net [get_nets -quiet -of_objects [get_pins -quiet $c/I0]]
            continue
        }
        return [list cell $c $ref $inv $path]
    }
    return [list deep "" "" $inv $path]
}

proc fda_chain_key {c} {
    # what every stage of one reset synchroniser shares: the primitive, the clock net and the asynchronous control net, with their inversions; "" when the cell cannot be a stage
    set ref [get_property REF_NAME $c]
    if {$ref ni {FDCE FDPE} || [get_property -quiet ASYNC_REG $c] ni {1 TRUE}} { return "" }
    set k $ref
    foreach p [list C [expr {$ref eq "FDCE" ? "CLR" : "PRE"}]] {
        lappend k [lsort [get_pins -quiet -leaf -of_objects [get_nets -quiet -of_objects [get_pins -quiet $c/$p]] -filter {DIRECTION == OUT}]] \
            [get_nets -quiet -segments -top_net_of_hierarchical_group -of_objects [get_pins -quiet $c/$p]] [get_property -quiet IS_${p}_INVERTED $c]
    }
    if {[get_property -quiet IS_D_INVERTED $c] in {1 1'b1}} { return "" }
    # always enabled
    set ce [get_cells -quiet -of_objects [get_pins -quiet -leaf -of_objects [get_nets -quiet -of_objects [get_pins -quiet $c/CE]] -filter {DIRECTION == OUT}]]
    if {[llength $ce] != 1 || [get_property REF_NAME $ce] ne "VCC"} { return "" }
    return $k
}

proc fda_sync_chain {c} {
    # brief 518: 1 when the register is a stage of a reset synchroniser by its shape, whatever module it is written in: two or more ASYNC_REG stages of one key,
    # a constant into the first that is the opposite of what the control sets, D from the stage before, and only the second stage reading the first
    set key [fda_chain_key $c]
    if {$key eq ""} { return "" }
    set at $c; set n 1
    for {set i 0} {$i < 16} {incr i} {
        set d [get_cells -quiet -of_objects [get_pins -quiet -leaf -of_objects [get_nets -quiet -of_objects [get_pins -quiet $at/D]] -filter {DIRECTION == OUT}]]
        if {[llength $d] != 1} { return "" }
        set dref [get_property REF_NAME $d]
        if {$dref in {VCC GND}} {
            if {$dref ne [expr {[get_property REF_NAME $c] eq "FDCE" ? "VCC" : "GND"}]} { return "" }
            set loads [get_pins -quiet -leaf -of_objects [get_nets -quiet -of_objects [get_pins -quiet $at/Q]] -filter {DIRECTION == IN}]
            if {[llength $loads] != 1 || [get_property REF_PIN_NAME $loads] ne "D" || [fda_chain_key [get_cells -quiet -of_objects $loads]] ne $key} { return "" }
            return 1
        }
        if {[fda_chain_key $d] ne $key} { return "" }
        set at $d
    }
    return ""
}

proc fda_reset_scan {fname} {
    # one TSV row per register with a reset pin that is not tied to a constant; DSP and block-RAM reset pins too (rows
    # with their primitive's name as ref), for the polarity and clock-domain rules. Written to a temporary file and
    # renamed at the end, so an error never leaves a partial scan that looks complete.
    global fda_hcache
    array unset fda_hcache
    global fda_scache
    array unset fda_scache
    set f [open $fname.part w]
    puts $f [join {cell ref pin pin_inverted clock hier root_kind root root_ref root_inverted path root_clock root_async_reg root_hier d_ref q_refs sync_struct sync_chain} "\t"]
    array set walk {}
    array set clk {}
    set pinof [dict create FDRE R FDSE S FDCE CLR FDPE PRE LDCE CLR LDPE PRE]
    # registers (FD*, LD*) by their one reset pin; IDDR and ODDR with SRTYPE ASYNC by their R and S pins (brief 71B: an IDDR or
    # ODDR set up as asynchronous is a register with an asynchronous reset the FD*/LD* list alone would miss)
    set items {}
    foreach c [get_cells -quiet -hierarchical -filter {IS_PRIMITIVE && (REF_NAME =~ FD* || REF_NAME =~ LD*)}] {
        set ref [get_property REF_NAME $c]
        if {[dict exists $pinof $ref]} { lappend items [list $c [dict get $pinof $ref]] }
    }
    foreach c [get_cells -quiet -hierarchical -filter {IS_PRIMITIVE && (REF_NAME == IDDR || REF_NAME == ODDR)}] {
        if {[get_property -quiet SRTYPE $c] eq "ASYNC"} { lappend items [list $c R] [list $c S] }
    }
    foreach item $items {
        lassign $item c pn
        set ref [get_property REF_NAME $c]
        set pin [get_pins -quiet $c/$pn]
        set net [get_nets -quiet -of_objects $pin]
        if {$net eq ""} { continue }
        if {![info exists walk($net)]} { set walk($net) [fda_walk $net] }
        lassign $walk($net) kind root rref rinv path
        if {$kind eq "const"} { continue }
        set pinv [get_property -quiet IS_${pn}_INVERTED $c]
        if {$pinv eq ""} { set pinv 0 }
        set cpin [lindex [get_pins -quiet -of_objects $c -filter {REF_PIN_NAME == C || REF_PIN_NAME == G}] 0]
        if {$cpin eq ""} { set cpin $pin }
        set cnet [get_nets -quiet -of_objects $cpin]
        if {![info exists clk($cnet)]} { set clk($cnet) [join [get_clocks -quiet -of_objects $cpin] ","] }
        set rclk ""; set rasync ""; set rhier ""
        if {$kind eq "cell"} {
            if {[string match FD* $rref]} {
                set rclk [join [get_clocks -quiet -of_objects [get_pins -quiet $root/C]] ","]
                set rasync [get_property -quiet ASYNC_REG $root]
            }
            set rhier [fda_hier_refs $root]
        }
        set dref ""; set qrefs ""
        if {$ref in {FDCE FDPE LDCE LDPE}} {
            set dn [get_nets -quiet -of_objects [get_pins -quiet $c/D]]
            if {$dn ne ""} { set dref [join [lsort -unique [get_property -quiet REF_NAME [get_cells -quiet -of_objects [get_pins -quiet -leaf -of_objects $dn -filter {DIRECTION == OUT}]]]] ","] }
            set qn [get_nets -quiet -of_objects [get_pins -quiet $c/Q]]
            if {$qn ne ""} { set qrefs [join [lsort -unique [get_property -quiet REF_NAME [get_cells -quiet -of_objects [get_pins -quiet -leaf -of_objects $qn -filter {DIRECTION == IN && REF_PIN_NAME !~ RST* && REF_PIN_NAME !~ *RST*}]]]] ","] }
        }
        puts $f [join [list $c $ref $pn $pinv $clk($cnet) [fda_hier_refs $c] $kind $root $rref $rinv [join $path ">"] $rclk $rasync $rhier $dref $qrefs [fda_sync_struct $c] [fda_sync_chain $c]] "\t"]
    }
    foreach c [get_cells -quiet -hierarchical -filter {IS_PRIMITIVE && (REF_NAME =~ DSP48* || REF_NAME =~ RAMB*)}] {
        set ref [get_property REF_NAME $c]
        set ck [lindex [get_pins -quiet -of_objects $c -filter {REF_PIN_NAME == CLK || REF_PIN_NAME == CLKARDCLK || REF_PIN_NAME == CLKBWRCLK}] 0]
        set cks [expr {$ck eq "" ? "" : [join [get_clocks -quiet -of_objects $ck] ","]}]
        foreach pin [get_pins -quiet -of_objects $c -filter {DIRECTION == IN && REF_PIN_NAME =~ RST*}] {
            set net [get_nets -quiet -of_objects $pin]
            if {$net eq ""} { continue }
            if {![info exists walk($net)]} { set walk($net) [fda_walk $net] }
            lassign $walk($net) kind root rref rinv path
            if {$kind eq "const" || $kind eq "none"} { continue }
            set pn [get_property REF_PIN_NAME $pin]
            set pinv [get_property -quiet IS_${pn}_INVERTED $c]
            if {$pinv eq ""} { set pinv 0 }
            set rclk ""; set rasync ""; set rhier ""
            if {$kind eq "cell"} {
                if {[string match FD* $rref]} {
                    set rclk [join [get_clocks -quiet -of_objects [get_pins -quiet $root/C]] ","]
                    set rasync [get_property -quiet ASYNC_REG $root]
                }
                set rhier [fda_hier_refs $root]
            }
            puts $f [join [list $c $ref $pn $pinv $cks [fda_hier_refs $c] $kind $root $rref $rinv [join $path ">"] $rclk $rasync $rhier "" "" [fda_sync_struct $c] ""] "\t"]
        }
    }
    close $f
    file rename -force $fname.part $fname
}

proc fda_init_block {pin} {
    # {block block_ref pin} when a leaf pin belongs to a hard block, else "". UltraScale+ DSP48E2 is a macro of DSP_*
    # leaf cells: report the macro (its name and DSP48E2), not the leaf.
    set b [get_cells -quiet -of_objects $pin]
    set r [get_property REF_NAME $b]
    if {![regexp {^(DSP|RAMB|URAM|FIFO)} $r]} { return "" }
    set bn [get_property NAME $b]
    if {[regexp {^(.*)/DSP_[A-Z_]+_INST$} $bn -> top]} {
        set m [get_cells -quiet -hier -filter "NAME == \"$top\""]
        if {$m ne ""} { set bn $top; set r [get_property REF_NAME $m] }
    }
    return [list $bn $r [get_property REF_PIN_NAME $pin]]
}

proc fda_init_scan {fname} {
    # brief 206: one TSV row per flip-flop with INIT = 1 that connects straight (no logic between) to a hard block (DSP,
    # block RAM, UltraRAM, FIFO): its D driven by the block's output, or its Q loading the block's input. Measured on
    # Vivado 2026.1 (results/206_power_up): such a register is never absorbed into the block's pipeline or output
    # register, because those registers power up 0 (DSP, UltraRAM) or hold one INIT per port (block RAM); it stays in the
    # fabric with no warning. flow/checks/init_values.py classifies the rows. Written to .part and renamed at the end.
    set f [open $fname.part w]
    puts $f [join {cell ref init dir block block_ref block_pin} "\t"]
    foreach c [get_cells -hier -quiet -filter {IS_PRIMITIVE && REF_NAME =~ FD*}] {
        if {[get_property INIT $c] ne "1'b1"} continue
        set rows {}
        set dnet [get_nets -quiet -of_objects [get_pins -quiet $c/D]]
        if {$dnet ne ""} {
            foreach p [get_pins -quiet -leaf -of_objects $dnet -filter {DIRECTION == OUT}] {
                set x [fda_init_block $p]
                if {$x ne ""} { lappend rows [concat from $x] }
            }
        }
        set qnet [get_nets -quiet -of_objects [get_pins -quiet $c/Q]]
        if {$qnet ne ""} {
            foreach p [get_pins -quiet -leaf -of_objects $qnet -filter {DIRECTION == IN}] {
                # only a DSP has input registers a register could be absorbed into (a RAM's address and data inputs have none)
                set x [fda_init_block $p]
                if {$x ne "" && [string match DSP* [lindex $x 1]]} { lappend rows [concat to $x] }
            }
        }
        foreach x $rows {
            lassign $x dir b r pn
            puts $f [join [list $c [get_property REF_NAME $c] 1 $dir $b $r $pn] "\t"]
        }
    }
    close $f
    file rename -force $fname.part $fname
}

proc fda_rule_catalogue {fname} {
    # every methodology and DRC rule this Vivado release knows: id, severity, description (verifies the rule ids we map)
    set f [open $fname w]
    foreach c [get_methodology_checks] {
        puts $f [join [list methodology $c [get_property -quiet SEVERITY $c] [get_property -quiet DESCRIPTION $c]] "\t"]
    }
    foreach c [get_drc_checks] {
        puts $f [join [list drc $c [get_property -quiet SEVERITY $c] [get_property -quiet DESCRIPTION $c]] "\t"]
    }
    close $f
}

proc fda_report {name out} {
    # one requested report; a refusal (licence tier, unsupported on this design) is recorded, never fatal
    set cmds [dict create \
        methodology       [list report_methodology -file $out/methodology.rpt] \
        drc               [list report_drc -file $out/drc.rpt] \
        cdc               [list report_cdc -details -file $out/cdc.rpt] \
        control_sets      [list report_control_sets -verbose -file $out/control_sets.rpt] \
        high_fanout       [list report_high_fanout_nets -timing -load_types -max_nets 25 -file $out/high_fanout.rpt] \
        qor_suggestions   [list report_qor_suggestions -file $out/qor_suggestions.rpt] \
        logic_levels      [list report_design_analysis -logic_level_distribution -logic_level_dist_paths 5000 -file $out/logic_levels.rpt] \
        clock_utilization [list report_clock_utilization -file $out/clock_utilization.rpt] \
        clock_networks    [list report_clock_networks -file $out/clock_networks.rpt] \
        congestion        [list report_design_analysis -congestion -file $out/congestion.rpt] \
        clock_interaction [list report_clock_interaction -delay_type min_max -file $out/clock_interaction.rpt] \
        timing_summary    [list report_timing_summary -max_paths 10 -report_unconstrained -file $out/timing_summary.rpt] \
        utilization       [list report_utilization -file $out/utilization.rpt]]
    if {$name eq "reset_scan"} {
        set cmd [list fda_reset_scan $out/reset_scan.tsv]
    } elseif {$name eq "init_scan"} {
        set cmd [list fda_init_scan $out/init_scan.tsv]
    } elseif {$name eq "cmt"} {
        # flow/cmt_check.tcl (brief 18): VCO and PFD legality of hand-instantiated MMCME2/PLLE2 (7-series)
        source [file join $::fda_checks_dir .. cmt_check.tcl]
        set cmd [list cmt_check $out/cmt.rpt]
    } elseif {$name eq "clock_mux"} {
        # flow/clock_mux_dump.tcl (brief 208): clock-buffer muxes, their clocks and control pins, LUTs on clock paths
        source [file join $::fda_checks_dir .. clock_mux_dump.tcl]
        set cmd [list clock_mux_dump $out/clock_mux.tsv]
    } elseif {$name eq "rule_catalogue"} {
        set cmd [list fda_rule_catalogue $out/rule_catalogue.tsv]
    } elseif {[dict exists $cmds $name]} {
        set cmd [dict get $cmds $name]
    } else {
        set f [open $out/$name.not_run.txt w]; puts $f "unknown report $name"; close $f
        return
    }
    set t0 [clock milliseconds]
    # brief 219 fix 2: a marker first, deleted when the report completes. A report that kills the process (report_clock_networks
    # segfaulted Vivado 2026.1) leaves it behind: the reader sees "report unavailable", never a partial file taken as a pass.
    set mark [open $out/$name.not_run.txt w]
    puts $mark "report unavailable: $name did not complete (the Vivado session ended inside it); not a pass"
    close $mark
    if {[catch {uplevel #0 $cmd} err]} {
        set f [open $out/$name.not_run.txt w]
        puts $f "$name not run: $err"
        close $f
    } else {
        file delete $out/$name.not_run.txt
    }
    puts "FDA-CHECK $name [expr {[clock milliseconds] - $t0}] ms"
}

if {![info exists ::fda_checks_lib]} {
    lassign $argv dcp out names
    set_param general.maxThreads 1
    file mkdir $out
    open_checkpoint $dcp
    # report_clock_networks last (brief 219 fix 2): a crash in it costs only that report
    set order {}
    foreach n [split $names ","] { if {$n ne "clock_networks"} { lappend order $n } }
    if {"clock_networks" in [split $names ","]} { lappend order clock_networks }
    foreach n $order { fda_report $n $out }
    puts "FDA-CHECKS-DONE"
}
