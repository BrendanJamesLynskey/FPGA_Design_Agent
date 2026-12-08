"""Power note for brief 301, from brief 299's records only (no board, no build).

    python3 results/301_fixed_clock_failure_count/power.py

Question: with at most 10 placements per variant (299's 6 plus up to 4 more; 20 builds in all), what true difference between `reg_in` and `base`
(in the clock where a build first fails) would a two-sided rank-sum permutation test at alpha 0.05 see, for three ways of measuring a placement?

  sweep       the first-failure sweep of 296 to 299: the threshold read on a grid 1.5 % wide;
  continuous  the best a fixed-clock count could do: the threshold read exactly (an unlimited number of finely spaced test clocks);
  points      three fixed test clocks, 330, 340 and 350 MHz, scored as the number of clocks at which the build fails (0 to 3).

Rule written before the run (PREREG.md): the design "can detect" a 2 to 4 % effect if its power at a true 4 % difference is at least 0.80 for the
measure and the largest allowed n (10 per variant), under both noise models below. Otherwise the board step is not run.

Noise: the spread of a build's threshold between placements, taken from 299's twelve builds (records/summary.json): the standard deviation of
log(first failure) within a variant (pooled), and a bootstrap that resamples the twelve values after subtracting each variant's median and adds
+-0.75 % of jitter. Within one build the three loads agree (299: 30 of 36 loads fail all 5 runs at the first failing step), so load noise is not added.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
S299 = HERE.parents[1] / "results/299_regpair_more_placements/records/summary.json"
GRID_STEP = 0.015                         # a step of the sweep grid, 1.5 % (log units, close enough)
POINTS = (330.0, 340.0, 350.0)
EFFECTS = (0.0, 0.02, 0.03, 0.04, 0.06, 0.08)
NS = (6, 8, 10)
REPS = 600
PERMS = 400
ALPHA = 0.05
RULE_EFFECT, RULE_N, RULE_POWER = 0.04, 10, 0.80


def load_299() -> dict[str, list[float]]:
    d = json.loads(S299.read_text())["builds"]
    out: dict[str, list[float]] = {"base": [], "reg_in": []}
    for b in d.values():
        out["base" if b["row"] == "igmp_base" else "reg_in"].append(float(b["f_first_median_mhz"]))
    return out


def rank_stat(x: np.ndarray, y: np.ndarray) -> float:
    """Rank sum of y among x+y with midranks."""
    z = np.concatenate([x, y])
    order = np.argsort(z, kind="stable")
    ranks = np.empty(len(z))
    ranks[order] = np.arange(1, len(z) + 1)
    for v in np.unique(z):                                        # midranks for ties
        m = z == v
        if m.sum() > 1:
            ranks[m] = ranks[m].mean()
    return ranks[len(x):].sum()


def perm_p(x: np.ndarray, y: np.ndarray, rng: np.random.Generator) -> float:
    z = np.concatenate([x, y])
    n1, n2 = len(x), len(y)
    order = np.argsort(z, kind="stable")
    ranks = np.empty(len(z))
    ranks[order] = np.arange(1, len(z) + 1)
    for v in np.unique(z):
        m = z == v
        if m.sum() > 1:
            ranks[m] = ranks[m].mean()
    mid = n2 * (n1 + n2 + 1) / 2
    obs = abs(ranks[n1:].sum() - mid)
    idx = np.argsort(rng.random((PERMS, len(z))), axis=1)[:, :n2]
    cnt = int((np.abs(ranks[idx].sum(axis=1) - mid) >= obs - 1e-9).sum())
    return (cnt + 1) / (PERMS + 1)


def measure(kind: str, f: np.ndarray) -> np.ndarray:
    """f: true first-failure clock (MHz). Returns the number the measure gives."""
    if kind == "continuous":
        return f
    if kind == "sweep":
        # the sweep reports the lowest grid clock at or above f; the grid is geometric from 100 MHz
        k = np.ceil(np.log(f / 100.0) / GRID_STEP - 1e-12)
        return 100.0 * np.exp(k * GRID_STEP)
    if kind == "points":
        return np.array([[1.0 if p >= t else 0.0 for p in POINTS] for t in f]).sum(axis=1)
    raise ValueError(kind)


def power(noise: str, kind: str, n: int, eff: float, mu: float, sd: float, pool: np.ndarray, rng: np.random.Generator) -> float:
    hits = 0
    for _ in range(REPS):
        if noise == "normal":
            a = np.exp(mu + sd * rng.standard_normal(n))
            b = np.exp(mu + eff + sd * rng.standard_normal(n))
        else:
            a = np.exp(mu + rng.choice(pool, n) + rng.uniform(-0.0075, 0.0075, n))
            b = np.exp(mu + eff + rng.choice(pool, n) + rng.uniform(-0.0075, 0.0075, n))
        if perm_p(measure(kind, a), measure(kind, b), rng) < ALPHA:
            hits += 1
    return hits / REPS


def main() -> int:
    v = load_299()
    lg = {k: np.log(np.array(x)) for k, x in v.items()}
    sd = math.sqrt(sum(((x - x.mean()) ** 2).sum() for x in lg.values()) / (sum(len(x) for x in lg.values()) - 2))
    mu = float(np.concatenate(list(lg.values())).mean())
    pool = np.concatenate([x - np.median(x) for x in lg.values()])
    rng = np.random.default_rng(301)
    res: dict = {"inputs": {"builds_first_failure_mhz": v, "pooled_sd_log": round(sd, 4), "pooled_sd_percent": round(100 * sd, 2),
                            "mean_log_mhz": round(mu, 4), "reps": REPS, "perms": PERMS, "alpha": ALPHA, "grid_step": GRID_STEP, "points_mhz": POINTS},
                 "power": {}}
    for noise in ("normal", "bootstrap"):
        for kind in ("sweep", "continuous", "points"):
            for n in NS:
                for eff in EFFECTS:
                    res["power"][f"{noise}/{kind}/n{n}/{eff}"] = round(power(noise, kind, n, eff, mu, sd, pool, rng), 3)
    ok = {}
    for kind in ("sweep", "continuous", "points"):
        ok[kind] = all(res["power"][f"{noise}/{kind}/n{RULE_N}/{RULE_EFFECT}"] >= RULE_POWER for noise in ("normal", "bootstrap"))
    res["rule"] = {"effect": RULE_EFFECT, "n": RULE_N, "power": RULE_POWER, "can_detect_by_measure": ok}
    # smallest true difference with power >= 0.80 at n = 10, per measure and noise model (on the grid of effects tried, plus a finer one below)
    (HERE / "records").mkdir(exist_ok=True)
    (HERE / "records/power.json").write_text(json.dumps(res, indent=1) + "\n")
    lines = ["| Noise | Measure | n per variant | " + " | ".join(f"{int(e * 100)} %" for e in EFFECTS) + " |", "|---|---|---|" + "---|" * len(EFFECTS)]
    for noise in ("normal", "bootstrap"):
        for kind in ("sweep", "continuous", "points"):
            for n in NS:
                lines.append(f"| {noise} | {kind} | {n} | " + " | ".join(f"{res['power'][f'{noise}/{kind}/n{n}/{e}']:.2f}" for e in EFFECTS) + " |")
    (HERE / "records/power.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(res["inputs"], indent=1)); print("\n".join(lines)); print(res["rule"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
