# Brief 301 report: can a fixed-clock failure count see a 2 to 4 % design effect that first-failure sweeps cannot?

Plain headline: **no, so the board was not used. From brief 299's twelve builds of `igmp_join` (N_GROUPS 4) the first-failure clock spreads between placements by a standard deviation of 3.12 %. With the most the brief allows, 10 placements per variant, a two-sided rank test has a power of 0.62 to 0.76 at a true 4 % difference of the registered variant and 0.20 to 0.24 at 2 %, whether a placement is read by the 1.5 % sweep, by three fixed clocks or by an exact threshold. The rule written first (0.80 at 4 %) was not met, so no build and no board run were made.** The measure was not the limit: failures are sharp (groups 0 and 1 every time; 30 of 36 loads fail 5 of 5 runs at the first failing step) so counting reads the same threshold as the sweep.

## Done

- [PREREG.md](../results/301_fixed_clock_failure_count/PREREG.md): the design (the same pair and harness, 299's twelve placements plus up to four more per variant from the pre-written list, test clocks 330, 340 and 350 MHz, 5 runs per point, 3 loads, exact-or-permutation Mann-Whitney), the power rule, and an amendment saying the power script was run before the file was pushed (no build or board run had been made).
- [power.py](../results/301_fixed_clock_failure_count/power.py): the power note from 299's records, three measures, two noise models, n of 6, 8 and 10 per variant, true differences 0 to 8 %.
- Stopped before any build, heavy slot or board hold, as the brief says to do when the note says the effect cannot be detected.

## How it was verified

- `python3 results/301_fixed_clock_failure_count/power.py` (about 30 s): false-positive rate 0.02 to 0.06 at a true 0 % in every cell, 0.99 to 1.00 at 8 % for n = 10.
- The statements about 299's loads (sharp failures, groups 0 and 1) were counted from `results/299_regpair_more_placements/records/board/*.json`.
- Site, doccheck, tests: see the PR.

## What is illustrative

The power figures assume the twelve builds' spread represents the population of placements (one pair, one die) and are Monte Carlo (600 repetitions, error about 0.02 per cell). They say what the design could see, not that no effect exists.

## Known gaps

More than 20 builds, a paired design with a lower spread, or a different harness were not simulated. 299's six matched-pair ratios (0.914 to 1.043) are no tighter than the variants' own spread. A fixed-clock count could answer other questions (a safe clock for one build, how failures grow above the threshold); this note does not cover those.

## Gotchas

The first power run used a Python loop of permutations and ran over two minutes; the permutations were then vectorised and the repetitions cut to 600 per cell.

## Follow-ups for the planner

- A 2 to 4 % effect of this kind needs a variance-reduction idea other than a finer reading: the spread belongs to the placement. Options: far more placements (not available, the flow has no seed and the directives are few), a change large enough to exceed the spread, or measuring in a setting that fixes the placement (placed-cell reuse, or RapidWright-style relocation). Not attempted.
- The run-order item (c7) can be closed as "cannot see it, by calculation".

## Course impact

None.

## Interview note

In two lines: before spending board time, size the experiment from the noise you already have; here the placement-to-placement spread (3 %) is bigger than the effect (2 to 4 %), and a cleverer reading of the same threshold cannot shrink real differences between builds. The honest result was a power calculation and a stop.
