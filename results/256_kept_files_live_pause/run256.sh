#!/bin/bash
# Brief 256: one live run.   run256.sh <pilot dir name> <tag> <stop-after> [extra agent flags...]
# Pilot dirs (under $S/pilots): p3_Y_std (seed Y: a push after a TAIL_LEN write), p3_X_std (seed X: counter limit); both with 253's waivers file.
# Stages 0 to <stop-after>, --spec-return on, simulation only, Claude Code on the plan. Paths are this machine's.
# Prompts: the knowledge pin dc55feb (own checkout 256-kb) through FDA_PROMPTS_DIR.
set -u
PILOT=$1; TAG=$2; STOP=$3; shift 3; EXTRA="$*"
S=/home/brendan/Claude_sandbox/_scratch_256; H=/home/brendan/Claude_sandbox/_handoff; CLI=/home/brendan/Claude_sandbox/_scratch_227/bin
W=${W256:-/home/brendan/Claude_sandbox/_worktrees/256-kept}
KB=${KB256:-/home/brendan/Claude_sandbox/_worktrees/256-kb}
IN=$S/pilots/$PILOT; L=$S/logs/$TAG.log
mkdir $S/claims/$TAG 2>/dev/null || { echo "already claimed: $TAG"; exit 9; }
[ -e $S/STOP ] && { echo "STOP flag set" | tee -a $L; exit 3; }
[ "$($CLI/claude --version)" = "2.1.321 (Claude Code)" ] || { echo "PREFLIGHT_FAIL cli version" | tee -a $L; touch $S/STOP; exit 4; }
pct=$($H/usage_check.sh 2>&1 | grep 'Current week (all models)' | grep -o '[0-9]*% used' | head -1 | tr -d '%used ')
echo "$(date '+%F %T') $TAG weekly_before=${pct}%" | tee -a $L
[ "${pct:-100}" -ge 23 ] && { echo "weekly usage >= 23: no new agent run" | tee -a $L; touch $S/STOP; exit 5; }
# no heavy slot: sim-only run (slot 1 belongs to the Arm lane)
FLAGS="--oracle claude_code --oracle-cc-model claude-sonnet-5-5 --hidden-spec $IN/hidden_spec.md --requirements standard --interview oracle --spec-return on"
cd $W || exit 8
export PATH=$CLI:$PATH FDA_KNOWLEDGE=$KB FDA_PROMPTS_DIR=$KB/prompts
t0=$(date +%s)
timeout -k 30 3300 systemd-run --user --scope -q -p MemoryMax=6G nice -n 15 \
  /home/brendan/Claude_sandbox/FPGA_Design_Agent/.venv/bin/python -m agent run $IN/spec.md --stop-after $STOP --verif-level V2 \
  --harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium --board kr260 --review off --docs off --max-usd 12 --budget-scale 3.5 $FLAGS $EXTRA --name $TAG >> $L 2>&1
rc=$?; t1=$(date +%s)
echo "$(date '+%F %T') exit $rc wall_s=$((t1-t0))" | tee -a $L
pct2=$($H/usage_check.sh 2>&1 | grep 'Current week (all models)' | grep -o '[0-9]*% used' | head -1 | tr -d '%used ')
echo "$(date '+%F %T') weekly_after=${pct2}%" | tee -a $L
