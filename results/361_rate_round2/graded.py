#!/usr/bin/env python3
"""Brief 361: the pre-registered graded secondary measures of both rounds, run by run (no test, no new measure; written after the runs).

    python3 results/361_rate_round2/graded.py        # from the repository root; writes graded.json and graded.md

Round 1 is read from its committed records, with the values that scoring again changed taken from rescore.json."""
from __future__ import annotations
import json
from pathlib import Path

R = Path(__file__).resolve().parent
OLD = R.parent / "333_rate_baseline" / "records"
DIFF = json.loads((R / "rescore.json").read_text())["rows_that_differ"]
BASE = json.loads((R / "rescore.json").read_text())["runs"]


def one(path: Path, again: dict | None = None) -> dict:
    r = json.loads(path.read_text())
    d = (again or {}).get(path.parent.name) or {}
    gates = d.get("gates_last", {}).get("rescored", r.get("gates_last")) or {}
    g = d.get("grader", {}).get("rescored") or r.get("grader") or {}
    passed = [v["n"] for v in r.get("stage_visit_results") or [] if v["passed"]] + ([9] if gates.get("configuration-and-debug") else [])
    st = r.get("customer_statements_327") or {}
    first = r.get("first_failed_visit")
    return {"highest_stage_passed": max(passed, default=None), "stage_visits": sum((r.get("visits") or {}).values()), "visits_by_stage": r.get("visits"),
            "stop_kind": (r.get("stop_detail") or {}).get("kind") or ("paused at stage 9" if r.get("reached_stage9_pause") else None),
            "first_failed_stage": first and first["n"], "failed_gates_at_end": sorted(x for x, v in gates.items() if not v),
            "hidden_passed": g.get("tests_passed") if r["kind"] == "bench" else None, "hidden_tests": g.get("tests") if r["kind"] == "bench" else None,
            **{k: st.get(k) for k in ("stated", "carried", "changed", "lost")}, "wns_ns": r.get("wns_ns"), "whs_ns": r.get("whs_ns"),
            "wall_min": round((r.get("wall_s_agent") or 0) / 60, 1), "plan_cost_usd": r.get("plan_cost_estimate_usd"), "scope_peak_gib": r.get("vivado_scope_peak_gib"),
            "usage_pct": [r.get("usage_before_pct"), r.get("usage_after_pct")], "api_key_source": r.get("api_key_source"), "endpoints": r.get("model_call_endpoints"),
            "cli": r.get("cli_versions")}


def main() -> None:
    out = {k: {"round1": one(OLD / k / "run_record.json", DIFF), "round2": one(R / "records" / k / "run_record.json")} for k in sorted(BASE)}
    (R / "graded.json").write_text(json.dumps(out, indent=1) + "\n")
    cell = lambda a, b, k: f"{'none' if a[k] is None else a[k]} / {'none' if b[k] is None else b[k]}"
    share = lambda x: f"{x['hidden_passed']} of {x['hidden_tests']}" if x["hidden_tests"] else "none run (no RTL)"
    rows = ["Each cell is round 1 (scored again) / round 2. Hidden tests are for the development tasks only.", "",
            "| Run | Highest stage passed | Gate visits | Hidden tests passed | Carried | Changed | Lost | WNS ns | Wall min |", "|---|---|---|---|---|---|---|---|---|"]
    for k, v in out.items():
        a, b = v["round1"], v["round2"]
        hid = "n/a" if b["hidden_tests"] is None else f"{share(a)} / {share(b)}"
        rows.append(f"| {k} | {cell(a, b, 'highest_stage_passed')} | {cell(a, b, 'stage_visits')} | {hid} | {cell(a, b, 'carried')} | {cell(a, b, 'changed')} | "
                    f"{cell(a, b, 'lost')} | {cell(a, b, 'wns_ns')} | {cell(a, b, 'wall_min')} |")
    (R / "graded.md").write_text("\n".join(rows) + "\n")
    for side in ("round1", "round2"):
        vs = [v[side] for v in out.values()]
        print(side, {k: sum(x[k] or 0 for x in vs) for k in ("stage_visits", "hidden_passed", "hidden_tests", "stated", "carried", "changed", "lost")},
              "wall_h", round(sum(x["wall_min"] for x in vs) / 60, 1), "plan_usd", round(sum(x["plan_cost_usd"] or 0 for x in vs), 1),
              "stops", {s: sum(x["stop_kind"] == s for x in vs) for s in {x["stop_kind"] for x in vs}})
    hs = [(v["round1"]["highest_stage_passed"], v["round2"]["highest_stage_passed"]) for v in out.values()]
    hs = [(-1 if a is None else a, -1 if b is None else b) for a, b in hs]
    print("highest stage: higher", sum(b > a for a, b in hs), "lower", sum(b < a for a, b in hs), "same", sum(a == b for a, b in hs))
    sh = [(v["round1"]["hidden_passed"] / v["round1"]["hidden_tests"] if v["round1"]["hidden_tests"] else 0,
           v["round2"]["hidden_passed"] / v["round2"]["hidden_tests"] if v["round2"]["hidden_tests"] else 0) for k, v in out.items() if v["round2"]["hidden_tests"] is not None]
    print("hidden share: higher", sum(b > a for a, b in sh), "lower", sum(b < a for a, b in sh), "same", sum(a == b for a, b in sh),
          "mean", round(sum(a for a, _ in sh) / len(sh), 3), round(sum(b for _, b in sh) / len(sh), 3))


if __name__ == "__main__":
    main()
