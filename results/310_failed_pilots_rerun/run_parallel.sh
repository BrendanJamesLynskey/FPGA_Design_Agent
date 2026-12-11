#!/usr/bin/env bash
# Brief 310 amendment 1: runs 5-9 two at a time (p4 r2 was already running from run_all.sh). Never more than two active.
# Starts the next run in the pre-registered order whenever fewer than two are active. Stops on the STOP flag.
D="$(dirname "$0")"; L=/home/brendan/Claude_sandbox/_worktrees/310-rerun/runs/_logs
Q=("p5_async_fifo 2" "p6_glitchfree_mux 2" "p4_fir_dsp 3" "p5_async_fifo 3" "p6_glitchfree_mux 3")
PIDS=()
active() { local n=0; [ -f $L/p4_fir_dsp_r2.done ] || n=1; for p in "${PIDS[@]}"; do kill -0 $p 2>/dev/null && n=$((n+1)); done; echo $n; }
for item in "${Q[@]}"; do
  set -- $item
  while [ "$(active)" -ge 2 ]; do sleep 20; done
  [ -f $L/STOP ] && break
  echo "$(date '+%F %T') 310: starting $1 run $2 (active $(active))" >> /home/brendan/Claude_sandbox/_handoff/fpga_agent/progress/310.log
  "$D/run_one_par.sh" "$1" "$2" & PIDS+=($!)
  sleep 90   # let this run take its slot before the next start is considered
done
wait
echo "$(date '+%F %T') 310: parallel queue finished" >> /home/brendan/Claude_sandbox/_handoff/fpga_agent/progress/310.log
