#!/usr/bin/env python3
"""Brief 327: totals of the recorded traces -> counts.json and table.md (run from the worktree root).

Each folder named *_loose is a run that built to stage 2 and goes into the totals; the *_std folder is the run that stopped at stage 0 under
`--requirements standard` and is listed apart (its counts are for the stages it reached: interview, summary, spec).
"""
import json
from pathlib import Path

from tools.requirement_trace.trace import aggregate, counts, table_md

R = Path("results/327_requirement_trace")
per, std = {}, {}
for d in sorted(R.iterdir()):
    if (d / "trace.json").exists():
        tr = json.loads((d / "trace.json").read_text())
        rr = json.loads((d / "run_record.json").read_text())
        c = counts(tr)
        c["stop"] = rr.get("stop")
        (per if d.name.endswith("_loose") else std)[d.name] = c
agg = aggregate({k: v for k, v in per.items()})
agg["standard_stopped_runs"] = std
agg["note"] = ("Customer is the model oracle (simulated). stated = request atoms + answered oracle answers; carried/changed/lost = result at the last stage reached; "
               "not_elicited = hidden-spec statements the customer was never given. Atoms in one run are not independent: intervals are descriptive.")
(R / "counts.json").write_text(json.dumps(agg, indent=1) + "\n")
(R / "table.md").write_text(table_md(agg) + ("\nStopped at stage 0 under `--requirements standard` (stages reached only):\n\n"
                            + table_md({"designs": std, "totals": agg["totals"]}).split("| **Total**")[0] if std else ""))
