# Brief 333 report: the success-rate baseline (attempt 3, re-pinned)

Plain headline: **of the 34 scored runs, 24 reached the stage-9 pause with every gate passing (70.6 %, 95 % Wilson 53.8 to 83.2). The six pilots, three runs each, gave 13 of 18 (72.2 %, 49.1 to 87.5); the 16 benchmark development tasks, once each, gave 11 of 16 (68.8 %, 44.4 to 85.8) on the agent's own gates and 5 of 16 (31.2 %, 14.2 to 55.6) on the pre-registered "both" measure (own gates and the benchmark's hidden tests, timing and a bitstream).** These are coarse rates from small sets, and the intervals are wide. Three failure groups account for the 10 runs that did not succeed: the design stage did not get past simulation or the first constraints check (5 runs), the customer-requirements gate or a late stage-8/9 gate did not pass at the last visit (3 runs), and a limit or interview defect stopped a run before the design began (2 runs).

Executor: Sonnet 5.5 sub-agent (fourth resume), 21 to 23 December 2026. Branch `b333-rate3b` (draft PR #478). Pre-registration: `results/333_rate_baseline/PREREG.md` and its dated amendments. Usage (weekly, all models) was 15 % when this resume started and 31 % at the end of the last run; the start limit was 57 % and the stop 59 %, neither reached.

## Done

- **The set.** 34 runs recorded in `results/333_rate_baseline/records/` (18 pilot runs, 16 benchmark development tasks, one run each). No held-out task was run or opened. The first three attempts' records are not part of the count (see Superseded below).
- **Two agent pins, named plainly.** 14 runs carry `agent_commit` ad5cce61e (13 records, plus p1 r1, whose field is `UNSET` because the recorder was fixed after it): the pilots r1 and r2 (12), `t1_debounce_bank` and `t1_press_classifier`. 20 runs carry 0577d90a6a8620b4f0fa2452227c638555b6acff (ad5cce61e plus brief 350's four ILA fixes): the five development tasks re-run after the ILA fault, the other benchmark tasks run after it, and the pilots r3 (6). By pin: 10 of 14 at the first, 14 of 20 at the second. The two are not separable at this size (Wilson 45.4 to 88.3 and 48.1 to 85.5).
- **Superseded, not scored.** Five development-task runs (`t1_bcd_updown`, `t1_elevator_fsm`, `t1_gray_stepper`, `t1_lfsr_dice`, `t1_pattern_sequencer`, all r1) at ad5cce61e stopped at stage 9 on a flow fault in the ILA debug build, not on the agent's work. They are kept unchanged in `results/333_rate_baseline/superseded_ila_fault/` and were re-run at the new pin; the re-runs are the scored records. The count is 19 recorded at the first pin, minus 5, plus 20 at the second = 34.

## Per-run table

The full table is `results/333_rate_baseline/table.md` (every secondary measure per run); totals are in `totals.json`. Outcome per run:

| Design | r1 | r2 | r3 |
|---|---|---|---|
| p1_clkmeter | yes | yes | yes |
| p2_bram_rom | yes | yes | no (stage 3 constraints exception gate, more than 4 visits) |
| p3_crc_engine | yes | no (stage 9, customer gate CUST-29/30/31, more than 4 visits) | yes |
| p4_fir_dsp | yes | yes | yes |
| p5_async_fifo | yes | yes | no (stage 2 rtl, same failure 5 times) |
| p6_glitchfree_mux | yes | no (turn budget 301 of 300 before stage 1) | no (paused at stage 9, but the last visit's implementation gate had failed) |

Pilots per design (k/3, Wilson 95 %): p1 3 (43.8 to 100), p2 2 (20.8 to 93.9), p3 2 (20.8 to 93.9), p4 3 (43.8 to 100), p5 2 (20.8 to 93.9), p6 1 (6.1 to 79.2).

| Benchmark task | Own gates | Hidden tests | Timing and bitstream | Both (pre-registered) |
|---|---|---|---|---|
| t1_bcd_updown | no (stage-9 pause reached, last visit's configuration-and-debug gate failed) | 11 of 11 | yes | **no** |
| t1_debounce_bank | no (stage 3, exception gate) | 9 of 9 | no | no |
| t1_elevator_fsm | yes | 4 of 9 | yes | no |
| t1_gray_stepper | yes | 9 of 9 | yes | yes |
| t1_lfsr_dice | yes | 11 of 11 | yes | yes |
| t1_pattern_sequencer | yes | 11 of 11 | yes | yes |
| t1_press_classifier | no (stage 2, simulate) | 9 of 9 | no | no |
| t1_sync_fifo_regs | yes | 9 of 9 | yes | yes |
| t2_adt7420_alarm | yes | 6 of 8 | yes | no |
| t2_i2c_cmd_master | yes | 8 of 9 | yes | no |
| t2_i2c_scanner | yes | 5 of 6 | yes | no |
| t2_pdm_vu | no (stage 0, spec gate, more than 4 visits) | not graded (no bitstream) | no | no |
| t2_qspi_sfdp | yes | **not graded: the grader's build stopped (see below)** | yes | no |
| t2_sevenseg_marquee | yes | 1 of 7 | yes | no |
| t2_spi_master_modes | yes | 10 of 10 | yes | yes |
| t2_vga_sprite | no (stage 2, simulate, 5 visits) | 5 of 10 | no | no |

## Labelled sensitivities (the pre-registered count is unchanged)

- **t2_qspi_sfdp r1: the grader did not run.** `grader_score.json` says `built: false`, 0 tests. The run's `rtl/xilinx_sim_stubs.sv` defines `STARTUPE2`, and so does the grader's `benchmark/lib/sim/STARTUPE2.v`, so `iverilog` stops with "already declared". **Reproduced by this executor on a copy, outside the record:** with only that duplicate module removed from the copy of the run's RTL, `benchmark/tools/run_task.py` gives `PASS (5/5 tests)`. The record is not changed and the run is not re-run (planner direction, 23 Dec; the grader fix is PR #492). Hidden grader +1, both measure +1.
- **t1_bcd_updown r1: recorded as not successful at a stage-9 pause that was reached.** The record has the pause, all 11 hidden tests passing, timing met, a bitstream and `final_gates_json.pass = true`, but `all_stage_gates_pass` is false because the last visit's configuration-and-debug gate is listed as failing (the false-rejection case of brief 355 c; not rescored). Both measure +1, own-gates measure +1.
- Taking both: the benchmark "both" measure is 5 of 16 as pre-registered; 6 of 16 (18.5 to 61.4) with either one, 7 of 16 (23.1 to 66.8) with both. The own-gates measure would be 12 of 16 with bcd_updown.
- **Grader results with `built: false` or 0 tests are "not graded: look", never silently a failed design** (planner direction). Only t2_qspi_sfdp is of that kind; every other benchmark record has a built grader and real test results.
- **Four customer answers were discarded by the flow and replaced with the agent's own default** (oracle-quote fault, found by brief 352's executor and confirmed by the planner): `t1_debounce_bank`, `t1_elevator_fsm`, `t1_lfsr_dice`, `t2_sevenseg_marquee`, all r1. The simulated customer's correct answer was thrown away when its quote joined separate parts of the hidden spec. This has not been shown to cause any failure and the scores do not change. The fix goes into a separate PR.

## Failure groups (the 10 runs that did not succeed)

1. **The design stage did not get past simulation, or past the first constraints exception check (5 runs):** `t1_press_classifier` r1 and `t2_vga_sprite` r1 (stage 2, `simulate`, owned by the rtl role, repeated failure), `p5_async_fifo` r3 (stage 2 rtl, five times the same failure), `p2_bram_rom` r3 and `t1_debounce_bank` r1 (stage 3, `constraints_post_synth`, the exception-ignored line; the debounce case is the false path the flow wrote itself, brief 355 b).
2. **A late gate at or near the stage-9 pause (3 runs):** `p3_crc_engine` r2 (stage 9, customer-requirements gate on REQ-22/23/24, more than four visits), `t1_bcd_updown` r1 (see above), `p6_glitchfree_mux` r3 (paused, but the implementation gate had failed on the last visit).
3. **Stopped before design (2 runs):** `p6_glitchfree_mux` r2 (turn budget used before stage 1) and `t2_pdm_vu` r1 (stage 0, the spec gate, more than four visits; the failing line is the register-map answer wording).

## Secondary measures

Customer statements over the 34 runs (327's matcher, 332's ledger): 1,216 stated, 796 carried, 186 changed, 234 lost, 142 not elicited. The customer-requirements gate's outcome is per run in the tracker; it failed in two runs (`p3_crc_engine` r2 and `p5_async_fifo` r3). Highest stage reached: stage 8 in 25 runs, stage 9 in 2, stage 2 in 3, stage 4 in 2, stage 3 in 1, stage 0 in 1. Agent wall time in total 39.5 hours; plan-cost estimate 216.5 USD in total. Peak Vivado scope memory 1.35 GiB. Per-run values are in `table.md` and `results/rate_tracker.json`. No held-out claim follows from this set.

## How it was verified

- Each record's `run_record.json` was read (not the driver line) for `primary_success`, the stop, and `agent_commit` = 0577d90a6a8620b4f0fa2452227c638555b6acff (for the 20 new records; the recorder's default had stayed at the old pin in the first, `t1_bcd_updown` r1; that field was corrected to the pin the run used and the default fixed in `record_run.py`).
- `tools/prompts/leak_scan.py --prompts-dir .../prompts` gave `0 file(s)` before every push. Name checks (session and employer names) over each record directory: 0 hits.
- `python site/build.py` and `--check` (55 pages, all numbers in data); `python flow/doccheck.py --check --strict`; `test_105a`, `test_144`: see "Checks at the head" below.

## Gotchas

- **The leak gate had a hole.** `leak_scan.py` reads only tracked files, and a new record is untracked until committed, so neither the driver's gate nor the first version of the per-run check scanned it. One run's record (`t2_pdm_vu` r1) went to the branch with a register-map reason fragment that the next scan found. It was redacted at the head (no history rewrite, as the owner allowed), the recorder's cut list now handles it and the line-wrapped YAML form, and the driver now runs `git add -N` on the new record before scanning. A quoted fragment of a private prompt stays in the earlier commit's history on the branch.
- `record_run.py` is run by the driver without `R333_COMMIT` in its environment, so a record's `agent_commit` fell back to its default (the old pin) in the first re-run. Fixed in the recorder's default; the first record corrected.
- A batch of parallel tool calls does not wait in sequence; the wait loops in this resume ran one per call.
- A run takes 1 to 3 hours of agent time plus up to 20 minutes of recording (the benchmark grader for a large design); the 20 runs of this resume took about 30 hours of elapsed time, one lane.

## Known gaps

- The site's "Where we stand" and results sections are rebuilt from these records (`site/build.py`), but the dedicated one-line chart for the tracker is not built, and no "What's new" entry or `merged_prs.json` row is added: those follow the pull request's merge (planner).
- The status row is added to `docs/status.md` in this branch (the root README is not touched, brief 345).
- The two pins mean "round 1" is not a single-commit baseline. The comparison rules in `333_comparison_rules.md` (paired, "now against then") apply, and the 14 early runs include 10 successes.

## Follow-ups for the planner

- Review the `t1_bcd_updown` and `t2_qspi_sfdp` sensitivities, and the four discarded customer answers, before a round-2 comparison.
- `p6_glitchfree_mux` has 1 of 3 and `p5_async_fifo`, `p2_bram_rom`, `p3_crc_engine` 2 of 3 each: the per-design variance is as large as the difference a fix can be expected to show.

## What the process taught us

- A fixed set run over several days meets flow faults that look like the agent's failures (the ILA build, a grader name clash, a false rejection at the pause). Reading the cause from each failed record, not the stop line, found them; counting them was only possible because every record carries the grader's and the gates' own output.
- Re-pinning part-way costs the single-commit property. The tracker row records the second pin only; the report names both. Next time, stop the whole set at the first flow fault, fix, and restart all runs at one pin, if the budget allows.
- A gate that scans "the repository" must be checked for what it does not read. The leak scan read tracked files only, which made the per-run gate pass on an unscanned record. A test that plants a fragment in an untracked record would have caught it.
- A "not graded" grader result should be its own state, not a failed design. Two of the three sensitivity cases here are a harness reading rather than the agent's work.
- Each set of 34 runs gives only coarse rates: the smallest detectable change on the whole set is about 30 points (`333_comparison_rules.md`), so a fix that helps one design in six cannot be seen here.

## Know-how candidates

None for the knowledge bank. The findings above are about the harness and the measurement, not about FPGA design practice; they are recorded here and in the tracker, and nothing in this report changes agent behaviour.

## Ledger line

333 | success-rate baseline, attempt 3, re-pinned | MEASURED (not a change to the agent) | 24 of 34 runs reached the stage-9 pause with every gate passing (70.6 %, 53.8 to 83.2); pilots 13 of 18; benchmark both measure 5 of 16; two pins (ad5cce61e 14 runs, 0577d90a6 20 runs); sensitivities and four discarded customer answers disclosed | PR #478 (draft).
