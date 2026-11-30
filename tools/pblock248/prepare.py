#!/usr/bin/env python3
"""Brief 248: synthesise each design out of context once and keep the post-synthesis checkpoint every arm and seed starts from; count the fast-path cells.

    python3 -m tools.pblock248.prepare <design> [--out build/248_pblock]       (one Vivado batch, one thread; hold a heavy slot first)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from flow.ipchar import vivado  # noqa: E402
from tools.pblock248.designs import DESIGNS, PART  # noqa: E402


def tcl(name: str, wd: Path) -> str:
    d = DESIGNS[name]
    srcs = d["sources"](wd)
    L = ["set_param general.maxThreads 1", "set_param synth.maxThreads 1", "set_param chipscope.maxJobs 1",
         f"create_project -in_memory -part {PART}"]
    L += [f"read_verilog -sv {s}" for s in srcs]
    xdc = wd / "clock.xdc"
    xdc.write_text("".join(f"create_clock -period {p} -name {c} [get_ports {c}]\n" for c, p in d["clocks"]))
    L += [f"read_xdc -mode out_of_context {xdc}", f"synth_design -top {d['top']} -part {PART} -mode out_of_context",
          f"write_checkpoint -force {wd}/post_synth.dcp", f"report_utilization -file {wd}/synth_utilization.rpt",
          f"report_utilization -hierarchical -hierarchical_depth 3 -file {wd}/synth_utilization_hier.rpt"]
    L.append(f"set f [open {wd}/cell_counts.json w]; puts $f \"\\{{\"")
    items = []
    for i, pat in enumerate(d["cells"]):
        L.append(f"set c [get_cells -quiet -hier -filter {{NAME =~ {pat}}}]")
        L.append(f"set lut [llength [get_cells -quiet -hier -filter {{NAME =~ {pat} && PRIMITIVE_TYPE =~ CLB.LUT.*}}]]")
        L.append(f"set ff [llength [get_cells -quiet -hier -filter {{NAME =~ {pat} && PRIMITIVE_TYPE =~ REGISTER.*}}]]")
        L.append(f"set ram [llength [get_cells -quiet -hier -filter {{NAME =~ {pat} && PRIMITIVE_TYPE =~ CLB.LUTRAM.*}}]]")
        L.append(f"set n [llength [get_cells -quiet {{{pat}}}]]")
        L.append(f"puts $f \"\\\"{pat}\\\": \\{{\\\"leaf_matched_by_get_cells\\\": $n, \\\"lut_primitives\\\": $lut, \\\"ff_primitives\\\": $ff, \\\"lutram_primitives\\\": $ram\\}}{',' if i < len(d['cells']) - 1 else ''}\"")
    L.append(f"puts $f \"\\}}\"; close $f")
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("design", choices=sorted(DESIGNS))
    ap.add_argument("--out", default=str(ROOT / "build" / "248_pblock"))
    ap.add_argument("--peak-g", type=int, default=6)
    a = ap.parse_args()
    wd = Path(a.out) / a.design / "synth"
    wd.mkdir(parents=True, exist_ok=True)
    (wd / "synth.tcl").write_text(tcl(a.design, wd))
    cmd = ["systemd-run", "--user", "--scope", "-q", "-p", f"MemoryMax={a.peak_g}G", "nice", "-n", "15", vivado(), "-mode", "batch", "-nojournal",
           "-log", str(wd / "vivado.log"), "-source", str(wd / "synth.tcl")]
    r = subprocess.run(cmd)
    print("exit", r.returncode, (wd / "post_synth.dcp").exists())
    return 0 if (wd / "post_synth.dcp").exists() else 1


if __name__ == "__main__":
    sys.exit(main())
