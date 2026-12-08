#!/usr/bin/env bash
# One board hold of brief 295: one build loaded once (flow/board_check.py --runs 1) and its stages run, under _handoff/nexys_board.lock (noclobber, released only if the text
# is this job's, hard timeout so the hold stays under 30 minutes). SRAM only. The heater is switched off by the check itself in a `finally`, by the RTL's 5 s keepalive if the host
# dies, and here again after the check (a second, separate Python process writes 0 to the heater register) before the lock is released. Run from the repository root.
#   results/295_nexys_hot_margin/board_hold.sh <add128_h|adcd_h> <stages: amb | mid | hot | amb,mid ...>
set -u
b="${1:?usage: board_hold.sh <build id> <stages>}"
stages="${2:?usage: board_hold.sh <build id> <stages>}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
LOCK=/home/brendan/Claude_sandbox/_handoff/nexys_board.lock
export FDA_VIVADO_MAX=2
PY="${PYTHON:-/home/brendan/Claude_sandbox/_worktrees/88-venv/bin/python}"
text="FPGA Force 295: $b stages $stages, $(date +%H:%M), expected end $(date -d '+28 min' +%H:%M)"
if ! ( set -C; echo "$text" > "$LOCK" ) 2>/dev/null; then echo "board_hold: lock held: $(cat "$LOCK" 2>/dev/null)" >&2; exit 1; fi
heater_off() { cd "$ROOT" && "$PY" -I results/295_nexys_hot_margin/heater_off.py; }
trap 'heater_off; case "$(cat "$LOCK" 2>/dev/null)" in "$text") rm -f "$LOCK";; esac' EXIT
echo "board_hold: took the board lock: $text"
set +u; . /opt/Xilinx/2026.1/Vivado/settings64.sh; set -u
cd "$ROOT" || exit 2
B295_STAGES="$stages" B295_HOLD_S=1380 timeout 1620 "$PY" flow/board_check.py "designs/b295_pt_$b" --runs 1
rc=$?
echo "board_hold: done $(date +%H:%M) rc=$rc"
exit $rc
