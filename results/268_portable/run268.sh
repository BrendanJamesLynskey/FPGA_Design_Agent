#!/bin/bash
# Brief 268: one live run, stages 0 to 2, all three services on.   run268.sh <tag> <design> <portable|fpga> [extra agent flags...]
# Claude Code on the plan (pinned CLI), simulation only (no Vivado, no Verilator build of a whole SoC: no heavy slot), prompts from the brief's knowledge checkout.
# Paths are this machine's. Stops (exit 5) when this week's usage is 45% or more; waits while the load is 6 or more or less than 12 GB is available.
set -u
TAG=$1; D=$2; ARM=$3; shift 3; EXTRA="$*"
W=/home/brendan/Claude_sandbox/_worktrees/268-portable; KB=/home/brendan/Claude_sandbox/_worktrees/268-kb
H=/home/brendan/Claude_sandbox/_handoff; CLI=/home/brendan/Claude_sandbox/_scratch_227/bin
S=/home/brendan/Claude_sandbox/_scratch_268; mkdir -p $S/logs $S/claims; L=$S/logs/$TAG.log
mkdir $S/claims/$TAG 2>/dev/null || { echo "already claimed: $TAG"; exit 9; }
[ -e $S/STOP ] && { echo "STOP flag set" | tee -a $L; exit 3; }
[ "$($CLI/claude --version)" = "2.1.321 (Claude Code)" ] || { echo "PREFLIGHT_FAIL cli version" | tee -a $L; touch $S/STOP; exit 4; }
pct=$($H/usage_check.sh 2>&1 | grep 'Current week (all models)' | grep -o '[0-9]*% used' | head -1 | tr -d '%used ')
echo "$(date '+%F %T') $TAG arm=$ARM design=$D weekly_before=${pct}% load=$(cut -d' ' -f1-3 /proc/loadavg)" | tee -a $L
[ "${pct:-100}" -ge 45 ] && { echo "weekly usage >= 45: no new live run" | tee -a $L; touch $S/STOP; exit 5; }
case "$ARM" in portable|fpga) ;; *) echo "arm?"; exit 6;; esac
# a simulation-only run needs no slot while the load is under 6 and more than 12 GB is available (CLAUDE.md, owner 2026-11-11)
tries=0
while :; do
  load=$(cut -d' ' -f1 /proc/loadavg | cut -d. -f1); avail=$(free -g | awk '/^Mem:/{print $7}')
  [ "$load" -lt 6 ] && [ "$avail" -gt 12 ] && break
  tries=$((tries+1)); [ $tries -gt 180 ] && { echo "machine busy for 90 minutes (load $load, available ${avail}G)" | tee -a $L; exit 7; }
  sleep 30
done
SPEC=inputs/b268/$D/spec.md
cd $W || exit 8
export PATH=$CLI:$PATH FDA_KNOWLEDGE=$KB FDA_PROMPTS_DIR=$KB/prompts FDA_PROMPTS_UNPINNED=1
t0=$(date +%s)
timeout -k 30 4500 systemd-run --user --scope -q -p MemoryMax=8G nice -n 15 \
  $W/.venv/bin/python -m agent run $SPEC --hdl sv --target $ARM --no-shell --stop-after 2 --verif-level V2 --interview off --requirements loose \
  --harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium --board nexys_a7_100t --review off --docs off --max-usd 12 --budget-scale 3.5 $EXTRA --name $TAG >> $L 2>&1
rc=$?; t1=$(date +%s)
echo "$(date '+%F %T') exit $rc wall_s=$((t1-t0)) load=$(cut -d' ' -f1-3 /proc/loadavg)" | tee -a $L
pct2=$($H/usage_check.sh 2>&1 | grep 'Current week (all models)' | grep -o '[0-9]*% used' | head -1 | tr -d '%used ')
echo "$(date '+%F %T') weekly_after=${pct2}%" | tee -a $L
