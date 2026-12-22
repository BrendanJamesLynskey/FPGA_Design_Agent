# xpm_cdc.tcl: the timing exceptions AMD's xpm_cdc macros ship in their scoped constraint files, applied by cell name.
#
# QR1 (2026-11-10) found that the non-project flow (read_verilog + synth_design, flow/build.tcl) does not apply
# AMD's scoped XPM constraints (data/ip/xpm/xpm_cdc/tcl/xpm_cdc_*.tcl): a design with one xpm_cdc_single and one
# xpm_cdc_gray between two clocks showed Exception "None" for both crossings in report_cdc and a clk_a -> clk_b
# setup WNS of -1.364 ns (5 failing endpoints), i.e. every XPM crossing was timed as a synchronous path.
# The same rules are applied here, after synth_design, for every xpm_cdc_single / sync_rst first stage, every
# xpm_cdc_gray (max_delay -datapath_only at the source period plus set_bus_skew at the smaller period) and every
# xpm_cdc_handshake data bus (max_delay and bus skew at destination period x sync stages, AMD's 2026.1 template; brief 207). Written from hil/cdc_soak/tcl/rig_cdc.tcl section 4b (proven in the rig build).
# Everything is get_cells -quiet: a design with no XPM macros gets no exception.
#
# Status: the gap was measured for xpm_cdc_single and xpm_cdc_gray (flow/tests/fixtures/xpm_probe). This fix reuses the rig's
# rules (proven there). Re-run on the probe through flow/run_vivado.sh (2026-11-10): report_cdc shows Max Delay Datapath Only
# and False Path on the two rows, clk_a -> clk_b WNS +8.891 ns (was -1.364 ns). xpm_cdc_array_single may match the first-stage pattern by name (not
# checked); xpm_cdc_pulse and xpm_cdc_async_rst get no exception here.

proc xpm_cells_like {pat} { get_cells -quiet -hierarchical -filter "IS_PRIMITIVE && NAME =~ $pat" }
proc xpm_pins_of {cells} {
    if {[llength $cells] == 0} { return {} }
    return [get_pins -quiet -of_objects $cells -filter {REF_PIN_NAME == D}]
}
proc xpm_src_period {cells} {
    set c [get_clocks -quiet -of_objects [get_pins -quiet -of_objects [lindex $cells 0] -filter {REF_PIN_NAME == C}]]
    if {$c eq ""} { return 10.000 }
    return [get_property PERIOD [lindex $c 0]]
}
proc xpm_dst_period {pins} {
    set c [get_clocks -quiet -of_objects [get_pins -quiet -of_objects [get_cells -of_objects [lindex $pins 0]] -filter {REF_PIN_NAME == C}]]
    if {$c eq ""} { return 10.000 }
    return [get_property PERIOD [lindex $c 0]]
}

# Brief 140: in some designs Vivado applies AMD's scoped XPM constraint files itself ("Project 1-1714: 48 XPM XDC files have been applied",
# measured in the debug build dbg_xvc, which holds a Debug Bridge, an ILA and a PS8; the eyescan build and the default build get no such
# message). Applying the same exceptions again here made the flow's copy override AMD's (37 "totally overridden" rows in report_exceptions,
# which the exception gate fails) and AMD's CDC-15 waiver for the handshake hid the Max Delay Datapath Only exception from report_cdc.
# So: when AMD's own rows are already in the exception list (the unscoped patterns AMD's files use, which this file never writes), the kind
# they cover is left to AMD; every other kind, and a design where AMD's files were not applied, gets the rules below exactly as before.
proc xpm_amd_applied {} {
    set res [dict create single 0 hs 0 gray 0]
    if {[catch {report_exceptions -return_string} rep]} { return $res }
    regsub -all {\s+} $rep {} rep
    if {[regexp {get_cells.syncstages_ff_reg\[0\]} $rep]} { dict set res single 1 }
    if {[regexp {get_cellssrc_hsdata_ff_reg\*} $rep]}      { dict set res hs 1 }
    if {[regexp {get_cellssrc_gray_ff_reg\*} $rep]}        { dict set res gray 1 }
    return $res
}

# Brief 309 (307's p5 run 3 and p4 run 2: "no RAM clock or output pins found" for a FIFO in block RAM). Distributed RAM (RAM32M16, RAM64M8, RAM64X1D, ...) is
# clocked by WCLK (CLK for the single-port RAM*X1S) and its output is an asynchronous read of the array, so write clock -> output is a timing path and gets the
# exception below. A block RAM (RAMB18/RAMB36, 7 series E1 and UltraScale+ E2) writes through port B, CLKBWRCLK, and its output changes only on the read clock
# CLKARDCLK: Vivado has no CLKBWRCLK -> DOUT arc, so no path crosses the memory, and an exception from CLKBWRCLK is reported "Non-existent path" (ignored;
# measured in Vivado 2026.1, results/309_pilot_stop_causes) and report_methodology shows no TIMING-7 without it. So a block-RAM memory is found (its
# clock and output pins must exist) and counted, and no exception is written for it.
proc xpm_ram_write_clk_pins {ram} {
    return [get_pins -quiet -of_objects $ram -filter {REF_PIN_NAME == CLK || REF_PIN_NAME == WCLK}]
}
proc xpm_ram_bram_write_pins {ram} {
    return [get_pins -quiet -of_objects $ram -filter {REF_PIN_NAME == CLKBWRCLK}]
}

# Brief 312 (309's follow-up: "Constraints 18-514", path segmentation, 8 on xck26 and 12 on xc7a100t for a distributed-RAM FIFO). all_fanout -endpoints_only
# from the RAM's output pins also returns the RAM's own output pins that drive nothing (a RAMS32 write-port read-back, a spare RAMD32 output): they are their own
# endpoints. Used as -to pins of a set_max_delay each is forced to be a timing endpoint, which segments the path (no hold paths to the pin). The -to list is
# therefore the endpoints outside the RAM cells (the registers behind the memory), and the same paths are constrained. The start pins drop the macro's own WCLK
# (RAM32M16 and the like: "not a valid startpoint", Constraints 18-402); the macro's leaf cells carry CLK, which is the start point.
proc xpm_ram_read_endpoints {ram outpins} {
    set own [dict create]
    foreach n [get_property NAME $ram] { dict set own $n 1 }
    set ends {}
    foreach p [all_fanout -from $outpins -endpoints_only -flat] {
        set parent [file dirname [get_property NAME $p]]
        if {[dict exists $own $parent] || [dict exists $own [file dirname $parent]]} { continue }
        lappend ends $p
    }
    return $ends
}
proc xpm_ram_start_pins {clkpins} {
    set keep {}
    foreach p $clkpins {
        set c [get_cells -quiet -of_objects $p]
        if {[llength $c] && [get_property PRIMITIVE_LEVEL $c] eq "MACRO"} { continue }
        lappend keep $p
    }
    if {[llength $keep] == 0} { return $clkpins }
    return $keep
}

# Brief 312 follow-up: when set_clock_groups already makes the FIFO's write and read clocks asynchronous, Vivado lists a max-delay exception between them as
# "Totally overridden path by CG" in report_exceptions -ignored, and flow/exceptions_check.py fails an ignored row that the flow wrote (EXC-IGNORED). The
# group's own rows in report_exceptions say "clock_group" for a From and To clock list; if the write clock is in one and the read clock in the other, no
# FIFO-memory exception is written (and the skip is logged on the xpm_cdc line).
proc xpm_clocks_in_groups {wclk rclk} {
    if {$wclk eq "" || $rclk eq "" || [catch {report_exceptions -return_string} rep]} { return 0 }
    foreach l [split $rep "\n"] {
        if {[regexp {^\s*\d+\s+\[get_clocks \{ (.*?) \}\]\s+\[get_clocks \{ (.*?) \}\]\s+clock_group\s+clock_group} $l -> from to]} {
            if {([lsearch -exact $from $wclk] >= 0 && [lsearch -exact $to $rclk] >= 0) || ([lsearch -exact $from $rclk] >= 0 && [lsearch -exact $to $wclk] >= 0)} { return 1 }
        }
    }
    return 0
}

# Brief 313: the same rule for the flow's other per-clock-pair exceptions (the synchroniser false path, the Gray-pointer and handshake max delays). 312 left them: in the
# same real-Vivado runs report_exceptions -ignored still listed five rows the flow wrote ("Totally overridden path by CG"), and flow/exceptions_check.py fails them
# (EXC-IGNORED). xpm_cells_clock_names gives the clocks of the cells' own C pins ("" when a cell has none, as an input port has none); xpm_async_grouped is 1 only when
# every start clock and every end clock are known and every start/end pair is in async groups. A pair that cannot be shown to be grouped (a port, a clock in no group,
# the same clock on both sides) keeps its exception. The bus-skew bound is kept either way: a clock group removes the timing relation, not the skew bound.
proc xpm_cells_clock_names {cells} {
    set names {}
    foreach c $cells {
        set k [get_clocks -quiet -of_objects [get_pins -quiet -of_objects $c -filter {REF_PIN_NAME == C}]]
        if {$k eq ""} { return "" }
        lappend names [lindex $k 0]
    }
    return [lsort -unique $names]
}
proc xpm_async_grouped {startcells endcells} {
    set sc [xpm_cells_clock_names $startcells]
    set dc [xpm_cells_clock_names $endcells]
    if {$sc eq "" || $dc eq ""} { return 0 }
    foreach a $sc { foreach b $dc { if {![xpm_clocks_in_groups $a $b]} { return 0 } } }
    return 1
}

# Brief 355: the same rule for a first stage fed only by input ports the flow itself has already false-pathed (known_post.xdc, slow and asynchronous ports). Every path to
# such a pin starts at one of those ports, so set_false_path -from the ports covers it, and when that is true of every first stage in the design the rule below covers no
# path of its own: Vivado lists it as "Totally overridden path by FP" and flow/exceptions_check.py fails the row (EXC-IGNORED; measured on a switch debouncer). The list
# comes from flow/prepare.py (flow_false_from in inputs.tcl), which leaves it out when the design's own XDC has a false path that could reach the same pins: the rule is
# then written as before and the exception gate judges the overlap. A pin with any other start point, or with none, keeps its rule.
proc xpm_flow_false_ports {} {
    if {![info exists ::flow_false_from] || [llength $::flow_false_from] == 0} { return {} }
    return [get_property NAME [get_ports -quiet $::flow_false_from]]
}
proc xpm_only_false_ports {pin ports} {
    if {[llength $ports] == 0} { return 0 }
    set starts [all_fanin -quiet -startpoints_only -flat $pin]
    if {[llength $starts] == 0} { return 0 }
    foreach s $starts {
        if {[get_property CLASS $s] ne "port" || [lsearch -exact $ports [get_property NAME $s]] < 0} { return 0 }
    }
    return 1
}

proc apply_xpm_cdc_constraints {} {
    set nskip 0
    set nport 0
    set amd [xpm_amd_applied]
    # xpm_cdc_single, xpm_cdc_sync_rst: false path to the first synchroniser stage
    set xs [xpm_cells_like *syncstages_ff_reg?0?*]
    set nxs 0
    if {[llength $xs] && ![dict get $amd single]} {
        set keep {}
        set fports [xpm_flow_false_ports]
        foreach c $xs {
            if {[xpm_only_false_ports [xpm_pins_of $c] $fports]} { incr nport; continue }
            if {[xpm_async_grouped [get_cells -quiet -of_objects [all_fanin -quiet -startpoints_only -flat [xpm_pins_of $c]]] [get_cells -quiet -of_objects [xpm_pins_of $c]]]} { incr nskip } else { lappend keep $c }
        }
        if {[llength $keep]} { set_false_path -to [xpm_pins_of $keep] }
        set nxs [llength $keep]
    }
    # xpm_cdc_gray: per instance, max_delay -datapath_only (source period) and bus skew (smaller period)
    set nxg 0
    set xg [dict create]
    foreach c [xpm_cells_like *dest_graysync_ff_reg?0?*] {
        regsub {/dest_graysync_ff_reg\[0\]\[\d+\]$} [get_property NAME $c] {} key
        dict lappend xg $key $c
    }
    dict for {key cs} $xg {
        if {[dict get $amd gray]} { break }
        set ends [xpm_pins_of $cs]
        set starts [get_cells -quiet -of_objects [all_fanin -quiet -startpoints_only -flat $ends]]
        if {[llength $starts] == 0} { continue }
        set ps [xpm_src_period $starts]
        set pd [xpm_dst_period $ends]
        if {[xpm_async_grouped $starts [get_cells -of_objects $ends]]} { incr nskip } else { set_max_delay -datapath_only -from $starts -to $ends $ps; incr nxg }
        set_bus_skew -from $starts -to $ends [expr {min($ps, $pd)}]
    }
    # xpm_cdc_handshake: the held data bus. Brief 207: AMD's own template (Vivado 2026.1 data/ip/xpm/xpm_cdc/tcl/xpm_cdc_handshake.tcl, read, not
    # copied) bounds a bus of up to 100 bits with max_delay -datapath_only AND set_bus_skew, both at the destination period x the number of
    # src-to-dest synchroniser stages (the data is held while the request crosses); above 100 bits, max_delay at the smaller period and no bus
    # skew. Until brief 207 this file used the source period and no bus skew (measured: results/207_cdc_margin, xpm_a7 and xpm_k26).
    set nxh 0
    set xh [dict create]
    foreach c [xpm_cells_like *dest_hsdata_ff_reg*] {
        regsub {/dest_hsdata_ff_reg\[\d+\]$} [get_property NAME $c] {} key
        dict lappend xh $key $c
    }
    dict for {key cs} $xh {
        if {[dict get $amd hs]} { break }
        set ends [xpm_pins_of $cs]
        set starts [get_cells -quiet -of_objects [all_fanin -quiet -startpoints_only -flat $ends] -filter {NAME =~ *src_hsdata_ff_reg*}]
        if {[llength $starts] == 0} { continue }
        set ps [xpm_src_period $starts]
        set pd [xpm_dst_period $ends]
        set nsync [llength [get_cells -quiet "$key/xpm_cdc_single_src2dest_inst/syncstages_ff_reg*"]]
        if {[llength $ends] <= 100 && $nsync > 0} {
            set v [expr {$pd * $nsync}]
            if {[xpm_async_grouped $starts [get_cells -of_objects $ends]]} { incr nskip } else { set_max_delay -datapath_only -from $starts -to $ends $v; incr nxh }
            set_bus_skew -from $starts -to $ends $v
        } elseif {[xpm_async_grouped $starts [get_cells -of_objects $ends]]} {
            incr nskip
        } else {
            set_max_delay -datapath_only -from $starts -to $ends [expr {min($ps, $pd)}]
            incr nxh
        }
    }
    # brief 96C: xpm_fifo_async. AMD ships no scoped constraint for the FIFO's block memory (its gray pointers are xpm_cdc_gray and are handled above). The memory
    # is written in the write clock and read in the read clock only after the pointer has crossed, so its read path needs a bound, not a timing relationship:
    # without one, the two user clocks are timed together through the RAM and report_methodology raises TIMING-7 (Critical) "no common node between related
    # clocks" (measured on brief 96C's rate_match: 0 checks with this exception, 1 without). Datapath-only max delay, at the write clock's period, from the
    # RAM's clock pins to exactly the register pins the RAM outputs reach (all_fanout, endpoints only). Applied once per FIFO instance, nothing for a design with
    # no xpm_fifo_async; if the exception cannot be built the build fails (a FIFO without it is a Critical methodology warning, not a pass).
    set nxf 0
    set nxb 0
    set nxg2 0
    set froots {}
    set allram [get_cells -quiet -hierarchical -filter {NAME =~ *xpm_fifo_base_inst/gen_sdpram.xpm_memory_base_inst/* && REF_NAME =~ RAM*}]
    if {[llength $allram]} {
        foreach n [get_property NAME $allram] {
            regsub {\.xpm_fifo_base_inst/.*$} $n {} n
            if {[lsearch -exact $froots $n] < 0} { lappend froots $n }
        }
    }
    foreach root $froots {
        set ram [get_cells -quiet -hierarchical -filter "NAME =~ ${root}.xpm_fifo_base_inst/gen_sdpram.xpm_memory_base_inst/* && REF_NAME =~ RAM*"]
        set clkpins [xpm_ram_write_clk_pins $ram]
        set outpins [get_pins -quiet -of_objects $ram -filter {DIRECTION == OUT}]
        if {[llength $clkpins] == 0 && [llength [xpm_ram_bram_write_pins $ram]] > 0 && [llength $outpins] > 0} { incr nxb; continue }
        if {[llength $clkpins] == 0 || [llength $outpins] == 0} { error "xpm_cdc: FIFO $root: no RAM clock or output pins found" }
        set clk [get_clocks -quiet -of_objects [lindex $clkpins 0]]
        if {$clk eq ""} { error "xpm_cdc: FIFO $root: the RAM's write clock has no clock definition (cannot take its period)" }
        set per [get_property PERIOD $clk]
        set endpins [xpm_ram_read_endpoints $ram $outpins]
        if {[llength $endpins] == 0} { error "xpm_cdc: FIFO $root: the RAM output reaches no register" }
        set rclk [get_clocks -quiet -of_objects [get_pins -quiet -of_objects [get_cells -quiet -of_objects [lindex $endpins 0]] -filter {REF_PIN_NAME == C}]]
        if {[xpm_clocks_in_groups [lindex $clk 0] [lindex $rclk 0]]} { incr nxg2; continue }
        set_max_delay -datapath_only -from [xpm_ram_start_pins $clkpins] -to $endpins $per
        incr nxf
    }
    puts "xpm_cdc: false path to $nxs first stages, $nxg Gray instances, $nxh handshake data buses, $nxf FIFO memories, $nxb block-RAM FIFO memories (no exception: no write-clock to output path), $nxg2 FIFO memories skipped (the write and read clocks are already asynchronous through set_clock_groups: an exception would be overridden), $nskip synchroniser, Gray and handshake exceptions skipped (same reason, brief 313), $nport first stages skipped (fed only by ports known_post.xdc already false-paths, brief 355)"
    puts "xpm_cdc: AMD's own scoped XPM exceptions already present (flow rule skipped for these kinds): $amd"
}
