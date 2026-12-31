# vivado_518.tcl <flow dir> <fixture dir> <out dir>: makes the recorded dumps of this folder (Vivado 2026.1, synthesis only, xc7a100tcsg324-1)
lassign $argv flow fx out
set ::fda_checks_lib 1
foreach s {io_paths.tcl clock_mux_dump.tcl checks/vivado_checks.tcl} { source $flow/$s }
set part xc7a100tcsg324-1
read_verilog -sv [glob $fx/*.sv]
synth_design -top resets -part $part
create_clock -period 10 -name clk [get_ports clk]; create_clock -period 13 -name clk2 [get_ports clk2]
fda_reset_scan $out/resets_scan.tsv
close_design
synth_design -top inputs -part $part
create_clock -period 10 -name clk [get_ports clk]
foreach p {ok f_plain f_tap f_two} { set_max_delay -datapath_only -from [get_ports $p] 10 }
set_input_delay -clock clk -max 2 [get_ports f_half]
io_dump_paths $out/io_paths_synth.txt
check_timing -verbose -file $out/check_timing_synth.rpt
close_design
foreach k {0 1 2 3} {
    synth_design -top mux -part $part -generic KIND=$k
    create_clock -period 10 -name ca [get_ports ca]; create_clock -period 13 -name cb [get_ports cb]
    set_clock_groups -logically_exclusive -group [get_clocks ca] -group [get_clocks cb]
    clock_mux_dump $out/mux_$k.tsv
    report_clock_interaction -delay_type min_max -file $out/mux_$k.ci.rpt
    close_design
}
exit
