# 361: success-rate round 2

Round 2 of the fixed set of [333](../333_rate_baseline/README.md), on one frozen main. Pre-registration: [PREREG.md](PREREG.md); set: [SET.md](SET.md); queue: [queue.txt](queue.txt).

**Status: stopped on 23 December 2026 after one run, and restarted whole the same day at main `63012fb12`** (PREREG amendment); the restarted round is running. One run had been made: `t1_bcd_updown` r1, own gates passed, hidden tests 6 of 11. It is kept in [superseded_358_seg_note/](superseded_358_seg_note/) and is not part of the restarted round. Nothing here is a result of round 2.

## Records

Round 2's records will be in `records/<design>_r<k>/`, one directory per run, as in [333](../333_rate_baseline/README.md). None yet for the restarted round. [superseded_358_seg_note/](superseded_358_seg_note/) holds the one run made at `79b78e766` before the set was stopped, exactly as recorded.

## What is here

| File | What it is |
|---|---|
| [record_run.py](record_run.py) | 333's recorder, repaired: it carries the grader's `grade`, never reads "not graded" as a failed design, counts the visit that waits at the stage 9 pause, and needs the agent commit named |
| [rescore.py](rescore.py), [rescore.json](rescore.json) | round 1's 34 kept runs scored again, with every row that differs. Round 1's published count is unchanged |
| [stop_pct.sh](stop_pct.sh) | the weekly usage stop, read before every run |
| [compare.py](compare.py) | the pre-registered paired test; `--plan` prints what the set could show |
| [run_one.sh](run_one.sh), [driver.sh](driver.sh), [aggregate.py](aggregate.py) | one run, one lane, the totals (as 333's) |

## Reproduce

From the repository root: `python3 results/361_rate_round2/compare.py --plan`. The re-score needs round 1's runs folder, which is kept on the build PC and not committed: `python3 results/361_rate_round2/rescore.py <runs folder> <scratch folder>`.

## Known gaps and limits

Coarse rates from small sets; development tasks only; round 2 is "now against then" with no same-week control.
