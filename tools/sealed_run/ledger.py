"""The ledger of rounds on graded task sets (brief 408): a private file, one JSON object a line, that the sealed runner reads before a run.

A held-out set or a pool stands for two revision rounds: after that it is spent. The runner refuses a further one. The file is kept by hand
and by the runner, outside every repository; its path is given with ``--ledger`` or ``FDA_ROUND_LEDGER``. No rule means no: a missing or
unreadable file, a set it does not declare, or a count it does not settle stops the run. The line kinds are in this folder's README.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import time
from pathlib import Path

ENV = "FDA_ROUND_LEDGER"
MAX_ROUNDS = 2
LIMITED = ("held-out", "pool")
KINDS = (*LIMITED, "development")


class Refused(SystemExit):
    pass


def _text(x) -> bool:
    return isinstance(x, str) and bool(x.strip())


def parse(raw: str) -> tuple[dict[str, str], list[dict]]:
    """``({set: kind}, the other lines)``. Anything not understood refuses the whole file: a line skipped could be a round."""
    kinds: dict[str, str] = {}
    rows: list[dict] = []
    for n, line in enumerate(raw.split("\n"), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            raise Refused(f"the round ledger is unreadable: line {n} is not JSON") from None
        ok = isinstance(row, dict) and _text(row.get("set"))
        if ok and "kind" in row:
            ok = row["kind"] in KINDS and "round" not in row and kinds.setdefault(row["set"], row["kind"]) == row["kind"]
        elif ok:
            if "round" in row:
                ok = _text(row["round"]) and "rounds" not in row and isinstance(row.get("tasks_seen", 0), (int, str))
            elif "rounds" in row:
                ok = row["rounds"] == "unknown"
            else:
                ok = _text(row.get("note"))
            rows.append(row)
        if not ok:
            raise Refused(f"the round ledger is unreadable: line {n} is not a line it knows")
    for row in rows:
        if row["set"] not in kinds:
            raise Refused("the round ledger is unreadable: a line names a set that no line declares")
    return kinds, rows


def judge(raw: str, set_id: str, version: str, round_id: str, commit: str) -> str:
    """One line saying what the set has had and what this run is, or :class:`Refused`."""
    kinds, rows = parse(raw)
    kind = kinds.get(set_id)
    if kind is None:
        raise Refused(f"the round ledger does not declare the set {set_id!r}: no run")
    mine = [r for r in rows if r["set"] == set_id]
    rounds: dict[str, list[dict]] = {}
    for r in mine:
        if "round" in r:
            rounds.setdefault(r["round"], []).append(r)
    had = f"set {set_id} ({kind}) has had {len(rounds)} round(s)"
    again = rounds.get(round_id)
    if kind in LIMITED:
        if any("rounds" in r for r in mine):
            raise Refused(f"the round ledger does not settle how many rounds set {set_id} has had (recorded: {len(rounds)}, and unknown): no run")
        if again is None and len(rounds) >= MAX_ROUNDS:
            raise Refused(f"{had}: the limit is {MAX_ROUNDS}, the set is spent. No run")
        # a round is one version of the agent on one version of the set: its name cannot be used again for another
        if again and any(r.get("version") != version or r.get("commit") != commit for r in again):
            raise Refused(f"{had}; round {round_id!r} is recorded with another set version or agent commit: that would be a new round")
    seen = {r["task"] for r in again or [] if "task" in r}
    return f"{had}; {round_id!r} is " + (f"one of them, {len(seen)} task(s) recorded" if again else "a new one")


def read(path: Path | None) -> str:
    if path is None:
        raise Refused(f"no round ledger: give --ledger or set {ENV}")
    try:
        if not path.is_file():
            raise OSError
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise Refused("the round ledger is missing or unreadable: no run") from None


def check(path: Path | None, set_id: str, version: str, round_id: str, commit: str) -> str:
    """Reads only."""
    return judge(read(path), set_id, version, round_id, commit)


def record(path: Path | None, set_id: str, version: str, round_id: str, commit: str, task: str, by: str) -> None:
    """One line for one sealed run, written before the agent starts, so an interrupted or crashed run is counted. Judged again under a
    lock, so two runs started together cannot both be the last round. The file must exist: it is never made here."""
    read(path)
    try:
        with open(path, "r+", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            raw = f.read()
            judge(raw, set_id, version, round_id, commit)
            row = {"set": set_id, "version": version, "round": round_id, "date": time.strftime("%F %T"), "commit": commit,
                   "task": hashlib.sha256(task.encode()).hexdigest()[:12], "by": by}       # which task, without its name
            f.write(("" if not raw or raw.endswith("\n") else "\n") + json.dumps(row) + "\n")
            f.flush()
            os.fsync(f.fileno())
    except OSError:
        raise Refused("the round ledger cannot be written: no run") from None
