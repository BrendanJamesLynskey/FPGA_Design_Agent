"""The pre-registered statistics of a scored set with repeats: k of n with a Wilson interval, an interval by task (repeats of one task are not
independent), and tasks passed at least 2 of 3. Usage: ``python -m tools.sealed_run.stats <records dir> [--repeats 3]``."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

Z = 1.959963984540054
#: two-sided 95 % points of Student's t by degrees of freedom
T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179,
       13: 2.160, 14: 2.145, 15: 2.131, 16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086, 21: 2.080, 22: 2.074, 23: 2.069}
MEASURES = ("both", "own_gates", "hidden_tests")


def wilson(k: int, n: int) -> tuple[float, float] | None:
    if n <= 0:
        return None
    p, d = k / n, 1 + Z * Z / n
    mid = (p + Z * Z / (2 * n)) / d
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return (max(0.0, mid - half), min(1.0, mid + half))


def by_task_interval(per_task: list[tuple[int, int]]) -> dict:
    """The task is the unit: mean of the tasks' pass fractions, +- t(tasks - 1) standard errors, cut to [0, 1]. When every task has the same
    fraction there is no spread to estimate from, and the interval is not given."""
    f = [k / n for k, n in per_task if n > 0]
    m = len(f)
    if m < 2:
        return {"tasks": m, "mean": f[0] if f else None, "interval": None, "why": "fewer than 2 tasks"}
    mean = sum(f) / m
    var = sum((x - mean) ** 2 for x in f) / (m - 1)
    if var < 1e-12:
        return {"tasks": m, "mean": mean, "interval": None, "why": "every task has the same pass fraction"}
    half = T95.get(m - 1, 2.069 if m - 1 > 23 else 12.706) * math.sqrt(var / m)
    return {"tasks": m, "mean": mean, "interval": (max(0.0, mean - half), min(1.0, mean + half)), "why": None}


def two_of_three(per_task: list[tuple[int, int]], repeats: int = 3) -> dict:
    """Tasks passed at least 2 of ``repeats``. A task with runs not made is "undetermined" when the missing runs could still decide it."""
    need = repeats // 2 + 1
    passed = sum(1 for k, _ in per_task if k >= need)
    open_ = sum(1 for k, n in per_task if k < need and k + (repeats - n) >= need)
    return {"need": need, "passed": passed, "undetermined": open_, "tasks": len(per_task)}


def summarise(records: list[dict], measure: str, repeats: int = 3, tasks: list[str] | None = None) -> dict:
    """``records``: one per run made, ``{"name", "repeat", measure: bool | None}``. None (not graded) and runs not made leave the denominator and
    are counted apart."""
    names = tasks or sorted({r["name"] for r in records})
    per, excluded = {}, 0
    for t in names:
        rs = [r for r in records if r["name"] == t]
        made = [r for r in rs if r.get(measure) is not None]
        excluded += len(rs) - len(made)
        per[t] = (sum(1 for r in made if r[measure] is True), len(made))
    k, n = sum(a for a, _ in per.values()), sum(b for _, b in per.values())
    return {"measure": measure, "k": k, "n": n, "planned": len(names) * repeats, "not_graded": excluded, "wilson95": wilson(k, n),
            "by_task": by_task_interval(list(per.values())), "majority": two_of_three(list(per.values()), repeats),
            "per_task": {t: {"k": a, "n": b} for t, (a, b) in per.items()}}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("records", type=Path)
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--tasks", type=int, help="the number of tasks planned (to fail when a task has no record)")
    a = ap.parse_args()
    recs = [json.loads(p.read_text()) for p in sorted(a.records.glob("*/run_record.json"))]
    names = sorted({r["name"] for r in recs})
    if a.tasks and len(names) != a.tasks:
        raise SystemExit(f"{len(names)} task(s) have records, {a.tasks} planned: the missing ones are not in the counts below; give them records")
    print(json.dumps([summarise(recs, m, a.repeats) for m in MEASURES], indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
