# 328: resource hints before each heavy call, actuals after it, and what the hints would have said (offline)

Question: what would a hint written before each recorded Vivado run have said, and how close was it? **Offline**: the hints are computed from the
monitor's samples file after the fact, from the runs before each one, not written before the runs. Nothing here ran a model or a board.

## Headline

- The hint rule (the partner project's: 0.9 nearest rank with 3 or more earlier runs of the key, 1.2 times the largest with 1 or 2, the pooled 0.9 rank otherwise) gave
  **memory hints that were over-run by about 1 run in 6 (16 %), typically by 4 %**, and **time hints over-run by 17 %, typically by 1.3 times**.
- Memory hints made from the key's own history (3 or more earlier runs) were the closest (median ratio 0.97) but also went over most often (20 %).
- The pooled time hint (a design with no earlier run) is wide: the median run took 0.20 of it, and the 9 % that went over did so by 1.7 times typically.
- The rule works on this machine's own history, with the same shape as the partner project's RH1 figures (its table: memory over 21 %, time over 23 to 26 %).
  Differences: our key has no stop step (the samples do not record it) and the table uses 1,505 runs, not 1,528.

## How the numbers were made

`backfill.json` was written by this snippet from the monitor file `_handoff/fpga_agent/resources/vivado_samples.csv` (54,473 lines at
2026-12-18T14:20:37; the file keeps growing, so a later run counts more runs):

```
from flow import call_hints as ch
runs = ch.history_from_samples(ch.SAMPLES_CSV)        # one run per Vivado process (pid and hint path, split at gaps over 90 s), oldest first
table = ch.backfill_table(runs)                       # for each run, ch.hint_for(...) from the runs before it; ratio = actual / hint
```

A run's peak memory is the largest resident size sampled for that one process (a lower bound within one 5 s sample; not the scope's anonymous total
that the live hint records), and its wall time is the last elapsed time seen. Vivado's `task_worker` helpers are left out. "Typical overrun" is the
median ratio among the runs that went over (ratio above 1). No `declared_peak_mb` (the `vivado_peak.py` estimate) is used in the table, which
matches the cold-start path (default or pooled); live, a new design's first hint is that estimate.

| hint source | runs | memory over hint | memory median ratio | memory typical overrun | time over hint | time median ratio | time typical overrun |
|---|---|---|---|---|---|---|---|
| all | 1505 | 16 % | 0.90 | 1.04 | 17 % | 0.63 | 1.31 |
| own history | 854 | 20 % | 0.97 | 1.02 | 13 % | 0.70 | 1.17 |
| few runs | 250 | 12 % | 0.84 | 1.15 | 43 % | 0.93 | 1.33 |
| pooled | 400 | 8 % | 0.83 | 1.09 | 9 % | 0.20 | 1.74 |
| default | 1 | 0 % | 0.57 | - | 0 % | 0.18 | - |

## The six `run_vivado` summaries on disk (in sample, indicative only)

The six `run.json` files that exist under the main working copy's `designs/*/build/*/` (the build folders are not committed). Their runs are also in the samples
file, so each hint below was made with the run itself in the history: this shows the arithmetic, not a forecast.

| key | scope anon peak MiB | hint MiB | ratio | wall s | hint s | ratio | source (earlier runs) |
|---|---|---|---|---|---|---|---|
| `vivado:designs/b2_acl_adxl362:base` | 1905 | 3347 | 0.57 | 248.0 | 197 | 1.26 | few_runs (2) |
| `vivado:designs/b2_mic_pdm:base` | 1891 | 3365 | 0.56 | 182.9 | 230 | 0.79 | few_runs (2) |
| `vivado:designs/b2_qspi_jedec:base` | 1895 | 3355 | 0.56 | 148.8 | 234 | 0.64 | few_runs (1) |
| `vivado:designs/b2_tmp_adt7420:base` | 1890 | 3356 | 0.56 | 226.4 | 209 | 1.08 | few_runs (1) |
| `vivado:designs/t1_dimmer_counter:base` | 2068 | 2801 | 0.74 | 164.8 | 241 | 0.68 | own_history (14) |
| `vivado:designs/t1_dimmer_counter:ila` | 3961 | 3462 | 1.14 | 572.0 | 370 | 1.55 | own_history (23) |

## Reproduce

From the repository root, with the monitor file present (the table changes as the file grows):

```
python3 -m flow.call_hints backfill        # prints n_runs and the table; no other input
python3 -m pytest -q flow/tests/test_328_call_hints.py
```

The six `run.json` rows need the main working copy's build folders, which are not committed, so they are a record, not reproducible elsewhere.

## Files

- `backfill.json`: the table and the six rows above, with the date and the sample-file size.
- Code: `flow/call_hints.py` (`history_from_samples`, `backfill_table`, `hint_for`); tests `flow/tests/test_328_call_hints.py`; fields `docs/call_hints.md`.

## Known gaps and limits

- Offline and in time order, one machine, one tool (Vivado). Simulations were not monitored before 2026-12-18, so no simulator is in the table.
- Peak is a process's resident size, not the scope's anonymous total; the live journal records the latter.
- The key here is design and variant; the live key adds the stop step, so live hints split calls that this table pools.
- Operating conditions are the shared PC's: load and other sessions' jobs were not controlled.
