"""What a set of runs can detect, worked out before any new run by resampling the kept rounds 1 and 2 (brief 394).

The two rounds give, for each design, two arms that nobody could tell apart. Their difference per design is the noise a paired comparison has to
beat. For a set of designs run ``k`` times per arm, a resample draws designs with replacement, scales each design's difference to ``k`` runs and
gives it a random sign (no true change); adding a shift and counting how often the two-sided 5 % test sees it gives the smallest change seen four
times in five. The second part asks the same of the per-case rule on stable cases, by simulating the runs.

No model, no tool. ``python -m flow.detectable [--json OUT]``
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROUND1, ROUND2 = ROOT / "results" / "333_rate_baseline", ROOT / "results" / "361_rate_round2"
POWER, ALPHA = 0.80, 0.05


def observations() -> dict[str, dict]:
    """Per design: ``set`` (pilot, bench) and, per round, the lists of ``own`` (0/1), ``share`` (hidden tests passed, bench only; a run with nothing to
    grade scores 0), ``both`` (0/1, bench only: own gates and every hidden test) and ``tokens`` of its runs, in run order. Round 1 is read as scored
    again by round 2's rules (``rescore.json``), for its gates as for its hidden tests: the basis of the published comparison."""
    graded = json.loads((ROUND2 / "graded.json").read_text())
    rescored = json.loads((ROUND2 / "rescore.json").read_text())["runs"]
    out: dict[str, dict] = {}
    for n, folder in ((1, ROUND1), (2, ROUND2)):
        for f in sorted((folder / "records").glob("*/run_record.json")):
            r = json.loads(f.read_text())
            d = out.setdefault(r["design"], {"set": r["kind"], "own": {1: [], 2: []}, "share": {1: [], 2: []}, "both": {1: [], 2: []},
                                              "tokens": {1: [], 2: []}})
            own = bool((rescored[f.parent.name] if n == 1 else r)["primary_success"])
            d["own"][n].append(int(own))
            d["tokens"][n].append(int(r.get("tokens") or 0))
            if r["kind"] == "bench":
                g = graded[f.parent.name][f"round{n}"]
                share = (g.get("hidden_passed") or 0) / g["hidden_tests"] if g.get("hidden_tests") else 0.0
                d["share"][n].append(share)
                d["both"][n].append(int(own and share == 1.0))
    return out


def _mean(x):
    return sum(x) / len(x)


def differences(obs: dict, measure: str, which: tuple[str, ...]) -> list[tuple[float, int]]:
    """(round 2 mean less round 1 mean, runs per arm) for each design of the sets that has the measure."""
    return [(_mean(d[measure][2]) - _mean(d[measure][1]), len(d[measure][1])) for _, d in sorted(obs.items())
            if d["set"] in which and d[measure][1] and d[measure][2]]


def smallest_change(diffs: list[tuple[float, int]], n: int, k: int, resamples: int = 20000, seed: int = 394) -> float:
    """The smallest shift of the mean paired difference that ``n`` designs at ``k`` runs per arm see with probability ``POWER``."""
    rng = random.Random(seed)
    noise = [d * (k0 / k) ** 0.5 for d, k0 in diffs]
    null = [sum(rng.choice((-1, 1)) * rng.choice(noise) for _ in range(n)) / n for _ in range(resamples)]
    critical = sorted(abs(x) for x in null)[int((1 - ALPHA) * resamples)]
    ordered = sorted(null)
    need = ordered[int((1 - POWER) * resamples)]          # POWER of the resamples lie above this
    return critical - need


def below_baseline(diffs: list[tuple[float, int]], n: int, resamples: int = 20000, seed: int = 394) -> float:
    """How often an unchanged agent, on ``n`` tasks run once, comes out strictly below its baseline."""
    rng = random.Random(seed)
    noise = [d * k0 ** 0.5 for d, k0 in diffs]
    return sum(sum(rng.choice((-1, 1)) * rng.choice(noise) for _ in range(n)) < -1e-9 for _ in range(resamples)) / resamples


def case_rule(before: list[int], after: list[int]) -> tuple[bool, bool]:
    """The per-case rule on stable cases, ``k`` = 3 runs given as counts passed: (no stable pass fell to 1 of 3 or less, a stable fail rose to 2 or more)."""
    no_worse = not any(b == 3 and a <= 1 for b, a in zip(before, after))
    one_fixed = any(b == 0 and a >= 2 for b, a in zip(before, after))
    return no_worse, one_fixed


def simulate_rule(rates: list[float], fixed: float, trials: int = 20000, seed: int = 394) -> dict:
    """Three runs per case per arm. ``fixed``: the share of each case's failures the change truly removes (0: the agent is unchanged)."""
    rng = random.Random(seed)
    draw = lambda p: sum(rng.random() < p for _ in range(3))        # noqa: E731
    worse = promoted = stable = 0
    for _ in range(trials):
        before = [draw(p) for p in rates]
        after = [draw(p + fixed * (1 - p)) for p in rates]
        no_worse, one_fixed = case_rule(before, after)
        worse += not no_worse
        promoted += no_worse and one_fixed
        stable += sum(b in (0, 3) for b in before)
    return {"called_a_regression": worse / trials, "promoted": promoted / trials, "stable_cases": stable / trials}


def rates(obs: dict, smoothed: bool) -> list[float]:
    """Each design's own-gate pass rate over its runs of both rounds; smoothed, half a pass and half a fail are added."""
    out = []
    for _, d in sorted(obs.items()):
        x = d["own"][1] + d["own"][2]
        out.append((sum(x) + 0.5) / (len(x) + 1) if smoothed else _mean(x))
    return out


def token_ratios(obs: dict) -> list[float]:
    return [_mean(d["tokens"][2]) / _mean(d["tokens"][1]) for _, d in sorted(obs.items()) if _mean(d["tokens"][1] or [0]) and d["tokens"][2]]


def report() -> dict:
    obs = observations()
    sets = {"22 designs": ("pilot", "bench"), "16 development tasks": ("bench",), "6 pilots": ("pilot",)}
    out: dict = {"smallest_change": [], "below_baseline": [], "rule": [], "tokens": {}, "headroom": {}}
    for measure, name in (("own", "passed its own gates (all or nothing)"), ("share", "share of hidden tests passed"),
                          ("both", "own gates and every hidden test")):
        for label, which in sets.items():
            diffs = differences(obs, measure, which)
            if not diffs or (measure != "own" and label != "16 development tasks"):
                continue                                    # no pilot has a hidden-test result in rounds 1 and 2
            for n in ([len(diffs)] if label != "16 development tasks" else [16, 28]):
                for k in (1, 3):
                    out["smallest_change"].append({"measure": name, "set": label if n == len(diffs) else "28 tasks like the 16", "designs": n, "runs_per_arm": k,
                                                   "points": round(100 * smallest_change(diffs, n, k), 1)})
    for measure, name in (("share", "share of hidden tests passed"), ("both", "own gates and every hidden test")):
        for n in (8, 12):
            out["below_baseline"].append({"measure": name, "tasks": n,
                                          "percent": round(100 * below_baseline(differences(obs, measure, ("bench",)), n))})
    for measure in ("own", "share", "both"):
        d = [x for _, x in sorted(obs.items()) if x[measure][1]]
        level = _mean([_mean(x[measure][1] + x[measure][2]) for x in d])
        out["headroom"][measure] = {"designs": len(d), "mean_now": round(100 * level, 1), "most_it_can_rise": round(100 * (1 - level), 1),
                                    "designs_already_at_full": sum(_mean(x[measure][1] + x[measure][2]) == 1 for x in d)}
    for smoothed, label in ((False, "rates as observed"), (True, "rates pulled towards one half")):
        for fixed in (0.0, 0.25, 0.5, 1.0):
            out["rule"].append({"rates": label, "failures_removed": fixed, **{k: round(v, 3) for k, v in simulate_rule(rates(obs, smoothed), fixed).items()}})
    r = sorted(token_ratios(obs))
    out["tokens"] = {"designs": len(r), "median_ratio": round(r[len(r) // 2], 2), "largest_ratio": round(r[-1], 2),
                     "above_1_5": sum(x > 1.5 for x in r)}
    return out


def tables(rep: dict) -> str:
    lines = ["| Measure | Set | Designs | Runs per arm | Smallest change seen 4 times in 5 (points) |", "|---|---|---|---|---|"]
    lines += [f"| {r['measure']} | {r['set']} | {r['designs']} | {r['runs_per_arm']} | {r['points']} |" for r in rep["smallest_change"]]
    lines += ["", "| Unchanged agent, tasks run once | Tasks | Comes out strictly below its baseline |", "|---|---|---|"]
    lines += [f"| {r['measure']} | {r['tasks']} | {r['percent']} % |" for r in rep["below_baseline"]]
    lines += ["", "| Measure | Designs | Mean over rounds 1 and 2 | Most it can rise (points) | Designs already at full |", "|---|---|---|---|---|"]
    lines += [f"| {m} | {h['designs']} | {h['mean_now']} % | {h['most_it_can_rise']} | {h['designs_already_at_full']} |" for m, h in rep["headroom"].items()]
    lines += ["", "| Per-case rule, 3 runs per arm, 22 designs | Failures truly removed | Stable cases (of 22) | Called a regression | Promoted |", "|---|---|---|---|---|"]
    lines += [f"| {r['rates']} | {int(100 * r['failures_removed'])} % | {r['stable_cases']:.1f} | {100 * r['called_a_regression']:.0f} % | {100 * r['promoted']:.0f} % |"
              for r in rep["rule"]]
    t = rep["tokens"]
    lines += ["", f"Tokens per design, round 2 over round 1: median {t['median_ratio']}, largest {t['largest_ratio']}, above 1.5 in {t['above_1_5']} of {t['designs']}."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m flow.detectable", description="What a set of runs can detect (brief 394).")
    ap.add_argument("--json", help="also write the figures here")
    a = ap.parse_args(argv)
    rep = report()
    if a.json:
        Path(a.json).write_text(json.dumps(rep, indent=1) + "\n")
    print(tables(rep))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
