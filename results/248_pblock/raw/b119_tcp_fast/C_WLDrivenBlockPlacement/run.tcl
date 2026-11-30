set_param general.maxThreads 1
file mkdir {/home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b119_tcp_fast/C_WLDrivenBlockPlacement}
set t0 [clock seconds]
open_checkpoint {/home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b119_tcp_fast/synth/post_synth.dcp}
create_pblock fast_path
resize_pblock [get_pblocks fast_path] -add {SLICE_X23Y60:SLICE_X40Y81}
add_cells_to_pblock [get_pblocks fast_path] [get_cells -quiet {u_dut/*}]
opt_design
place_design -directive WLDrivenBlockPlacement
route_design
report_utilization -file {/home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b119_tcp_fast/C_WLDrivenBlockPlacement/utilization.rpt}
report_timing_summary -max_paths 5 -file {/home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b119_tcp_fast/C_WLDrivenBlockPlacement/timing_summary.rpt}
report_timing -max_paths 1 -path_type full -file {/home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b119_tcp_fast/C_WLDrivenBlockPlacement/worst_path.rpt}
if {[catch {
set fp [get_cells -quiet -hier -filter {IS_SEQUENTIAL && (NAME =~ u_dut/*)}]
set nleaf [llength [get_cells -quiet -hier -filter {IS_PRIMITIVE && (NAME =~ u_dut/*)}]]
set f [open /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b119_tcp_fast/C_WLDrivenBlockPlacement/fastpath_cells.txt w]; puts $f "[llength $fp] $nleaf"; close $f
report_timing -from $fp -to $fp -delay_type max -max_paths 50 -nworst 1 -path_type full -file /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b119_tcp_fast/C_WLDrivenBlockPlacement/fastpath_top50.rpt
set pb [get_pblocks fast_path]
set f [open /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b119_tcp_fast/C_WLDrivenBlockPlacement/pblock_check.txt w]; puts $f "cells [llength [get_cells -quiet -of_objects $pb]] ranges [get_property GRID_RANGES $pb]"; close $f
} err]} { set f [open /home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b119_tcp_fast/C_WLDrivenBlockPlacement/measure_error.txt w]; puts $f $err; close $f }
set f [open {/home/brendan/Claude_sandbox/_worktrees/248-pblock/build/248_pblock/b119_tcp_fast/C_WLDrivenBlockPlacement/done.txt} w]; puts $f [expr {[clock seconds] - $t0}]; close $f
