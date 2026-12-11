#!/usr/bin/env python3
"""Brief 310: one finished run's record. Copies the run's records into results/310_failed_pilots_rerun/<id>/run<k>/ and writes run_record.json.

    python3 results/310_failed_pilots_rerun/record_run.py <run dir> <design id> <k>        (run from the worktree root)
The stop cause class is NOT guessed here: it is set by hand in `stop_class` of run_record.json after the diagnosis (see the README).
"""
from __future__ import annotations
import json, re, shutil, sys
from pathlib import Path

run, did, k = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
name = f"{did}_r{k}"
log = Path(f"runs/_logs/{name}.log").read_text().splitlines()
def logval(key):
    v = [l.split("=", 1)[1] for l in log if l.startswith(key + "=")]
    return v[-1] if v else None
S = json.loads((run / "summary.json").read_text())
calls = [json.loads(l) for l in (run / "claude_code_calls.jsonl").read_text().splitlines() if l.strip()]
mc = [json.loads(l) for l in (run / "model_calls.jsonl").read_text().splitlines() if l.strip()]
rec = {"design": did, "run": int(k), "run_id": run.name, "agent_commit": "da750a399", "stop": S.get("stop"), "stop_detail": S.get("stop_detail"),
       "stages_visited": S.get("stages_visited"), "visits": {str(s): S["stages_visited"].count(s) for s in sorted(set(S["stages_visited"]))},
       "truncated_calls": S.get("truncated_calls"), "turns": S.get("turns"), "wall_s_agent": S.get("wall_s"), "harness_fault": S.get("harness_fault"),
       "plan_cost_estimate_usd": round(sum(c.get("plan_cost_estimate_usd") or 0 for c in calls), 4), "cc_calls": len(calls),
       "tokens": S.get("tokens"), "gates_last": S.get("gates_last"), "reached_stage9_pause": str(S.get("stop") or "").startswith("paused: awaiting the owner's approval to program"), "all_stage_gates_pass": all((S.get("gates_last") or {"x": False}).values()),
       "api_key_source": sorted({(c.get("init") or {}).get("apiKeySource") for c in calls if c.get("init")}, key=str),
       "cli_versions": sorted({str(c.get("claude_code_version")) for c in calls}),
       "model_call_endpoints": sorted({str(c.get("endpoint")) for c in mc}),
       "usage_before_pct": logval("usage_before_launch"), "usage_after_pct": logval("usage_after")}
pk = Path(f"runs/_logs/{name}.peak")
rec["vivado_scope_peak_gib"] = round(int(pk.read_text()) / 2**30, 2) if pk.exists() else None
sl = [l for l in log if l.startswith("slot ")]; st = [l for l in log if l.startswith("start ")]; ex = [l for l in log if l.startswith("exit ")]
rec["slot_line"], rec["start_line"], rec["exit_line"] = (sl or [None])[0], (st or [None])[0], (ex or [None])[-1]
b = next(run.glob(f"{name}/build"), None)
rec["bitstream_built"] = bool(b and list(b.glob("base/*.bit")))
if b:
    t = (b / "base/timing_summary.rpt")
    if t.exists():
        m = re.search(r"WNS\(ns\).*?\n.*?\n\s*(-?[\d.]+)\s+(-?[\d.]+)\s+\d+\s+\d+\s+(-?[\d.]+)", t.read_text(), re.S)
        rec["wns_ns"] = float(m.group(1)) if m else None
    u = b / "base/utilization.rpt"
    if u.exists():
        x = u.read_text(); g = lambda rx: (re.search(rx, x) or [None, None])[1]
        rec["util"] = {"LUT": g(r"\| (?:Slice|CLB) LUTs\*?\s+\|\s+(\d+)"), "FF": g(r"\| (?:Slice|CLB) Registers\s+\|\s+(\d+)"), "BRAM": g(r"\| Block RAM Tile\s+\|\s+([\d.]+)"), "DSP": g(r"\| DSPs\s+\|\s+(\d+)")}
if b and (b / "base/gates.json").exists():
    g = json.loads((b / "base/gates.json").read_text())
    fnd = ((g.get("stages") or {}).get("post_route") or {}).get("cdc_margin", {}).get("findings", [])
    rec["final_gates_json"] = {"pass": g.get("pass"), "first_failed_stage": g.get("first_failed_stage"), "failed_gates": [x for x, v in (g.get("gates") or {}).items() if not v],
                               "cdc_margin_gate_findings": sorted({(f["code"], f.get("mtbf")) for f in fnd if f.get("level") == "gate"}, key=str), "n_gate_findings": sum(1 for f in fnd if f.get("level") == "gate")}
if b and (b / "base/run.json").exists():
    r = json.loads((b / "base/run.json").read_text())
    rec["vivado_last_build"] = {x: r.get(x) for x in ("wall_s", "vivado_peak_rss_mib", "scope_memory_peak_mib", "scope_anon_peak_mib", "memory_cap")}
# brief 310: which 309 paths fired (searched in the run directory; the matching file lists are the evidence)
import subprocess
def _grep(pattern, *globs):
    cmd = ["grep", "-rlE", pattern, str(run)] + [a for g in globs for a in ("--include", g)]
    out = subprocess.run(cmd, capture_output=True, text=True).stdout.split()
    return sorted(str(Path(x).relative_to(run)) for x in out)
rec["p309_paths"] = {
    "arch_change_requested": _grep("arch_change_request", "*.jsonl", "*.json", "*.md", "*.log", "*.yaml")[:8],
    "arch_change_request_file": sorted(str(x.relative_to(run)) for x in run.rglob("ARCH_CHANGE_REQUEST*"))[:5],
    "block_ram_fifo_line_xpm_cdc": _grep("xpm_cdc: false path to [0-9]+ first stages.*, [1-9][0-9]* block-RAM FIFO memories", "vivado.log", "stdout.txt")[:5],
    "report_gate_blocked_events": [{"stage": e.get("stage"), "visit": e.get("visit"), "codes": e.get("codes")} for e in (S.get("routing_events") or []) if e.get("event") == "report_gates_checked" and e.get("blocked")],
    "stage2_to_3_forward_or_route": [e for e in (S.get("routing_events") or []) if "report_gate" in str(e.get("event")) and e.get("event") != "report_gates_checked"][:3],
    "port_map_file": sorted(str(x.relative_to(run)) for x in run.rglob("constraints_port_map.json"))[:5],
}
_busy = subprocess.run(["grep","-rhoE","[0-9] Vivado job\\(s\\) running \\(PIDs [0-9, ]*\\)",str(run),"--include","trace.jsonl"],capture_output=True,text=True).stdout.split("\n")
rec["vivado_busy_refusals"] = len([x for x in _busy if x]); rec["vivado_busy_distinct_pids"] = len({x for x in _busy if x})
rec["text_call_logins"] = sorted({json.dumps(c.get("login"), sort_keys=True) for c in calls if "login" in c})
rec["calls_without_login_info"] = sum(1 for c in calls if not c.get("init") and not c.get("login"))
d = Path(f"results/310_failed_pilots_rerun/{did}/run{k}"); d.mkdir(parents=True, exist_ok=True)
if (d / "run_record.json").exists():                       # keep the hand-set fields
    old = json.loads((d / "run_record.json").read_text())
    for x in ("stop_class",):
        if x in old: rec[x] = old[x]
    if not rec.get("usage_after_pct"): rec["usage_after_pct"] = old.get("usage_after_pct")
for f in ("summary.json", "model_calls.jsonl", "claude_code_calls.jsonl", "role_usage.jsonl", "config.json", "doc.json"):
    if (run / f).exists(): shutil.copy(run / f, d / f)
shutil.copy(f"runs/_logs/{name}.log", d / "agent_stdout.log")
if b:
    for f in ("trace/trace.md", "trace/trace.json", "verif/verif_gates.json", "base/timing_summary.rpt", "base/utilization.rpt", "bringup_ready.json"):
        if (b / f).exists(): shutil.copy(b / f, d / f.replace("/", "__"))
(d / "run_record.json").write_text(json.dumps(rec, indent=1) + "\n")
print(json.dumps({k2: rec[k2] for k2 in ("run_id", "stop", "visits", "truncated_calls", "wall_s_agent", "plan_cost_estimate_usd", "api_key_source", "model_call_endpoints", "bitstream_built", "wns_ns", "util", "usage_before_pct", "usage_after_pct", "vivado_scope_peak_gib") if k2 in rec}, indent=None))
