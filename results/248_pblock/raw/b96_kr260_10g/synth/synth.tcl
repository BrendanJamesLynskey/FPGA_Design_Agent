set_param general.maxThreads 1
set_param synth.maxThreads 1
set_param chipscope.maxJobs 1
create_project -in_memory -part xck26-sfvc784-2LV-c
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b96_kr260_10g/rtl/b96_pkg.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b96_kr260_10g/rtl/pcs_rx.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b96_kr260_10g/rtl/pcs_tx.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b96_kr260_10g/rtl/mac64_rx.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b96_kr260_10g/rtl/mac64_tx.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b96_kr260_10g/rtl/trade64.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b96_kr260_10g/rtl/frame_src.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b96_kr260_10g/rtl/tx_path.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b96_kr260_10g/rtl/rx_path_legacy.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/tools/pblock248/b96_fast_wrap.sv
read_xdc -mode out_of_context /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b96_kr260_10g/synth/clock.xdc
synth_design -top b96_fast_wrap -part xck26-sfvc784-2LV-c -mode out_of_context
write_checkpoint -force /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b96_kr260_10g/synth/post_synth.dcp
report_utilization -file /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b96_kr260_10g/synth/synth_utilization.rpt
report_utilization -hierarchical -hierarchical_depth 3 -file /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b96_kr260_10g/synth/synth_utilization_hier.rpt
set f [open /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b96_kr260_10g/synth/cell_counts.json w]; puts $f "\{"
set c [get_cells -quiet -hier -filter {NAME =~ u_rx/*}]
set lut [llength [get_cells -quiet -hier -filter {NAME =~ u_rx/* && PRIMITIVE_TYPE =~ CLB.LUT.*}]]
set ff [llength [get_cells -quiet -hier -filter {NAME =~ u_rx/* && PRIMITIVE_TYPE =~ REGISTER.*}]]
set ram [llength [get_cells -quiet -hier -filter {NAME =~ u_rx/* && PRIMITIVE_TYPE =~ CLB.LUTRAM.*}]]
set n [llength [get_cells -quiet {u_rx/*}]]
puts $f "\"u_rx/*\": \{\"leaf_matched_by_get_cells\": $n, \"lut_primitives\": $lut, \"ff_primitives\": $ff, \"lutram_primitives\": $ram\},"
set c [get_cells -quiet -hier -filter {NAME =~ u_p_go/*}]
set lut [llength [get_cells -quiet -hier -filter {NAME =~ u_p_go/* && PRIMITIVE_TYPE =~ CLB.LUT.*}]]
set ff [llength [get_cells -quiet -hier -filter {NAME =~ u_p_go/* && PRIMITIVE_TYPE =~ REGISTER.*}]]
set ram [llength [get_cells -quiet -hier -filter {NAME =~ u_p_go/* && PRIMITIVE_TYPE =~ CLB.LUTRAM.*}]]
set n [llength [get_cells -quiet {u_p_go/*}]]
puts $f "\"u_p_go/*\": \{\"leaf_matched_by_get_cells\": $n, \"lut_primitives\": $lut, \"ff_primitives\": $ff, \"lutram_primitives\": $ram\},"
set c [get_cells -quiet -hier -filter {NAME =~ u_p_so/*}]
set lut [llength [get_cells -quiet -hier -filter {NAME =~ u_p_so/* && PRIMITIVE_TYPE =~ CLB.LUT.*}]]
set ff [llength [get_cells -quiet -hier -filter {NAME =~ u_p_so/* && PRIMITIVE_TYPE =~ REGISTER.*}]]
set ram [llength [get_cells -quiet -hier -filter {NAME =~ u_p_so/* && PRIMITIVE_TYPE =~ CLB.LUTRAM.*}]]
set n [llength [get_cells -quiet {u_p_so/*}]]
puts $f "\"u_p_so/*\": \{\"leaf_matched_by_get_cells\": $n, \"lut_primitives\": $lut, \"ff_primitives\": $ff, \"lutram_primitives\": $ram\},"
set c [get_cells -quiet -hier -filter {NAME =~ u_p_fe/*}]
set lut [llength [get_cells -quiet -hier -filter {NAME =~ u_p_fe/* && PRIMITIVE_TYPE =~ CLB.LUT.*}]]
set ff [llength [get_cells -quiet -hier -filter {NAME =~ u_p_fe/* && PRIMITIVE_TYPE =~ REGISTER.*}]]
set ram [llength [get_cells -quiet -hier -filter {NAME =~ u_p_fe/* && PRIMITIVE_TYPE =~ CLB.LUTRAM.*}]]
set n [llength [get_cells -quiet {u_p_fe/*}]]
puts $f "\"u_p_fe/*\": \{\"leaf_matched_by_get_cells\": $n, \"lut_primitives\": $lut, \"ff_primitives\": $ff, \"lutram_primitives\": $ram\},"
set c [get_cells -quiet -hier -filter {NAME =~ u_p_or/*}]
set lut [llength [get_cells -quiet -hier -filter {NAME =~ u_p_or/* && PRIMITIVE_TYPE =~ CLB.LUT.*}]]
set ff [llength [get_cells -quiet -hier -filter {NAME =~ u_p_or/* && PRIMITIVE_TYPE =~ REGISTER.*}]]
set ram [llength [get_cells -quiet -hier -filter {NAME =~ u_p_or/* && PRIMITIVE_TYPE =~ CLB.LUTRAM.*}]]
set n [llength [get_cells -quiet {u_p_or/*}]]
puts $f "\"u_p_or/*\": \{\"leaf_matched_by_get_cells\": $n, \"lut_primitives\": $lut, \"ff_primitives\": $ff, \"lutram_primitives\": $ram\},"
set c [get_cells -quiet -hier -filter {NAME =~ u_p_pr/*}]
set lut [llength [get_cells -quiet -hier -filter {NAME =~ u_p_pr/* && PRIMITIVE_TYPE =~ CLB.LUT.*}]]
set ff [llength [get_cells -quiet -hier -filter {NAME =~ u_p_pr/* && PRIMITIVE_TYPE =~ REGISTER.*}]]
set ram [llength [get_cells -quiet -hier -filter {NAME =~ u_p_pr/* && PRIMITIVE_TYPE =~ CLB.LUTRAM.*}]]
set n [llength [get_cells -quiet {u_p_pr/*}]]
puts $f "\"u_p_pr/*\": \{\"leaf_matched_by_get_cells\": $n, \"lut_primitives\": $lut, \"ff_primitives\": $ff, \"lutram_primitives\": $ram\},"
set c [get_cells -quiet -hier -filter {NAME =~ u_bus/*}]
set lut [llength [get_cells -quiet -hier -filter {NAME =~ u_bus/* && PRIMITIVE_TYPE =~ CLB.LUT.*}]]
set ff [llength [get_cells -quiet -hier -filter {NAME =~ u_bus/* && PRIMITIVE_TYPE =~ REGISTER.*}]]
set ram [llength [get_cells -quiet -hier -filter {NAME =~ u_bus/* && PRIMITIVE_TYPE =~ CLB.LUTRAM.*}]]
set n [llength [get_cells -quiet {u_bus/*}]]
puts $f "\"u_bus/*\": \{\"leaf_matched_by_get_cells\": $n, \"lut_primitives\": $lut, \"ff_primitives\": $ff, \"lutram_primitives\": $ram\},"
set c [get_cells -quiet -hier -filter {NAME =~ u_tx/*}]
set lut [llength [get_cells -quiet -hier -filter {NAME =~ u_tx/* && PRIMITIVE_TYPE =~ CLB.LUT.*}]]
set ff [llength [get_cells -quiet -hier -filter {NAME =~ u_tx/* && PRIMITIVE_TYPE =~ REGISTER.*}]]
set ram [llength [get_cells -quiet -hier -filter {NAME =~ u_tx/* && PRIMITIVE_TYPE =~ CLB.LUTRAM.*}]]
set n [llength [get_cells -quiet {u_tx/*}]]
puts $f "\"u_tx/*\": \{\"leaf_matched_by_get_cells\": $n, \"lut_primitives\": $lut, \"ff_primitives\": $ff, \"lutram_primitives\": $ram\}"
puts $f "\}"; close $f
