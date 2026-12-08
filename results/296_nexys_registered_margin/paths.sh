#!/usr/bin/env bash
# The endpoint list of each routed build's worst setup paths (paths.tcl), in one heavy slot (Vivado 2026.1, memory cap 3G, hard timeout).
#   results/296_nexys_registered_margin/paths.sh arp_base_a arp_reg_a igmp_base_b igmp_reg_b
set -u
HAND=/home/brendan/Claude_sandbox/_handoff
LOG=$HAND/fpga_agent/progress/296.log
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
say() { echo "$(date '+%F %T') $*" >> "$LOG"; }
text="FPGA: 296 path report, $(date +%H:%M), expected end $(date -d "+15 min" +%H:%M), Vivado analysis only, peak 3G"
lock=""
for _ in $(seq 1 480); do
  if out="$("$HAND/take_heavy_slot.sh" "$text" 2>/dev/null)"; then lock="$(printf '%s' "$out" | grep -o '/[^ ]*\.lock' | head -1)"; break; fi
  say "296 path report: waiting for a heavy slot"; sleep 15
done
[ -n "$lock" ] || { say "296 path report: no slot in 2 hours"; exit 3; }
release() { case "$(cat "$lock" 2>/dev/null)" in "$text") rm -f "$lock"; say "296 path report: released $lock";; esac; }
trap release EXIT
set +u; . /opt/Xilinx/2026.1/Vivado/settings64.sh; set -u
mkdir -p "$ROOT/results/296_nexys_registered_margin/records/paths"
for b in "$@"; do
  d="$ROOT/designs/b296_pt_$b/build/base"
  timeout 900 systemd-run --user --scope -p MemoryMax=3G nice -n 15 vivado -mode batch -nojournal -nolog -source "$ROOT/results/296_nexys_registered_margin/paths.tcl" \
    -tclargs "$d/post_route.dcp" "$ROOT/results/296_nexys_registered_margin/records/paths/b296_pt_$b.txt" > "$ROOT/path_report_$b.log" 2>&1
  say "296 path report $b rc=$?"
done
