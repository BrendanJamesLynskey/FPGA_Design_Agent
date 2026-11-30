#!/usr/bin/env bash
# run.sh: brief 251's measurement, one configuration per run, each in a heavy slot (declared peak 4G, vivado_peak.py's default for a part with no
# prior samples), under systemd-run MemoryMax=5G.
#   run.sh <out dir> <config> ...      config = <kind>_<N>_<M>_<clk_b ns>, e.g. ce_2_2_2.000 xpm_3_1_2.000
set -u
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../../.." && pwd)"
V="${VIVADO:-$(python3 "$root/flow/version_pin.py" --vivado)}"
H=/home/brendan/Claude_sandbox/_handoff
PART=xck26-sfvc784-2LV-c
out="$1"; shift; mkdir -p "$out"
for cfg in "$@"; do
  IFS=_ read -r kind n m pb <<< "$cfg"
  while :; do
    load=$(cut -d' ' -f1 /proc/loadavg); avail=$(awk '/MemAvailable/{print int($2/1048576)}' /proc/meminfo)
    if awk -v l="$load" 'BEGIN{exit !(l < 6)}' && [ "$avail" -gt 12 ]; then
      end=$(date -d "+12 min" +%H:%M)
      if envs=$("$H/take_heavy_slot.sh" --env "251: Vivado impl $cfg, $(date +%H:%M), expected end $end, peak 4G"); then break; fi
    fi
    echo "$(date +%H:%M) waiting for a slot ($cfg)"; sleep 60
  done
  eval "$envs"
  echo "$(date +%H:%M) $cfg on $HEAVY_LOCK threads $FDA_VIVADO_THREADS"
  ( cd "$out" && systemd-run --user --scope -q -p MemoryMax=5G nice -n 15 "$V" -mode batch -nojournal -log "$out/$cfg.log" \
      -source "$here/measure.tcl" -tclargs "$root" "$PART" "$kind" "$n" "$m" "$pb" "$out/$cfg" > /dev/null 2>&1 ) || echo "FAILED $cfg (see $out/$cfg.log)"
  case "$(cat "$HEAVY_LOCK" 2>/dev/null)" in "251:"*) rm -f "$HEAVY_LOCK";; esac
  echo "$(date +%H:%M) $cfg done"
done
