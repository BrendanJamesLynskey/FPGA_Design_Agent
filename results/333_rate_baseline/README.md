# 333: success-rate baseline (third attempt)

Restart on the post-340 main. Pre-registration: [PREREG.md](PREREG.md); set: [SET.md](SET.md). Records appear in `records/` as runs finish. The second attempt (draft PR #472, 6 pilot runs on the pre-340 code, not part of this set) is kept unchanged in [attempt2_pre340/](attempt2_pre340/). Status is in `progress/333.log` of the planner's hand-off folder and in the PR description.

## Result (all 34 runs recorded, 23 December 2026)

**24 of 34 runs reached the stage-9 pause with every gate passing (70.6 %, 95 % Wilson 53.8 to 83.2).** Pilots 13 of 18 (72.2 %, 49.1 to 87.5); benchmark development tasks 11 of 16 on the agent's own gates (68.8 %, 44.4 to 85.8) and 5 of 16 on the pre-registered "both" measure (own gates plus the hidden tests, timing and a bitstream; 31.2 %, 14.2 to 55.6). Coarse rates from small sets. Totals: [totals.json](totals.json); every run with its secondary measures: [table.md](table.md); tracker row: [../rate_tracker.json](../rate_tracker.json) and [docs/success_rate.md](../../docs/success_rate.md); full report: [reports/333_success_rate_baseline_report.md](../../reports/333_success_rate_baseline_report.md).

- **Two agent pins.** 14 runs carry `agent_commit` ad5cce61e (one, p1 r1, has the field unset: the recorder was fixed after it); 20 carry 0577d90a6a8620b4f0fa2452227c638555b6acff (ad5cce61e plus brief 350's ILA fixes). Five runs that stopped on the ILA flow fault are in [superseded_ila_fault/](superseded_ila_fault/), unscored, and were re-run at the second pin.
- **Labelled sensitivities, not in the count:** `t2_qspi_sfdp` r1 was not graded (a grader build clash on `STARTUPE2`; with the duplicate module removed on a copy, 5 of 5 hidden tests pass; reproduced by the executor); `t1_bcd_updown` r1 reached the pause with all hidden tests passing but is recorded as not successful (last visit's configuration-and-debug gate). Four customer answers were discarded by the flow and replaced by the agent's default (`t1_debounce_bank`, `t1_elevator_fsm`, `t1_lfsr_dice`, `t2_sevenseg_marquee`, all r1); not shown to cause a failure; scores unchanged.
- A leak-scan redaction was made at the head for `t2_pdm_vu` r1 (a register-map reason fragment; no history rewrite).

## Records

One directory per scored run in [records/](records/) (`<design>_r<k>/`): `run_record.json` (the outcome, stop, `agent_commit`, gates, customer statements carried, changed and lost, and for a benchmark task the grader's result), the final design, the gate summaries and the model-call logs, with the harness's private prompt text cut by `record_run.py`. Unscored runs are in [superseded_ila_fault/](superseded_ila_fault/) and [attempt2_pre340/](attempt2_pre340/).

## Reproduce

From the worktree root, with the pinned agent code and the knowledge pin named in [PREREG.md](PREREG.md): `bash results/333_rate_baseline/driver.sh 1` runs the queue in `queue.txt` (each run needs a heavy slot; usage limits are in `run_one.sh`), and `R333_COMMIT=<agent commit> python3 results/333_rate_baseline/aggregate.py` rewrites `table.md` and `totals.json` from the records. The runs use a model as the customer, so a repeat will not give the same outcomes; the records are the evidence.

## Known gaps and limits

Coarse rates (34 runs; the intervals above are wide); two pins rather than one; no held-out task was run; the benchmark "both" measure is read as pre-registered, with the two labelled sensitivities above not counted; the leak scan reads tracked files only, so a new record is scanned after `git add -N` (the driver does this now); the earlier `t2_pdm_vu` r1 commit still holds a register-map reason fragment in its history.
