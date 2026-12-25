# What a set of runs can detect (brief 394)

Computed from rounds 1 and 2 before any new run, so that a change is not judged by a set that could never have shown it. No model, no tool.
The method is in [`flow/detectable.py`](../../flow/detectable.py): each design's difference between the two rounds is taken as the noise of a paired
comparison, scaled to the runs per arm and given a random sign; the smallest shift of the mean seen four times in five at two-sided 5 % is printed.
The per-case rule is simulated from each design's pass rate over both rounds.

| Measure | Set | Designs | Runs per arm | Smallest change seen 4 times in 5 (points) |
|---|---|---|---|---|
| passed its own gates (all or nothing) | 22 designs | 22 | 1 | 33.2 |
| passed its own gates (all or nothing) | 22 designs | 22 | 3 | 19.2 |
| passed its own gates (all or nothing) | 16 development tasks | 16 | 1 | 37.5 |
| passed its own gates (all or nothing) | 16 development tasks | 16 | 3 | 21.7 |
| passed its own gates (all or nothing) | 28 tasks like the 16 | 28 | 1 | 28.6 |
| passed its own gates (all or nothing) | 28 tasks like the 16 | 28 | 3 | 16.5 |
| passed its own gates (all or nothing) | 6 pilots | 6 | 1 | 57.7 |
| passed its own gates (all or nothing) | 6 pilots | 6 | 3 | 33.3 |
| share of hidden tests passed | 16 development tasks | 16 | 1 | 24.4 |
| share of hidden tests passed | 16 development tasks | 16 | 3 | 14.1 |
| share of hidden tests passed | 28 tasks like the 16 | 28 | 1 | 18.7 |
| share of hidden tests passed | 28 tasks like the 16 | 28 | 3 | 10.8 |
| own gates and every hidden test | 16 development tasks | 16 | 1 | 37.5 |
| own gates and every hidden test | 16 development tasks | 16 | 3 | 21.7 |
| own gates and every hidden test | 28 tasks like the 16 | 28 | 1 | 28.6 |
| own gates and every hidden test | 28 tasks like the 16 | 28 | 3 | 16.5 |

| Unchanged agent, tasks run once | Tasks | Comes out strictly below its baseline |
|---|---|---|
| share of hidden tests passed | 8 | 48 % |
| share of hidden tests passed | 12 | 49 % |
| own gates and every hidden test | 8 | 37 % |
| own gates and every hidden test | 12 | 39 % |

| Measure | Designs | Mean over rounds 1 and 2 | Most it can rise (points) | Designs already at full |
|---|---|---|---|---|
| own | 22 | 72.7 % | 27.3 | 10 |
| share | 16 | 72.1 % | 27.9 | 6 |
| both | 16 | 40.6 % | 59.4 | 4 |

| Per-case rule, 3 runs per arm, 22 designs | Failures truly removed | Stable cases (of 22) | Called a regression | Promoted |
|---|---|---|---|---|
| rates as observed | 0 % | 15.5 | 44 % | 22 % |
| rates as observed | 25 % | 15.5 | 30 % | 44 % |
| rates as observed | 50 % | 15.5 | 16 % | 74 % |
| rates as observed | 100 % | 15.5 | 0 % | 100 % |
| rates pulled towards one half | 0 % | 10.5 | 65 % | 16 % |
| rates pulled towards one half | 25 % | 10.5 | 47 % | 36 % |
| rates pulled towards one half | 50 % | 10.5 | 26 % | 61 % |
| rates pulled towards one half | 100 % | 10.5 | 0 % | 94 % |

Tokens per design, round 2 over round 1: median 0.91, largest 3.79, above 1.5 in 2 of 22.

Round 1 is read as scored again by round 2's rules (`rescore.json`), for its own gates as for its hidden tests, as the published comparison does:
25 of 34 runs passed their own gates in each round (round 1's published row is 24), and 7 and then 6 of the 16 development tasks passed **both** their
own gates and every hidden test.

What this says:

- Three runs of each of 22 designs see a change of about 19 points in the all-or-nothing own-gate rate, and about 27 points is all the room there is.
  One run each needs 33, more than the room.
- On "both", 16 tasks see about 38 points at one run and 22 at three; 28 such tasks at three runs about 17.
- The share of hidden tests passed is finer (about 14 points at 16 tasks and three runs), against about 28 points of room.
- **With one run per task, a lower figure than the baseline means little:** an unchanged agent on 8 or 12 tasks comes out strictly below it about 4
  times in 10 on "both" and about half the time on the share of hidden tests.
- **A per-case rule with three runs, applied to all 22 designs, calls an unchanged agent worse 44 % of the time (65 % if the rates are pulled towards
  one half).** It needs cases that behave the same every time, which whole designs do not; the
  [stage-level cases](../394_stage_cases/README.md) are built to find such cases.
- A limit of 1.5 times the tokens per design was already exceeded by 2 of 22 designs between the two rounds.

## Files

| File | Holds |
|---|---|
| `figures.json` | Every figure in the tables above |

## Reproduce

Run from the repository root; it reads the committed records of both rounds and writes the figures file again:

```bash
python -m flow.detectable --json results/394_detectable/figures.json
```

## Known gaps and limits

- Two rounds only, and the agent's code differed between them: the differences hold real changes as well as chance, so the noise is if anything
  too large.
- The development tasks have one run per round, so how much of their noise would average out over three runs is assumed, not measured.
- A run with nothing to grade counts as 0 % of the hidden tests, so the graded share still carries part of the all-or-nothing outcome.
- The pilots had no hidden tests in these rounds: there is no graded figure for them.
- The simulation takes runs as independent and each design's rate as fixed.
