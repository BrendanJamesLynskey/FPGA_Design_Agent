#!/usr/bin/env bash
# Brief 341: one agent run of one pilot design through the Claude Code arm (one at a time). Usage: run_one.sh <id> <k>
# Preflight (CLI version, usage), heavy slot, memory-capped scope with a peak-memory sampler, post-run subscription check.
set -uo pipefail
ID="${1:?id}"; K="${2:?k}"
ROOT=/home/brendan/Claude_sandbox/_worktrees/341-p5board
H=/home/brendan/Claude_sandbox/_handoff
EVAL=/home/brendan/Claude_sandbox/_worktrees/307-evalbin
PY=/home/brendan/Claude_sandbox/_worktrees/88-venv/bin/python
WANT="2.1.321 (Claude Code)"
cd "$ROOT"; mkdir -p runs/_logs
R="results/341_board_bringup"; LOG="runs/_logs/${ID}_r${K}.log"; STOP="$ROOT/runs/_logs/STOP"
export PATH="$EVAL/bin:$PATH" FDA_KNOWLEDGE=/home/brendan/Claude_sandbox/_worktrees/kb-prompts-pin
pct() { "$H/usage_check.sh" 2>&1 | sed -n 's/^Current week (all models): \([0-9]*\)%.*/\1/p' | head -1; }
[ -f "$STOP" ] && { echo "STOP flag present" | tee -a "$LOG"; exit 3; }
if [ "$("$EVAL/bin/claude" --version)" != "$WANT" ]; then echo "$(date '+%F %T') PREFLIGHT_FAIL cli version" | tee -a "$LOG"; touch "$STOP"; exit 4; fi
BEFORE="$(pct)"; echo "usage_before=$BEFORE" >> "$LOG"
if [ -z "$BEFORE" ] || [ "$BEFORE" -ge 85 ]; then echo "usage $BEFORE >= 85: no new run" | tee -a "$LOG"; touch "$STOP"; exit 5; fi
TEXT="341: $ID agent run $K (Claude Code arm), $(date +%H:%M), expected end +90min, peak 6G, Vivado impl"
HEAVY=""
# Brief 341: 333 and partner-project jobs have priority and this run never queues ahead: it calls take_heavy_slot only while no other
# session has a live entry in slot_waiters, and drops its own entry after a refusal so it never blocks anyone.
other_waiters() { local now w c f l; now=$(date +%s)
  for w in "$H"/slot_waiters/*; do [ -f "$w" ] || continue; [ "$(basename "$w")" = 341 ] && continue
    read -r c f l < "$w" || continue; [ $((now - ${l:-0})) -le 420 ] && return 0; done; return 1; }
until ! other_waiters && HEAVY="$("$H/take_heavy_slot.sh" "$TEXT" 2>/dev/null)"; do
  rm -- "$H/slot_waiters/341" 2>/dev/null; echo "$(date '+%F %T') waiting for a slot" >> "$LOG"; sleep 20; done
trap 'case "$(cat "$HEAVY" 2>/dev/null)" in "341: $ID agent run $K"*) rm -f "$HEAVY"; echo "## $(date +%F\ %H:%M) FPGA Force brief 341: $ID run $K released $(basename $HEAVY)" >> /home/brendan/Claude_sandbox/_handoff/confer_2026-12-07.md;; esac' EXIT
echo "slot $HEAVY taken $(date '+%F %T')" >> "$LOG"
echo "## $(date '+%F %H:%M') FPGA Force brief 341: $ID run $K taken $(basename $HEAVY), declared peak 6G, Vivado impl, expected end $(date -d '+100 min' +%H:%M)" >> /home/brendan/Claude_sandbox/_handoff/confer_2026-12-07.md
BEFORE="$(pct)"; echo "usage_before_launch=$BEFORE" >> "$LOG"
export FDA_HEAVY_SLOT="$HEAVY"
UNIT="fda341-${ID}-r${K}"
( PEAK=0; CG=/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/$UNIT.scope
  while sleep 20; do v=$(cat $CG/memory.peak 2>/dev/null) && [ -n "$v" ] && { [ "$v" -gt "$PEAK" ] && PEAK=$v; echo $PEAK > "runs/_logs/${ID}_r${K}.peak"; }; [ -f "runs/_logs/${ID}_r${K}.done" ] && break; done ) &
SAMP=$!
echo "start $(date '+%F %T')" >> "$LOG"
systemd-run --user --scope -q -u "$UNIT" -p MemoryMax=7G nice -n 15 \
  "$PY" -m agent run "pilots/209/$ID/spec.md" --name "${ID}_r${K}" --board kr260 --review off --interview off --verif-level V2 --budget-scale 3.5 \
  --harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code >> "$LOG" 2>&1
echo "exit $? $(date '+%F %T')" >> "$LOG"
touch "runs/_logs/${ID}_r${K}.done"; wait $SAMP 2>/dev/null
echo "usage_after=$(pct)" >> "$LOG"
