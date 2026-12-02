#!/bin/bash
# Brief 267: the one fresh live run.   run267.sh <tag> <design under inputs/b261>
# All three services on, stages 0 to 2 (the requirements document is written after stage 0, the verification plan and the design specification after stage 2), --docs on so that
# one model call per new document writes its prose blocks. Simulation only; Claude Code on the plan, pinned CLI. Paths are this machine's.
set -u
TAG=$1; D=$2
W=/home/brendan/Claude_sandbox/_worktrees/267-docs; KB=/home/brendan/Claude_sandbox/_worktrees/267-kb
H=/home/brendan/Claude_sandbox/_handoff; CLI=/home/brendan/Claude_sandbox/_scratch_227/bin
S=/home/brendan/Claude_sandbox/_scratch_267; mkdir -p $S/logs; L=$S/logs/$TAG.log
[ "$($CLI/claude --version)" = "2.1.321 (Claude Code)" ] || { echo "PREFLIGHT_FAIL cli version" | tee -a $L; exit 4; }
pct=$($H/usage_check.sh 2>&1 | grep 'Current week (all models)' | grep -o '[0-9]*% used' | head -1 | tr -d '%used ')
echo "$(date '+%F %T') $TAG weekly_before=${pct}%" | tee -a $L
[ "${pct:-100}" -ge 28 ] && { echo "weekly usage >= 28: no new live run" | tee -a $L; exit 5; }
cd $W || exit 8
export PATH=$CLI:$PATH FDA_KNOWLEDGE=$KB FDA_PROMPTS_DIR=$KB/prompts FDA_PROMPTS_UNPINNED=1
t0=$(date +%s)
timeout -k 30 3300 systemd-run --user --scope -q -p MemoryMax=6G nice -n 15 \
  /home/brendan/Claude_sandbox/FPGA_Design_Agent/.venv/bin/python -m agent run inputs/b261/$D/spec.md --stop-after 2 --verif-level V2 --interview off --requirements loose \
  --harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium --board nexys_a7_100t --review off --docs on --no-shell --max-usd 12 --budget-scale 3.5 --name $TAG >> $L 2>&1
rc=$?; t1=$(date +%s)
echo "$(date '+%F %T') exit $rc wall_s=$((t1-t0))" | tee -a $L
pct2=$($H/usage_check.sh 2>&1 | grep 'Current week (all models)' | grep -o '[0-9]*% used' | head -1 | tr -d '%used ')
echo "$(date '+%F %T') weekly_after=${pct2}%" | tee -a $L
