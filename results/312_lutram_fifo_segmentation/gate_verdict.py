#!/usr/bin/env python3
"""gate_verdict.py <run folder>...: run flow/exceptions_check.py (stage synth, no XDC files: the runs have none) on each run folder written by fifo_ooc.tcl and print
the failing rules, and whether any failure is the flow's FIFO-memory exception (a row naming the RAM cells, xpm_memory_base_inst). Writes records/gate_verdicts.json
next to this file when given --write."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from flow import exceptions_check as ec
args = [a for a in sys.argv[1:] if a != "--write"]
out = {}
for d in map(Path, args):
    r = ec.evaluate(d, "synth", xdc_files=[])
    fifo = [f for f in r["failures"] if f["rule"] == "EXC-IGNORED" and "xpm_memory_base_inst" in json.dumps(f["vivado"])]
    out[d.name] = {"pass": r["pass"], "exceptions": r["exceptions"], "ignored": r["ignored"],
                   "failures": sorted({f["rule"] for f in r["failures"]}), "ignored_rows_failed": sorted(f["position"] for f in r["failures"] if f["rule"] == "EXC-IGNORED"),
                   "fifo_memory_row_failed": bool(fifo)}
    print(d.name, out[d.name])
if "--write" in sys.argv:
    (Path(__file__).parent / "records_followup" / "gate_verdicts.json").write_text(json.dumps(out, indent=1) + "\n")
