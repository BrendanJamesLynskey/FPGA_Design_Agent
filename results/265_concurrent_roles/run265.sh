#!/bin/bash
# Brief 265: one live run, stages 0 to 2, all three services on.   run265.sh <tag> <design> <sequential|concurrent> [extra agent flags...]
# Claude Code on the plan (pinned CLI), simulation plus the stage-2 synthesis (Vivado, in a heavy slot taken here), prompts from the pinned knowledge checkout.
# Paths are this machine's. Stops (exit 5) when this week's usage is 45% or more.
set -u
TAG=$1; D=$2; ARM=$3; shift 3; EXTRA="$*"
W=/home/brendan/Claude_sandbox/_worktrees/265-concurrent; KB=/home/brendan/Claude_sandbox/_worktrees/265-kb
H=/home/brendan/Claude_sandbox/_handoff; CLI=/home/brendan/Claude_sandbox/_scratch_227/bin
S=/home/brendan/Claude_sandbox/_scratch_265; mkdir -p $S/logs $S/claims; L=$S/logs/$TAG.log
mkdir $S/claims/$TAG 2>/dev/null || { echo "already claimed: $TAG"; exit 9; }
[ -e $S/STOP ] && { echo "STOP flag set" | tee -a $L; exit 3; }
[ "$($CLI/claude --version)" = "2.1.321 (Claude Code)" ] || { echo "PREFLIGHT_FAIL cli version" | tee -a $L; touch $S/STOP; exit 4; }
pct=$($H/usage_check.sh 2>&1 | grep 'Current week (all models)' | grep -o '[0-9]*% used' | head -1 | tr -d '%used ')
echo "$(date '+%F %T') $TAG arm=$ARM design=$D weekly_before=${pct}% load=$(cut -d' ' -f1-3 /proc/loadavg)" | tee -a $L
[ "${pct:-100}" -ge 45 ] && { echo "weekly usage >= 45: no new live run" | tee -a $L; touch $S/STOP; exit 5; }
case "$ARM" in sequential) CONC=off;; concurrent) CONC=on;; *) echo "arm?"; exit 6;; esac
HDL=sv; [ "$D" = irq_regs ] && HDL=vhdl
SPEC=inputs/b261/$D/spec.md
PEAK=$(python3 $H/fpga_agent/resources/vivado_peak.py $D | grep -o 'peak [0-9.]*G')
# a heavy slot for the stage-2 synthesis (the owner-checked take; wait up to 90 minutes for one)
tries=0; LOCK=""
while [ -z "$LOCK" ] && [ $tries -lt 90 ]; do
  LOCK=$($H/take_heavy_slot.sh "265: agent run $TAG ($ARM, $D), Vivado impl (stage-2 synthesis) $PEAK, $(date +%H:%M), expected end $(date -d '+70 min' +%H:%M)" 2>/dev/null) || { LOCK=""; tries=$((tries+1)); sleep 60; }
done
[ -z "$LOCK" ] && { echo "no heavy slot in 90 minutes" | tee -a $L; exit 7; }
echo "$(date '+%F %T') slot $LOCK taken ($PEAK)" | tee -a $L
release() { case "$(cat $LOCK 2>/dev/null)" in "265:"*) rm -f $LOCK;; esac; }
trap release EXIT
export FDA_VIVADO_THREADS=2          # the same Vivado thread count in both arms (two heavy jobs share the 4 cores)
cd $W || exit 8
export PATH=$CLI:$PATH FDA_KNOWLEDGE=$KB FDA_PROMPTS_DIR=$KB/prompts FDA_PROMPTS_UNPINNED=1
t0=$(date +%s)
timeout -k 30 4500 systemd-run --user --scope -q -p MemoryMax=8G nice -n 15 \
  $W/.venv/bin/python -m agent run $SPEC --hdl $HDL --concurrency $CONC --no-shell --stop-after 2 --verif-level V2 --interview off --requirements loose \
  --harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium --board nexys_a7_100t --review off --docs off --max-usd 12 --budget-scale 3.5 $EXTRA --name $TAG >> $L 2>&1
rc=$?; t1=$(date +%s)
echo "$(date '+%F %T') exit $rc wall_s=$((t1-t0)) load=$(cut -d' ' -f1-3 /proc/loadavg)" | tee -a $L
pct2=$($H/usage_check.sh 2>&1 | grep 'Current week (all models)' | grep -o '[0-9]*% used' | head -1 | tr -d '%used ')
echo "$(date '+%F %T') weekly_after=${pct2}%" | tee -a $L
