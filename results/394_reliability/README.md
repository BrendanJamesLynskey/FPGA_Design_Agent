# Reliability figures for the success-rate rounds (brief 394)

Beside the pooled success rate, how often one design succeeds **every** time it is asked, and at least once. Computed from the run records of rounds
1 and 2; no run, model call or tool. Success here is the run's own gates (reaching the stage-9 pause with every gate passing).

| Round | Set | Runs | Faults | Scored | Passed (of all runs) | Designs that passed every time | Designs that passed at least once |
|---|---|---|---|---|---|---|---|
| round 1 | bench | 16 | 1 | 15 | 11 of 16 | no figure: 16 designs, one run each | no figure |
| round 1 | pilot | 18 | 2 | 16 | 13 of 18 | 2 of 6 | 6 of 6 |
| round 2 | bench | 16 | 3 | 13 | 11 of 16 | no figure: 16 designs, one run each | no figure |
| round 2 | pilot | 18 | 3 | 15 | 14 of 18 | 3 of 6 | 6 of 6 |

Per design, `k` of 3 passed runs: `figures.json`.

## Files

| File | Holds |
|---|---|
| `figures.json` | Per round: the counts per set and per design |

The code is [`flow/reliability.py`](../../flow/reliability.py); it reads each record's `run_record.json` and the
[failure kinds](../394_failure_kinds/README.md) of the same runs.

## Reproduce

Run from the repository root. It reads committed records only and writes the figures file again:

```bash
python -m flow.reliability --json results/394_reliability/figures.json \
    --round "round 1" results/333_rate_baseline/records results/394_failure_kinds/round1.json \
    --round "round 2" results/361_rate_round2/records results/394_failure_kinds/round2.json
```

## Known gaps and limits

- Three runs of six designs: a change of one design in "passed every time" is well within chance.
- The development tasks have one run each, so they have no reliability figure.
- Faults are read from the failure kinds, which are labelled in hindsight and leave most other failures `unknown`: the fault count is a lower figure.
- Hidden tests are not counted here; the pooled "both" figure of the development tasks is in [success_rate.md](../../docs/success_rate.md).
