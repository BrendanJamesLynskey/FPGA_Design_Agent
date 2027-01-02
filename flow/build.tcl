# build.tcl: the non-project Vivado flow, RTL + XDC to a bitstream and reports.
#
#   vivado -mode batch -source flow/build.tcl -tclargs <build dir>/inputs.tcl
#
# Run it through flow/run_vivado.sh, which writes inputs.tcl (flow/prepare.py),
# applies the memory guard and records time and memory. Every report the
# gates read (flow/gates.py) lands in the build directory, one group per
# UltraFast stage (docs/methodology.md): rtl, post_synth, post_place,
# post_route, bitstream. AMD UG949 v2026.1 places report_methodology at three
# stages (elaborated RTL, after synthesis, after implementation; ch. 1 "Using
# the UltraFast Design Methodology DRCs"), check_timing and the timing summary
# after synthesis and after each implementation step (ch. 6 "Evaluating Design
# WNS After Each Step"), report_qor_assessment after synthesis (ch. 5
# "Assessing Post-Synthesis Quality of Results") and report_drc/report_cdc/
# report_power at closure (ch. 6).

# Threads (brief 33). The pins come from FDA_VIVADO_THREADS (1-8; unset: 1), which
# _handoff/take_heavy_slot.sh --env sets on the shared PC: 4 when this is the only
# Vivado job, 2 when the other heavy slot also runs Vivado. The old pin of 1 dated
# from the 16 GB PC, where builds above 1 thread were OOM-killed at 5-6 GB; on the
# 32 GB PC (2026-11-04) the measured peaks per thread count are in results/33_vivado_speed.
# general.maxThreads does not lower synth.maxThreads (it stays at 7), so both are
# set. chipscope.maxJobs stays at 1 at every thread count: when automatic (0) the
# ILA build synthesises its debug cores in parallel helper Vivado processes, each
# with its own memory (F0A: the 6 GB cap reached 111 times without the pin).
set fda_threads 1
if {[info exists ::env(FDA_VIVADO_THREADS)] && $::env(FDA_VIVADO_THREADS) ne ""} {
    set fda_threads $::env(FDA_VIVADO_THREADS)
    if {![string is integer -strict $fda_threads] || $fda_threads < 1 || $fda_threads > 8} {
        error "build.tcl: FDA_VIVADO_THREADS must be an integer from 1 to 8, not '$fda_threads'"
    }
}
set_param general.maxThreads $fda_threads
set_param synth.maxThreads   $fda_threads
set_param chipscope.maxJobs  1
# brief 204a (UG949 p.198): the tool writes only the first 100 occurrences of a message; raise the limit so the log review sees them all
catch {set_param messaging.defaultLimit 100000}
puts "FLOW-THREADS $fda_threads"

source [lindex $argv 0]
set flow_dir [file dirname [file normalize [info script]]]
file mkdir $out
set t0 [clock milliseconds]
set stage_log [open $out/stages.txt w]
# the Vivado that runs and its licence tier, for flow/manifest.py post (get_vivado_tier is a 2026.1 command)
set tool_txt [open $out/tool.txt w]
puts $tool_txt "version [version -short]"
if {![catch {get_vivado_tier} fda_tier]} { puts $tool_txt "tier $fda_tier" }
close $tool_txt
proc stage {name} {
    global t0 stage_log
    set s [expr {([clock milliseconds] - $t0) / 1000.0}]
    puts $stage_log [format "%-16s %8.1f" $name $s]
    flush $stage_log
    puts "FLOW-STAGE $name at ${s}s"
}

# procs of the flow (definitions only)
source $flow_dir/xpm_cdc.tcl
# brief 251: the clock-enabled synchroniser's own constraints (ip_lib/ce_sync/constraints/ce_sync.tcl): a false path to its first stage and a multicycle path of M between stages, by cell name
set fda_ce_sync_tcl [file normalize $flow_dir/../ip_lib/ce_sync/constraints/ce_sync.tcl]
if {[file exists $fda_ce_sync_tcl]} { source $fda_ce_sync_tcl }
set ::fda_checks_lib 1
source $flow_dir/checks/vivado_checks.tcl
source $flow_dir/cdc_paths.tcl
source $flow_dir/pin_delays.tcl        ;# brief 515: the FPGA's own delay at each pin, read by flow/pin_checks.py
source $flow_dir/clock_mux_dump.tcl    ;# briefs 208 and 514: clock multiplexers, read with report_clock_interaction by flow/clock_mux_check.py
source $flow_dir/mcp_paths.tcl
source $flow_dir/io_paths.tcl
source $flow_dir/hold_paths.tcl        ;# brief 531: every path that fails hold after placement, read by flow/gates.py
source $flow_dir/iob_paths.tcl
source $flow_dir/result_hash.tcl
source $flow_dir/placement_id.tcl   ;# brief 284: placement fingerprint (placement_fingerprint), read by flow/placement_id.py
source $flow_dir/security.tcl     ;# brief 196: production_secure settings and the evidence dump (definitions only)
source $flow_dir/dsp_cells.tcl
source $flow_dir/power_levers.tcl      ;# brief 266: fda_power_levers (off unless FDA_POWER_LEVERS=1)
# brief 140: check_timing's no_clock list at the synthesis stage names output pins of a hard block that drive nothing (measured in dbg_xvc: the
# PS8's EMIO clock outputs, nets with no load; opt_design removes the nets and the routed check_timing lists none). A pin with no load is
# no endpoint and nothing can be timed from it. This writes the pins of that list that are outputs with no loads, one per line, to
# <file>; flow/gates.py takes them out of the no_clock count of the post-synthesis gate only (input pins, and any output that has a load,
# stay counted).
proc fda_unloaded_noclock {check_file out_file} {
    set f [open $check_file r]; set txt [read $f]; close $f
    set lines [split $txt "\n"]
    set pins {}
    set n [llength $lines]
    for {set i 0} {$i < $n} {incr i} {
        if {[regexp {There are ([0-9]+) register/latch pins with no clock} [lindex $lines $i] -> cnt]} {
            if {$cnt == 0} { break }      ;# no pin listed: the lines that follow belong to the next check
            incr i
            while {$i < $n && [string trim [lindex $lines $i]] eq ""} { incr i }
            while {$i < $n && [string trim [lindex $lines $i]] ne ""} { lappend pins [string trim [lindex $lines $i]]; incr i }
            break
        }
    }
    set o [open $out_file w]
    foreach nm $pins {
        if {[string match *<hidden>* $nm] || ![regexp {^[A-Za-z_]} $nm]} { continue }
        set p [get_pins -quiet $nm]
        if {$p eq "" || [get_property DIRECTION $p] ne "OUT"} { continue }
        set net [get_nets -quiet -of_objects $p]
        if {$net eq "" || [llength [get_pins -quiet -leaf -of_objects $net -filter {DIRECTION == IN}]] == 0} { puts $o $nm }
    }
    close $o
}
proc exception_reports {out sfx} {
    mcp_dump_paths $out/mcp_paths_$sfx.txt
    report_exceptions           -file $out/exceptions_$sfx.rpt
    report_exceptions -ignored  -file $out/exceptions_ignored_$sfx.rpt
    report_exceptions -coverage -file $out/exceptions_coverage_$sfx.rpt
}
# stage-limited build (FDA_STOP_AFTER via flow/prepare.py): stop here after the post_synth reports
proc stop_here {name} {
    global stop_after stage_log
    if {$stop_after eq $name} {
        close $stage_log
        puts "FLOW-STOPPED after $name"
        exit 0
    }
}

# brief 118: FDA_INSPECT_CKPTS=1 also writes post_opt.dcp and post_place.dcp (after phys_opt), for `python -m flow inspect`. Off by default: an
# ordinary build writes the same files, at the same times, with the same stamps. The time each write took is printed as FLOW-INSPECT-CKPT.
proc fda_inspect_ckpt {out name} {
    if {![info exists ::env(FDA_INSPECT_CKPTS)] || $::env(FDA_INSPECT_CKPTS) ne "1"} { return }
    set t [clock milliseconds]
    write_checkpoint -force $out/$name.dcp
    puts "FLOW-INSPECT-CKPT $name [format %.1f [expr {([clock milliseconds] - $t) / 1000.0}]]s [file size $out/$name.dcp] bytes"
}

# --- resume (brief 33) --------------------------------------------------------
# flow/run_vivado.sh sets resume_from when an earlier build of the same inputs (the same flow key: sources, XDC,
# generics, build.yaml settings, flow scripts, thread count, Vivado) stopped at an earlier stage. "synth" opens that
# build's post_synth.dcp and "route" its post_route.dcp (resume_dir), and the reports that build wrote for the stages
# skipped here are copied unchanged: they describe the same netlist. Unset or "": the whole flow from the RTL.
if {![info exists resume_from]} { set resume_from "" }
if {![info exists resume_dir]}  { set resume_dir "" }
proc copy_reports {from to patterns} {
    set n 0
    foreach pat $patterns {
        foreach f [glob -nocomplain -directory $from $pat] {
            if {[file isfile $f]} { file copy -force $f $to; incr n }
        }
    }
    return $n
}
# report_qor_assessment needs more than the free Basic licence tier on Vivado 2026.1 (ERROR Implflow 47-2944, empty Tcl error string; 2025.2 ran it
# on the same tier; brief 48). On that error, write qor_unavailable_<stage>.txt instead, so flow/gates.py records the QoR gate
# as not available rather than as a failure; any other error still stops the build.
proc fda_qor {out stage} {
    if {[catch {report_qor_assessment -file $out/qor_assessment_$stage.rpt} err]} {
        # Vivado returns an empty error string here (the message goes to the log), so the tier is read from get_vivado_tier
        # (a 2026.1 command; absent on 2025.2, where the report always ran)
        if {[catch {get_vivado_tier} tier] || [string toupper $tier] ne "BASIC"} { error "report_qor_assessment failed: $err" }
        set f [open $out/qor_unavailable_$stage.txt w]
        puts $f "report_qor_assessment not run: $err"
        close $f
        puts "FLOW-QOR-UNAVAILABLE ($stage): licence tier"
    }
}
# brief 514: the clock-mux dump of one stage, for the gates post_synth_clock_mux_clean and clock_mux_clean. An error is recorded, never fatal: the gate then
# reads "not judged"
proc fda_clock_mux {out stage} {
    if {[catch {clock_mux_dump $out/clock_mux_$stage.tsv} err]} {
        set f [open $out/clock_mux_$stage.not_run.txt w]; puts $f "the clock-mux dump failed: $err"; close $f
    }
}
# every file the rtl and post_synth stages write (the gates read these)
set synth_files {methodology_rtl.rpt *_synth.rpt *_synth.txt *_synth.tsv *_synth.not_run.txt post_synth.dcp}
if {$resume_from ni {"" synth route}} { error "build.tcl: resume_from must be synth or route, not '$resume_from'" }

if {$resume_from eq ""} {
    # --- read --------------------------------------------------------------------
    # brief 55: VHDL sources are read as VHDL-2008 (prepare.py lists them after the SystemVerilog, in analysis order)
    foreach f $sources     { if {[string match -nocase *.vhd $f] || [string match -nocase *.vhdl $f]} { read_vhdl -vhdl2008 $f } else { read_verilog -sv $f } }
    foreach x $constraints { read_xdc $x }
    # brief 102: netlists made outside the project (build.yaml netlists, managed-project components): an EDIF is read here, so RTL
    # that instantiates its module (a (* black_box *) slot) gets the netlist; a checkpoint fills its cell after synthesis (below)
    if {[info exists netlists]} { foreach n $netlists { if {[lindex $n 0] eq "edif"} { read_edif [lindex $n 1] } } }
    # brief 59A: AMD IP the design instantiates, created in the in-memory project by the design's own Tcl (build.yaml ip_tcl)
    if {[info exists ip_tcls]} { foreach t $ip_tcls { source $t } }
    stage read
    set gen_args {}
    foreach g $generics { lappend gen_args -generic $g }

    # --- stage rtl: elaborate and run the RTL methodology DRCs ------------------
    # UG949 ch. 3 "Running RTL DRCs": report_methodology on the elaborated design.
    # synth_design -rtl elaborates without synthesising; the real synth_design below
    # re-elaborates from the sources (non-project mode), so nothing is reused.
    synth_design -rtl -rtl_skip_ip -top $top -part $part {*}$gen_args
    stage elaborate
    report_methodology -file $out/methodology_rtl.rpt
    stage rtl_reports
    # brief 325: a build that asks for the elaboration record only (the stage 2 gate) stops here, before synthesis, with no complete constraints needed
    stop_here rtl

    # --- stage post_synth ----------------------------------------------------------
    synth_design -top $top -part $part {*}$gen_args
    # brief 102: a post-synthesis (or placed) checkpoint of an imported block fills its black-box cell (UG835 read_checkpoint -cell)
    if {[info exists netlists]} { foreach n $netlists { if {[lindex $n 0] eq "checkpoint"} { read_checkpoint -cell [lindex $n 2] [lindex $n 1] } } }
    # brief 337B1: build.yaml soc: - the supplied processor system (flow/softcpu), synthesised before this run, fills its black box
    if {[info exists soc_dcp]} {
        set soc_cells [get_cells -quiet -hierarchical -filter {REF_NAME == fda_mbv_soc && IS_BLACKBOX}]
        if {[llength $soc_cells] != 1} {
            error "build.tcl: build.yaml has soc:, so the design must instantiate fda_mbv_soc exactly once; found [llength $soc_cells]"
        }
        read_checkpoint -cell [lindex $soc_cells 0] $soc_dcp
    }
    stage synth
    # brief 140: a design that instantiates AMD debug IP (an ILA IP, a Debug Bridge) gets its debug hub only in opt_design, so the post-synthesis
    # netlist holds a hub with no inside: the clock that reaches the ILA's capture memory and registers through the hub (dbg_hub/sl_iport0_o[1])
    # cannot be followed, 1000 register pins read as unclocked (check_timing no_clock, TIMING-17 Critical), and the hub's own timing is absent.
    # implement_debug_core (UG908: "Implementing the debug cores") builds the hub now, as opt_design would; a design with no debug core has
    # nothing to do. The ILA variant makes its own hub in flow/debug.tcl.
    if {$ila eq "0" && [llength [get_debug_cores -quiet]]} {
        implement_debug_core
        puts "FLOW-DEBUG-CORES-IMPLEMENTED [get_debug_cores -quiet]"
        # With the hub in, report_drc raises AVAL-244/-245 (Critical) on the ILA's trace RAM: AMD ships it with CLOCK_DOMAINS=INDEPENDENT and
        # both ports on one clock. opt_design corrects exactly this (Opt 31-422 in dbg_xvc's log: "The CLOCK_DOMAINS attribute on the BRAM cell
        # ... has been changed"), so the finding would otherwise be gone one step later. Do the same here, for RAMs inside a debug core only.
        set n_cd 0
        foreach core [get_debug_cores -quiet] {
            foreach r [get_cells -quiet -hierarchical -filter "IS_PRIMITIVE && REF_NAME =~ RAMB* && NAME =~ $core/* && CLOCK_DOMAINS == INDEPENDENT"] {
                # the two clock pins sit on different net objects of one hierarchical net: compare the driving pins (AVAL-244's own test)
                set a [get_pins -quiet -leaf -of_objects [get_nets -quiet -of_objects [get_pins -quiet $r/CLKARDCLK]] -filter {DIRECTION == OUT}]
                set b [get_pins -quiet -leaf -of_objects [get_nets -quiet -of_objects [get_pins -quiet $r/CLKBWRCLK]] -filter {DIRECTION == OUT}]
                if {$a ne "" && $a eq $b} { set_property CLOCK_DOMAINS COMMON $r; incr n_cd }
            }
        }
        puts "FLOW-DEBUG-RAM-CLOCK-DOMAINS set to COMMON on $n_cd RAM(s) inside debug cores (both clock pins on one driver)"
    }
    # AMD's scoped XPM constraints are not applied in this non-project flow (QR1, docs/methodology.md): apply them by cell name.
    # FDA_XPM_CDC=0 skips this, only to measure the gap (brief 49 re-measured the QR1 probe both ways); never set it in a real build.
    if {![info exists ::env(FDA_XPM_CDC)] || $::env(FDA_XPM_CDC) ne "0"} { apply_xpm_cdc_constraints }
    if {[llength [info procs apply_ce_sync_constraints]]} { apply_ce_sync_constraints }
    write_checkpoint -force $out/post_synth.dcp
    # UG949 ch. 5 "Moving Past Synthesis": DRCs, methodology, timing constraints,
    # QoR assessment, utilisation, clock trees; ch. 6 "Baselining and Timing
    # Constraints Validation Procedure" steps 2-5 and 10 (timing summary, check_timing,
    # clock networks, clock interaction, high-fanout nets).
    report_timing_summary -max_paths 10 -report_unconstrained -file $out/timing_summary_synth.rpt
    check_timing -verbose -file $out/check_timing_synth.rpt
    fda_unloaded_noclock $out/check_timing_synth.rpt $out/no_clock_unloaded_synth.txt
    report_methodology    -file $out/methodology_synth.rpt
    # design standard STD-CDC-02 (docs/design_standards.md, brief 05d): report_cdc on the synthesised netlist
    report_cdc -details   -file $out/cdc_synth.rpt
    # brief 16: every asynchronous register-to-register path of the netlist, for flow/cdc_structure.py (gate post_synth_cdc_structure_clean)
    cdc_dump_paths $out/cdc_paths_synth.rpt
    # brief 71: the reset check's netlist scan (flow/checks/resets.py; gate post_synth_resets_clean) and the control sets
    # (flow/checks control_sets); a scan error is recorded, never fatal to the build
    if {[catch {fda_reset_scan $out/reset_scan_synth.tsv} err]} {
        set f [open $out/reset_scan_synth.not_run.txt w]; puts $f $err; close $f
    }
    report_control_sets -verbose -file $out/control_sets_synth.rpt
    report_drc            -file $out/drc_synth.rpt
    catch {fda_dsp_cells $out/dsp_cells_synth.txt}      ;# brief 185: register properties of every DSP48 (flow/dsp_regs_check.py)
    fda_qor $out synth
    report_utilization    -file $out/utilization_synth.rpt
    report_clock_interaction -delay_type min_max -file $out/clock_interaction_synth.rpt
    fda_clock_mux $out synth
    stage clock_mux_synth
    report_high_fanout_nets -timing -load_types -max_nets 25 -file $out/high_fanout_synth.rpt
    # brief 204a (flow/report_gates.py): logic levels against the period and the global clocks, before placement (UG949 p.200, p.234);
    # report_ip_status only when the session holds IP (a debug core); none of them can fail the build
    catch {report_design_analysis -logic_level_distribution -logic_level_dist_paths 5000 -file $out/logic_levels_synth.rpt}
    catch {report_clock_utilization -file $out/clock_utilization_synth.rpt}
    if {[llength [get_ips -quiet]]} { catch {report_ip_status -file $out/ip_status_synth.rpt} }
    # brief 20: every timing exception, the ones Vivado drops (overridden or no path) and the endpoints each covers, for
    # flow/exceptions_check.py (gates post_synth_exceptions_clean and exceptions_clean; UG906 ch. 5 "Report Exceptions")
    exception_reports $out synth
    # brief 20 part B: each port's delays, IOB register and synchroniser, the clocks (virtual, generated, input jitter), for
    # flow/io_check.py (gates post_synth_io_constraints_clean and io_timing_clean)
    io_dump_paths $out/io_paths_synth.txt
    # brief 219 fix 2: report_clock_networks is the LAST synthesis report. It segfaulted Vivado 2026.1 (HASTClockSniffer::isForwardedClock)
    # on a post-synthesis MMCM design (brief 208), so every report the gates need is already written when it runs. The marker file
    # stays if the process dies inside it: a reader then sees "report unavailable", never a pass (flow/checks, flow/standards_check.py)
    set cn_mark [open $out/clock_networks_synth.not_run.txt w]
    puts $cn_mark "report unavailable: report_clock_networks did not complete (Vivado 2026.1 can crash in it); not a pass"
    close $cn_mark
    report_clock_networks -file $out/clock_networks_synth.rpt
    file delete $out/clock_networks_synth.not_run.txt
    stage synth_reports
} elseif {$resume_from eq "synth"} {
    # brief 350: the ILA IP is made before the checkpoint is opened (create_ip needs a project; a checkpoint design has none)
    if {$ila} { source $flow_dir/debug.tcl; make_ila_ip $probes_tcl $out }
    open_checkpoint $resume_dir/post_synth.dcp
    puts "FLOW-RESUMED from $resume_dir/post_synth.dcp ([copy_reports $resume_dir $out $synth_files] files copied)"
    stage resumed_synth
}
if {$ila eq "0"} { stop_here synth }

if {$ila} {
    source $flow_dir/debug.tcl
    insert_ila $probes_tcl $out
    stage ila_inserted
}

if {$resume_from ne "route"} {
    # --- implementation ----------------------------------------------------------
    # brief 20 part B: build.yaml timing_margin_ns, an implementation-only setup margin on every design clock (UG949 v2026.1
    # ch. 6 "Overconstraining the Design": -setup only, reset to 0 before the router), taken off before routing
    set margin_clocks {}
    if {[info exists timing_margin_ns] && $timing_margin_ns > 0} {
        foreach c [get_clocks -quiet] { if {[get_property -quiet SOURCE_PINS $c] ne ""} { lappend margin_clocks $c } }
        if {[llength $margin_clocks]} { set_clock_uncertainty -setup $timing_margin_ns $margin_clocks }
        set mf [open $out/timing_margin.txt w]
        puts $mf "margin_ns $timing_margin_ns"
        puts $mf "clocks [join $margin_clocks { }]"
        close $mf
    }
    opt_design
    stage opt
    fda_inspect_ckpt $out post_opt
    # brief 33: incremental implementation (FDA_INCREMENTAL=1 via flow/run_vivado.sh, which keeps the previous build's
    # post_route.dcp as the reference). Vivado reuses the reference's placement and routing for the cells that match and
    # falls back to the default flow when too little matches (report_incremental_reuse says which). Off by default: the
    # gates' reference builds always run the default flow.
    if {[info exists incremental_ref] && $incremental_ref ne ""} {
        read_checkpoint -incremental $incremental_ref
        stage incremental_read
    }
    # brief 299: build.yaml place_directive (flow/prepare.py), the -directive of place_design; absent, the plain command as before
    if {[info exists place_directive] && $place_directive ne ""} {
        set pdf [open $out/place_directive.txt w]
        puts $pdf "place_directive $place_directive"
        close $pdf
        place_design -directive $place_directive
    } else {
        place_design
    }
    stage place
    phys_opt_design
    stage phys_opt
    fda_inspect_ckpt $out post_place
    # brief 284: placement fingerprint after placement and phys_opt (cells only; flow/placement_id.py hashes it and removes the dump)
    placement_fingerprint $out/placement_place.txt 0
    stage placement_id_place
    # stage post_place: UG949 ch. 6 "Pre- and Post-Placement" (large hold violations
    # must be fixed before routing) and figure 113 "Baselining the Design"
    report_timing_summary -max_paths 10 -file $out/timing_summary_place.rpt
    hold_dump_paths $out/hold_paths_place.txt
    if {[llength $margin_clocks]} {
        set_clock_uncertainty -setup 0 $margin_clocks
        report_timing_summary -max_paths 3 -file $out/timing_summary_place_nomargin.rpt
    }
    stage place_reports
    if {$ila eq "0"} { stop_here place }
    route_design
    stage route
    write_checkpoint -force $out/post_route.dcp
    # brief 284: the routed fingerprint (cells and the routing, so that a route-only difference shows); the net lines add little to the dump time (results/284_placement_fingerprint)
    placement_fingerprint $out/placement_route.txt 1
    stage placement_id_route
    if {[info exists incremental_ref] && $incremental_ref ne ""} {
        report_incremental_reuse -file $out/incremental_reuse.rpt
    }
    # brief 33: the placed and routed result as text, for comparing builds (flow/result_hash.py); off unless FDA_RESULT_HASH=1
    if {[info exists ::env(FDA_RESULT_HASH)] && $::env(FDA_RESULT_HASH) eq "1"} {
        result_dump $out/result_dump.txt
        stage result_dump
    }

    # --- stage post_route: reports (the gates read these) ------------------------
    report_timing_summary -max_paths 10 -report_unconstrained -file $out/timing_summary.rpt
    # brief 48: every clock pair as timed after routing; flow/gates.py reads it to fail an ILA build whose debug hub crossing is timed as synchronous
    report_clock_interaction -delay_type min_max -file $out/clock_interaction_route.rpt
    stage clock_pairs_route
    fda_clock_mux $out route
    stage clock_mux_route
    # brief 515: for the gate serial_reads_in_time; an error is recorded, never fatal: the gate then reads "not judged"
    if {[catch {pin_delays_dump $out/pin_delays_route.tsv} err]} {
        set f [open $out/pin_delays_route.not_run.txt w]; puts $f "the pin-delay dump failed: $err"; close $f
    }
    stage pin_delays_route
    check_timing -verbose -file $out/check_timing.rpt
    report_utilization    -file $out/utilization.rpt
    report_utilization    -hierarchical -file $out/utilization_hier.rpt
    report_methodology    -file $out/methodology.rpt
    report_cdc -details   -file $out/cdc.rpt
    # brief 189: MTBF of every identified synchroniser chain, parsed by flow/mtbf.py. UltraScale+ gives numbers; 7-series prints a warning and
    # none. Advisory: a failure of the command never fails the build.
    if {[catch {report_synchronizer_mtbf -file $out/mtbf.rpt} mtbf_err]} { puts "FDA: report_synchronizer_mtbf not written: $mtbf_err" }
    # brief 207 (docs/cdc_margin_method.md, flow/cdc_margin.py): every set_bus_skew after routing (report_timing_summary leaves bus
    # skew out, UG906 p. 161), and on UltraScale+ the synchroniser MTBF (UG835: not supported on 7 series)
    report_bus_skew -max_paths 50 -nworst 1 -file $out/bus_skew_route.rpt
    if {[regexp {^(xck|xczu|xcvu|xcku|xcau)} $part]} {
        if {[catch { report_synchronizer_mtbf -file $out/mtbf_route.rpt } mtbf_err]} { puts "FLOW-MTBF report_synchronizer_mtbf failed: $mtbf_err" }
    }
    # brief 251: the settling slack of every synchroniser stage (a path from one ASYNC_REG flip-flop to the next), the figure Vivado's own MTBF
    # is built on (UG835) and the only MTBF evidence a 7-series part has; flow/cdc_margin.py gates a spec's MTBF requirement on it there.
    set fda_sync [get_cells -quiet -hierarchical -filter {ASYNC_REG == TRUE}]
    if {[llength $fda_sync] > 0} {
        if {[catch { report_timing -from $fda_sync -to $fda_sync -max_paths 2000 -nworst 1 -unique_pins -file $out/sync_settling_route.rpt } fda_se]} {
            set fda_f [open $out/sync_settling_route.rpt w]; puts $fda_f "FLOW-SETTLING report_timing failed: $fda_se"; close $fda_f
        }
    } else {
        set fda_f [open $out/sync_settling_route.rpt w]; puts $fda_f "FLOW-SETTLING no ASYNC_REG cells"; close $fda_f
    }
    report_drc            -file $out/drc.rpt
    catch {fda_dsp_cells $out/dsp_cells.txt}
    if {[info exists ::env(FDA_POWER_LEVERS)] && $::env(FDA_POWER_LEVERS) eq "1"} { catch {fda_power_levers $out/power_levers.txt} }     ;# brief 266, evidence only
    fda_qor $out route
    exception_reports $out route
    io_dump_paths $out/io_paths_route.txt
    # brief 129: each port's register and whether it is in the I/O block, for flow/iob_check.py (gate iob_packed)
    iob_dump $out/iob_route.txt
    report_timing -delay_type max -max_paths 1 -file $out/timing_worst_setup.rpt
    report_timing -delay_type min -max_paths 1 -file $out/timing_worst_hold.rpt
    # brief 204a: congestion windows and the routed clock buffers (UG949 p.240, p.244, p.200); never fatal
    catch {report_design_analysis -congestion -file $out/congestion_route.rpt}
    catch {report_clock_utilization -file $out/clock_utilization_route.rpt}
    # the board's thermal environment (boards/<board>/board.yaml, via prepare.py) so that the
    # junction temperature is the board's, not Vivado's default heat sink and 250 LFM airflow
    if {[info exists power_env] && $power_env ne ""} { set_operating_conditions {*}$power_env }
    report_power          -file $out/power.rpt
    report_io             -file $out/io.rpt
    stage reports
    # brief 18: machine-readable cross-probing (RTL file/line, clock region, routed tiles of the worst paths) as evidence;
    # off unless FDA_XPROBE=1, and it changes no report and no gate
    if {[info exists ::env(FDA_XPROBE)] && $::env(FDA_XPROBE) eq "1"} {
        source $flow_dir/xprobe.tcl
        xprobe_dump $out/xprobe.json
        stage xprobe
    }
} else {
    # an earlier build of the same inputs reached the post_route reports: only the bitstream is left
    open_checkpoint $resume_dir/post_route.dcp
    set n [copy_reports $resume_dir $out [list {*}$synth_files *_place*.rpt hold_paths_place.txt timing_margin.txt post_route.dcp \
        timing_summary.rpt check_timing.rpt utilization.rpt utilization_hier.rpt methodology.rpt cdc.rpt drc.rpt \
        qor_assessment_route.rpt *_route.rpt *_route.txt *_route.tsv *_route.not_run.txt timing_worst_*.rpt power.rpt io.rpt xprobe.json \
        result_dump.txt placement_id.json incremental_reuse.rpt]]
    puts "FLOW-RESUMED from $resume_dir/post_route.dcp ($n files copied)"
    stage resumed_route
}
if {$ila eq "0"} { stop_here route }

# --- stage bitstream -----------------------------------------------------------
# the build ID (flow/manifest.py: the first 8 hex digits of the manifest's hash, appended to inputs.tcl as
# build_id) goes into the USR_ACCESS register (AMD XAPP1232). The configuration logic holds it after loading, the hardware
# manager reads it as REGISTER.USR_ACCESS (flow/program.tcl), and fabric logic could read it through USR_ACCESSE2. Set
# here, not in the XDC, so the routed checkpoint is the same whatever the build ID.
if {[info exists build_id] && $build_id ne ""} {
    if {![regexp {^[0-9a-f]{8}$} $build_id]} { error "build.tcl: build_id must be 8 hex digits, not '$build_id'" }
    set_property BITSTREAM.CONFIG.USR_ACCESS 0x$build_id [current_design]
    puts "FLOW-BUILD-ID $build_id"
}
# brief 196: production_secure. The settings (flow/security.py via prepare.py) go on the design just before write_bitstream; the properties are read back
# after it, with the debug inventory and the system monitor, for the gates of flow/security.py. Off: nothing here runs and the build is unchanged.
if {[info exists security_on] && $security_on} {
    fda_security_apply $out $security_props $security_switches
    write_bitstream -force -verbose $out/$top.bit      ;# -verbose prints the options applied to the bitstream: the log is evidence for flow/security.py
    fda_security_dump $out
} else {
    write_bitstream -force $out/$top.bit
}
if {$ila} {
    write_debug_probes -force $out/$top.ltx
    # brief 48: an ILA that is an IP can get a .ltx the hardware manager calls inconsistent; repair what is safe, fail the build on
    # any gap (flow/ltx_fix.py). The core-inserted ILA of 2025.2 has no probe_nets.txt and is not touched.
    if {[file exists $out/probe_nets.txt]} {
        if {[catch {exec python3 $flow_dir/ltx_fix.py $out} msg]} { error "ltx_fix failed: $msg" }
        puts "FLOW-LTX $msg"
    }
}
# brief 337B1: build.yaml firmware: - put the compiled program into the block RAM contents of the bitstream (updatemem). The bitstream
# without it is kept as <top>.nofw.bit; firmware_embed.txt is what flow/gates.py's gate bitstream_holds_firmware reads.
if {[info exists firmware_mem]} {
    proc fda_sha256 {f} { return [lindex [exec sha256sum $f] 0] }
    file delete $out/firmware_embed.txt
    file rename -force $out/$top.bit $out/$top.nofw.bit
    write_mem_info -force $out/firmware.mmi
    set f [open $out/firmware.mmi r]
    set mmi [read $f]
    close $f
    if {![regexp {<Processor Endianness="\w+" InstPath="([^"]+)"} $mmi -> fw_proc]} { error "build.tcl: the memory map names no processor" }
    puts [exec updatemem -force -meminfo $out/firmware.mmi -data $firmware_mem -bit $out/$top.nofw.bit -proc $fw_proc -out $out/$top.bit]
    set f [open $out/firmware_embed.txt w]
    puts $f "proc $fw_proc"
    puts $f "mem_sha256 [fda_sha256 $firmware_mem]"
    puts $f "bit_without_sha256 [fda_sha256 $out/$top.nofw.bit]"
    puts $f "bit_sha256 [fda_sha256 $out/$top.bit]"
    close $f
    puts "FLOW-FIRMWARE-EMBEDDED $fw_proc"
}
stage bitstream
close $stage_log
puts "FLOW-DONE $out/$top.bit"
