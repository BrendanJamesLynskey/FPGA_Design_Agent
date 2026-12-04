set_param general.maxThreads 1
file mkdir {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/opt_ExploreWithRemap+place_ExtraNetDelay_high}
set t0 [clock seconds]
open_checkpoint {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/post_synth.dcp}
source {/home/brendan/Claude_sandbox/_worktrees/284-placement/flow/placement_id.tcl}
opt_design -directive ExploreWithRemap
place_design -directive ExtraNetDelay_high
placement_fingerprint {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/opt_ExploreWithRemap+place_ExtraNetDelay_high/placement_place.txt} 0
route_design
placement_fingerprint {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/opt_ExploreWithRemap+place_ExtraNetDelay_high/placement_route.txt} 1
report_utilization -file {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/opt_ExploreWithRemap+place_ExtraNetDelay_high/utilization.rpt}
report_timing_summary -max_paths 5 -file {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/opt_ExploreWithRemap+place_ExtraNetDelay_high/timing_summary.rpt}
report_timing -max_paths 1 -path_type full -file {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/opt_ExploreWithRemap+place_ExtraNetDelay_high/worst_path.rpt}
write_checkpoint -force {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/opt_ExploreWithRemap+place_ExtraNetDelay_high/result.dcp}
set f [open {/home/brendan/Claude_sandbox/_worktrees/284-placement/build/284/udp_tx/opt_ExploreWithRemap+place_ExtraNetDelay_high/done.txt} w]; puts $f [expr {[clock seconds] - $t0}]; close $f
