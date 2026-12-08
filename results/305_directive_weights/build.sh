#!/usr/bin/env bash
# Brief 305: take one heavy slot, run measure.py (3 syntheses, 4 implementation runs), release the slot if it is still ours.
#   results/305_directive_weights/build.sh <work dir> [spare job name:arm:n ...]
set -u
HAND=/home/brendan/Claude_sandbox/_handoff
LOG=$HAND/fpga_agent/progress/305.log
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="${PYTHON:-/home/brendan/Claude_sandbox/_worktrees/88-venv/bin/python}"
WORK="$(readlink -f "${1:?work dir}")"; shift
say() { echo "$(date '+%F %T') $*" >> "$LOG"; }
text="FPGA: 305 builds, $(date +%H:%M), expected end $(date -d "+120 min" +%H:%M), Vivado impl, peak 3.5G"
lock=""
for _ in $(seq 1 1440); do
  if out="$("$HAND/take_heavy_slot.sh" "$text" 2>/dev/null)"; then lock="$(printf '%s' "$out" | grep -o '/[^ ]*\.lock' | head -1)"; break; fi
  sleep 15
done
[ -n "$lock" ] || { say "305 builds: no slot in 6 hours"; exit 3; }
say "305 builds: took $lock"
release() { case "$(cat "$lock" 2>/dev/null)" in "$text") rm -f "$lock"; say "305 builds: released $lock";; esac; }
trap release EXIT
set +u; . /opt/Xilinx/2026.1/Vivado/settings64.sh; set -u
cd "$ROOT" || exit 2
mkdir -p "$WORK"
FDA_BUILD_CACHE=0 timeout 14400 "$PY" results/305_directive_weights/measure.py "$WORK" "$@"
rc=$?
say "305 builds: measure.py rc=$rc"
exit $rc
