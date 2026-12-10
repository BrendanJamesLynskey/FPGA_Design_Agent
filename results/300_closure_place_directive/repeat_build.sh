#!/usr/bin/env bash
# Brief 300: build brief 299's b299_pt_igmp_base_n1 (place_directive Explore) twice, in one heavy slot, build cache off, and keep both builds' records.
#
#   python3 results/299_regpair_more_placements/builds.py gen       # writes designs/b299_pt_igmp_base_n1 (git-ignored)
#   results/300_closure_place_directive/repeat_build.sh
#
# Waits for a slot, releases it only if the lock still holds this job's own text, writes one progress line per build to
# _handoff/fpga_agent/progress/300.log. Run from the repository root (or a worktree of it). The peak (anonymous memory of the scope) goes to the log.
set -u
HAND=/home/brendan/Claude_sandbox/_handoff
LOG=$HAND/fpga_agent/progress/300.log
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PY="${PYTHON:-/home/brendan/Claude_sandbox/_worktrees/88-venv/bin/python}"
D=designs/b299_pt_igmp_base_n1
OUT=results/300_closure_place_directive/records/builds
say() { echo "$(date '+%F %T') $*" >> "$LOG"; }
text="FPGA: 300 repeat builds, $(date +%H:%M), expected end $(date -d "+30 min" +%H:%M), Vivado impl, peak 3G"
lock=""
for _ in $(seq 1 720); do
  if out="$("$HAND/take_heavy_slot.sh" "$text" 2>/dev/null)"; then lock="$(printf '%s' "$out" | grep -o '/[^ ]*\.lock' | head -1)"; break; fi
  say "300 repeat builds: waiting for a heavy slot ($(head -1 "$HAND"/heavy_slot.lock 2>/dev/null | cut -c1-60))"
  sleep 15
done
[ -n "$lock" ] || { say "300 repeat builds: no slot in 3 hours"; exit 3; }
say "300 repeat builds: took $lock"
release() { case "$(cat "$lock" 2>/dev/null)" in "$text") rm -f "$lock"; say "300 repeat builds: released $lock";; esac; }
trap release EXIT
set +u; . /opt/Xilinx/2026.1/Vivado/settings64.sh; set -u
cd "$ROOT" || exit 2
rc=0
for n in $(seq "${FROM:-1}" 2); do
  say "300 repeat build $n of 2 start"
  FDA_BUILD_CACHE=0 FDA_RESULT_HASH=1 MEM_MAX=4G PYTHON="$PY" FDA_VIVADO_THREADS=2 timeout 3000 nice -n 15 flow/run_vivado.sh "$D" base > "build_300_$n.log" 2>&1
  r=$?
  say "300 repeat build $n of 2 rc=$r"
  # rc 1 is the gate verdict (the routed WNS is negative at this clock, as in brief 299), not a failed build: what counts is that the build reached the end
  [ -f "$D/build/base/placement_id.json" ] || { rc=1; say "300 repeat build $n of 2: no placement_id.json"; break; }
  mkdir -p "$OUT/$n"
  for f in placement_id.json timing_summary.rpt timing_worst_setup.rpt timing_summary_place.rpt time.txt gates.json run.json place_directive.txt prepare.json utilization.rpt; do
    [ -f "$D/build/base/$f" ] && cp "$D/build/base/$f" "$OUT/$n/"
  done
  mv "$D/build" "$D/build_rep$n"
done
say "300 repeat builds: finished rc=$rc"
exit $rc
