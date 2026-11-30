set_param general.maxThreads 1
file mkdir {/home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b110_itch_ouch/A_WLDrivenBlockPlacement}
set t0 [clock seconds]
open_checkpoint {/home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b110_itch_ouch/synth/post_synth.dcp}
opt_design
place_design -directive WLDrivenBlockPlacement
route_design
report_utilization -file {/home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b110_itch_ouch/A_WLDrivenBlockPlacement/utilization.rpt}
report_timing_summary -max_paths 5 -file {/home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b110_itch_ouch/A_WLDrivenBlockPlacement/timing_summary.rpt}
report_timing -max_paths 1 -path_type full -file {/home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b110_itch_ouch/A_WLDrivenBlockPlacement/worst_path.rpt}
if {[catch {
set fp [get_cells -quiet -hier -filter {IS_SEQUENTIAL && (NAME =~ u_dut/u_mold/* || NAME =~ u_dut/u_dec/* || NAME =~ u_dut/u_book/* || NAME =~ u_dut/u_risk/* || NAME =~ u_dut/u_ouch/*)}]
set nleaf [llength [get_cells -quiet -hier -filter {IS_PRIMITIVE && (NAME =~ u_dut/u_mold/* || NAME =~ u_dut/u_dec/* || NAME =~ u_dut/u_book/* || NAME =~ u_dut/u_risk/* || NAME =~ u_dut/u_ouch/*)}]]
set f [open /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b110_itch_ouch/A_WLDrivenBlockPlacement/fastpath_cells.txt w]; puts $f "[llength $fp] $nleaf"; close $f
report_timing -from $fp -to $fp -delay_type max -max_paths 50 -nworst 1 -path_type full -file /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b110_itch_ouch/A_WLDrivenBlockPlacement/fastpath_top50.rpt
} err]} { set f [open /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b110_itch_ouch/A_WLDrivenBlockPlacement/measure_error.txt w]; puts $f $err; close $f }
set f [open {/home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b110_itch_ouch/A_WLDrivenBlockPlacement/done.txt} w]; puts $f [expr {[clock seconds] - $t0}]; close $f
