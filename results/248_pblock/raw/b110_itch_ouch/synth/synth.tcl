set_param general.maxThreads 1
set_param synth.maxThreads 1
set_param chipscope.maxJobs 1
create_project -in_memory -part xck26-sfvc784-2LV-c
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b110_itch_ouch/rtl/itch_pkg.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b110_itch_ouch/rtl/feed_arb_in.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b110_itch_ouch/rtl/feed_arb.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b110_itch_ouch/rtl/mold_rx.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b110_itch_ouch/rtl/itch_dec.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b110_itch_ouch/rtl/book_core.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b110_itch_ouch/rtl/ouch_enter.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b110_itch_ouch/rtl/risk_glue.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/designs/b110_itch_ouch/rtl/itch_ouch_top.sv
read_verilog -sv /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b110_itch_ouch/synth/ooc_wrap.sv
read_xdc -mode out_of_context /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b110_itch_ouch/synth/clock.xdc
synth_design -top ooc_wrap -part xck26-sfvc784-2LV-c -mode out_of_context
write_checkpoint -force /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b110_itch_ouch/synth/post_synth.dcp
report_utilization -file /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b110_itch_ouch/synth/synth_utilization.rpt
report_utilization -hierarchical -hierarchical_depth 3 -file /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b110_itch_ouch/synth/synth_utilization_hier.rpt
set f [open /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b110_itch_ouch/synth/cell_counts.json w]; puts $f "\{"
set c [get_cells -quiet -hier -filter {NAME =~ u_dut/u_mold/*}]
set lut [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/u_mold/* && PRIMITIVE_TYPE =~ CLB.LUT.*}]]
set ff [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/u_mold/* && PRIMITIVE_TYPE =~ REGISTER.*}]]
set ram [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/u_mold/* && PRIMITIVE_TYPE =~ CLB.LUTRAM.*}]]
set n [llength [get_cells -quiet {u_dut/u_mold/*}]]
puts $f "\"u_dut/u_mold/*\": \{\"leaf_matched_by_get_cells\": $n, \"lut_primitives\": $lut, \"ff_primitives\": $ff, \"lutram_primitives\": $ram\},"
set c [get_cells -quiet -hier -filter {NAME =~ u_dut/u_dec/*}]
set lut [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/u_dec/* && PRIMITIVE_TYPE =~ CLB.LUT.*}]]
set ff [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/u_dec/* && PRIMITIVE_TYPE =~ REGISTER.*}]]
set ram [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/u_dec/* && PRIMITIVE_TYPE =~ CLB.LUTRAM.*}]]
set n [llength [get_cells -quiet {u_dut/u_dec/*}]]
puts $f "\"u_dut/u_dec/*\": \{\"leaf_matched_by_get_cells\": $n, \"lut_primitives\": $lut, \"ff_primitives\": $ff, \"lutram_primitives\": $ram\},"
set c [get_cells -quiet -hier -filter {NAME =~ u_dut/u_book/*}]
set lut [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/u_book/* && PRIMITIVE_TYPE =~ CLB.LUT.*}]]
set ff [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/u_book/* && PRIMITIVE_TYPE =~ REGISTER.*}]]
set ram [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/u_book/* && PRIMITIVE_TYPE =~ CLB.LUTRAM.*}]]
set n [llength [get_cells -quiet {u_dut/u_book/*}]]
puts $f "\"u_dut/u_book/*\": \{\"leaf_matched_by_get_cells\": $n, \"lut_primitives\": $lut, \"ff_primitives\": $ff, \"lutram_primitives\": $ram\},"
set c [get_cells -quiet -hier -filter {NAME =~ u_dut/u_risk/*}]
set lut [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/u_risk/* && PRIMITIVE_TYPE =~ CLB.LUT.*}]]
set ff [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/u_risk/* && PRIMITIVE_TYPE =~ REGISTER.*}]]
set ram [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/u_risk/* && PRIMITIVE_TYPE =~ CLB.LUTRAM.*}]]
set n [llength [get_cells -quiet {u_dut/u_risk/*}]]
puts $f "\"u_dut/u_risk/*\": \{\"leaf_matched_by_get_cells\": $n, \"lut_primitives\": $lut, \"ff_primitives\": $ff, \"lutram_primitives\": $ram\},"
set c [get_cells -quiet -hier -filter {NAME =~ u_dut/u_ouch/*}]
set lut [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/u_ouch/* && PRIMITIVE_TYPE =~ CLB.LUT.*}]]
set ff [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/u_ouch/* && PRIMITIVE_TYPE =~ REGISTER.*}]]
set ram [llength [get_cells -quiet -hier -filter {NAME =~ u_dut/u_ouch/* && PRIMITIVE_TYPE =~ CLB.LUTRAM.*}]]
set n [llength [get_cells -quiet {u_dut/u_ouch/*}]]
puts $f "\"u_dut/u_ouch/*\": \{\"leaf_matched_by_get_cells\": $n, \"lut_primitives\": $lut, \"ff_primitives\": $ff, \"lutram_primitives\": $ram\}"
puts $f "\}"; close $f
