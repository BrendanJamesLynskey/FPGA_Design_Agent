# Brief 360: how many stage-0 visits of 333's runs would not have been charged

The change: a stage-0 visit whose gate fails only for want of a link to a customer statement that joined the ledger during that same visit is not charged against the visit
limit, at most two a run ([docs/agent.md](../../docs/agent.md), "Run limits").

[replay.py](replay.py) asks the gate's own decision function about every stage-0 visit of the 34 runs of the second customer-requirements round (333), from the failures the
run's checkpoints saved and the ledger in its per-visit snapshots. No model, no tool run. Result per visit: [replay.json](replay.json). Prediction, written before the first
run: [expect.yaml](expect.yaml).

| | expected | replayed |
|---|---|---|
| stage-0 visits that ran a gate | | 100 |
| visits not charged | | 4 |
| first visits not charged (of 34) | 20 to 32 | 3 |
| runs with a later visit not charged | at most 4 | 1 |
| runs with two | at most 3 | 0 |

**The prediction for first visits was wrong.** It rested on the number of unlinked answers, which is what had been counted before. The saved failure lists show that 31 of the
34 first visits also fail on a compound requirement, so they stay charged. The runs that gain a visit are `t1_elevator_fsm_r1`, `t1_lfsr_dice_r1`, `t1_press_classifier_r1`
(first visit) and `t2_qspi_sfdp_r1` (second). All four passed stage 0 anyway.

**The run that used up its visits, `t2_pdm_vu_r1`, gains none.** Its four visits failed on a compound requirement, then the register map, then a compound requirement, then
the register map. A further visit would not have been granted, and this change does not touch either failure.

This counts visits left. It does not show that any run would then have passed: what the Clarifier does with an extra visit needs a live run.

Gate replay over the kept corpus: 0 verdicts changed against the baseline, as predicted (the gate is unchanged). Exit code 2 is the known changed evidence of
`333a2_p2_bram_rom_r1`.

## Records

| File | What it is |
|---|---|
| [expect.yaml](expect.yaml) | the prediction, written before the replay was first run |
| [replay.py](replay.py) | the replay; it reads the run folders and changes nothing in them |
| [replay.json](replay.json) | its result, visit by visit |
| [gate_replay.txt](gate_replay.txt) | the output of `flow.gate_replay --expect` |

## Reproduce

The run folders are not published, so this is a local step. 333's records are on its public branch.

```
python results/360_fresh_answers/replay.py --records <333's records> --runs '<worktrees>/333-rate*/runs' --scratch <empty dir>
python -m flow.gate_replay --expect results/360_fresh_answers/expect.yaml
```

## Known gaps and limits

- This counts visits left. It does not show that any run would then have passed: what the Clarifier does with an extra visit needs a live run.
- The replay sees the visits each run made. A run that gained a visit might have gone differently from that point, which it cannot show.
- Only the 34 runs of one round, on one model and one set of prompts. An interview that asks more questions would meet the condition more often or less.
