#!/usr/bin/env bash
# Builds of brief 304, one after the other, in one heavy slot (flow/run_vivado.sh, Vivado 2026.1, memory cap 4G, hard timeout).
#
#   results/304_boundary_real_pin/build_all.sh A_a B_a C_a
#
# Waits for a slot (polls take_heavy_slot.sh, which keeps the fair order), releases it only if the lock still holds this job's own text,
# and writes one progress line per build to _handoff/fpga_agent/progress/304.log. Run from the repository root (or a worktree of it).
set -u
export FDA_VIVADO_MAX=2
HAND=/home/brendan/Claude_sandbox/_handoff
LOG=$HAND/fpga_agent/progress/304.log
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="${PYTHON:-/home/brendan/Claude_sandbox/_worktrees/88-venv/bin/python}"
say() { echo "$(date '+%F %T') $*" >> "$LOG"; }
text="FPGA: 304 builds, $(date +%H:%M), expected end $(date -d "+40 min" +%H:%M), Vivado impl, peak 4G"
lock=""
for _ in $(seq 1 480); do                       # up to 2 hours of waiting
  if out="$("$HAND/take_heavy_slot.sh" "$text" 2>/dev/null)"; then lock="$(printf '%s' "$out" | grep -o '/[^ ]*\.lock' | head -1)"; break; fi
  say "304 builds: waiting for a heavy slot ($(cat "$HAND"/heavy_slot.lock 2>/dev/null | head -1 | cut -c1-60))"
  sleep 15
done
[ -n "$lock" ] || { say "304 builds: no slot in 2 hours"; exit 3; }
say "304 builds: took $lock"
release() { case "$(cat "$lock" 2>/dev/null)" in "$text") rm -f "$lock"; say "304 builds: released $lock";; esac; }
trap release EXIT
set +u; . /opt/Xilinx/2026.1/Vivado/settings64.sh; set -u
cd "$ROOT" || exit 2
rc=0
for b in "$@"; do
  d="designs/b304_pt_$b"
  say "304 build $d start"
  MEM_MAX=4G PYTHON="$PY" FDA_VIVADO_THREADS=2 timeout 3000 nice -n 15 flow/run_vivado.sh "$d" base > "build_b304_pt_$b.log" 2>&1
  r=$?
  w="$(grep -h -o 'WNS[^,]*' "$d/build/base/timing_summary.rpt" 2>/dev/null | head -1)"
  say "304 build $d rc=$r"
  mkdir -p "$ROOT/results/304_boundary_real_pin/records/paths"
  if [ -f "$d/build/base/post_route.dcp" ]; then
    timeout 900 systemd-run --user --scope -p MemoryMax=3G nice -n 15 vivado -mode batch -nojournal -nolog -source "$ROOT/results/304_boundary_real_pin/paths.tcl" \
      -tclargs "$d/build/base/post_route.dcp" "$ROOT/results/304_boundary_real_pin/records/paths/b304_pt_$b" > "$ROOT/path_report_$b.log" 2>&1
    say "304 path report $b rc=$?"
  fi
  [ $r -eq 0 ] || rc=1
done
say "304 builds: finished rc=$rc"
exit $rc
