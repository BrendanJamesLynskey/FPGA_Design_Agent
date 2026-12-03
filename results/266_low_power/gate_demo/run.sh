#!/bin/bash
# Run the clock-gating demonstration for the three modes: build, funcsim netlist, xsim SAIF for the active and idle scenarios, power.
# Needs Vivado 2025.2 on PATH (source settings64.sh) and a heavy slot for the Vivado steps. Usage: run.sh <workdir> [modes...]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../.." && pwd)
work=$1; shift
modes=${*:-0 1 2}
for m in $modes; do
  d=$work/mode$m
  mkdir -p "$d"
  vivado -mode batch -nojournal -log "$d/impl.log" -source "$here/impl.tcl" -tclargs "$m" "$d" > /dev/null
  (cd "$repo" && python3 -m flow.power_saif plan "$d/p" --dcp "$d/post_route.dcp" --top pwr_demo --bench tb_pwr_demo --dut-path dut --clock-mhz 50 \
      --scenario "active:5000:1000:one burst of 256 words every 5000 clocks" --scenario "idle:::no start") 
  (cd "$d/p" && vivado -mode batch -nojournal -log netlist.log -source netlist.tcl > /dev/null)
  python3 - "$d/p" "$repo" <<'PY'
import sys, pathlib
sys.path.insert(0, sys.argv[2])
from flow import power_saif as P
d = pathlib.Path(sys.argv[1])
(d / "net_conn.svh").write_text(P.netlist_conn_include((d / "funcsim.v").read_text(), "pwr_demo"))
PY
  (cd "$d/p" && xvlog funcsim.v "$XILINX_VIVADO/data/verilog/src/glbl.v" > xvlog.log && xvlog -sv -d NETLIST -i . "$here/tb_pwr_demo.sv" >> xvlog.log \
     && xelab -debug typical -timescale 1ns/1ps -L unisims_ver tb_pwr_demo glbl -s pwr > xelab.log \
     && for s in active idle; do xsim pwr -testplusarg SCENARIO=$s -tclbatch sim_$s.tcl > xsim_$s.log; done \
     && (cd "$repo" && python3 -m flow.power_saif normalise "$d/p/active.saif" "$d/p/idle.saif") \
     && vivado -mode batch -nojournal -log power.log -source power.tcl > /dev/null)
  if [ "$m" = 2 ]; then
    # what the report does with the BUFGCE enable: read the idle SAIF, then state the enable as constant 0 (UG907: set_case_analysis on CE)
    cat > "$d/p/case.tcl" <<TCL
open_checkpoint $d/post_route.dcp
set_units -power uW
reset_switching_activity -all
read_saif -strip_path tb_pwr_demo/dut idle.saif
report_power -file power_idle_no_case.rpt
set ce [get_pins -quiet -hier -filter {REF_PIN_NAME == CE && NAME =~ *u_gate*}]
puts "FDA-CE-PINS [llength \$ce]"
catch {set_case_analysis 0 \$ce}
report_power -file power_idle_case0.rpt
reset_switching_activity -all
read_saif -strip_path tb_pwr_demo/dut active.saif
report_power -file power_active_no_case.rpt
catch {set_case_analysis 1 \$ce}
report_power -file power_active_case1.rpt
exit
TCL
    (cd "$d/p" && vivado -mode batch -nojournal -log case.log -source case.tcl > /dev/null) || true
  fi
  (cd "$repo" && python3 -m flow.power_saif collect "$d/p" --design "pwr_demo_mode$m" --part xc7a100tcsg324-1)
done
