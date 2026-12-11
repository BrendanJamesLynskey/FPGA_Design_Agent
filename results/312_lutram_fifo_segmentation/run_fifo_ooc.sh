#!/bin/bash
# run_fifo_ooc.sh: brief 312. Out-of-context synthesis of results/309_pilot_stop_causes/xpm_fifo_ram/fifo_top.sv (an xpm_fifo_async in block RAM and in distributed
# RAM, on an UltraScale+ and a 7-series part) with flow/xpm_cdc.tcl as it is on main ("before"), as it is on this branch ("after"), with and without the
# asynchronous clock groups. One held slot, one run at a time, each under MemoryMax=5G (these runs peak near 3.1 GB).
#   run_fifo_ooc.sh <repo root> <out root> <main's xpm_cdc.tcl> [slot prefix text]
set -u
ROOT=$1; OUT=$2; BEFORE=$3
VIVADO=$(python3 "$ROOT/flow/version_pin.py" --vivado)
SLOT=/home/brendan/Claude_sandbox/_handoff
TEXT="312: xpm_fifo_async OOC synthesis runs (Vivado synth only, one at a time, peak 3.1G), $(date +%H:%M), expected end $(date -d '+45 min' +%H:%M)"
LOCK=""
until LOCK=$("$SLOT/take_heavy_slot.sh" "$TEXT"); do sleep 60; done
echo "slot taken: $LOCK"
echo "- $(date '+%Y-%m-%d %H:%M') Brief 312 (FPGA lane): took $LOCK, xpm_fifo_async OOC Vivado synthesis, one at a time, declared peak 3.1G, MemoryMax 5G, expected end $(date -d '+45 min' +%H:%M)" >> $SLOT/confer_2026-12-07.md
release() { case "$(cat "$LOCK")" in "312:"*) rm -f "$LOCK"; echo "- $(date '+%Y-%m-%d %H:%M') Brief 312 (FPGA lane): released $LOCK" >> $SLOT/confer_2026-12-07.md;; esac; }
trap release EXIT
mkdir -p "$OUT"
one() {   # part mem tag tcl mode grp
  local d="$OUT/$1_$2_$3_$6"; mkdir -p "$d"
  ( cd "$d" && systemd-run --user --scope -q -p MemoryMax=5G nice -n 15 "$VIVADO" -mode batch -log "$d/vivado.log" -journal "$d/vivado.jou" \
      -source "$ROOT/results/312_lutram_fifo_segmentation/fifo_ooc.tcl" -tclargs "$ROOT" "$1" "$2" "$4" "$d" "$5" "$6" >/dev/null 2>&1 )
}
# CASES=groups: only the four distributed-RAM runs with the clock groups (brief 312 follow-up; "before" is then the file passed as the third argument)
if [ "${CASES:-all}" = groups ]; then
  for part in xck26-sfvc784-2LV-c xc7a100tcsg324-1; do
    one $part distributed before "$BEFORE" yes grp
    one $part distributed after "$ROOT/flow/xpm_cdc.tcl" yes grp
  done
  echo done; exit 0
fi
for part in xck26-sfvc784-2LV-c xc7a100tcsg324-1; do
  for mem in distributed block; do
    for grp in grp nogrp; do
      one $part $mem before "$BEFORE" yes $grp
      one $part $mem after "$ROOT/flow/xpm_cdc.tcl" yes $grp
    done
  done
done
echo done
