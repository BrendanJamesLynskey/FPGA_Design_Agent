# p7_char.tcl (brief 311): out-of-context synthesis, placement and routing of the resource-mapping micro-benchmarks, one thread (adapted from
# results/185_dsp_slices/dsp_char.tcl: same flow, plus report_power and the synthesis messages that name a mapping attribute).
#   vivado -mode batch -source p7_char.tcl -tclargs <jobs.tcl>
# <jobs.tcl> sets p7(part), p7(sources) and p7(jobs): a list of {name top workdir clock_ns}.
set_param general.maxThreads 1
set_param synth.maxThreads 1
set_param chipscope.maxJobs 1
source [lindex $argv 0]
foreach job $p7(jobs) {
    lassign $job name top wd clock_ns
    file mkdir $wd
    set t0 [clock seconds]
    puts "P7-START $name"
    if {[catch {
        create_project -in_memory -part $p7(part)
        read_verilog -sv $p7(sources)
        set f [open $wd/clock.xdc w]
        puts $f "create_clock -period $clock_ns -name clk \[get_ports clk\]"
        close $f
        read_xdc -mode out_of_context $wd/clock.xdc
        synth_design -top $top -part $p7(part) -mode out_of_context
        report_utilization -file $wd/utilization_synth.rpt
        opt_design
        place_design
        route_design
        report_utilization -file $wd/utilization.rpt
        report_timing_summary -max_paths 3 -file $wd/timing_summary.rpt
        report_timing -delay_type max -max_paths 1 -file $wd/timing_worst_setup.rpt
        report_power -file $wd/power.rpt
        report_methodology -file $wd/methodology.rpt
        report_drc -file $wd/drc.rpt
        set f [open $wd/done.txt w]; puts $f [expr {[clock seconds] - $t0}]; close $f
    } err]} {
        set f [open $wd/error.txt w]; puts $f $err; close $f
        puts "P7: $name failed: $err"
    }
    close_project -quiet
    puts "P7-END $name [expr {[clock seconds] - $t0}] s"
}
