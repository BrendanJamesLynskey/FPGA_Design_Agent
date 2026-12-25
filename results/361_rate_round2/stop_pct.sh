#!/usr/bin/env bash
# Brief 361: the FPGA Force executor stop, in percent, from a usage_stops.md. Usage: stop_pct.sh <usage_stops.md>
# The first whole number followed by % in the executor cell of the FPGA Force row ("**89%** until 24 Dec" is 89). Exit 1, printing nothing, when there is
# none or it is not between 1 and 100: no run may start on a stop that cannot be read.
set -uo pipefail
P="$(awk -F'|' '/^\| FPGA Force \(/{print $4; exit}' "${1:?usage_stops.md}" 2>/dev/null | grep -oE '[0-9]+%' | head -1 | tr -d '%')"
[[ "$P" =~ ^[0-9]{1,3}$ ]] && [ "$((10#$P))" -ge 1 ] && [ "$((10#$P))" -le 100 ] || exit 1
echo "$((10#$P))"
