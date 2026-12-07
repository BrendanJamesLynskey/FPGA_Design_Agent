#!/usr/bin/env bash
# One board hold of brief 293: both points of one row (claim clock, then stress clock), 3 runs each, through flow/board_check.py.
#
#   results/293_nexys_fmax_validation/board_row.sh <row>        row: adcd | adcb | utx | utl
#
# Takes _handoff/nexys_board.lock with noclobber (exit 1 if another lane holds it), runs both points under a hard timeout
# (the hold stays under 30 minutes), and releases the lock only if its text is this job's. SRAM only: flow/board_check.py
# programs through flow/program.py, which never writes flash. Run it from the repository root (or a worktree of it).
set -u
row="${1:?usage: board_row.sh <adcd|adcb|utx|utl> [kinds, default "c s f"]}"
kinds="${2:-c s f}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
LOCK=/home/brendan/Claude_sandbox/_handoff/nexys_board.lock
export FDA_VIVADO_MAX=2     # the board step opens a short Vivado hardware session; the flow refuses it while two Vivado jobs run (hw.py caps at 2)
PY="${PYTHON:-/home/brendan/Claude_sandbox/_worktrees/88-venv/bin/python}"
start="$(date +%H:%M)"
end="$(date -d '+28 min' +%H:%M)"
text="FPGA Force 293: row $row board runs, $start, expected end $end"
if ! ( set -C; echo "$text" > "$LOCK" ) 2>/dev/null; then
  echo "board_row: the board lock is held: $(cat "$LOCK" 2>/dev/null)" >&2
  exit 1
fi
release() { case "$(cat "$LOCK" 2>/dev/null)" in "FPGA Force 293:"*) rm -f "$LOCK";; esac; }
trap release EXIT
echo "board_row: took the board lock at $start: $text"
cd "$ROOT" || exit 2
rc=0
for kind in $kinds; do
  d="designs/b293_pt_${row}_${kind}"
  [ -d "$d" ] || continue
  echo "board_row: $d"
  timeout 600 "$PY" flow/board_check.py "$d" --runs 3 || rc=1
done
echo "board_row: done at $(date +%H:%M), rc=$rc"
exit $rc
