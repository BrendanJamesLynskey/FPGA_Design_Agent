# Brief 301: can a fixed-clock failure count see a 2 to 4 % design effect that first-failure sweeps cannot?

Plain headline: **no, and the board step was not run. Brief 299's twelve builds of `igmp_join` (N_GROUPS 4) first failed anywhere between 325.0 and 355.556 MHz, a placement-to-placement standard deviation of 3.12 %. A rank test on at most 10 placements per variant (the 20-build limit) has a power of 0.62 to 0.76 at a true 4 % difference (0.74 to 0.75 for the sweep, 0.75 to 0.76 for an exact threshold reading, 0.62 to 0.68 for three fixed clocks) of `reg_in` against `base`, and 0.20 to 0.24 at 2 %. The pre-registered rule asked for 0.80 at 4 %, so no board time or build time was spent.** The reason is not the measure: the three loads of a build agree and failures are sharp, so counting at fixed clocks reads the same threshold as the sweep; the spread is real difference between placements.

Part `xc7a100tcsg324-1` (Nexys A7-100T), Vivado 2026.1. No build, no board run, nothing loaded; no new measurement of any device. Everything here is computed from brief 299's records. Written first in [PREREG.md](PREREG.md) (see its amendment on the order of writing).

## What 299's records show about a fixed-clock count

From [brief 299's board records](../299_regpair_more_placements/records/board) (12 builds, 36 loads, 5 runs per step):

- At the first failing step all 5 runs failed in 30 of 36 loads; in the other six loads 4 of 5 failed (four loads) or 1 of 5 (two loads of `b297_pt_igmp_reg_p3`), and every higher step failed 5 of 5. A partial step is never more than one grid step (1.5 %) wide.
- The groups that went wrong were groups 0 and 1 in every failing run of every build; there is no per-group signal to count.
- In 35 of 36 loads the load's first-failure clock equals its build's median (the exception is one load of `b297_pt_igmp_reg_p3`, one step higher).

So a count at fixed clocks is, per build, a 0/5 or 5/5 reading at each point: an ordinal reading of the same threshold the sweep gives. It cannot reduce the spread between placements.

## Power note

[power.py](power.py) draws two groups of n placements with thresholds log-normal (pooled sd 3.12 % from 299's twelve builds) or bootstrapped from 299's twelve values (each variant's median removed, plus 0.75 % of jitter), shifts the registered group by the true difference, reads them with each measure, and counts how often a two-sided rank-sum permutation test (alpha 0.05, midranks, 400 permutations, 600 repetitions per cell) gives p below 0.05. Power at n = 10 per variant (the largest the 20-build limit allows), from [records/power.md](records/power.md):

| Noise | Measure | 0 % | 2 % | 3 % | 4 % | 6 % | 8 % |
|---|---|---|---|---|---|---|---|
| normal | 1.5 % sweep | 0.04 | 0.20 | 0.47 | 0.75 | 0.96 | 1.00 |
| normal | exact threshold (best a fixed-clock count could do) | 0.04 | 0.22 | 0.49 | 0.76 | 0.97 | 1.00 |
| normal | three fixed clocks (330, 340, 350 MHz), 0 to 3 | 0.05 | 0.20 | 0.42 | 0.68 | 0.95 | 0.99 |
| bootstrap | 1.5 % sweep | 0.06 | 0.24 | 0.52 | 0.74 | 0.99 | 1.00 |
| bootstrap | exact threshold | 0.04 | 0.24 | 0.52 | 0.75 | 0.98 | 1.00 |
| bootstrap | three fixed clocks | 0.05 | 0.24 | 0.41 | 0.62 | 0.91 | 0.99 |

Reading: with the builds' own spread, ten placements per variant see a difference of about 4 to 5 % only about three times in four and a 2 % difference about one time in five, whichever measure is used; the exact threshold (an unlimited number of finely spaced clocks) is only 0.01 better than the sweep. The false-positive rate is 0.04 to 0.06, as it should be. The rule written before the run (power at least 0.80 at 4 %, n = 10, both noise models) fails for all three measures, so [PREREG.md](PREREG.md) says the board step is not run.

## Records

- [PREREG.md](PREREG.md); [power.py](power.py) (reads [brief 299's summary](../299_regpair_more_placements/records/summary.json)); [records/power.json](records/power.json) and [records/power.md](records/power.md) (every cell, seed 301).

## Known gaps and limits

- The spread is estimated from twelve builds of one pair on one die; with so few values the standard deviation is itself uncertain (a larger true spread lowers the power, a smaller one raises it). The bootstrap uses the same twelve values. Not simulated: more than 10 per variant (the brief's cap), a smaller spread, or a paired design; the six matched-pair ratios of 299 (0.914 to 1.043) are no tighter than the variants' own spread.
- 600 repetitions give a Monte Carlo error of about 0.02 per cell, so 0.75 and 0.80 are not far apart in this table; the rule is as written, and a larger run could move a cell by that much. It would not move 0.2 at 2 %.
- A fixed-clock count could still be worth doing for a different question (a clock at which a given build is safe, or how failure grows above the threshold); this note covers only the question of separating a 2 to 4 % variant effect from placement spread.
- The result says the design cannot see the effect; it does not say there is none.

## Reproduce

The power note needs only brief 299's committed summary and numpy; it uses no board, no Vivado and no build folder, and writes records/power.json and records/power.md with seed 301, so a rerun gives the same table.

```
~/Claude_sandbox/_worktrees/88-venv/bin/python results/301_fixed_clock_failure_count/power.py    # about 30 seconds, numpy only
```
