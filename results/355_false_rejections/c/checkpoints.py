"""Brief 355 C: what the paused record of each kept run would say, from the run's own saved state. usage: checkpoints.py <runs folder> <out.json>
The checkpoint file is copied to a temporary folder and only the copy is opened, so the runs folder is only read. Nothing is rescored or written back."""
import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from langgraph.checkpoint.sqlite import SqliteSaver           # noqa: E402

from agent.graph import run as gr                              # noqa: E402
from agent.graph.stages import MACHINE                         # noqa: E402

S9 = MACHINE[9].name
rows = []
for f in sorted(Path(sys.argv[1]).glob("*/summary.json")):
    s, d = json.loads(f.read_text()), f.parent
    if not (d / "checkpoints.sqlite").is_file():
        continue
    with tempfile.TemporaryDirectory() as t:
        for x in d.glob("checkpoints.sqlite*"):
            shutil.copyfile(x, Path(t) / x.name)
        con = sqlite3.connect(Path(t) / "checkpoints.sqlite")
        saved = list(SqliteSaver(con).list(None, limit=1))
        con.close()
    if not saved:
        continue
    v = saved[0].checkpoint["channel_values"]
    pend = (s.get("paused") or {}).get("kind") == "hardware approval"
    visit = gr.pending_visit(v, {"hardware": pend})
    now = gr.gates_last({**v, "pending_visit": visit} if visit else v)
    was = s.get("gates_last") or {}
    rows.append({"run": d.name, "design": s.get("design"), "paused_for_the_board": pend, "stage_9_recorded": was.get(S9, "absent"), "stage_9_now": now.get(S9, "absent"),
                 "other_stages_changed": sorted(k for k in {*was, *now} - {S9} if was.get(k) != now.get(k))})
ch = [r for r in rows if r["stage_9_recorded"] != r["stage_9_now"]]
out = {"runs": len(rows), "paused_for_the_board": sum(r["paused_for_the_board"] for r in rows), "false_to_true": sum(r["stage_9_recorded"] is False for r in ch),
       "absent_to_true": sum(r["stage_9_recorded"] == "absent" for r in ch), "changed_when_not_paused": sum(not r["paused_for_the_board"] for r in ch),
       "other_stages_changed": sum(bool(r["other_stages_changed"]) for r in rows), "rows": rows}
Path(sys.argv[2]).write_text(json.dumps(out, indent=1) + "\n")
print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))
for r in rows:
    print(r["run"], r["design"], r["paused_for_the_board"], r["stage_9_recorded"], "->", r["stage_9_now"], r["other_stages_changed"])
