#!/bin/bash
# Brief 253: python -m agent resume for a run, in a heavy slot.   resume253.sh <run-id> <tag>
set -u
RID=$1; TAG=$2
S=/home/brendan/Claude_sandbox/_scratch_253; H=/home/brendan/Claude_sandbox/_handoff; CLI=/home/brendan/Claude_sandbox/_scratch_227/bin
L=$S/logs/${TAG}_resume.log
# no slot: sim-only run; slot 1 belongs to the Arm lane (planner, 2026-11-30), slot 2 is not taken for a single sim-only run
cd /home/brendan/Claude_sandbox/_worktrees/253-live || exit 8
export PATH=$CLI:$PATH FDA_KNOWLEDGE=/home/brendan/Claude_sandbox/_worktrees/kb-prompts-pin FDA_PROMPTS_DIR=/home/brendan/Claude_sandbox/_worktrees/kb-prompts-pin/prompts
t0=$(date +%s)
timeout -k 30 3300 systemd-run --user --scope -q -p MemoryMax=6G nice -n 15 /home/brendan/Claude_sandbox/FPGA_Design_Agent/.venv/bin/python -m agent resume $RID >> $L 2>&1
echo "$(date '+%F %T') exit $? wall_s=$(( $(date +%s)-t0 ))" | tee -a $L
