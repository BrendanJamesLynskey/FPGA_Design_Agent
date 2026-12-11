#!/bin/bash
# run_fifo_ooc.sh: brief 309 item 2. Out-of-context synthesis of results/309_pilot_stop_causes/xpm_fifo_ram/fifo_top.sv (an xpm_fifo_async in block RAM and in
# distributed RAM, on an UltraScale+ and a 7-series part), with flow/xpm_cdc.tcl as it was on main ("before"), as it is on this branch ("after"), and with no
# CDC constraint step ("none", the baseline). One held slot, one run at a time, each under MemoryMax=5G (the first attempt under 2G was killed: Vivado synthesis of these FIFOs peaks near 3.1 GB, so they are not the light class).
#   run_fifo_ooc.sh <repo root> <out root> <main's xpm_cdc.tcl>
set -u
ROOT=$1; OUT=$2; BEFORE=$3
VIVADO=$(python3 "$ROOT/flow/version_pin.py" --vivado)
SLOT=/home/brendan/Claude_sandbox/_handoff
TEXT="309: synthesis only, xpm_fifo_async OOC runs (Vivado synth, one at a time, peak 4G), $(date +%H:%M), expected end $(date -d '+40 min' +%H:%M)"
LOCK=""
until LOCK=$("$SLOT/take_heavy_slot.sh" "$TEXT"); do sleep 45; done
echo "slot taken: $LOCK"
release() { case "$(cat "$LOCK")" in "309:"*) rm -f "$LOCK";; esac; }
trap release EXIT
mkdir -p "$OUT"
one() {   # part mem tag tcl mode
  local d="$OUT/$1_$2_$3${6:+_$6}"; mkdir -p "$d"
  ( cd "$d" && systemd-run --user --scope -q -p MemoryMax=5G nice -n 15 "$VIVADO" -mode batch -log "$d/vivado.log" -journal "$d/vivado.jou" \
      -source "$ROOT/results/309_pilot_stop_causes/xpm_fifo_ram/fifo_ooc.tcl" -tclargs "$ROOT" "$1" "$2" "$4" "$d" "$5" "${6:-grp}" >/dev/null 2>&1 )
}
for part in xck26-sfvc784-2LV-c xc7a100tcsg324-1; do
  for mem in block distributed; do
    one $part $mem before "$BEFORE" yes grp
    one $part $mem after "$ROOT/flow/xpm_cdc.tcl" yes grp
    one $part $mem before "$BEFORE" yes nogrp
    one $part $mem after "$ROOT/flow/xpm_cdc.tcl" yes nogrp
  done
done
echo done
