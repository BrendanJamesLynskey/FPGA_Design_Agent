#!/usr/bin/env bash
# Brief 333: one agent run (pilot or benchmark development task) through the Claude Code arm. Usage: run_one.sh <pilot|bench> <id> <k>
# Preflight (CLI version, usage), heavy slot, memory-capped scope with a peak-memory sampler, usage readings. Exit: 0 ran, 3 stop flag, 4 CLI mismatch, 5 usage stop.
set -uo pipefail
KIND="${1:?kind}"; ID="${2:?id}"; K="${3:?k}"
ROOT=/home/brendan/Claude_sandbox/_worktrees/333-rate
export R333_COMMIT=809f669f44350c572d97845804770263f2527155   # the pre-registered code commit (main 8c1128f6b + the SW0 benchmark amendment)
H=/home/brendan/Claude_sandbox/_handoff
EVAL=/home/brendan/Claude_sandbox/_worktrees/307-evalbin
PY=/home/brendan/Claude_sandbox/_worktrees/88-venv/bin/python
WANT="2.1.321 (Claude Code)"
START_LIMIT=84          # no run starts at this weekly usage or above (executor stop 87 minus 3)
cd "$ROOT"; mkdir -p runs/_logs
LOG="runs/_logs/${ID}_r${K}.log"; STOP="$ROOT/runs/_logs/STOP"
export PATH="$EVAL/bin:$PATH" FDA_KNOWLEDGE=/home/brendan/Claude_sandbox/_worktrees/kb-prompts-pin FDA_PROMPTS_DIR=/home/brendan/Claude_sandbox/_worktrees/kb-prompts-pin/prompts FDA_SLOT_PREFIX=333
pct() { "$H/usage_check.sh" 2>&1 | sed -n 's/^Current week (all models): \([0-9]*\)%.*/\1/p' | head -1; }
[ -f "$STOP" ] && { echo "STOP flag present" | tee -a "$LOG"; exit 3; }
if [ "$("$EVAL/bin/claude" --version)" != "$WANT" ]; then echo "$(date '+%F %T') PREFLIGHT_FAIL cli version" | tee -a "$LOG"; touch "$STOP"; exit 4; fi
BEFORE="$(pct)"; echo "usage_before=$BEFORE" >> "$LOG"
if [ -z "$BEFORE" ] || [ "$BEFORE" -ge "$START_LIMIT" ]; then echo "usage $BEFORE >= $START_LIMIT: no new run" | tee -a "$LOG"; touch "$STOP"; exit 5; fi
if [ "$KIND" = pilot ]; then
  BOARD=kr260; SPEC="pilots/209/$ID/spec.md"; HID="results/227_requirements_readiness/pilot_hidden_specs/${ID}.md"
else
  BOARD=nexys_a7_100t; SPEC="benchmark/tasks/$ID/spec.md"; HID="benchmark/tasks/$ID/hidden/spec.yaml"
fi
PEAK_G="$("$PY" "$H/fpga_agent/resources/vivado_peak.py" "$ID" 2>/dev/null | sed -n 's/^peak \([0-9.]*\)G.*/\1/p' | head -1)"; PEAK_G="${PEAK_G:-5}"
CAP_G=$(( ${PEAK_G%.*} + 3 ))
TEXT="333: $ID agent run $K (Claude Code arm), $(date +%H:%M), expected end +240min, peak ${PEAK_G}G, Vivado impl"
HEAVY=""
until HEAVY="$("$H/take_heavy_slot.sh" "$TEXT" 2>/dev/null)"; do
  [ -f "$STOP" ] && { echo "STOP flag present while waiting" | tee -a "$LOG"; exit 3; }
  [ -n "${LANE2_DEADLINE:-}" ] && [ "$(date +%s)" -ge "$LANE2_DEADLINE" ] && { echo "lane 2 deadline reached while waiting (HO4 rule)" | tee -a "$LOG"; exit 3; }
  echo "$(date '+%F %T') waiting for a slot" >> "$LOG"; sleep 120
done
trap 'case "$(cat "$HEAVY" 2>/dev/null)" in "333: $ID agent run $K"*) rm -f "$HEAVY"; echo "## $(date +%F\ %H:%M) FPGA Force brief 333: $ID run $K released $(basename $HEAVY)" >> '"$H"'/confer_2026-12-07.md;; esac' EXIT
echo "slot $HEAVY taken $(date '+%F %T')" >> "$LOG"
echo "## $(date '+%F %H:%M') FPGA Force brief 333: $ID run $K taken $(basename $HEAVY), declared peak ${PEAK_G}G, Vivado impl, expected end $(date -d '+240 min' +%H:%M)" >> "$H/confer_2026-12-07.md"
BEFORE="$(pct)"; echo "usage_before_launch=$BEFORE" >> "$LOG"
if [ -z "$BEFORE" ] || [ "$BEFORE" -ge "$START_LIMIT" ]; then echo "usage $BEFORE >= $START_LIMIT after slot: no new run" | tee -a "$LOG"; touch "$STOP"; exit 5; fi
export FDA_HEAVY_SLOT="$HEAVY"
UNIT="fda333-${ID}-r${K}"
( PK=0; CG=/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/$UNIT.scope
  while sleep 20; do v=$(cat $CG/memory.peak 2>/dev/null) && [ -n "$v" ] && { [ "$v" -gt "$PK" ] && PK=$v; echo $PK > "runs/_logs/${ID}_r${K}.peak"; }; [ -f "runs/_logs/${ID}_r${K}.done" ] && break; done ) &
SAMP=$!
echo "start $(date '+%F %T')" >> "$LOG"
systemd-run --user --scope -q -u "$UNIT" -p MemoryMax=${CAP_G}G nice -n 15 \
  "$PY" -m agent run "$SPEC" --name "${ID}_r${K}" --board "$BOARD" --review off --interview oracle --hidden-spec "$HID" --requirements loose \
  --verif-level V2 --budget-scale 3.5 --harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code >> "$LOG" 2>&1
echo "exit $? $(date '+%F %T')" >> "$LOG"
touch "runs/_logs/${ID}_r${K}.done"; wait $SAMP 2>/dev/null
echo "usage_after=$(pct)" >> "$LOG"
exit 0
