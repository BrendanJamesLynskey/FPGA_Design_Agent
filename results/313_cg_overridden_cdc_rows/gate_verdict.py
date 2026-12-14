#!/usr/bin/env python3
"""gate_verdict.py <run folder>... [--write]: run flow/exceptions_check.py (stage synth, no XDC files) on each run folder; print and (with --write) record the verdicts in
records/gate_verdicts.json: pass, number of exceptions and ignored rows, failing rules, and the position of each failing ignored row."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from flow import exceptions_check as ec
args = [a for a in sys.argv[1:] if a != "--write"]
out = {}
for d in map(Path, args):
    r = ec.evaluate(d, "synth", xdc_files=[])
    out[d.name] = {"pass": r["pass"], "exceptions": r["exceptions"], "ignored": r["ignored"], "failures": sorted({f["rule"] for f in r["failures"]}),
                   "ignored_rows_failed": sorted(f["position"] for f in r["failures"] if f["rule"] == "EXC-IGNORED")}
    print(d.name, out[d.name])
if "--write" in sys.argv:
    (Path(__file__).parent / "records" / "gate_verdicts.json").write_text(json.dumps(out, indent=1) + "\n")
