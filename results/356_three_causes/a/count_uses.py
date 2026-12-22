#!/usr/bin/env python3
"""Brief 356 A: how often the kept designs use a parameter of the test shell for something else. Reads RTL and the request files only: nothing is built, graded or rescored.

    python3 results/356_three_causes/a/count_uses.py <worktrees folder> <out.json>
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from flow import shell_params as SP  # noqa: E402

W = Path(sys.argv[1])
RUN = "2*/*/rtl"
december = [d for n in ("333-rate3/runs", "333-attempt1-runs", "333-rate/runs", "338-rerun/runs") for d in (W / n).glob(RUN)]
other = [d for r in [*W.glob("*/runs"), *W.glob("*-runs")] if not re.match(r"(333|338|352|356)-", r.relative_to(W).parts[0]) for d in r.glob(RUN)]
sets = {"repository designs": (ROOT / "designs").glob("*/rtl"),
        "public reference designs": [*(ROOT / "benchmark" / "tasks").glob("*/ref/rtl"), *(ROOT / "benchmark").glob("*/tasks/*/ref/rtl")],
        "December success-rate runs": december, "older kept runs": other}
seen, out = set(), {}
for name, dirs in sets.items():
    row = {"designs": 0, "with_the_test_shell": 0, "fault": 0, "advice_only": 0, "asked_for": 0, "uses": []}
    for d in sorted(dirs):
        files = [*sorted(d.rglob("*.sv")), *sorted(d.rglob("*.v"))]
        text = "".join(f.read_text(errors="replace") for f in files)
        h = hashlib.sha256(text.encode()).hexdigest()
        if not files or h in seen:
            continue
        seen.add(h)
        row["designs"] += 1
        row["with_the_test_shell"] += "fpga_shell" in text
        found = SP.scan(files, d)
        bad = [u for u in found if u.shell_parameter in SP.FAULT]
        asked = [u for u in bad if SP.asked_for(d.parent, u.shell_parameter)]
        row["asked_for"] += bool(asked)
        row["fault"] += len(bad) > len(asked)
        row["advice_only"] += bool(found) and len(bad) == len(asked)
        where = f"{d.parent.parent.name}/{d.parent.name}" if name.endswith("runs") else d.parent.name
        row["uses"] += [{"design": where, "file": u.file, "line": u.line, "name": u.name, "shell_parameter": u.shell_parameter} for u in found]
    out[name] = row
    print(name, {k: v for k, v in row.items() if k != "uses"})
out["total"] = {k: sum(r[k] for r in out.values()) for k in ("designs", "with_the_test_shell", "fault", "advice_only", "asked_for")}
print("total", out["total"])
Path(sys.argv[2]).write_text(json.dumps(out, indent=1) + "\n")
