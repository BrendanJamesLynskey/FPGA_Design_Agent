set_param general.maxThreads 1
file mkdir {/home/brendan/Claude_sandbox/_worktrees/303-work/udp_tx_6p5ns/AltSpreadLogic_high_2}
set t0 [clock seconds]
open_checkpoint {/home/brendan/Claude_sandbox/_worktrees/303-work/udp_tx_6p5ns/post_synth.dcp}
source {/home/brendan/Claude_sandbox/_worktrees/303-dirlive/flow/placement_id.tcl}
opt_design
place_design -directive AltSpreadLogic_high
placement_fingerprint {/home/brendan/Claude_sandbox/_worktrees/303-work/udp_tx_6p5ns/AltSpreadLogic_high_2/placement_place.txt} 0
route_design
placement_fingerprint {/home/brendan/Claude_sandbox/_worktrees/303-work/udp_tx_6p5ns/AltSpreadLogic_high_2/placement_route.txt} 1
report_utilization -file {/home/brendan/Claude_sandbox/_worktrees/303-work/udp_tx_6p5ns/AltSpreadLogic_high_2/utilization.rpt}
report_timing_summary -max_paths 5 -file {/home/brendan/Claude_sandbox/_worktrees/303-work/udp_tx_6p5ns/AltSpreadLogic_high_2/timing_summary.rpt}
report_timing -max_paths 1 -path_type full -file {/home/brendan/Claude_sandbox/_worktrees/303-work/udp_tx_6p5ns/AltSpreadLogic_high_2/worst_path.rpt}
write_checkpoint -force {/home/brendan/Claude_sandbox/_worktrees/303-work/udp_tx_6p5ns/AltSpreadLogic_high_2/result.dcp}
set f [open {/home/brendan/Claude_sandbox/_worktrees/303-work/udp_tx_6p5ns/AltSpreadLogic_high_2/done.txt} w]; puts $f [expr {[clock seconds] - $t0}]; close $f
