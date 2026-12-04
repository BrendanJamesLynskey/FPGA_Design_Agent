"""Brief 265: run work in two lanes at once and keep the record of when each lane ran (``build/checkpoints/lanes.jsonl``).

``run_concurrently`` starts each job in its own thread and waits for all of them; an exception in one job is held until every job has ended (a Claude Code
call that is running cannot be cancelled, so the other lane finishes its current call), then the caller re-raises the most important one with
:func:`first_error`. A job checks ``abort`` (an ``Event`` the runner sets when any job failed) between its own steps and stops starting new ones.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any, Callable

#: the order an error is raised in when several lanes failed: a run-level stop first, then a blocked arm, then the rest
PRIORITY = ("BudgetExceeded", "HarnessFault", "ArmBlocked", "ReplyTooLong")     # brief 280: a tool server that did not start is named before a general block


def run_concurrently(jobs: dict[str, Callable[[threading.Event], Any]], clock: Callable[[], float] = time.time) -> dict[str, dict]:
    """Run every job at once. Returns ``{name: {"start", "end", "wall_s", "result", "error"}}`` (times from ``clock``). One job runs in the calling thread."""
    abort = threading.Event()
    out: dict[str, dict] = {k: {"start": None, "end": None, "wall_s": 0.0, "result": None, "error": None} for k in jobs}

    def run(name: str) -> None:
        r = out[name]
        r["start"] = clock()
        try:
            r["result"] = jobs[name](abort)
        except BaseException as e:                              # noqa: BLE001 (held until every lane has ended, then re-raised by the caller)
            r["error"] = e
            abort.set()
        finally:
            r["end"] = clock()
            r["wall_s"] = round(r["end"] - r["start"], 1)

    names = list(jobs)
    threads = [threading.Thread(target=run, args=(n,), name=f"lane-{n}", daemon=False) for n in names[1:]]
    for t in threads:
        t.start()
    if names:
        run(names[0])
    for t in threads:
        t.join()
    return out


def first_error(results: dict[str, dict]) -> BaseException | None:
    errs = [r["error"] for r in results.values() if r["error"] is not None]
    if not errs:
        return None
    for name in PRIORITY:
        for e in errs:
            if type(e).__name__ == name and not (name == "BudgetExceeded" and not str(e).startswith("run ")):
                return e
    return errs[0]


def overlap_s(a: dict, b: dict) -> float:
    """Seconds both lanes were running at the same time (0 when they did not overlap)."""
    if None in (a["start"], a["end"], b["start"], b["end"]):
        return 0.0
    return round(max(0.0, min(a["end"], b["end"]) - max(a["start"], b["start"])), 1)


def record(design: Path, phase: str, results: dict[str, dict], extra: dict | None = None) -> dict:
    """One line per phase (a stage-2 visit, a gate overlap): each lane's start and end (epoch seconds), wall, the overlap, and whether it ended in an error."""
    names = list(results)
    row = {"phase": phase, "time": round(time.time(), 1),
           "lanes": {n: {"start": round(r["start"], 1) if r["start"] else None, "end": round(r["end"], 1) if r["end"] else None, "wall_s": r["wall_s"],
                         "error": type(r["error"]).__name__ if r["error"] is not None else None} for n, r in results.items()},
           "overlap_s": overlap_s(results[names[0]], results[names[1]]) if len(names) == 2 else 0.0,
           "sum_of_lanes_s": round(sum(r["wall_s"] for r in results.values()), 1),
           "wall_s": round(max((r["end"] or 0) for r in results.values()) - min((r["start"] or 1e18) for r in results.values()), 1) if results else 0.0, **(extra or {})}
    d = Path(design) / "build" / "checkpoints"
    d.mkdir(parents=True, exist_ok=True)
    with (d / "lanes.jsonl").open("a") as f:
        f.write(json.dumps(row) + "\n")
    return row


def read(design: Path) -> list[dict]:
    p = Path(design) / "build" / "checkpoints" / "lanes.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.is_file() else []
