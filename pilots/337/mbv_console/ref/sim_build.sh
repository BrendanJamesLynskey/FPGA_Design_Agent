#!/usr/bin/env bash
# sim_build.sh <work dir> <testbench.sv>: the simulation contract of tests/grade.py for this design.
#   1. the block design, synthesised (soc.tcl; reused while bd/soc_bd.tcl and soc.tcl are unchanged, MBV_SOC_CACHE);
#   2. the firmware (fw/build_fw.sh), put into the synthesised netlist's block RAM (netsim.tcl);
#   3. netlist, top and testbench compiled with xsim, one snapshot per "name:HB" in $SNAPSHOTS.
# The netlist and not the vendor's behavioural model: MicroBlaze V's behavioural model ran about 47 clocks a second in xsim
# on the build PC, the synthesised netlist about 1,200 (results/337_mbv_console).
# Step 1 is a Vivado synthesis (about 3 minutes, 3.1 GB): hold a heavy slot when the cache is empty.
# MBV_FW_DIR, MBV_TOP_SV, MBV_BD_TCL: replacements used by the seeded faults (faults/run_faults.py).
# MBV_VIVADO_LOCK: a lock file that lets several builds run at once with one Vivado at a time (one heavy slot holds them all).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="$(mkdir -p "$1" && cd "$1" && pwd)"
TB="$(realpath "$2")"
SNAPSHOTS="${SNAPSHOTS:-tb_def:0}"
XB="${VIVADO_BIN:-/opt/Xilinx/2026.1/Vivado/bin}"
BD="${MBV_BD_TCL:-$HERE/bd/soc_bd.tcl}"
FW="${MBV_FW_DIR:-$HERE/fw}"
KEY="$(cat "$BD" "$HERE/soc.tcl" | sha256sum | cut -c1-16)"
CACHE="${MBV_SOC_CACHE:-$HERE/build/simnet}/$KEY"
if [ ! -f "$CACHE/done" ]; then
  mkdir -p "$CACHE"
  (cd "$CACHE" && MBV_BD_TCL="$BD" nice -n 15 flock "${MBV_VIVADO_LOCK:-$CACHE/vivado.lock}" "$XB/vivado" -mode batch -nojournal -log syn.log -source "$HERE/soc.tcl" \
     -tclargs "$CACHE" > syn.out 2>&1) || { tail -30 "$CACHE/syn.out"; exit 1; }
  touch "$CACHE/done"
fi
bash "$HERE/fw/build_fw.sh" "$WORK/fw" "$FW" > "$WORK/fw_build.log" 2>&1
cd "$WORK"
flock "${MBV_VIVADO_LOCK:-$WORK/vivado.lock}" "$XB/vivado" -mode batch -nojournal -log netsim.log -source "$HERE/netsim.tcl" -tclargs "$CACHE/soc.dcp" "$WORK/fw/fw.mem" \
  "$WORK/soc_funcsim.v" > netsim.out 2>&1 || { tail -20 netsim.out; exit 1; }
rm -rf xsim.dir
"$XB/xvlog" soc_funcsim.v "$XB/../data/verilog/src/glbl.v" > xvlog.log 2>&1 || { grep ^ERROR xvlog.log; exit 1; }
"$XB/xvlog" -sv "${MBV_TOP_SV:-$HERE/rtl/mbv_console_top.sv}" "$TB" > xvlog_tb.log 2>&1 || { grep ^ERROR xvlog_tb.log; exit 1; }
pids=()
for s in $SNAPSHOTS; do
  name="${s%:*}"; hb="${s#*:}"
  "$XB/xelab" -O3 --nospecify --notimingchecks -L unisims_ver -L secureip --generic_top "HB=$hb" --snapshot "$name" \
     -timescale 1ns/1ps tb glbl > "elab_$name.log" 2>&1 &
  pids+=($!)
done
for p in "${pids[@]}"; do wait "$p" || { grep -h ^ERROR elab_*.log | head; exit 1; }; done
