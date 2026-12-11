#!/usr/bin/env bash
# Brief 310: the nine runs in the pre-registered order, one at a time. Stops at the first STOP flag (usage or PREFLIGHT_FAIL).
D="$(dirname "$0")"
for k in 1 2 3; do for id in p4_fir_dsp p5_async_fifo p6_glitchfree_mux; do
  "$D/run_one.sh" "$id" "$k" || exit $?
  echo "$(date '+%F %T') 310: finished $id run $k" >> /home/brendan/Claude_sandbox/_handoff/fpga_agent/progress/310.log
done; done
