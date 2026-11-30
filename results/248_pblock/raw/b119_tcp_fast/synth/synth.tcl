set_param general.maxThreads 1
set_param synth.maxThreads 1
set_param chipscope.maxJobs 1
create_project -in_memory -part xck26-sfvc784-2LV-c
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b110_itch_ouch/rtl/ouch_enter.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b119_tcp_fast/rtl/tcp_fast.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b119_tcp_fast/synth/ooc_wrap.sv
read_xdc -mode out_of_context /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b119_tcp_fast/synth/clock.xdc
synth_design -top ooc_wrap -part xck26-sfvc784-2LV-c -mode out_of_context
write_checkpoint -force /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b119_tcp_fast/synth/post_synth.dcp
report_utilization -file /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b119_tcp_fast/synth/synth_utilization.rpt
report_utilization -hierarchical -hierarchical_depth 3 -file /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b119_tcp_fast/synth/synth_utilization_hier.rpt
set f [open /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b119_tcp_fast/synth/cell_counts.json w]; puts $f "\{"
set c [get_cells -quiet -hier -filter {NAME =~ u_dut/*}]
set lut [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/* && PRIMITIVE_TYPE =~ CLB.LUT.*}]]
set ff [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/* && PRIMITIVE_TYPE =~ REGISTER.*}]]
set ram [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/* && PRIMITIVE_TYPE =~ CLB.LUTRAM.*}]]
set n [llength [get_cells -quiet {u_dut/*}]]
puts $f "\"u_dut/*\": \{\"leaf_matched_by_get_cells\": $n, \"lut_primitives\": $lut, \"ff_primitives\": $ff, \"lutram_primitives\": $ram\},"
set c [get_cells -quiet -hier -filter {NAME =~ u_enter/*}]
set lut [llength [get_cells -quiet -hier -filter {NAME =~ u_enter/* && PRIMITIVE_TYPE =~ CLB.LUT.*}]]
set ff [llength [get_cells -quiet -hier -filter {NAME =~ u_enter/* && PRIMITIVE_TYPE =~ REGISTER.*}]]
set ram [llength [get_cells -quiet -hier -filter {NAME =~ u_enter/* && PRIMITIVE_TYPE =~ CLB.LUTRAM.*}]]
set n [llength [get_cells -quiet {u_enter/*}]]
puts $f "\"u_enter/*\": \{\"leaf_matched_by_get_cells\": $n, \"lut_primitives\": $lut, \"ff_primitives\": $ff, \"lutram_primitives\": $ram\}"
puts $f "\}"; close $f
