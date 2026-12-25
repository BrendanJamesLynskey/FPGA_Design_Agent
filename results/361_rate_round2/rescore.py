#!/usr/bin/env python3
"""Brief 361: score round 1's kept runs again with the repaired recorder. Usage (from the worktree root): rescore.py <round 1 runs folder> <scratch folder> [<lanes>]
       rescore.py --collate <scratch folder>      # compare records already made there

Round 1's records (results/333_rate_baseline/records) and its runs folder are only read. The full new records go to the scratch folder; what is committed is
results/361_rate_round2/rescore.json: for each of the 34 runs, every compared field that differs, and the counts as published and as scored again.
"""
from __future__ import annotations
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path("results/361_rate_round2")
OLD = Path("results/333_rate_baseline/records")
FIRST_PIN = "ad5cce61e07a6713299175afc17395889b601f41"      # p1 r1's record says UNSET; 333's PREREG names this commit for it
FIELDS = ("primary_success", "bench_success", "grader_pass", "all_stage_gates_pass", "reached_stage9_pause", "timing_met", "bitstream_built", "gates_last", "failed_gates_last",
          "final_gates_json", "customer_gate", "customer_statements_327", "stop", "stages_visited", "wns_ns", "whs_ns")


def brief_grader(g: dict | None) -> dict | None:
    if g is None:
        return None
    return {"pass": g.get("pass"), "tests": g.get("tests"), "tests_passed": g.get("tests_passed"), "failed": g.get("failed")}


def differences(old: dict, new: dict) -> dict:
    out = {x: {"published": old.get(x), "rescored": new.get(x)} for x in FIELDS if old.get(x) != new.get(x)}
    a, b = brief_grader(old.get("grader")), brief_grader(new.get("grader"))
    if a is not None and b is not None and any(a[x] != b[x] for x in a if a[x] is not None):
        out["grader"] = {"published": a, "rescored": {**b, **{x: (new["grader"]).get(x) for x in ("grade", "built", "replaced_modules", "design_fault", "reason") if x in new["grader"]}}}
    return out


def counts(recs: list[dict]) -> dict:
    pil = [r for r in recs if r["kind"] == "pilot"]; ben = [r for r in recs if r["kind"] == "bench"]
    return {"own_gates": sum(r["primary_success"] for r in recs), "of": len(recs), "pilots_own_gates": sum(r["primary_success"] for r in pil), "pilots": len(pil),
            "dev_own_gates": sum(r["primary_success"] for r in ben), "dev_hidden_grader": sum(r.get("grader_pass") is True for r in ben),
            "dev_both": sum(r.get("bench_success") is True for r in ben), "dev": len(ben), "dev_not_graded": sorted(r["design"] for r in ben if r.get("grader", {}).get("grade") == "not graded")}


def main() -> None:
    collate = sys.argv[1] == "--collate"
    runs, scratch = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    lanes = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    olds = {p.parent.name: json.loads(p.read_text()) for p in sorted(OLD.glob("*/run_record.json"))}
    scratch.mkdir(parents=True, exist_ok=True)

    def one(item: tuple[str, dict]) -> None:
        name, old = item
        commit = old["agent_commit"] if old["agent_commit"] != "UNSET" else FIRST_PIN
        env = {**os.environ, "R361_COMMIT": commit, "R361_OUT": str(scratch), "R361_LOGS": str(runs / "_logs"), "R361_SCORE_LOCK": str(scratch / f"{name}.lock")}
        r = subprocess.run([sys.executable, str(HERE / "record_run.py"), old["kind"], old["design"], str(old["run"]), str(runs / old["run_id"])], env=env, capture_output=True, text=True)
        (scratch / f"{name}.out").write_text(r.stdout + r.stderr)
        print(name, "rc", r.returncode, flush=True)
        if r.returncode:
            raise SystemExit(f"{name}: recorder failed")

    with ThreadPoolExecutor(lanes) as ex:
        list(ex.map(one, [] if collate else olds.items()))
    news = {n: json.loads((scratch / "records" / n / "run_record.json").read_text()) for n in olds}
    rows = {n: d for n in olds if (d := differences(olds[n], news[n]))}
    out = {"published": counts(list(olds.values())), "rescored": counts(list(news.values())), "rows_that_differ": rows,
           "gates_last_source": {n: news[n]["gates_last_source"] for n in news},
           "runs": {n: {"kind": news[n]["kind"], "design": news[n]["design"], "run": news[n]["run"], "primary_success": news[n]["primary_success"],
                        "bench_success": news[n].get("bench_success")} for n in news}}
    (HERE / "rescore.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({x: out[x] for x in ("published", "rescored")}, indent=1))
    print(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
