#!/usr/bin/env bash
# Builds of brief 299, one after the other, in one heavy slot (flow/run_vivado.sh, Vivado 2026.1, memory cap 4G, hard timeout).
#
#   results/299_regpair_more_placements/build_all.sh igmp_base_r1 igmp_reg_r1 igmp_base_n1 ...      (build ids of builds.py)
#
# Waits for a slot (polls take_heavy_slot.sh, which keeps the fair order), releases it only if the lock still holds this job's own text,
# and writes one progress line per build to _handoff/fpga_agent/progress/299.log. Run from the repository root (or a worktree of it).
set -u
HAND=/home/brendan/Claude_sandbox/_handoff
LOG=$HAND/fpga_agent/progress/299.log
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="${PYTHON:-/home/brendan/Claude_sandbox/_worktrees/88-venv/bin/python}"
say() { echo "$(date '+%F %T') $*" >> "$LOG"; }
text="FPGA: 299 builds, $(date +%H:%M), expected end $(date -d "+$(( $# * 6 + 10 )) min" +%H:%M), Vivado impl, peak 4G"
lock=""
for _ in $(seq 1 720); do                       # up to 3 hours of waiting
  if out="$("$HAND/take_heavy_slot.sh" "$text" 2>/dev/null)"; then lock="$(printf '%s' "$out" | grep -o '/[^ ]*\.lock' | head -1)"; break; fi
  say "299 builds: waiting for a heavy slot ($(cat "$HAND"/heavy_slot.lock 2>/dev/null | head -1 | cut -c1-60))"
  sleep 15
done
[ -n "$lock" ] || { say "299 builds: no slot in 3 hours"; exit 3; }
say "299 builds: took $lock"
release() { case "$(cat "$lock" 2>/dev/null)" in "$text") rm -f "$lock"; say "299 builds: released $lock";; esac; }
trap release EXIT
set +u; . /opt/Xilinx/2026.1/Vivado/settings64.sh; set -u
cd "$ROOT" || exit 2
rc=0
n=0
for b in "$@"; do
  n=$((n + 1))
  name="$("$PY" -c "import sys; sys.path.insert(0, 'results/299_regpair_more_placements'); import builds; print(builds.name(sys.argv[1]))" "$b")"
  d="designs/$name"
  say "299 build $d start [$n of $#]"
  MEM_MAX=4G PYTHON="$PY" FDA_VIVADO_THREADS=2 timeout 3000 nice -n 15 flow/run_vivado.sh "$d" base > "build_$name.log" 2>&1
  r=$?
  say "299 build $d rc=$r [$n of $#]"
  [ $r -eq 0 ] || rc=1
done
say "299 builds: finished rc=$rc"
exit $rc
