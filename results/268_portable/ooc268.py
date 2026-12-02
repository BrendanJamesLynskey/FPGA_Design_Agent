#!/usr/bin/env python3
"""Brief 268: what portability costs on the FPGA. Builds each record's RTL out of context with Vivado (2026.1), one thread, and writes records/<label>/ooc.json.

    python results/268_portable/ooc268.py [label ...]       # run it inside a heavy slot (slot 2) and a memory-capped scope: see README, Reproduce

synth_design -mode out_of_context, opt_design, place_design, route_design on xc7a100tcsg324-1 with a 4.0 ns clock on each clock port (the two clocks of async_fifo are declared
asynchronous to each other, the same for both arms); utilisation (LUT, FF, LUT RAM, SRL, block-RAM tiles, DSP) and WNS from the reports. The same script and settings for both arms."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PART, CLOCK_NS = "xc7a100tcsg324-1", 4.0
CLOCKS = {"sync_fifo": ["clk"], "uart_rx": ["clk"], "async_fifo": ["wr_clk", "rd_clk"], "fir4": ["clk"]}


def vivado() -> str:
    import os
    return os.environ.get("VIVADO") or subprocess.run([sys.executable, str(ROOT / "flow" / "version_pin.py"), "--vivado"], capture_output=True, text=True, check=True).stdout.strip()


def tcl(rec: Path, design: str, wd: Path) -> str:
    srcs = " ".join(str(f.resolve()) for f in sorted((rec / "rtl").glob("*.sv")))
    ck = CLOCKS[design]
    xdc = [f"create_clock -period {CLOCK_NS} -name {c} [get_ports {c}]" for c in ck]
    if len(ck) == 2:
        xdc.append(f"set_clock_groups -asynchronous -group {ck[0]} -group {ck[1]}")
    (wd / "clock.xdc").write_text("\n".join(xdc) + "\n")
    return f"""set_param general.maxThreads 1
set_param synth.maxThreads 1
set_param chipscope.maxJobs 1
create_project -in_memory -part {PART}
read_verilog -sv {{{srcs}}}
read_xdc -mode out_of_context {wd}/clock.xdc
synth_design -top {design} -part {PART} -mode out_of_context
report_utilization -file {wd}/utilization_synth.rpt
opt_design
place_design
route_design
report_utilization -file {wd}/utilization.rpt
report_timing_summary -max_paths 3 -file {wd}/timing_summary.rpt
set f [open {wd}/done.txt w]; puts $f ok; close $f
"""


def parse(wd: Path) -> dict:
    u = (wd / "utilization.rpt").read_text()

    def row(name: str) -> float | None:
        m = re.search(r"^\|\s*" + re.escape(name) + r"\s*\|\s*([\d.]+)\s*\|", u, re.M)
        return float(m.group(1)) if m else None
    t = (wd / "timing_summary.rpt").read_text()
    m = re.search(r"WNS\(ns\).*?\n.*?\n\s*([-\d.]+)\s+([-\d.]+)\s+(\d+)\s+(\d+)\s+([-\d.]+)", t, re.S)
    return {"lut": row("Slice LUTs") or row("CLB LUTs"), "ff": row("Slice Registers") or row("CLB Registers"), "lutram": row("LUT as Memory"),
            "bram_tiles": row("Block RAM Tile"), "dsp": row("DSPs"), "wns_ns": float(m.group(1)) if m else None, "whs_ns": float(m.group(2)) if m else None}


def main(labels: list[str]) -> None:
    for lab in labels:
        rec = HERE / "records" / lab
        m = json.loads((rec / "metrics.json").read_text())
        wd = Path("/home/brendan/Claude_sandbox/_scratch_268/ooc") / lab
        wd.mkdir(parents=True, exist_ok=True)
        (wd / "run.tcl").write_text(tcl(rec, m["design"], wd))
        r = subprocess.run([vivado(), "-mode", "batch", "-nojournal", "-nolog", "-source", str(wd / "run.tcl")], cwd=wd, capture_output=True, text=True)
        out = {"design": m["design"], "arm": m["arm"], "part": PART, "clock_ns": CLOCK_NS, "tool": "Vivado 2026.1 out of context, one thread", "status": "ok" if (wd / "done.txt").is_file() else "failed"}
        if out["status"] == "ok":
            out.update(parse(wd))
        else:
            out["error"] = (r.stdout + r.stderr)[-600:]
        (rec / "ooc.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
        print(lab, out)


if __name__ == "__main__":
    main(sys.argv[1:] or [p.parent.name for p in sorted((HERE / "records").glob("*/metrics.json"))])
