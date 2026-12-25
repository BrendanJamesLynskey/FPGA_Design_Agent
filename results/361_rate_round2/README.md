# 361: success-rate round 2

Round 2 of the fixed set of [333](../333_rate_baseline/README.md), on one frozen main. Pre-registration: [PREREG.md](PREREG.md); set: [SET.md](SET.md); queue: [queue.txt](queue.txt).

**Status: complete on 25 December 2026. All 34 runs are recorded, at main `63012fb12`.** Neither measure is separable from round 1 as scored again: own gates 25 of 34 against 25 of 34; own gates, hidden tests, timing and bitstream on the 16 development tasks 6 against 7 (now against then; no cause is claimed). The set was stopped once, on 23 December, after one run had been seen, and restarted whole (PREREG amendment); that run is kept in [superseded_358_seg_note/](superseded_358_seg_note/) and is in no count. Read the [report](../../reports/361_success_rate_round2_report.md).

## Records

One directory per run in `records/<design>_r<k>/`, as in [333](../333_rate_baseline/README.md). Totals: [totals.json](totals.json), run table: [table.md](table.md), paired test: [comparison.json](comparison.json), run by run against round 1: [graded.md](graded.md).

## What is here

| File | What it is |
|---|---|
| [record_run.py](record_run.py) | 333's recorder, repaired: it carries the grader's `grade`, never reads "not graded" as a failed design, counts the visit that waits at the stage 9 pause, and needs the agent commit named |
| [rescore.py](rescore.py), [rescore.json](rescore.json) | round 1's 34 kept runs scored again, with every row that differs. Round 1's published count is unchanged |
| [stop_pct.sh](stop_pct.sh) | the weekly usage stop, read before every run |
| [compare.py](compare.py) | the pre-registered paired test; `--plan` prints what the set could show |
| [run_one.sh](run_one.sh), [driver.sh](driver.sh), [aggregate.py](aggregate.py) | one run, one lane, the totals (as 333's) |
| [graded.py](graded.py) | the graded secondary measures of both rounds, written after the runs |

## Reproduce

From the repository root: `python3 results/361_rate_round2/compare.py` (the test), `python3 results/361_rate_round2/compare.py --plan` (the power table) and `python3 results/361_rate_round2/graded.py`. The re-score needs round 1's runs folder, which is kept on the build PC and not committed: `python3 results/361_rate_round2/rescore.py <runs folder> <scratch folder>`.

## Known gaps and limits

Coarse rates from small sets; development tasks only; round 2 is "now against then" with no same-week control.
