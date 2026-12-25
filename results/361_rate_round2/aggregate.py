#!/usr/bin/env python3
"""Brief 361: totals of the recorded runs. Usage (from the worktree root): aggregate.py [--write-tracker <round label>]

Reads results/361_rate_round2/records/*/run_record.json and queue.txt; prints and writes results/361_rate_round2/table.md and totals.json. With
--write-tracker, also adds or replaces one row of results/rate_tracker.json (one row per measured round).
"""
from __future__ import annotations
import json, os, subprocess, sys
from pathlib import Path
sys.path.insert(0, ".")
from tools.requirement_trace.trace import wilson

R = Path("results/361_rate_round2")
recs = [json.loads(p.read_text()) for p in sorted((R / "records").glob("*/run_record.json"))]
queue = [l.split() for l in (R / "queue.txt").read_text().splitlines() if l.strip()]
PIL = sorted({i for k, i, _ in queue if k == "pilot"})
SW0 = []   # the three SW0 tasks were remapped (amendment 2026-12-19) and run
def iv(k, n): lo, hi = wilson(k, n); return [round(lo, 3), round(hi, 3)]
pil = [r for r in recs if r["kind"] == "pilot"]; ben = [r for r in recs if r["kind"] == "bench"]
tot = {"pilots": {"made": len(pil), "planned": 18, "k": sum(r["primary_success"] for r in pil), "wilson95": iv(sum(r["primary_success"] for r in pil), len(pil))},
       "passed_with_findings_open": sorted(f"{r['design']} r{r['run']}" for r in recs if r.get("findings_open")),      # brief 396: apart, not in any k
       "per_design": {}, "benchmark": {"made": len(ben), "planned_runnable": 16, "k_both": sum(r.get("bench_success") is True for r in ben),
       "k_primary": sum(r["primary_success"] for r in ben), "k_grader": sum(r.get("grader_pass") is True for r in ben),
       "not_graded": sorted(r["design"] for r in ben if r.get("grader", {}).get("grade") == "not graded")}}
b = tot["benchmark"]; b["wilson95_both_of_made"] = iv(b["k_both"], len(ben)); b["wilson95_both_of_16"] = iv(b["k_both"], 16)
b["not_run_sw0"] = SW0
for d in PIL:
    rr = [r for r in pil if r["design"] == d]; k = sum(r["primary_success"] for r in rr)
    tot["per_design"][d] = {"made": len(rr), "k": k, "wilson95": iv(k, len(rr))}
rows = ["| Design | Run | Primary | Stop | Stage reached | Visits | Wall min | WNS ns | WHS ns | Stated | Carried | Changed | Lost | Customer gate | Plan USD | Usage % |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
for r in recs:
    c = r.get("customer_statements_327") or {}; g = r.get("customer_gate") or {}
    gate = "n/a" if not g else ("ok" if g.get("ok") else "FAIL " + ",".join(map(str, (g.get("problems") or [])[:2])))
    st = str(r.get("stop"))[:70].replace("|", "/")
    prim = ("yes" if r["primary_success"] else "no") + (f" (grader {(r.get('grader') or {}).get('grade')})" if r["kind"] == "bench" else "")
    rows.append(f"| {r['design']} | {r['run']} | {prim} | {st} | {r.get('stage_reached')} | {sum((r.get('visits') or {}).values())} | {round((r.get('wall_s_agent') or 0) / 60, 1)} | "
                f"{r.get('wns_ns')} | {r.get('whs_ns')} | {c.get('stated')} | {c.get('carried')} | {c.get('changed')} | {c.get('lost')} | {gate} | {r.get('plan_cost_estimate_usd')} | {r.get('usage_before_pct')} to {r.get('usage_after_pct')} |")
(R / "table.md").write_text("\n".join(rows) + "\n"); (R / "totals.json").write_text(json.dumps(tot, indent=1) + "\n")
print(json.dumps(tot, indent=1)); print("\n".join(rows))
if "--write-tracker" in sys.argv:
    label = sys.argv[sys.argv.index("--write-tracker") + 1]
    tp = Path("results/rate_tracker.json"); rows_t = json.loads(tp.read_text()) if tp.exists() else {"schema": "fpga-design-agent/rate-tracker/v1", "rounds": []}
    row = {"round": label, "brief": 361, "date": subprocess.run(["date", "+%F"], capture_output=True, text=True).stdout.strip(),
           "main_commit": os.environ.get("R361_COMMIT", "UNSET"), "prompts_pin": "040d347", "requirements": "loose", "customer": "model oracle",
           "pilots": {"k": tot["pilots"]["k"], "n": tot["pilots"]["made"], "of_planned": 18, "wilson95": tot["pilots"]["wilson95"], "per_design": tot["per_design"]},
           "benchmark_dev": {"k_both": b["k_both"], "n_made": b["made"], "runnable": 16, "of_16": 16, "wilson95_of_made": b["wilson95_both_of_made"],
                             "not_run_sw0": SW0, "k_primary": b["k_primary"], "k_grader": b["k_grader"]},
           "per_run": [{"design": r["design"], "run": r["run"], "primary": r["primary_success"], "bench_success": r.get("bench_success"), "stop": str(r.get("stop"))[:120],
                        "stage_reached": r.get("stage_reached"), "statements_327": r.get("customer_statements_327"), "customer_gate": r.get("customer_gate"),
                        "customer_reqs_failed_visits_added": r.get("customer_reqs_failed_visits_added"), "wns_ns": r.get("wns_ns"), "whs_ns": r.get("whs_ns"),
                        "wall_s": r.get("wall_s_agent"), "usage_before": r.get("usage_before_pct"), "usage_after": r.get("usage_after_pct")} for r in recs]}
    rows_t["rounds"] = [x for x in rows_t["rounds"] if x.get("round") != label] + [row]
    tp.write_text(json.dumps(rows_t, indent=1) + "\n")
