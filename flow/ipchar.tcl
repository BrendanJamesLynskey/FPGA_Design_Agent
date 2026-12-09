# ipchar.tcl: out-of-context characterisation of ip_lib variants. Batch, no GUI, no project on disk.
#   vivado -mode batch -source flow/ipchar.tcl -tclargs <jobs.tcl>
# <jobs.tcl> (written by flow/ipchar.py) sets ipchar(part), ipchar(sources) and ipchar(jobs): a list of
#   {name top workdir clock_ns generics clkport ?pad?}  (pad, brief 306, opt-in: a list of {port direction delay_ns} for pad-facing ports)
# where generics is a flat name/value list. ipchar(clk_src) is the HD.CLK_SRC site for the clock port (flow/ooc_clock_src.py; empty: none); ipchar(io_frac) is the boundary delay as a fraction of the period (0: none), ipchar(io_ref) what it is measured from (insertion, clk or ns: brief 276) and ipchar(boundary_tcl) the proc file. For each job: synth_design -mode out_of_context, clock on port clk, then
# opt, place and route, and the utilisation, timing and vectorless power reports into the job's workdir. A failing job
# writes <workdir>/error.txt and the next job runs.
set_param general.maxThreads 1
set_param synth.maxThreads 1
set_param chipscope.maxJobs 1
source [lindex $argv 0]
source [file join [file dirname [info script]] placement_id.tcl]   ;# brief 284

foreach job $ipchar(jobs) {
    lassign $job name top wd clock_ns generics clkport pad
    if {$clkport eq ""} { set clkport clk }
    file mkdir $wd
    set t0 [clock seconds]
    if {[catch {
        create_project -in_memory -part $ipchar(part)
        read_verilog -sv $ipchar(sources)
        set f [open $wd/clock.xdc w]
        puts $f "create_clock -period $clock_ns -name clk \[get_ports $clkport\]"
        close $f
        read_xdc -mode out_of_context $wd/clock.xdc
        set g {}
        foreach {k v} $generics { lappend g "$k=$v" }
        synth_design -top $top -part $ipchar(part) -mode out_of_context -generic $g
        # brief 271: model the global buffer on the clock (HD.CLK_SRC, UG905) so a path from a gated clock sees its insertion delay; ipchar(clk_src) is empty for a part not measured
        if {$ipchar(clk_src) ne ""} {
            if {[catch {set_property HD.CLK_SRC $ipchar(clk_src) [get_ports $clkport]} cs_err]} { puts "ipchar: clock source: $cs_err" }
        }
        # briefs 274 and 276: block-alone boundary budget (flow/ooc_boundary.tcl; ipchar(io_frac) 0: none; ipchar(io_ref) insertion | clk | <ns>)
        if {$ipchar(io_frac) > 0} {
            source $ipchar(boundary_tcl)
            ooc_boundary $clkport $clock_ns $ipchar(io_frac) $ipchar(io_ref) $pad   ;# brief 306: $pad is empty unless the block names pad-facing ports
        }
        report_utilization -file $wd/utilization_synth.rpt
        opt_design
        place_design
        placement_fingerprint $wd/placement_place.txt 0   ;# brief 284
        if {$ipchar(io_frac) > 0} { ooc_refine $clkport $ipchar(io_ref) }   ;# brief 276: re-measure the clock insertion on the placed design
        route_design
        if {$ipchar(io_frac) > 0} { ooc_refine $clkport $ipchar(io_ref) }   ;# and on the routed one, so the reports use the final value
        placement_fingerprint $wd/placement_route.txt 1   ;# brief 284
        report_utilization -file $wd/utilization.rpt
        report_timing_summary -max_paths 3 -file $wd/timing_summary.rpt
        report_timing -delay_type max -max_paths 1 -file $wd/timing_worst_setup.rpt
        report_timing -delay_type min -max_paths 1 -file $wd/timing_worst_hold.rpt
        # brief 274: the worst path into an output port (empty when the ports are unconstrained), with the clock skew
        catch {report_timing -delay_type max -max_paths 1 -to [get_ports -quiet -filter "DIRECTION == OUT" *] -file $wd/timing_worst_output.rpt}
        # brief 276: the worst path from an input port, to read the input side of the boundary the same way
        catch {report_timing -delay_type max -max_paths 1 -from [get_ports -quiet -filter "DIRECTION == IN && NAME != $clkport" *] -file $wd/timing_worst_input.rpt}
        report_utilization -hierarchical -file $wd/utilization_hier.rpt
        report_power -file $wd/power.rpt
        set f [open $wd/done.txt w]; puts $f [expr {[clock seconds] - $t0}]; close $f
    } err]} {
        set f [open $wd/error.txt w]; puts $f $err; close $f
        puts "ipchar: $name failed: $err"
    }
    close_project -quiet
    puts "ipchar: $name finished in [expr {[clock seconds] - $t0}] s"
}
