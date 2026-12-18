#!/usr/bin/env python3
"""Brief 327: keep one finished run's records and its trace under results/327_requirement_trace/<tag>/.

    python3 results/327_requirement_trace/record_run.py <run dir> <design id> <tag>     (from the worktree root)
Copies the run's summary, per-role usage, the interview and requirements records and the design files the trace read (spec, test plan, RTL, tests,
constraints; no bitstream or checkpoint), then writes trace.json and counts.json with tools/requirement_trace/trace.py and run_record.json.
"""
from __future__ import annotations
import json, shutil, subprocess, sys
from pathlib import Path

run, did, tag = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
out = Path("results/327_requirement_trace") / tag
out.mkdir(parents=True, exist_ok=True)
for f in ("summary.json", "role_usage.jsonl", "oracle_calls.jsonl"):
    if (run / f).exists():
        shutil.copy(run / f, out / f)
d = next((p for p in run.iterdir() if p.is_dir() and (p / "spec.yaml").exists()), None)
if d is not None:
    for rel in ("spec.yaml", "spec.md", "REQUIREMENTS_NEEDED.md", "verif/testplan.yaml", "design.xdc", "build.yaml"):
        if (d / rel).exists():
            (out / "design" / Path(rel).parent).mkdir(parents=True, exist_ok=True)
            shutil.copy(d / rel, out / "design" / rel)
    for sub, exts in (("rtl", (".sv", ".v", ".vhd")), ("tests", (".py", ".sv")), ("verif", (".py", ".sv"))):
        if (d / sub).is_dir():
            for f in sorted((d / sub).rglob("*")):
                if f.is_file() and f.suffix in exts and "checkers" not in f.parts or (f.is_file() and f.suffix in exts and sub == "verif"):
                    (out / "design" / f.relative_to(d)).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(f, out / "design" / f.relative_to(d))
    for g in sorted(d.rglob("gates.json")):
        (out / "design" / "build").mkdir(parents=True, exist_ok=True)
        shutil.copy(g, out / "design" / "build" / "gates.json")
        break
S = json.loads((run / "summary.json").read_text())
calls = [json.loads(l) for l in (run / "claude_code_calls.jsonl").read_text().splitlines() if l.strip()] if (run / "claude_code_calls.jsonl").exists() else []
rec = {"design": did, "tag": tag, "run_id": run.name, "stop": S.get("stop"), "stages_visited": S.get("stages_visited"), "gates_last": S.get("gates_last"),
       "wall_s": S.get("wall_s"), "plan_cost_estimate_usd": round(sum(c.get("plan_cost_estimate_usd") or 0 for c in calls), 4), "cc_calls": len(calls),
       "api_key_source": sorted({str((c.get("init") or {}).get("apiKeySource")) for c in calls if c.get("init")}),
       "cli_versions": sorted({str(c.get("claude_code_version")) for c in calls})}
log = Path(f"runs/_logs/{tag}.log")
if log.exists():
    for l in log.read_text().splitlines():
        for k in ("usage_before", "usage_after", "load", "start", "exit"):
            if l.startswith(k):
                rec[k] = l
(out / "run_record.json").write_text(json.dumps(rec, indent=1) + "\n")
hidden = f"results/227_requirements_readiness/pilot_hidden_specs/{did}.md"
subprocess.run([sys.executable, "-m", "tools.requirement_trace.trace", "--run", str(out), "--request", f"pilots/209/{did}/spec.md", "--hidden", hidden, "--out", str(out)], check=True)
