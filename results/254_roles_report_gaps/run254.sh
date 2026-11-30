#!/bin/bash
# Brief 254: one live run.   run254.sh <S|C> <k> [extra agent flags...]
# S = the 253 seeded package (clause removed), C = the control (the same package, clause intact). Stages 0 to 2, --spec-return on, simulation only, Claude Code on the plan.
# Prompts: the knowledge branch b254-kb through FDA_PROMPTS_DIR (FDA_PROMPTS_UNPINNED=1: its manifest is not the pinned one). Paths are this machine's.
set -u
ARM=$1; K=$2; shift 2; EXTRA="$*"
S=/home/brendan/Claude_sandbox/_scratch_254; H=/home/brendan/Claude_sandbox/_handoff; CLI=/home/brendan/Claude_sandbox/_scratch_227/bin
W=${W254:-/home/brendan/Claude_sandbox/_worktrees/254-agent}
KB=${KB254:-/home/brendan/Claude_sandbox/_worktrees/254-kb}
IN=$S/pilots/p3_crc_engine_$([ "$ARM" = S ] && echo S1 || echo C)
TAG=b254_${ARM}_p3_crc_engine_r${K}; L=$S/logs/$TAG.log
mkdir $S/claims/$TAG 2>/dev/null || { echo "already claimed: $TAG"; exit 9; }
[ -e $S/STOP ] && { echo "STOP flag set" | tee -a $L; exit 3; }
[ "$($CLI/claude --version)" = "2.1.321 (Claude Code)" ] || { echo "PREFLIGHT_FAIL cli version" | tee -a $L; touch $S/STOP; exit 4; }
pct=$($H/usage_check.sh 2>&1 | grep 'Current week (all models)' | grep -o '[0-9]*% used' | head -1 | tr -d '%used ')
echo "$(date '+%F %T') $TAG weekly_before=${pct}%" | tee -a $L
[ "${pct:-100}" -ge 25 ] && { echo "weekly usage >= 25: no new agent run" | tee -a $L; touch $S/STOP; exit 5; }
# no heavy slot: sim-only run (slot 1 belongs to the Arm lane)
FLAGS="--interview off --oracle claude_code --oracle-cc-model claude-sonnet-5-5 --hidden-spec $IN/hidden_spec.md --requirements loose --spec-return on"
cd $W || exit 8
export PATH=$CLI:$PATH FDA_KNOWLEDGE=$KB FDA_PROMPTS_DIR=$KB/prompts FDA_PROMPTS_UNPINNED=1
t0=$(date +%s)
timeout -k 30 3300 systemd-run --user --scope -q -p MemoryMax=6G nice -n 15 \
  /home/brendan/Claude_sandbox/FPGA_Design_Agent/.venv/bin/python -m agent run $IN/spec.md --stop-after 2 --verif-level V2 \
  --harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium --board kr260 --review off --docs off --max-usd 12 --budget-scale 3.5 $FLAGS $EXTRA --name $TAG >> $L 2>&1
rc=$?; t1=$(date +%s)
echo "$(date '+%F %T') exit $rc wall_s=$((t1-t0))" | tee -a $L
pct2=$($H/usage_check.sh 2>&1 | grep 'Current week (all models)' | grep -o '[0-9]*% used' | head -1 | tr -d '%used ')
echo "$(date '+%F %T') weekly_after=${pct2}%" | tee -a $L
