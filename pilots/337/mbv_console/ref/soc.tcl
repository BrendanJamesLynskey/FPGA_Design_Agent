# Generate the block design and synthesise it out of context into a checkpoint (brief 337A).
#   vivado -mode batch -source soc.tcl -tclargs <out dir>
# MBV_BD_TCL replaces bd/soc_bd.tcl (the seeded hardware faults).
set here [file dirname [file normalize [info script]]]
lassign $argv out
file mkdir $out
set bd_tcl [expr {[info exists ::env(MBV_BD_TCL)] ? $::env(MBV_BD_TCL) : "$here/bd/soc_bd.tcl"}]
set_param general.maxThreads 1
set_param synth.maxThreads 1
create_project -force soc $out/prj -part xc7a100tcsg324-1
set_property target_language Verilog [current_project]
source $bd_tcl
make_wrapper -files [get_files mbv_soc.bd] -top -import
set_property synth_checkpoint_mode None [get_files mbv_soc.bd]
generate_target all [get_files mbv_soc.bd]
set_property top mbv_soc_wrapper [current_fileset]
synth_design -top mbv_soc_wrapper -part xc7a100tcsg324-1 -mode out_of_context
report_utilization -file $out/soc_utilization.rpt
write_checkpoint -force $out/soc.dcp
puts "SOC-DONE"
