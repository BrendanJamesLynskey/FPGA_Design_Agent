#!/usr/bin/env python3
"""Brief 396: would kept runs still have stopped on the stage-0 visit limit, under ``stage0_wait``? Offline, from each run's checkpoints.

``python -m tools.stage0_replay <dir of run folders> <scratch dir>``. The checkpoint database is copied before it is opened. This does not
say that a run would then have passed: the visits after the recorded stop never happened."""

from __future__ import annotations

import json
import re
import shutil
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

from langgraph.checkpoint.sqlite import SqliteSaver

from agent.graph import stage0_wait
from flow import customer_ledger

_LIMIT = re.compile(r"stage 0 visited more than (\d+) times")


def states(run: Path, scratch: Path) -> list[dict]:
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir(parents=True)
    for p in run.glob("checkpoints.sqlite*"):
        shutil.copy(p, scratch / p.name)
    con = sqlite3.connect(scratch / "checkpoints.sqlite", check_same_thread=False)
    try:
        tid = con.execute("select distinct thread_id from checkpoints").fetchone()[0]
        return [c.checkpoint["channel_values"] for c in SqliteSaver(con).list({"configurable": {"thread_id": tid}})][::-1]
    finally:
        con.close()


def replay(run: Path, scratch: Path) -> dict:
    seq = states(run, scratch)
    final = seq[-1]
    m = _LIMIT.search(str(final.get("stop") or ""))
    if not m:
        return {"run": run.name, "stopped_on_limit": False, "waiting": str(final.get("stop") or "").startswith("requirements:")}
    request = next(run.glob("*/spec.md")).read_text()
    # the questions asked so far, after each gated clarify visit
    after: list[list[dict]] = []
    fails: list[list[str]] = []
    done = 0
    for v in seq:
        hist = [h for h in v.get("history") or [] if h.get("n") == 0 and h.get("gated", True)]
        if len(hist) > done:
            done = len(hist)
            after.append(list((v.get("interview") or {}).get("questions") or []))
            fails.append(list(hist[-1].get("fails") or []))
    total, free_row, free = 0, 0, []
    for k, lines in enumerate(fails):
        seen = {e["id"] for e in customer_ledger.build_ledger(request, after[k - 1] if k else [])["entries"]}
        total, free_row, why = stage0_wait.charge(SimpleNamespace(checks_off=()), total, free_row, fails=lines, seen=seen, stopped=False)
        if why:
            free.append(k + 1)
    limit = int(m[1])
    charged = stage0_wait.charged(0, len(fails), total)
    return {"run": run.name, "stopped_on_limit": True, "limit": limit, "gated": len(fails), "charged": charged, "free": free,
            "still_stops": charged >= limit, "last_fails": [x[:110] for x in (fails[-1] if fails else [])][:3]}


def main(runs: str, scratch: str) -> None:
    from agent.access import require_or_exit
    require_or_exit('tools/stage0_replay.py')
    rows = [replay(d, Path(scratch) / "cp") for d in sorted(Path(runs).iterdir()) if (d / "checkpoints.sqlite").is_file()]
    hit = [r for r in rows if r["stopped_on_limit"]]
    for r in hit:
        print(f"{r['run']} gated={r['gated']} limit={r['limit']} charged={r['charged']} free={r['free']} still_stops={r['still_stops']}"
              + (f" {r['last_fails']}" if r["still_stops"] else ""))
    print(f"runs {len(rows)}; stopped on the limit {len(hit)}; would still stop there {sum(r['still_stops'] for r in hit)}; "
          f"stopped waiting for an answer {sum(bool(r.get('waiting')) for r in rows)}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
