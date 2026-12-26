#!/usr/bin/env bash
# Brief 361: one lane of the run queue (start two for two lanes). Claims the next unclaimed line of queue.txt (atomic mkdir), runs it, records it.
set -uo pipefail
ROOT=/home/brendan/Claude_sandbox/_worktrees/361-round2; cd "$ROOT"
export R361_COMMIT=63012fb12804ca21529a18a8ef41775cab8b298c   # the recorder needs it (333 lost it here)
R=results/361_rate_round2; PY=/home/brendan/Claude_sandbox/_worktrees/88-venv/bin/python
mkdir -p runs/_logs/claims
LANE="${1:-1}"; MAX="${2:-0}"; N=0   # MAX runs for this lane (0: the whole queue)
while read -r KIND ID K; do
  [ -f runs/_logs/STOP ] && { echo "lane $LANE: STOP flag"; exit 0; }
  mkdir "runs/_logs/claims/${ID}_r${K}" 2>/dev/null || continue
  echo "$(date '+%F %T') lane $LANE: $KIND $ID r$K claimed" >> runs/_logs/driver.log
  bash "$R/run_one.sh" "$KIND" "$ID" "$K"; rc=$?
  echo "$(date '+%F %T') lane $LANE: $KIND $ID r$K run_one exit $rc" >> runs/_logs/driver.log
  if [ "$rc" -ne 0 ]; then rmdir "runs/_logs/claims/${ID}_r${K}"; [ "$rc" -ge 3 ] && exit 0; continue; fi
  "$PY" "$R/record_run.py" "$KIND" "$ID" "$K" >> runs/_logs/driver.log 2>&1
  if [ ! -f "$R/records/${ID}_r${K}/run_record.json" ]; then     # never drop a run out of the pairs silently
    touch runs/_logs/STOP; echo "$(date '+%F %T') lane $LANE: $KIND $ID r$K NO RECORD, STOP set" >> runs/_logs/driver.log; exit 1
  fi
  echo "$(date '+%F %T') lane $LANE: $KIND $ID r$K recorded" >> runs/_logs/driver.log
  # leak gate (planner 2026-12-21): a non-zero count stops every lane before anything is pushed; redact first, then re-scan
  git add -N "$R/records/${ID}_r${K}" 2>/dev/null   # leak_scan reads tracked files only: make the new record visible to it (22 Dec)
  LEAK="$("$PY" tools/prompts/leak_scan.py --prompts-dir /home/brendan/Claude_sandbox/_worktrees/kb-prompts-pin/prompts 2>&1 | tail -1)"
  echo "$(date '+%F %T') lane $LANE: leak_scan: $LEAK" >> runs/_logs/driver.log
  case "$LEAK" in "0 file(s)"*) ;; *) touch runs/_logs/STOP; echo "$(date '+%F %T') lane $LANE: LEAK HIT, STOP set" >> runs/_logs/driver.log; exit 0;; esac
  N=$((N+1)); [ "$MAX" -gt 0 ] && [ "$N" -ge "$MAX" ] && { echo "$(date '+%F %T') lane $LANE: $N run(s) done, as asked" >> runs/_logs/driver.log; exit 0; }
  sleep 120   # gap after each release so a waiting partner-project job can take a slot (planner 2026-12-20)
done < "$R/queue.txt"
echo "$(date '+%F %T') lane $LANE: queue finished" >> runs/_logs/driver.log
