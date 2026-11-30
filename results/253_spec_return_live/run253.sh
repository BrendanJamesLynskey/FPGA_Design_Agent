#!/bin/bash
# Brief 253: one live run.   run253.sh <clar|on|off> <package dir name> <k> [extra agent flags...]
# clar = Clarifier alone (--stop-after 0); on/off = stages 0 to 2 with/without --spec-return on. Simulation only, Claude Code on the plan.
set -u
MODE=$1; D=$2; K=$3; shift 3; EXTRA="$*"
S=/home/brendan/Claude_sandbox/_scratch_253; H=/home/brendan/Claude_sandbox/_handoff; CLI=/home/brendan/Claude_sandbox/_scratch_227/bin
W=${W253:-/home/brendan/Claude_sandbox/_worktrees/253-live}
TAG=b253_${MODE}_${D}_r${K}; L=$S/logs/$TAG.log
mkdir $S/claims/$TAG 2>/dev/null || { echo "already claimed: $TAG"; exit 9; }
[ -e $S/STOP ] && { echo "STOP flag set" | tee -a $L; exit 3; }
[ "$($CLI/claude --version)" = "2.1.321 (Claude Code)" ] || { echo "PREFLIGHT_FAIL cli version" | tee -a $L; touch $S/STOP; exit 4; }
pct=$($H/usage_check.sh 2>&1 | grep 'Current week (all models)' | grep -o '[0-9]*% used' | head -1 | tr -d '%used ')
echo "$(date '+%F %T') $TAG weekly_before=${pct}%" | tee -a $L
[ "${pct:-100}" -ge 30 ] && { echo "weekly usage >= 30: no new agent run" | tee -a $L; touch $S/STOP; exit 5; }
# no heavy slot: sim-only run (planner, 2026-11-30: slot 1 belongs to the Arm lane)
IN=$S/pilots/$D; [ "$MODE" = plant ] && IN=$S/pilots/${D}P
FLAGS="--interview off --oracle claude_code --oracle-cc-model claude-sonnet-5-5 --hidden-spec $IN/hidden_spec.md --requirements loose"
[ "$MODE" = on -o "$MODE" = plant ] && FLAGS="$FLAGS --spec-return on"
# planted: nobody to answer (no oracle, not loose), so the run must pause on the question and be resumed with an answer
[ "$MODE" = plant ] && FLAGS="--interview oracle --oracle claude_code --oracle-cc-model claude-sonnet-5-5 --hidden-spec $S/pilots/$D/hidden_plant.md --requirements standard --spec-return on"
STOP=2; [ "$MODE" = clar ] && STOP=0
cd $W || exit 8
[ "$MODE" = plant ] && export FDA_SPEC_RETURN_PLANT=$S/planted/GAP_REPORT_planted.yaml FDA_SPEC_RETURN_PLANT_STAGE=2
export PATH=$CLI:$PATH FDA_KNOWLEDGE=/home/brendan/Claude_sandbox/_worktrees/kb-prompts-pin FDA_PROMPTS_DIR=/home/brendan/Claude_sandbox/_worktrees/kb-prompts-pin/prompts
t0=$(date +%s)
timeout -k 30 3300 systemd-run --user --scope -q -p MemoryMax=6G nice -n 15 \
  /home/brendan/Claude_sandbox/FPGA_Design_Agent/.venv/bin/python -m agent run $IN/spec.md --stop-after $STOP --verif-level V2 \
  --harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium --board kr260 --review off --docs off --max-usd 12 --budget-scale 3.5 $FLAGS $EXTRA --name $TAG >> $L 2>&1
rc=$?; t1=$(date +%s)
echo "$(date '+%F %T') exit $rc wall_s=$((t1-t0))" | tee -a $L
pct2=$($H/usage_check.sh 2>&1 | grep 'Current week (all models)' | grep -o '[0-9]*% used' | head -1 | tr -d '%used ')
echo "$(date '+%F %T') weekly_after=${pct2}%" | tee -a $L
