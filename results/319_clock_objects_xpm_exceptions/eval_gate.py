#!/usr/bin/env python3
"""Brief 319: the exception gate of main (aecacc20a) and of this branch on the same real Vivado 2026.1 build directories (p5_real/<variant>/p5_async_fifo/build/base).
Usage: python3 results/319_clock_objects_xpm_exceptions/eval_gate.py > results/319_clock_objects_xpm_exceptions/gate_verdicts.json"""
import json
import subprocess
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from flow import exceptions_check as new  # noqa: E402

src = subprocess.run(["git", "-C", str(ROOT), "show", "aecacc20a:flow/exceptions_check.py"], check=True, capture_output=True, text=True).stdout
old = types.ModuleType("exceptions_check_main")
old.__file__ = str(ROOT / "flow" / "exceptions_check.py")          # the module finds the repository root from its own path
exec(compile(src, "exceptions_check_main.py", "exec"), old.__dict__)

out = {}
for v in ("clean", "plant_cg", "plant_cg_after", "plant_bound"):
    b = ROOT / "results/319_clock_objects_xpm_exceptions/p5_real" / v / "p5_async_fifo/build/base"
    if not b.is_dir():
        continue
    row = {}
    for label, mod in (("main", old), ("319", new)):
        r = mod.evaluate(b, "synth")
        row[label] = {"pass": r["pass"], "failures": [{"rule": f["rule"], "position": f.get("position"), "file": f.get("file"), "line": f.get("line"),
                                                       "status": (f.get("vivado") or {}).get("Status")} for f in r["failures"]],
                      "information": [{"rule": i["rule"], "position": i.get("position"), "status": i.get("status")} for i in r["info"]]}
    ign = b / "exceptions_ignored_synth.rpt"
    row["ignored_rows"] = [{k: x[k] for k in ("position", "From", "To", "Setup", "Status")} for x in new.parse_exceptions(ign.read_text())]
    out[v] = row
print(json.dumps(out, indent=1))
