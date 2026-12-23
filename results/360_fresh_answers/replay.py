"""Brief 360: which stage-0 visits of kept runs would not have been charged, and how many charged visits would have been left. Read only: no model, no tool run.

For each visit it takes the failures and evidence the run's checkpoints saved for that gate evaluation (``flow.gate_replay.recorded_events``), the customer ledger's ids from
the run's own per-visit snapshots (before the visit: the previous visit's, or the request's statements for the first), and asks ``agent.graph.stages.not_charged_ids``, the
function the gate uses. It shows visits left, not that a run would then have passed.

    python results/360_fresh_answers/replay.py --records <dir of 333 records> --runs <glob of runs folders> --scratch <dir> [--out replay.json]
"""
from __future__ import annotations

import argparse
import glob
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from agent.graph import stages  # noqa: E402
from flow.gate_replay import recorded_events  # noqa: E402

LINK = re.compile(r"^customer (?:requirement|convention) (CUST-\d+)\b")
UNKNOWN_FROM = re.compile(r"^spec requirement \S+ names CUST-\d+ in 'from'")
COMPOUND = re.compile(r"^requirement \S+ is compound")


def copy_run(run: Path, scratch: Path) -> Path:
    """The checkpoints (with their write-ahead log) in ``scratch``, so the run folder is never opened for writing."""
    out = scratch / run.name
    out.mkdir(parents=True, exist_ok=True)
    for name in ("checkpoints.sqlite", "checkpoints.sqlite-wal"):
        if (run / name).is_file():
            shutil.copy(run / name, out / name)
    return out


def ledgers(run: Path) -> list[dict | None]:
    """The ledger at each stage-0 review snapshot, in order."""
    out = []
    for s in json.loads((run / "snapshots.json").read_text()):
        if s.get("stage") != "clarify":
            continue
        r = subprocess.run(["git", "--git-dir", str(run / "snap.git"), "show", f"{s['commit']}:build/trace/customer_ledger.json"], capture_output=True, text=True)
        out.append(json.loads(r.stdout) if r.returncode == 0 else None)
    return out


def refused_entry(run: Path) -> bool:
    """The run stopped on stage 0's visit limit: the last row is the refused entry, which ran no gate (its checkpoints carry the visit before's result)."""
    try:
        d = json.loads((run / "summary.json").read_text()).get("stop_detail") or {}
    except (OSError, ValueError):
        return False
    return d.get("kind") == "visit_limit" and d.get("stage") == 0


def category(line: str) -> str:
    if LINK.match(line):
        return "link"
    if COMPOUND.match(line):
        return "compound requirement"
    if UNKNOWN_FROM.match(line):
        return "unknown from id"
    if "register" in line.lower():
        return "register map"
    if line.startswith("constants "):
        return "constants"
    return "other"


def replay_run(run: Path, scratch: Path) -> dict:
    events = [e for e in recorded_events(copy_run(run, scratch)) if e["stage"] == 0]
    leds = ledgers(run)
    refused = refused_entry(run)
    complete = len(leds) == len(events) and all(leds)
    if refused:
        events, leds = events[:-1], leds[: len(events) - 1]
    records: list[dict] = []
    rows = []
    for k, e in enumerate(events):
        ev = e["evidence"]
        lines = [str(x) for x in ev.get("spec_errors") or []]
        problems = [x for x in lines if LINK.match(x) or UNKNOWN_FROM.match(x)]
        errors = [x for x in lines if x not in problems]
        gaps = [{"id": LINK.match(x).group(1), "line": x} for x in problems if LINK.match(x)]
        fresh: set = set()
        if complete:
            now = {str(x["id"]) for x in leds[k]["entries"]}
            before = {str(x["id"]) for x in leds[k - 1]["entries"]} if k else {str(x["id"]) for x in leds[0]["entries"] if x["source"] == "request"}
            fresh = now - before
        ids = stages.not_charged_ids(e["fail_gates"], bool(ev.get("signed_off")), errors, problems, gaps, fresh) if len(records) < stages.UNCHARGED_STAGE0_CAP else []
        if ids:
            records.append({"stage": 0, "visit": e["visit"], "ids": ids})
        kinds = sorted({category(x) for x in errors} | ({"open question or unsigned"} if e["fails"] and not ev.get("signed_off") else set()))
        rows.append({"visit": e["visit"], "passed": not e["fails"], "links_owed": len(gaps), "of_them_new": len([g for g in gaps if g["id"] in fresh]),
                     "other_failures": kinds, "not_charged": bool(ids)})
    made, free = len(rows), len(records)
    return {"complete": complete, "ran_out": refused, "visits": rows, "made": made, "not_charged": free, "charged": made - free}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--records", required=True)
    ap.add_argument("--runs", required=True, help="glob of the folders that hold the run folders")
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--out", default=str(Path(__file__).with_name("replay.json")))
    a = ap.parse_args(argv)
    out = {}
    for d in sorted(Path(a.records).iterdir()):
        rec = json.loads((d / "run_record.json").read_text())
        run = next(Path(p) / rec["run_id"] for p in sorted(glob.glob(a.runs)) if (Path(p) / rec["run_id"]).is_dir())
        r = replay_run(run, Path(a.scratch))
        record_visits = sum(1 for x in rec["stage_visit_results"] if x["n"] == 0)
        out[d.name] = {**r, "run_id": rec["run_id"], "rows_in_record": record_visits, "left_of_4_before": 4 - r["made"], "left_of_4_after": 4 - r["charged"]}
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")
    s = out.values()
    print(json.dumps({"runs": len(out), "complete": sum(r["complete"] for r in s), "visits_made": sum(r["made"] for r in s), "not_charged": sum(r["not_charged"] for r in s),
                      "visit_1_not_charged": sum(bool(r["visits"]) and r["visits"][0]["not_charged"] for r in s),
                      "runs_with_a_later_one": sum(any(v["not_charged"] for v in r["visits"][1:]) for r in s), "runs_with_two": sum(r["not_charged"] == 2 for r in s), "ran_out": sum(r["ran_out"] for r in s),
                      "visits_per_run": {str(k): sum(r["made"] == k for r in s) for k in sorted({r["made"] for r in s})}}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
