# Generate the supplied block design and synthesise it out of context into <out>/soc.dcp (briefs 337A, 337B1).
#   vivado -mode batch -source synth.tcl -tclargs <out dir> <params.tcl> <part> [<component.tcl>]
# The fourth argument replaces mbv_soc.tcl; only the task's fault runner passes it (seeded hardware faults), never a build.
set here [file dirname [file normalize [info script]]]
lassign $argv out params part component
if {$component eq ""} { set component $here/mbv_soc.tcl }
file mkdir $out
set_param general.maxThreads 1
set_param synth.maxThreads 1
create_project -force soc $out/prj -part $part
set_property target_language Verilog [current_project]
source $params
source $component
make_wrapper -files [get_files fda_mbv_bd.bd] -top -import
set_property synth_checkpoint_mode None [get_files fda_mbv_bd.bd]
generate_target all [get_files fda_mbv_bd.bd]
# the wrapper takes the module name the design instantiates (the black box of config.stub_sv)
set wrapper $out/fda_mbv_soc.v
set f [open [get_files fda_mbv_bd_wrapper.v] r]
set text [read $f]
close $f
if {[regsub {module fda_mbv_bd_wrapper\M} $text {module fda_mbv_soc} text] != 1} { error "synth.tcl: no wrapper module to rename" }
set f [open $wrapper w]
puts -nonewline $f $text
close $f
add_files -norecurse $wrapper
set_property top fda_mbv_soc [current_fileset]
synth_design -top fda_mbv_soc -part $part -mode out_of_context
report_utilization -file $out/soc_utilization.rpt
write_checkpoint -force $out/soc.dcp
puts "SOC-DONE"
