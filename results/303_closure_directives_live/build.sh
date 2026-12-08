#!/usr/bin/env bash
# Brief 303: take one heavy slot, run measure.py (2 syntheses, 10 implementation runs), release the slot if it is still ours.
#   results/303_closure_directives_live/build.sh <work dir>
set -u
HAND=/home/brendan/Claude_sandbox/_handoff
LOG=$HAND/fpga_agent/progress/303.log
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="${PYTHON:-/home/brendan/Claude_sandbox/_worktrees/88-venv/bin/python}"
WORK="$(readlink -f "${1:?work dir}")"
say() { echo "$(date '+%F %T') $*" >> "$LOG"; }
text="FPGA: 303 builds, $(date +%H:%M), expected end $(date -d "+150 min" +%H:%M), Vivado impl, peak 3.5G"
lock=""
for _ in $(seq 1 1440); do
  if out="$("$HAND/take_heavy_slot.sh" "$text" 2>/dev/null)"; then lock="$(printf '%s' "$out" | grep -o '/[^ ]*\.lock' | head -1)"; break; fi
  sleep 15
done
[ -n "$lock" ] || { say "303 builds: no slot in 6 hours"; exit 3; }
say "303 builds: took $lock"
release() { case "$(cat "$lock" 2>/dev/null)" in "$text") rm -f "$lock"; say "303 builds: released $lock";; esac; }
trap release EXIT
set +u; . /opt/Xilinx/2026.1/Vivado/settings64.sh; set -u
cd "$ROOT" || exit 2
mkdir -p "$WORK"
FDA_BUILD_CACHE=0 timeout 14400 "$PY" results/303_closure_directives_live/measure.py "$WORK"
rc=$?
say "303 builds: measure.py rc=$rc"
exit $rc
