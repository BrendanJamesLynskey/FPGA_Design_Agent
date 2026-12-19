#!/usr/bin/env bash
# Brief 333: one lane of the run queue (start two for two lanes). Claims the next unclaimed line of queue.txt (atomic mkdir), runs it, records it.
set -uo pipefail
ROOT=/home/brendan/Claude_sandbox/_worktrees/333-rate; cd "$ROOT"
R=results/333_rate_baseline; PY=/home/brendan/Claude_sandbox/_worktrees/88-venv/bin/python
mkdir -p runs/_logs/claims
LANE="${1:-1}"
# Lane 2 takes no new run from 16:15 on 19 Dec (planner, APL HO4 queues for slot 2 at about 16:45 and has priority): set LANE2_DEADLINE (epoch) for lane 2.
if [ "$LANE" = 2 ]; then export LANE2_DEADLINE="$(date -d '2026-12-19 16:15' +%s)"; fi
while read -r KIND ID K; do
  [ -f runs/_logs/STOP ] && { echo "lane $LANE: STOP flag"; exit 0; }
  [ -n "${LANE2_DEADLINE:-}" ] && [ "$(date +%s)" -ge "$LANE2_DEADLINE" ] && { echo "lane $LANE: past the lane 2 deadline"; exit 0; }
  mkdir "runs/_logs/claims/${ID}_r${K}" 2>/dev/null || continue
  echo "$(date '+%F %T') lane $LANE: $KIND $ID r$K claimed" >> runs/_logs/driver.log
  bash "$R/run_one.sh" "$KIND" "$ID" "$K"; rc=$?
  echo "$(date '+%F %T') lane $LANE: $KIND $ID r$K run_one exit $rc" >> runs/_logs/driver.log
  if [ "$rc" -ne 0 ]; then rmdir "runs/_logs/claims/${ID}_r${K}"; [ "$rc" -ge 3 ] && exit 0; continue; fi
  "$PY" "$R/record_run.py" "$KIND" "$ID" "$K" >> runs/_logs/driver.log 2>&1
  echo "$(date '+%F %T') lane $LANE: $KIND $ID r$K recorded" >> runs/_logs/driver.log
done < "$R/queue.txt"
echo "$(date '+%F %T') lane $LANE: queue finished" >> runs/_logs/driver.log
