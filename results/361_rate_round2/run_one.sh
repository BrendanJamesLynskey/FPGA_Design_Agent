#!/usr/bin/env bash
# Brief 361: one agent run (pilot or benchmark development task) through the Claude Code arm. Usage: run_one.sh <pilot|bench> <id> <k>
# Preflight (CLI version, agent code, prompts pin, key file present, usage), heavy slot, memory-capped scope with a peak-memory sampler, usage readings.
# Exit: 0 ran, 3 stop flag, 4 preflight mismatch, 5 usage stop.
set -uo pipefail
KIND="${1:?kind}"; ID="${2:?id}"; K="${3:?k}"
ROOT=/home/brendan/Claude_sandbox/_worktrees/361-round2
export R361_COMMIT=79b78e76624cdf9dcfde1fd16d7e29dd5800de55   # main; one commit for the whole round (PREREG)
KB_PIN=040d3470a06c6fd42f6d19a55f5de94c54b78ff6
H=/home/brendan/Claude_sandbox/_handoff
EVAL=/home/brendan/Claude_sandbox/_worktrees/307-evalbin
PY=/home/brendan/Claude_sandbox/_worktrees/88-venv/bin/python
WANT="2.1.321 (Claude Code)"
# no new run at (FPGA Force executor stop - 2) or above; the stop is read from usage_stops.md before every run
STOP_PCT="$(awk -F'|' '/^\| FPGA Force \(/{gsub(/[^0-9]/,"",$4); print $4; exit}' "$H/usage_stops.md")"
[ -n "$STOP_PCT" ] || { echo "no FPGA Force stop in usage_stops.md: no new run"; exit 5; }
START_LIMIT=$((STOP_PCT - 2))
cd "$ROOT"; mkdir -p runs/_logs
LOG="runs/_logs/${ID}_r${K}.log"; STOP="$ROOT/runs/_logs/STOP"
export PATH="$EVAL/bin:$PATH" FDA_KNOWLEDGE=/home/brendan/Claude_sandbox/_worktrees/kb-prompts-pin FDA_PROMPTS_DIR=/home/brendan/Claude_sandbox/_worktrees/kb-prompts-pin/prompts FDA_SLOT_PREFIX=361
pct() { "$H/usage_check.sh" 2>&1 | sed -n 's/^Current week (all models): \([0-9]*\)%.*/\1/p' | head -1; }
[ -f "$STOP" ] && { echo "STOP flag present" | tee -a "$LOG"; exit 3; }
fail() { echo "$(date '+%F %T') PREFLIGHT_FAIL $1" | tee -a "$LOG"; touch "$STOP"; exit 4; }
[ "$("$EVAL/bin/claude" --version)" = "$WANT" ] || fail "cli version"
git diff --quiet "$R361_COMMIT" -- agent flow benchmark shell boards tools pilots ':!agent/tests' || fail "agent code differs from $R361_COMMIT"
[ "$(git -C "$FDA_KNOWLEDGE" rev-parse HEAD)" = "$KB_PIN" ] || fail "prompts worktree is not at $KB_PIN"
[ -f "$ROOT/.env" ] || fail "no key file in this worktree"
BEFORE="$(pct)"; echo "usage_before=$BEFORE" >> "$LOG"
if [ -z "$BEFORE" ] || [ "$BEFORE" -ge "$START_LIMIT" ]; then echo "usage $BEFORE >= $START_LIMIT: no new run" | tee -a "$LOG"; touch "$STOP"; exit 5; fi
if [ "$KIND" = pilot ]; then
  BOARD=kr260; SPEC="pilots/209/$ID/spec.md"; HID="results/227_requirements_readiness/pilot_hidden_specs/${ID}.md"
else
  BOARD=nexys_a7_100t; SPEC="benchmark/tasks/$ID/spec.md"; HID="benchmark/tasks/$ID/hidden/spec.yaml"
fi
PEAK_G="$("$PY" "$H/fpga_agent/resources/vivado_peak.py" "$ID" 2>/dev/null | sed -n 's/^peak \([0-9.]*\)G.*/\1/p' | head -1)"; PEAK_G="${PEAK_G:-5}"
CAP_G=$(( ${PEAK_G%.*} + 3 ))
TEXT="361: $ID agent run $K (Claude Code arm), $(date +%H:%M), expected end +240min, peak ${PEAK_G}G, Vivado impl"
HEAVY=""
until HEAVY="$("$H/take_heavy_slot.sh" "$TEXT" 2>/dev/null)"; do
  [ -f "$STOP" ] && { echo "STOP flag present while waiting" | tee -a "$LOG"; exit 3; }
  echo "$(date '+%F %T') waiting for a slot" >> "$LOG"; sleep 120
done
trap 'case "$(cat "$HEAVY" 2>/dev/null)" in "361: $ID agent run $K"*) rm -f "$HEAVY"; echo "## $(date +%F\ %H:%M) FPGA Force brief 361: $ID run $K released $(basename $HEAVY)" >> '"$H"'/confer_2026-12-07.md;; esac' EXIT
echo "slot $HEAVY taken $(date '+%F %T')" >> "$LOG"
echo "## $(date '+%F %H:%M') FPGA Force brief 361: $ID run $K taken $(basename $HEAVY), declared peak ${PEAK_G}G, Vivado impl, expected end $(date -d '+240 min' +%H:%M)" >> "$H/confer_2026-12-07.md"
BEFORE="$(pct)"; echo "usage_before_launch=$BEFORE" >> "$LOG"
if [ -z "$BEFORE" ] || [ "$BEFORE" -ge "$START_LIMIT" ]; then echo "usage $BEFORE >= $START_LIMIT after slot: no new run" | tee -a "$LOG"; touch "$STOP"; exit 5; fi
export FDA_HEAVY_SLOT="$HEAVY"
UNIT="fda361-${ID}-r${K}"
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
