#!/usr/bin/env bash
# Vivado runs of the clock-group naming fixtures (brief 250), one Vivado per variant; the caller holds a heavy slot.
#   run_all.sh <out dir> [variant ...]
set -u
here="$(cd "$(dirname "$0")" && pwd)"
flow="$(cd "$here/../../.." && pwd)"
V="${VIVADO:-$(python3 "$flow/version_pin.py" --vivado)}"
out="$1"; shift; mkdir -p "$out"
names=("$@")
[ ${#names[@]} -eq 0 ] && names=(cgo_g0 cgo_g1 cgo_g2 cgo_g3 cgo_g4 cgo_g5 cgo_g6)
for n in "${names[@]}"; do
  ( cd "$out" && systemd-run --user --scope -q -p MemoryMax=3G nice -n 15 \
    "$V" -mode batch -nojournal -log "$out/$n.log" -source "$here/measure.tcl" \
    -tclargs "$flow" "$here" "$n" "$out/$n" > /dev/null 2>&1 ) || echo "FAILED $n"
done
