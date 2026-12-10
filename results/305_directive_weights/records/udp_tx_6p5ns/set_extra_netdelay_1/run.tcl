set_param general.maxThreads 1
file mkdir {/home/brendan/Claude_sandbox/_worktrees/305-dirweights/build/305_work/udp_tx_6p5ns/set_extra_netdelay_1}
set t0 [clock seconds]
open_checkpoint {/home/brendan/Claude_sandbox/_worktrees/305-dirweights/build/305_work/udp_tx_6p5ns/post_synth.dcp}
source {/home/brendan/Claude_sandbox/_worktrees/305-dirweights/flow/placement_id.tcl}
opt_design -directive Explore
place_design -directive ExtraNetDelay_high
phys_opt_design -directive Explore
placement_fingerprint {/home/brendan/Claude_sandbox/_worktrees/305-dirweights/build/305_work/udp_tx_6p5ns/set_extra_netdelay_1/placement_place.txt} 0
route_design -directive NoTimingRelaxation
phys_opt_design -directive Explore
placement_fingerprint {/home/brendan/Claude_sandbox/_worktrees/305-dirweights/build/305_work/udp_tx_6p5ns/set_extra_netdelay_1/placement_route.txt} 1
report_utilization -file {/home/brendan/Claude_sandbox/_worktrees/305-dirweights/build/305_work/udp_tx_6p5ns/set_extra_netdelay_1/utilization.rpt}
report_timing_summary -max_paths 5 -file {/home/brendan/Claude_sandbox/_worktrees/305-dirweights/build/305_work/udp_tx_6p5ns/set_extra_netdelay_1/timing_summary.rpt}
report_timing -max_paths 1 -path_type full -file {/home/brendan/Claude_sandbox/_worktrees/305-dirweights/build/305_work/udp_tx_6p5ns/set_extra_netdelay_1/worst_path.rpt}
write_checkpoint -force {/home/brendan/Claude_sandbox/_worktrees/305-dirweights/build/305_work/udp_tx_6p5ns/set_extra_netdelay_1/result.dcp}
set f [open {/home/brendan/Claude_sandbox/_worktrees/305-dirweights/build/305_work/udp_tx_6p5ns/set_extra_netdelay_1/done.txt} w]; puts $f [expr {[clock seconds] - $t0}]; close $f
