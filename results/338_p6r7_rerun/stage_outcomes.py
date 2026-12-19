#!/usr/bin/env python3
"""Brief 338: per-stage outcome file for p5 (async FIFO) and p6 (glitch-free clock mux), from the committed records of briefs 310, 324, 326, 331, 335 and 338.

    python3 results/338_p6r7_rerun/stage_outcomes.py        (run from the worktree root; writes stage_outcomes.json beside this file)
Plain counts only; the fields are documented in the README of this directory.
"""
import json
from pathlib import Path

STAGES = ["clarify", "board-and-device-planning", "rtl-design-creation", "constraints", "synthesis", "implementation", "timing-closure",
          "power-closure", "drc-closure", "configuration-and-debug"]
ROOT = Path("results")
SOURCES = [("310", "310_failed_pilots_rerun"), ("324", "324_p5r3_p6r3_rerun"), ("326", "326_p5r4_p6r4_rerun"), ("331", "331_p6r5_rerun"), ("335", "335_p6r6_rerun"), ("338", "338_p6r7_rerun")]
DESIGNS = ["p5_async_fifo", "p6_glitchfree_mux"]


def last_fail_lines(rec):
    return [str(x) for x in ((rec.get("stop_detail") or {}).get("last_fails") or [])]


def one(brief, folder, design, rdir):
    rec = json.loads((rdir / "run_record.json").read_text())
    summ = json.loads((rdir / "summary.json").read_text())
    visits = {int(k): v for k, v in (rec.get("visits") or {}).items()}
    gl = rec.get("gates_last") or {}
    paused9 = bool(rec.get("reached_stage9_pause"))
    per_visit = None
    sv = rdir / "stage_visits.json"
    if sv.is_file():
        per_visit = json.loads(sv.read_text())
    fails = last_fail_lines(rec)
    stages = {}
    for n, name in enumerate(STAGES):
        v = visits.get(n, 0)
        if n == 9:
            v = 1 if paused9 else v
        row = {"name": name, "visits": v}
        if v == 0:
            row["passed"] = "not reached"
        elif n == 9:
            # the run stops at the programming-approval pause: everything but the board gates is checked, the board gates are not run (no board)
            row["passed"] = "paused at the programming approval" if paused9 else False
        else:
            row["passed"] = bool(gl.get(name)) if name in gl else False
        if per_visit:
            pv = [x["passed"] for x in per_visit["visits"] if x["n"] == n]
            if pv:
                row["visit_results"] = ["pass" if p else "fail" for p in pv]
        stages[str(n)] = row
    # stage 2 detail: lint, simulation, elaboration (the RTL record)
    s2 = stages["2"]
    if s2["visits"]:
        if s2["passed"] is True:
            s2.update(lint_pass=True, sim_pass=True, elaboration_pass=True, basis="the stage's gates all passed at its last visit")
        else:
            lint_failed = any(f.lower().startswith("lint") for f in fails)
            sim_failed = any(f.lower().startswith(("simulat", "sim:", "tests", "test ")) for f in fails)
            elab_ok = not any(f.lower().startswith("rtl:") for f in fails)
            s2.update(lint_pass=not lint_failed, sim_pass=not sim_failed, elaboration_pass=elab_ok,
                      basis="the failing lines of the last visit of stage 2 (stop_detail.last_fails): a gate is false only when a line names it")
    if stages["4"]["visits"]:
        stages["4"]["synth_pass"] = stages["4"]["passed"] is True
    reached = max([n for n in range(10) if stages[str(n)]["visits"]] or [0])
    return {"design": design, "brief": brief, "run": f"{brief} {rdir.name}", "outcome": ("stage 9 pause, every gate passing" if paused9 and all(gl.values()) else "stopped: " + str(rec.get("stop"))[:140]),
            "highest_stage_reached": reached, "stages": stages}


def main():
    runs = []
    for brief, folder in SOURCES:
        for d in DESIGNS:
            base = ROOT / folder / d
            if not base.is_dir():
                continue
            for rd in sorted(base.glob("run*")):
                if (rd / "run_record.json").is_file():
                    runs.append(one(brief, folder, d, rd))
    totals = {}
    for d in DESIGNS:
        totals[d] = {}
        for brief, _ in SOURCES + [("all", "")]:
            rs = [r for r in runs if r["design"] == d and (brief == "all" or r["brief"] == brief)]
            t = {"runs": len(rs), "stages": {}}
            for n in range(10):
                reached = [r for r in rs if r["stages"][str(n)]["visits"]]
                t["stages"][str(n)] = {"name": STAGES[n], "runs_reached": len(reached), "visits": sum(r["stages"][str(n)]["visits"] for r in rs),
                                       "runs_passed": sum(1 for r in reached if r["stages"][str(n)]["passed"] is True),
                                       "runs_paused_at_programming_approval": sum(1 for r in reached if r["stages"][str(n)]["passed"] == "paused at the programming approval")}
            totals[d][brief] = t
    out = {"note": "see README.md in this directory for the fields; counts only", "stage_names": STAGES, "runs": runs, "totals": totals}
    Path("results/338_p6r7_rerun/stage_outcomes.json").write_text(json.dumps(out, indent=1) + "\n")
    for r in runs:
        print(r["design"], r["run"], r["highest_stage_reached"], r["outcome"][:60])


main()
