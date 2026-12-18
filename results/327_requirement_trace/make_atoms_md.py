#!/usr/bin/env python3
"""Brief 327: per run, a readable table of every statement that is not carried at the end, with the stage statuses and the deciding line (run from the worktree root)."""
import json
from pathlib import Path

R = Path("results/327_requirement_trace")
for d in sorted(R.iterdir()):
    if not (d / "trace.json").exists():
        continue
    t = json.loads((d / "trace.json").read_text())
    rows = [f"# {d.name}: statements not carried at the last stage reached", "",
            "Customer: the model oracle (simulated). `n/a` = the statement came in the request, so it did not pass the interview or the summary. Evidence is the line the decision rests on (file:line); a statement judged lost shows the best partial line, if any.", "",
            "| Id | Source | Statement | Interview | Summary | Spec | Build | First change | Named items (spec / build) | Build evidence |", "|---|---|---|---|---|---|---|---|---|---|"]
    for a in t["atoms"]:
        if a["final"] == "carried":
            continue
        s = a["stages"]
        items = "; ".join(f"{i['text']} ({i['spec']} / {i['build']})" for i in a["items"] if i["build"] not in ("verbatim", "n/a") or i["spec"] not in ("verbatim", "n/a")) or "all kept"
        esc = lambda x: x.replace("|", "\\|")
        rows.append(f"| {a['id']} | {a['source']} | {esc(a['text'][:140])} | {s['interview']['status']} | {s['summary']['status']} | {s['spec']['status']} | {s['build']['status']} | {a['first_change'] or ''} | {esc(items)} | {esc(s['build']['evidence'][:120])} |")
    rows += ["", "## Not elicited (in the hidden spec, never given to the agent)", ""] + [f"- {n['text'][:200]}" for n in t["not_elicited"]]
    (d / "atoms.md").write_text("\n".join(rows) + "\n")
