# What a set of runs can detect (brief 394)

Computed from rounds 1 and 2 before any new run, so that a change is not judged by a set that could never have shown it. No model, no tool.
The method is in [`flow/detectable.py`](../../flow/detectable.py): each design's difference between the two rounds is taken as the noise of a paired
comparison, scaled to the runs per arm and given a random sign; the smallest shift of the mean seen four times in five at two-sided 5 % is printed.
The per-case rule is simulated from each design's pass rate over both rounds.

| Measure | Set | Designs | Runs per arm | Smallest change seen 4 times in 5 (points) |
|---|---|---|---|---|
| passed its own gates (all or nothing) | 22 designs | 22 | 1 | 35.8 |
| passed its own gates (all or nothing) | 22 designs | 22 | 3 | 20.7 |
| passed its own gates (all or nothing) | 16 development tasks | 16 | 1 | 43.8 |
| passed its own gates (all or nothing) | 16 development tasks | 16 | 3 | 25.3 |
| passed its own gates (all or nothing) | 28 tasks like the 16 | 28 | 1 | 32.1 |
| passed its own gates (all or nothing) | 28 tasks like the 16 | 28 | 3 | 18.6 |
| passed its own gates (all or nothing) | 6 pilots | 6 | 1 | 57.7 |
| passed its own gates (all or nothing) | 6 pilots | 6 | 3 | 33.3 |
| share of hidden tests passed | 16 development tasks | 16 | 1 | 24.4 |
| share of hidden tests passed | 16 development tasks | 16 | 3 | 14.1 |
| share of hidden tests passed | 28 tasks like the 16 | 28 | 1 | 18.7 |
| share of hidden tests passed | 28 tasks like the 16 | 28 | 3 | 10.8 |

| Measure | Designs | Mean over rounds 1 and 2 | Most it can rise (points) | Designs already at full |
|---|---|---|---|---|
| own | 22 | 70.5 % | 29.5 | 9 |
| share | 16 | 72.1 % | 27.9 | 6 |

| Per-case rule, 3 runs per arm, 22 designs | Failures truly removed | Stable cases (of 22) | Called a regression | Promoted |
|---|---|---|---|---|
| rates as observed | 0 % | 14.8 | 48 % | 22 % |
| rates as observed | 25 % | 14.8 | 33 % | 44 % |
| rates as observed | 50 % | 14.8 | 18 % | 74 % |
| rates as observed | 100 % | 14.8 | 0 % | 100 % |
| rates pulled towards one half | 0 % | 10.1 | 66 % | 17 % |
| rates pulled towards one half | 25 % | 10.1 | 48 % | 37 % |
| rates pulled towards one half | 50 % | 10.1 | 26 % | 62 % |
| rates pulled towards one half | 100 % | 10.1 | 0 % | 94 % |

Tokens per design, round 2 over round 1: median 0.91, largest 3.79, above 1.5 in 2 of 22.

What this says:

- Three runs of each of 22 designs see a change of about 21 points in the all-or-nothing rate, and about 30 points is all the room there is.
- The share of hidden tests passed is finer (about 14 points at 16 tasks and three runs), against about 28 points of room.
- **A per-case rule with three runs, applied to all 22 designs, calls an unchanged agent worse about half the time or more.** It needs cases that
  behave the same every time, which whole designs do not; the [stage-level cases](../394_stage_cases/README.md) are built to find such cases.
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
