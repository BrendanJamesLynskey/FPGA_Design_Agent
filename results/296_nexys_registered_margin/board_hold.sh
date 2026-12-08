#!/usr/bin/env bash
# One board hold of brief 296: one build's sweep, loaded 3 times (flow/board_check.py --runs 3), under _handoff/nexys_board.lock (noclobber,
# released only if the text is this job's, hard timeout so the hold stays under 30 minutes). SRAM only. Run from the repository root.
#   results/296_nexys_registered_margin/board_hold.sh <add128_a|adcd_a> [runs]
set -u
b="${1:?usage: board_hold.sh <build id> [runs]}"
runs="${2:-3}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
LOCK=/home/brendan/Claude_sandbox/_handoff/nexys_board.lock
export FDA_VIVADO_MAX=2
PY="${PYTHON:-/home/brendan/Claude_sandbox/_worktrees/88-venv/bin/python}"
text="FPGA Force 296: $b sweep board runs, $(date +%H:%M), expected end $(date -d '+28 min' +%H:%M)"
if ! ( set -C; echo "$text" > "$LOCK" ) 2>/dev/null; then echo "board_hold: lock held: $(cat "$LOCK" 2>/dev/null)" >&2; exit 1; fi
trap 'case "$(cat "$LOCK" 2>/dev/null)" in "$text") rm -f "$LOCK";; esac' EXIT
echo "board_hold: took the board lock: $text"
set +u; . /opt/Xilinx/2026.1/Vivado/settings64.sh; set -u
cd "$ROOT" || exit 2
timeout 1620 "$PY" flow/board_check.py "designs/b296_pt_$b" --runs "$runs"
rc=$?
echo "board_hold: done $(date +%H:%M) rc=$rc"
exit $rc
