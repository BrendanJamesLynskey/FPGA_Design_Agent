# Failure kinds of the two kept rounds (brief 394)

The kind of failure of every run of the two rounds of the success-rate set, worked out afterwards from the kept records and from copies of the
run folders on the build PC, with no model call. The kinds and the rules are in [docs/failure_kind.md](../../docs/failure_kind.md).

## Records

- `relabel.py`: the script. It reads a round's records and writes the two files below for it; it changes neither the records nor the run folders.
- `round1.json`, `round1.md`: round 1 (`results/333_rate_baseline`), from its records as published, not as scored again.
- `round2.json`, `round2.md`: round 2 (`results/361_rate_round2`).

## Reproduce

```
PYTHONPATH=. FDA_PROMPTS_DIR=<pinned prompts> python3 results/394_failure_kinds/relabel.py \
    --records results/361_rate_round2/records --runs <folder holding the run folders> --out round2
```

The run folders are not published. Without `--runs` the script reads `summary.json` alone, which holds only the last failed gate, so its labels
differ from the committed ones. Round 1's run folders are in more than one worktree; the script takes one folder, so links to them were gathered
in a temporary one. No heavy slot and no hardware.

## Known gaps and limits

- A refusal counted by the rule `recheck_refuted` is hindsight: a live run would label it unknown.
- Most failing simulations are unknown: the records do not say whether the design, the model or the bench was wrong.
- A benchmark run that passed its own gates and failed hidden tests is unknown for the same reason.
