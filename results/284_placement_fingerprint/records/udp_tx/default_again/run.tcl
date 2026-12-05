set_param general.maxThreads 1
file mkdir {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/default_again}
set t0 [clock seconds]
open_checkpoint {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/post_synth.dcp}
source {/home/brendan/Claude_sandbox/_worktrees/284-placement/flow/placement_id.tcl}
opt_design
place_design
placement_fingerprint {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/default_again/placement_place.txt} 0
route_design
placement_fingerprint {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/default_again/placement_route.txt} 1
report_utilization -file {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/default_again/utilization.rpt}
report_timing_summary -max_paths 5 -file {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/default_again/timing_summary.rpt}
report_timing -max_paths 1 -path_type full -file {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/default_again/worst_path.rpt}
write_checkpoint -force {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/default_again/result.dcp}
set f [open {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/default_again/done.txt} w]; puts $f [expr {[clock seconds] - $t0}]; close $f
