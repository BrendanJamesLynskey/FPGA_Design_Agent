#!/bin/bash
# Brief 261: one live run.   run261.sh <tag> <design> <variant: clean|buggy|none> <services> [extra agent flags...]
#   services req,verif   : --given-rtl designs/inputs/b261/<design>/rtl_<variant>   (verify existing RTL)
#   services req,design  : --given-tests designs/inputs/b261/<design>/tests_badbench (the Designer writes the RTL)
# Stages 0 to 2, simulation only (a run with a service off takes no Vivado), Claude Code on the plan, pinned CLI. Paths are this machine's.
# Prompts: the knowledge branch b261-kb through FDA_PROMPTS_DIR (FDA_PROMPTS_UNPINNED=1: its manifest is not the pinned one).
set -u
TAG=$1; D=$2; V=$3; SVC=$4; shift 4; EXTRA="$*"
W=/home/brendan/Claude_sandbox/_worktrees/261-rtl-given; KB=/home/brendan/Claude_sandbox/_worktrees/261-kb
H=/home/brendan/Claude_sandbox/_handoff; CLI=/home/brendan/Claude_sandbox/_scratch_227/bin
S=/home/brendan/Claude_sandbox/_scratch_261; mkdir -p $S/logs $S/claims; L=$S/logs/$TAG.log
mkdir $S/claims/$TAG 2>/dev/null || { echo "already claimed: $TAG"; exit 9; }
[ -e $S/STOP ] && { echo "STOP flag set" | tee -a $L; exit 3; }
[ "$($CLI/claude --version)" = "2.1.321 (Claude Code)" ] || { echo "PREFLIGHT_FAIL cli version" | tee -a $L; touch $S/STOP; exit 4; }
pct=$($H/usage_check.sh 2>&1 | grep 'Current week (all models)' | grep -o '[0-9]*% used' | head -1 | tr -d '%used ')
echo "$(date '+%F %T') $TAG weekly_before=${pct}%" | tee -a $L
[ "${pct:-100}" -ge 28 ] && { echo "weekly usage >= 28: no new live run" | tee -a $L; touch $S/STOP; exit 5; }
load=$(cut -d' ' -f1 /proc/loadavg | cut -d. -f1); free=$(free -g | awk '/Mem:/{print $7}')
[ "$load" -ge 6 ] || [ "$free" -le 12 ] && echo "note: load=$load free=${free}G (sim-only exemption needs load<6 and >12 GB free)" | tee -a $L
IN=designs/inputs/b261/$D
case "$SVC" in
  req,verif)   FLAGS="--given-rtl $IN/rtl_$V --no-shell"; SPEC=$IN/spec.md;;
  req,design)  FLAGS="--given-tests $IN/tests_badbench --no-shell"; SPEC=$IN/spec.md;;
  *) echo "unknown services $SVC"; exit 6;;
esac
cd $W || exit 8
export PATH=$CLI:$PATH FDA_KNOWLEDGE=$KB FDA_PROMPTS_DIR=$KB/prompts FDA_PROMPTS_UNPINNED=1
t0=$(date +%s)
timeout -k 30 3300 systemd-run --user --scope -q -p MemoryMax=6G nice -n 15 \
  $W/.venv/bin/python -m agent run $SPEC --services $SVC $FLAGS --stop-after 2 --verif-level V2 --interview off --requirements loose \
  --harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium --board nexys_a7_100t --review off --docs off --max-usd 12 --budget-scale 3.5 $EXTRA --name $TAG >> $L 2>&1
rc=$?; t1=$(date +%s)
echo "$(date '+%F %T') exit $rc wall_s=$((t1-t0))" | tee -a $L
pct2=$($H/usage_check.sh 2>&1 | grep 'Current week (all models)' | grep -o '[0-9]*% used' | head -1 | tr -d '%used ')
echo "$(date '+%F %T') weekly_after=${pct2}%" | tee -a $L
