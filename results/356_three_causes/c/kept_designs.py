#!/usr/bin/env python3
"""Brief 356 C: which kept agent designs define a module the grader also supplies. Reads files only: nothing is graded or rescored.

    python3 results/356_three_causes/c/kept_designs.py <runs folder> <out.json>
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from benchmark.tools import run_task  # noqa: E402

rows = {}
for d in sorted(Path(sys.argv[1]).glob("2*/t[12]_*_r*")):
    task = ROOT / "benchmark" / "tasks" / d.name.rsplit("_r", 1)[0]
    if (d / "rtl").is_dir() and (task / "hidden" / "bench.yaml").is_file():
        with tempfile.TemporaryDirectory() as t:
            rows[f"{d.parent.name}/{d.name}"] = run_task.use_grader_modules(run_task.sources(task, d / "rtl"), d / "rtl", Path(t))[1]
out = {"designs": len(rows), "with_a_clash": sum(1 for v in rows.values() if v), "replaced": rows}
Path(sys.argv[2]).write_text(json.dumps(out, indent=1) + "\n")
print(out["designs"], "designs,", out["with_a_clash"], "with a clash")
