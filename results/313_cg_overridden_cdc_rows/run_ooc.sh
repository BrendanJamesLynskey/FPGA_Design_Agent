#!/bin/bash
# run_ooc.sh: brief 313. Re-runs brief 312's out-of-context distributed-RAM xpm_fifo_async synthesis (results/312_lutram_fifo_segmentation/fifo_ooc.tcl, 309's fifo_top.sv)
# with flow/xpm_cdc.tcl as on main ("before") and as on this branch ("after"), with and without the asynchronous clock groups, on both parts: 8 runs. One held slot, one
# run at a time, each under MemoryMax=5G (these runs peak near 3.1 GB, declared 4G).
# CASES=after runs only the four "after" runs (the first pass of the "before" runs is kept; the after file was corrected once, see the README).
#   run_ooc.sh <repo root> <out root> <main's xpm_cdc.tcl>
set -u
ROOT=$1; OUT=$2; BEFORE=$3
VIVADO=$(python3 "$ROOT/flow/version_pin.py" --vivado)
SLOT=/home/brendan/Claude_sandbox/_handoff
TEXT="313: xpm_fifo_async OOC synthesis runs (Vivado synth only, one at a time, peak 4G), $(date +%H:%M), expected end $(date -d '+45 min' +%H:%M)"
LOCK=""
until LOCK=$("$SLOT/take_heavy_slot.sh" "$TEXT"); do sleep 60; done
echo "slot taken: $LOCK"
echo "- $(date '+%Y-%m-%d %H:%M') Brief 313 (FPGA lane): took $LOCK, xpm_fifo_async OOC Vivado synthesis, one at a time, declared peak 4G, MemoryMax 5G, expected end $(date -d '+45 min' +%H:%M)" >> $SLOT/confer_2026-12-07.md
release() { case "$(cat "$LOCK")" in "313:"*) rm -f "$LOCK"; echo "- $(date '+%Y-%m-%d %H:%M') Brief 313 (FPGA lane): released $LOCK" >> $SLOT/confer_2026-12-07.md;; esac; }
trap release EXIT
mkdir -p "$OUT"
one() {   # part tag tcl grp
  local d="$OUT/$1_distributed_$2_$4"; mkdir -p "$d"
  ( cd "$d" && systemd-run --user --scope -q -p MemoryMax=5G nice -n 15 "$VIVADO" -mode batch -log "$d/vivado.log" -journal "$d/vivado.jou" \
      -source "$ROOT/results/312_lutram_fifo_segmentation/fifo_ooc.tcl" -tclargs "$ROOT" "$1" distributed "$3" "$d" yes "$4" >/dev/null 2>&1 )
}
for part in xck26-sfvc784-2LV-c xc7a100tcsg324-1; do
  for grp in grp nogrp; do
    [ "${CASES:-all}" = after ] || one $part before "$BEFORE" $grp
    one $part after "$ROOT/flow/xpm_cdc.tcl" $grp
  done
done
echo done
