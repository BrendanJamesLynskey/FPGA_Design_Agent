#!/usr/bin/env bash
# build.sh: the reference design from source to a bitstream with the program in block RAM. Run it holding a heavy slot.
#   1. the firmware (fw/build_fw.sh);
#   2. the block design, synthesised out of context into build/soc/soc.dcp (soc.tcl);
#   3. the flow's own build of this directory: synthesis, place and route, reports, gates, bitstream (flow/run_vivado.sh);
#   4. the program put into the routed design's block RAM (updatemem.tcl, updatemem): build/mbv_console.bit.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../../../.." && pwd)"
XB="${VIVADO_BIN:-/opt/Xilinx/2026.1/Vivado/bin}"
bash "$HERE/fw/build_fw.sh" "$HERE/build/fw" "$HERE/fw"
mkdir -p "$HERE/build/soc"
(cd "$HERE/build/soc" && systemd-run --user --scope --quiet -p MemoryMax=6G nice -n 15 "$XB/vivado" -mode batch -nojournal \
   -log soc.log -source "$HERE/soc.tcl" -tclargs "$HERE/build/soc" > soc.out 2>&1) || { tail -30 "$HERE/build/soc/soc.out"; exit 1; }
rc=0
"$ROOT/flow/run_vivado.sh" "$HERE" || rc=$?
echo "build.sh: flow/run_vivado.sh exit $rc (non-zero also when a gate fails; see build/base/gates.json)"
[ -f "$HERE/build/base/mbv_console_top.bit" ] || exit "${rc:-1}"
(cd "$HERE/build" && systemd-run --user --scope --quiet -p MemoryMax=6G nice -n 15 "$XB/vivado" -mode batch -nojournal \
   -log mmi.log -source "$HERE/mmi.tcl" -tclargs "$HERE/build" > mmi.out 2>&1) || { tail -30 "$HERE/build/mmi.out"; exit 1; }
exit "$rc"
