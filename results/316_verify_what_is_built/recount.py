"""Brief 316: recount review 315 F1 (rtl/* written after the last stage 2 visit, by role_usage.jsonl files_changed and files_written) and the writes of a
waivers file, over the saved 307 and 310 records. Usage: python3 recount.py [repo root]. Output: recount.txt."""
import json,sys,glob,os
from pathlib import Path
root=Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
for base in ("307_failed_pilots_cc","310_failed_pilots_rerun"):
  for ru in sorted(glob.glob(f"{root}/results/{base}/*/run*/role_usage.jsonl")):
    p=Path(ru); rd=p.parent
    s=json.loads((rd/"summary.json").read_text()) if (rd/"summary.json").is_file() else {}
    gl=s.get("gates_last") or {}
    rows=[json.loads(l) for l in p.read_text().splitlines() if l.strip()]
    paused = bool(s.get("paused")) or "paused" in str(s.get("stop"))
    last2=None
    for i,r in enumerate(rows):
        if r.get("stage")=="rtl-design-creation": last2=i
    after=[]
    if last2 is not None:
        for r in rows[last2+1:]:
            ch=[f for f in (r.get("files_changed") or []) if f.startswith("rtl/")]
            wr=[f for f in (r.get("files_written") or []) if f.startswith("rtl/")]
            if ch or wr: after.append((r["stage"],r.get("role"),ch,wr))
    wv=[(r["stage"],r.get("role")) for r in rows if any("waivers" in f for f in (r.get("files_written") or [])+(r.get("files_changed") or []))]
    print(f"{base[:3]} {rd.parent.name}/{rd.name} paused={paused} stop={str(s.get('stop'))[:40]!r} rtl_after_stage2={'YES' if after else 'no'} {after[:4]} waivers={wv}")
