#!/usr/bin/env python3
"""Brief 361: the pre-registered paired comparison of round 2 with round 1 (re-scored), and what it could show.

    python3 results/361_rate_round2/compare.py --plan          # from rescore.json: improvements needed and power; written before the first run
    python3 results/361_rate_round2/compare.py                 # after the runs: records/ against rescore.json

Pairs are by task and repeat index. A pair with no value on either side (not run, or not graded) is left out of that measure and listed. The test is the
exact McNemar test, two-sided, 5 %: a change is confirmed only when p < 0.05; otherwise it is "not separable". No model is used.
"""
from __future__ import annotations
import json, sys
from math import comb, sqrt
from pathlib import Path

HERE = Path(__file__).resolve().parent
ALPHA = 0.05
#: measure name -> (the record field, the runs it is over)
MEASURES = {"primary: own gates, all runs": ("primary_success", None), "key secondary: both, development tasks": ("bench_success", "bench")}


def mcnemar_p(improved: int, regressed: int) -> float:
    n = improved + regressed
    return 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, i) for i in range(min(improved, regressed) + 1)) / 2 ** n)


def verdict(improved: int, regressed: int) -> str:
    if mcnemar_p(improved, regressed) >= ALPHA:
        return "not separable"
    return "gain" if improved > regressed else "loss"


def needed(regressed: int, can_improve: int) -> int | None:
    """The fewest improvements that confirm a gain beside this many regressions; None when the failures to fix are too few."""
    return next((b for b in range(can_improve + 1) if verdict(b, regressed) == "gain"), None)


def power(passed: int, failed: int, lose: float, fix: float) -> float:
    """The chance of a confirmed gain when each earlier pass is lost with chance ``lose`` and each earlier failure fixed with chance ``fix``, independently."""
    pmf = lambda k, n, p: comb(n, k) * p ** k * (1 - p) ** (n - k)
    return sum(pmf(c, passed, lose) * pmf(b, failed, fix) for c in range(passed + 1) for b in range(failed + 1) if verdict(b, c) == "gain")


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    if not n:
        return (0.0, 1.0)
    p, d = k / n, 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, mid - half), min(1.0, mid + half))


def paired(before: dict, after: dict, field: str, kind: str | None) -> dict:
    keys = sorted(k for k, r in before.items() if kind is None or r["kind"] == kind)
    out = {"pairs": 0, "before": 0, "after": 0, "improved": [], "regressed": [], "excluded": []}
    for k in keys:
        a, b = before[k].get(field), (after.get(k) or {}).get(field)
        if a is None or b is None:
            out["excluded"].append(k)
            continue
        out["pairs"] += 1; out["before"] += a; out["after"] += b
        if b and not a:
            out["improved"].append(k)
        if a and not b:
            out["regressed"].append(k)
    i, r = len(out["improved"]), len(out["regressed"])
    out.update(p_exact=round(mcnemar_p(i, r), 4), verdict=verdict(i, r), wilson95_before=[round(x, 3) for x in wilson(out["before"], out["pairs"])],
               wilson95_after=[round(x, 3) for x in wilson(out["after"], out["pairs"])])
    return out


def main() -> None:
    before = json.loads((HERE / "rescore.json").read_text())["runs"]
    if "--plan" in sys.argv:
        for label, (field, kind) in MEASURES.items():
            vals = [r[field] for r in before.values() if kind is None or r["kind"] == kind]
            p, f = sum(v is True for v in vals), sum(v is False for v in vals)
            print(f"{label}: round 1 {p} of {len(vals)} pass, {f} can improve")
            for c in range(0, 4):
                print(f"  regressions {c}: improvements needed {needed(c, f) or 'cannot be confirmed'}")
            for lose in (0.0, 0.1, 0.2):
                print(f"  power if {lose:.0%} of passes are lost, fixing 50/70/90 % of failures: " + " / ".join(f"{power(p, f, lose, q):.2f}" for q in (0.5, 0.7, 0.9)))
        return
    after = {p.parent.name: json.loads(p.read_text()) for p in (HERE / "records").glob("*/run_record.json")}
    out = {label: paired(before, after, field, kind) for label, (field, kind) in MEASURES.items()}
    (HERE / "comparison.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
