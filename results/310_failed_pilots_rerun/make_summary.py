#!/usr/bin/env python3
"""Brief 310: summary.json and the per-run tables for the README, from the run_record.json files. Run from the worktree root."""
import json, datetime as dt
from pathlib import Path
D = Path("results/310_failed_pilots_rerun"); O = Path("results/307_failed_pilots_cc")
IDS = ["p4_fir_dsp", "p5_async_fifo", "p6_glitchfree_mux"]
def ts(line, p): return dt.datetime.strptime(line.split(p, 1)[1].strip()[:19], "%Y-%m-%d %H:%M:%S")
runs = []
for i in IDS:
    for k in (1, 2, 3):
        r = json.loads((D / i / f"run{k}" / "run_record.json").read_text()); s = json.loads((D / i / f"run{k}" / "summary.json").read_text())
        r["_s"] = s; r["_t0"] = ts(r["start_line"], "start "); r["_t1"] = ts(r["exit_line"], " ") if False else dt.datetime.strptime(r["exit_line"].split(" ", 2)[2][:19], "%Y-%m-%d %H:%M:%S")
        r["_old"] = json.loads((O / i / f"run{k}" / "run_record.json").read_text()); runs.append(r)
def gl_false(r): return [k for k, v in r["_s"]["gates_last"].items() if not v]
for r in runs:
    r["pause"] = r["reached_stage9_pause"]; r["gjson"] = (r.get("final_gates_json") or {}).get("pass")
    r["clean_ab"] = bool(r["pause"] and r["gjson"] is True); r["clean_abc"] = bool(r["clean_ab"] and not gl_false(r))
order = sorted(runs, key=lambda r: r["_t0"]); over = []
for a in order:
    for b in order:
        if a is not b and a["_t0"] < b["_t0"] < a["_t1"]:
            over.append({"first": f'{a["design"]} r{a["run"]}', "second": f'{b["design"]} r{b["run"]}', "from": b["_t0"].strftime("%H:%M"), "to": min(a["_t1"], b["_t1"]).strftime("%H:%M")})
S = {"runs": 9, "stage9_pause": sum(r["pause"] for r in runs), "gates_json_pass_among_pause": sum(r["clean_ab"] for r in runs), "clean_every_gate_registered_criterion": sum(r["clean_abc"] for r in runs),
     "per_design": {i: {"stage9": sum(r["pause"] for r in runs if r["design"] == i), "clean_ab": sum(r["clean_ab"] for r in runs if r["design"] == i), "clean_abc": sum(r["clean_abc"] for r in runs if r["design"] == i), "runs": 3} for i in IDS},
     "plan_cost_total_usd": round(sum(r["plan_cost_estimate_usd"] for r in runs), 2), "truncated_calls_total": sum(r["truncated_calls"] or 0 for r in runs),
     "api_key_source_values": sorted({x for r in runs for x in r["api_key_source"]}), "text_call_logins": sorted({x for r in runs for x in r["text_call_logins"]}), "endpoints": sorted({x for r in runs for x in r["model_call_endpoints"]}),
     "calls_without_login_info_total": sum(r["calls_without_login_info"] for r in runs), "vivado_busy_refusals": {f'{r["design"]} r{r["run"]}': r["vivado_busy_refusals"] for r in runs},
     "overlaps_of_agent_runs": over, "usage_start_pct": int(order[0]["usage_before_pct"]), "usage_end_pct": int(order[-1]["usage_after_pct"]),
     "p309_paths_fired": {f'{r["design"]} r{r["run"]}': {k: len(v) for k, v in r["p309_paths"].items()} for r in runs}}
(D / "summary.json").write_text(json.dumps(S, indent=1) + "\n")
def cls(r):
    if r["pause"]: return "-"
    return {"p4_fir_dsp3": "other (stage 2 gate 'rtl: did not run', 6 visits)", "p5_async_fifo3": "constraints (infrastructure candidate: Vivado refusals)", "p6_glitchfree_mux1": "constraints (stage 3 EXC-IGNORED)", "p6_glitchfree_mux2": "design standards / architecture (stage 1 limit after a change request)", "p6_glitchfree_mux3": "constraints (builds refused; infrastructure candidate)"}.get(f'{r["design"]}{r["run"]}', "?")
rows = ["| Design | Run | Outcome | Final gates.json | Stage-gate entries false | WNS ns | LUT / FF / BRAM / DSP | Stop class | Stage visits | Wall min | Vivado busy refusals | Plan USD | Weekly usage % | Key source | 307 outcome (same slot) |", "|" + "---|" * 15]
for r in runs:
    u = r.get("util") or {}; o = r["_old"]
    rows.append("| {d} | {k} | {out} | {g} | {gf} | {w} | {res} | {c} | {v} | {wall} | {b} | {usd} | {u0} to {u1} | {ks} | {o} |".format(
        d=r["design"], k=r["run"], out="reached stage 9 pause" if r["pause"] else "stopped: " + (r["stop"] or "")[:60], g={True: "pass", False: "fail", None: "none (no build)"}[r["gjson"]] if r["gjson"] is not None else "none",
        gf=", ".join(gl_false(r)) or "-", w=r.get("wns_ns", "-"), res=(f'{u.get("LUT")} / {u.get("FF")} / {u.get("BRAM")} / {u.get("DSP")}' if u else "- / - / - / -"), c=cls(r),
        v=f'{sum(r["visits"].values())} (' + ", ".join(f"{a}:{b}" for a, b in r["visits"].items()) + ")", wall=round(r["wall_s_agent"] / 60), b=r["vivado_busy_refusals"], usd=r["plan_cost_estimate_usd"],
        u0=r["usage_before_pct"], u1=r["usage_after_pct"], ks=",".join(r["api_key_source"]), o="reached pause (gates.json fail)" if o["reached_stage9_pause"] else "stopped (" + str(o.get("stop_class")) + ")"))
(D / "_table.md").write_text("\n".join(rows) + "\n")
print(json.dumps({k: S[k] for k in ("stage9_pause", "gates_json_pass_among_pause", "clean_every_gate_registered_criterion", "plan_cost_total_usd", "usage_start_pct", "usage_end_pct")})); print(json.dumps(over)); print(json.dumps(S["per_design"]))
