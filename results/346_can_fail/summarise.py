#!/usr/bin/env python3
"""Brief 346: the table and totals from the records in runs/ against expect.yaml. Writes summary.json. Usage: summarise.py (needs pyyaml)."""
import collections
import json
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
expect = yaml.safe_load((HERE / "expect.yaml").read_text())["runs"]
rows, total, unpredicted, why = {}, collections.Counter(), [], collections.Counter()
for run, exp in expect.items():
    r = json.loads((HERE / "runs" / f"{run}.json").read_text())
    c = r["counts"]
    checked = c["can_fail"] + c["cannot_fail"] + c["undecided"]
    rows[run] = {"checked": checked, **{k: c[k] for k in ("can_fail", "cannot_fail", "undecided")}, "mutants_made": r["mutants"]["made"],
                 "mutants_simulated": r["mutants"]["simulated"], "simulator_runs": r["mutants"]["simulator_runs"], "wall_seconds": r["wall_seconds"]}
    total.update({k: rows[run][k] for k in ("checked", "can_fail", "cannot_fail", "undecided")})
    for rid, v in r["requirements"].items():
        if v["verdict"] == "cannot_fail" and exp.get(rid, {}).get("verdict") != "cannot_fail":
            unpredicted.append(f"{run}/{rid}")
        if v["verdict"] == "undecided":
            why["budget" if v["reason"].startswith("budget") else "no mutant touches what is named" if v["reason"].startswith("no mutant") else
                "missed dropped action, equivalence undecided" if v["reason"].startswith("a dropped") else "no kill and none shown to differ"] += 1
plants = {}
for pid, rid in (("P03", "REQ-02"), ("P08", "REQ-56"), ("P11", "REQ-02")):
    r = json.loads((HERE / "runs" / f"plant_{pid}.json").read_text())
    plants[pid] = {"requirement": rid, "verdict": r["requirements"][rid]["verdict"], "reason": r["requirements"][rid]["reason"], "wall_seconds": r["wall_seconds"]}
out = {"runs": rows, "total": dict(total), "undecided_pct": round(100 * total["undecided"] / total["checked"], 1), "undecided_why": dict(why),
       "unpredicted_cannot_fail": unpredicted, "plants_full_run": plants}
(HERE / "summary.json").write_text(json.dumps(out, indent=1) + "\n")
print("| run | checked | can fail | cannot fail | undecided | mutants simulated of made | wall s |")
print("|---|---|---|---|---|---|---|")
for run, x in rows.items():
    print(f"| {run} | {x['checked']} | {x['can_fail']} | {x['cannot_fail']} | {x['undecided']} | {x['mutants_simulated']} of {x['mutants_made']} | {x['wall_seconds']} |")
print(json.dumps({k: v for k, v in out.items() if k != "runs"}, indent=1))
