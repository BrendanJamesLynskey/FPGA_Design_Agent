#!/usr/bin/env python3
"""Brief 268: measure one live run from its (git-ignored) run directory and copy the safe records into records/<label>/.

    python results/268_portable/collect268.py runs/<run_id>:<label>:<design>:<portable|fpga> [...]

Written: metrics.json (the numbers every table and sentence of the README comes from), summary.json, config.json, role_usage.jsonl, claude_calls.jsonl (role, stage, wall, turns,
tokens, plan-cost estimate and the model served; no prompt, no transcript), the design's spec.yaml, rtl/, tests/, model.py, the harness-written rtl_settings.yaml and the stage-2 portable
gate record (build/portable_gate.json). No audit log (it holds file contents) and no transcripts."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
STAGE2 = "rtl-design-creation"


def jl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.is_file() else []


def measure(run: Path, design: Path, design_name: str, arm: str) -> dict:
    tr = jl(run / "trace.jsonl")
    ev = [r for r in tr if r.get("kind") == "event"]
    s2_start = [r for r in ev if r.get("event") == "stage_start" and r.get("n") == 2]
    s2_end = [r for r in ev if r.get("event") == "stage_end" and r.get("n") == 2]
    passed_rows = [r for r in s2_end if r.get("passed")]
    t0 = s2_start[0]["t"] if s2_start else None
    t1 = (passed_rows[0] if passed_rows else (s2_end[-1] if s2_end else None))
    t1 = t1["t"] if t1 else None
    calls = jl(run / "claude_code_calls.jsonl")
    s2calls = [c for c in calls if c.get("stage") == STAGE2]
    ru = jl(run / "role_usage.jsonl")
    est = lambda cs: round(sum(float(c.get("plan_cost_estimate_usd") or 0) for c in cs), 4)          # noqa: E731
    summ = json.loads((run / "summary.json").read_text()) if (run / "summary.json").is_file() else {}
    gate = {}
    try:
        gate = json.loads((design / "build" / "portable_gate.json").read_text())
    except (OSError, ValueError):
        pass
    open_ = [f for f in gate.get("findings") or [] if f.get("blocking") and "waived" not in f]
    out = {"design": design_name, "arm": arm, "run": run.name,
           "stage2_started": t0 is not None, "stage2_passed": bool(passed_rows),
           "stage2_wall_s": round(t1 - t0, 1) if t0 and t1 else None,
           "stage2_visits": len([r for r in s2_start if not passed_rows or r["t"] <= passed_rows[0]["t"]]),
           "stage2_model_calls": len(s2calls), "stage2_plan_cost_usd": est(s2calls), "run_plan_cost_usd": est(calls), "run_model_calls": len(calls),
           "rtl_repair_visits": len([r for r in ru if r.get("stage") == STAGE2 and r.get("role") == "rtl" and r.get("repair")]),
           "run_wall_s": round(tr[-1]["t"] - tr[0]["t"], 1) if tr else None, "stop": summ.get("stop"),
           "portable_gate": {"recorded": bool(gate), "open_findings": len(open_), "codes": sorted({f["code"] for f in open_}), "checks_not_run": gate.get("not_run") or {}},
           "portable_summary": summ.get("portable"),
           "verification_reached": (summ.get("gates_last") or {})}
    return out


def copy(run: Path, label: str, design_name: str, arm: str) -> None:
    dst = HERE / "records" / label
    dst.mkdir(parents=True, exist_ok=True)
    design = next(p for p in run.iterdir() if p.is_dir() and (p / "spec.md").is_file())
    (dst / "metrics.json").write_text(json.dumps(measure(run, design, design_name, arm), indent=1) + "\n")
    for f in ("summary.json", "config.json", "role_usage.jsonl"):
        if (run / f).is_file():
            shutil.copy(run / f, dst / f)
    keep = ("role", "stage", "wall_s", "turns", "tokens", "plan_cost_estimate_usd", "models_served", "timed_out", "is_error")
    (dst / "claude_calls.jsonl").write_text("".join(json.dumps({k: c.get(k) for k in keep}) + "\n" for c in jl(run / "claude_code_calls.jsonl")))
    for rel in ("spec.yaml", "spec.md", "model.py", "rtl_settings.yaml", "build/portable_gate.json"):
        if (design / rel).is_file():
            shutil.copy(design / rel, dst / Path(rel).name)
    for d in ("rtl", "tests"):
        if (design / d).is_dir():
            shutil.copytree(design / d, dst / d, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "sim_build", "*.vcd", "results.xml"))
    print(label, "stage2 passed" if json.loads((dst / "metrics.json").read_text())["stage2_passed"] else "stage2 NOT passed")


if __name__ == "__main__":
    for a in sys.argv[1:]:
        r, label, design, arm = a.split(":")
        copy(Path(r), label, design, arm)
