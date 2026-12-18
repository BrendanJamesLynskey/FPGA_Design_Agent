#!/usr/bin/env python3
"""Brief 326: per-visit stage results of one run, from the run's trace.jsonl (the `stage_end` events), plus the tool calls the harness did not make.

    python3 results/326_p5r4_p6r4_rerun/extract_visits.py <run dir> <design id> <k>      (run from the worktree root)
Writes results/326_p5r4_p6r4_rerun/<design id>/run<k>/stage_visits.json: one row per stage visit {stage, n, visit, passed}, the number of `build`
tool calls the model itself made in stage 2 (the RTL record the harness makes is not a tool call), and the final `stages.rtl` record of build/base/gates.json.
"""
import json, sys
from pathlib import Path
run, did, k = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
rows = [json.loads(l) for l in (run / "trace.jsonl").read_text().splitlines() if l.strip()]
visits = [{"stage": r["stage"], "n": r["n"], "visit": r["visit"], "passed": r["passed"]} for r in rows if r.get("event") == "stage_end"]
model_builds = {}
for r in rows:
    if r.get("kind") == "tool" and r.get("tool") == "build":
        model_builds[r.get("stage")] = model_builds.get(r.get("stage"), 0) + 1
g = run / f"{did}_r{k}" / "build" / "base" / "gates.json"
rtl = (json.loads(g.read_text()).get("stages") or {}).get("rtl") if g.is_file() else None
rtl_short = ({"ran": rtl.get("ran"), "gates": rtl.get("gates"), "methodology": {x: (rtl.get("methodology") or {}).get(x) for x in ("errors", "critical_warnings", "warnings")}} if rtl else None)
out = Path(f"results/326_p5r4_p6r4_rerun/{did}/run{k}"); out.mkdir(parents=True, exist_ok=True)
(out / "stage_visits.json").write_text(json.dumps({"design": did, "run": int(k), "visits": visits, "model_build_calls_by_stage": model_builds, "final_rtl_record": rtl_short}, indent=1) + "\n")
print(len(visits), "visits;", "model builds by stage:", model_builds, "; rtl record:", rtl_short and rtl_short["ran"])
