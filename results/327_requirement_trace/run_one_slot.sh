#!/usr/bin/env bash
# Brief 327: one oracle-customer run of one pilot to stage 2, inside a heavy slot (stage 2 runs a Vivado elaboration, see PREREG amendment 3). Usage: run_one_slot.sh <id> [loose|standard]
set -uo pipefail
ID="${1:?id}"; REQ="${2:-loose}"
ROOT=/home/brendan/Claude_sandbox/_worktrees/327-trace
H=/home/brendan/Claude_sandbox/_handoff
EVAL=/home/brendan/Claude_sandbox/_worktrees/307-evalbin
PY=/home/brendan/Claude_sandbox/_worktrees/88-venv/bin/python
WANT="2.1.321 (Claude Code)"
cd "$ROOT"; mkdir -p runs/_logs
LOG="runs/_logs/${ID}_t327_${REQ}.log"; STOP="$ROOT/runs/_logs/STOP"
export PATH="$EVAL/bin:$PATH" FDA_KNOWLEDGE=/home/brendan/Claude_sandbox/_worktrees/kb-prompts-pin
pct() { "$H/usage_check.sh" 2>&1 | sed -n 's/^Current week (all models): \([0-9]*\)%.*/\1/p' | head -1; }
[ -f "$STOP" ] && { echo "STOP flag present" | tee -a "$LOG"; exit 3; }
if [ "$("$EVAL/bin/claude" --version)" != "$WANT" ]; then echo "$(date '+%F %T') PREFLIGHT_FAIL cli version" | tee -a "$LOG"; touch "$STOP"; exit 4; fi
BEFORE="$(pct)"; echo "usage_before=$BEFORE" >> "$LOG"
if [ -z "$BEFORE" ] || [ "$BEFORE" -ge 66 ]; then echo "usage $BEFORE >= 66: no new run" | tee -a "$LOG"; touch "$STOP"; exit 5; fi
until [ "$(cut -d' ' -f1 /proc/loadavg | cut -d. -f1)" -lt 6 ] && [ "$(free -m | awk '/Mem:/{print $7}')" -gt 12288 ]; do echo "$(date '+%F %T') waiting: load/memory rule for sim-only runs" >> "$LOG"; sleep 120; done
echo "load=$(cut -d' ' -f1 /proc/loadavg) free_gb=$(free -g | awk '/Mem:/{print $7}')" >> "$LOG"
TEXT="327: $ID oracle-customer run (stage 2, Vivado elaboration), $(date +%H:%M), expected end +45min, peak 5G, Vivado"
HEAVY=""
until HEAVY="$("$H/take_heavy_slot.sh" "$TEXT")"; do echo "$(date '+%F %T') waiting for a slot" >> "$LOG"; sleep 120; done
trap 'case "$(cat "$HEAVY" 2>/dev/null)" in "327: $ID oracle-customer run"*) rm -f "$HEAVY"; echo "## $(date +%F\ %H:%M) FPGA Force brief 327: $ID released $(basename $HEAVY)" >> "$H/confer_2026-12-07.md";; esac' EXIT
echo "slot $HEAVY taken $(date '+%F %T')" >> "$LOG"
export FDA_HEAVY_SLOT="$HEAVY"
echo "## $(date '+%F %H:%M') FPGA Force brief 327: $ID oracle-customer run taken $(basename $HEAVY), declared peak 5G, expected end $(date -d '+50 min' +%H:%M)" >> "$H/confer_2026-12-07.md"
echo "start $(date '+%F %T')" >> "$LOG"
systemd-run --user --scope -q -u "fda327-${ID}-${REQ}" -p MemoryMax=6G nice -n 15 \
  "$PY" -m agent run "pilots/209/$ID/spec.md" --name "${ID}_t327_${REQ}" --board kr260 --review off --interview oracle \
  --hidden-spec "results/227_requirements_readiness/pilot_hidden_specs/${ID}.md" --requirements "$REQ" --verif-level V2 --budget-scale 3.5 \
  --harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code --stop-after 2 >> "$LOG" 2>&1
echo "exit $? $(date '+%F %T')" >> "$LOG"
echo "usage_after=$(pct)" >> "$LOG"
echo "## $(date '+%F %H:%M') FPGA Force brief 327: $ID oracle-customer run finished" >> "$H/confer_2026-12-07.md"
