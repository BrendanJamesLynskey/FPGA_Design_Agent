#!/usr/bin/env bash
# The pad-path reports of each routed build (paths.tcl), in one heavy slot (Vivado 2026.1 analysis only, memory cap 3G, hard timeout).
#   results/306_pad_charge/paths.sh A_a B_a C_a
set -u
export FDA_VIVADO_MAX=2
HAND=/home/brendan/Claude_sandbox/_handoff
LOG=$HAND/fpga_agent/progress/306.log
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
say() { echo "$(date '+%F %T') $*" >> "$LOG"; }
text="FPGA: 306 path report, $(date +%H:%M), expected end $(date -d "+15 min" +%H:%M), Vivado analysis only, peak 3G"
lock=""
for _ in $(seq 1 480); do
  if out="$("$HAND/take_heavy_slot.sh" "$text" 2>/dev/null)"; then lock="$(printf '%s' "$out" | grep -o '/[^ ]*\.lock' | head -1)"; break; fi
  sleep 15
done
[ -n "$lock" ] || { say "306 path report: no slot in 2 hours"; exit 3; }
release() { case "$(cat "$lock" 2>/dev/null)" in "$text") rm -f "$lock"; say "306 path report: released $lock";; esac; }
trap release EXIT
set +u; . /opt/Xilinx/2026.1/Vivado/settings64.sh; set -u
mkdir -p "$ROOT/results/306_pad_charge/records/paths"
for b in "$@"; do
  d="$ROOT/designs/b306_pt_$b/build/base"
  timeout 900 systemd-run --user --scope -p MemoryMax=3G nice -n 15 vivado -mode batch -nojournal -nolog -source "$ROOT/results/306_pad_charge/paths.tcl" \
    -tclargs "$d/post_route.dcp" "$ROOT/results/306_pad_charge/records/paths/b306_pt_$b" > "$ROOT/path_report_$b.log" 2>&1
  say "306 path report $b rc=$?"
done
