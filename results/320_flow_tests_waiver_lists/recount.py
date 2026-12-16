"""Brief 320 item 4: in the saved 307 and 310 runs, how often was rtl/* written at a stage after the synthesis gate (implementation and later), where the
synthesis-report gates (logic_levels, control_sets, synth_log) did not run before this brief? Usage: python3 recount.py [repo root]. Output: recount.txt."""
import glob, json, sys
from pathlib import Path
root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
LATE = {"implementation", "timing-closure", "power-closure", "drc-closure", "configuration-and-debug"}
tot = late = paused = paused_late = 0
for base in ("307_failed_pilots_cc", "310_failed_pilots_rerun"):
    for ru in sorted(glob.glob(f"{root}/results/{base}/*/run*/role_usage.jsonl")):
        p = Path(ru); rd = p.parent
        s = json.loads((rd / "summary.json").read_text()) if (rd / "summary.json").is_file() else {}
        pz = bool(s.get("paused")) or "paused" in str(s.get("stop"))
        rows = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
        hits = [(r["stage"], r.get("role"), sorted({f for f in (r.get("files_written") or []) + (r.get("files_changed") or []) if f.startswith("rtl/")}))
                for r in rows if r["stage"] in LATE and any(f.startswith("rtl/") for f in (r.get("files_written") or []) + (r.get("files_changed") or []))]
        tot += 1; late += bool(hits); paused += pz; paused_late += pz and bool(hits)
        print(f"{base[:3]} {rd.parent.name}/{rd.name} paused={pz} rtl_written_after_synthesis_stage={'YES' if hits else 'no'} {[(h[0], h[2]) for h in hits[:3]]}")
print(f"runs {tot}: {late} wrote rtl/* at a stage after synthesis; paused runs {paused}: {paused_late}")
