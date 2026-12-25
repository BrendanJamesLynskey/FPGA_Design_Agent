# 361: success rate, round 2 on one frozen main

Round 2 of the fixed set of 34 runs of [333](../results/333_rate_baseline/README.md), at main `63012fb12`, compared with round 1 as
scored again. Label: **now against then**. Pre-registration: [PREREG.md](../results/361_rate_round2/PREREG.md).

## Result

**Neither measure is separable between the rounds.** Exact McNemar, two-sided, on pairs by task and repeat; 95 % Wilson intervals.

| Measure | Round 1, scored again | Round 2 | Improved / regressed | p | Verdict |
|---|---|---|---|---|---|
| Primary: own gates, 34 runs | 25 of 34, 73.5 % (56.9 to 85.4) | 25 of 34, 73.5 % (56.9 to 85.4) | 5 / 5 | 1.0 | not separable |
| Key secondary: own gates, hidden tests, timing and bitstream, 16 development tasks | 7 of 16, 43.8 % (23.1 to 66.8) | 6 of 16, 37.5 % (18.5 to 61.4) | 2 / 3 | 1.0 | not separable |

Round 1's published counts are 24 of 34 and 5 of 16; they do not change. The baseline above is round 1 scored again with round 2's
recorder and grader, as pre-registered. All 34 runs were made and recorded; no pair is excluded.

**The set was stopped once after a bad result had been seen, a departure from the pre-registration.** One run had been made at
`79b78e766` (`t1_bcd_updown` r1: own gates passed, hidden tests 6 of 11) when the set was stopped because a note given to every role
named a port the board does not have (#503). The whole round restarted at `63012fb12`. The stopped run is published in
[superseded_358_seg_note/](../results/361_rate_round2/superseded_358_seg_note/) and is in no count. So there are 34 records in the
round and one superseded run.

**No cause is claimed.** Round 1 and round 2 were run on different days with many changes between them, and no control run of round
1's code in the same week has been made. That control (brief 364) has its own pre-registration and is planned to run after brief 385.

## Other counts

| Count | Round 1, scored again | Round 2 |
|---|---|---|
| Pilots, own gates (6 designs, 3 runs each) | 13 of 18, 72.2 % (49.1 to 87.5) | 14 of 18, 77.8 % (54.8 to 91.0) |
| Development tasks, own gates | 12 of 16, 75.0 % (50.5 to 89.8) | 11 of 16, 68.8 % (44.4 to 85.8) |
| Development tasks, hidden-test grader | 7 of 16 | 6 of 16 |

Per pilot design, runs passing out of 3 (round 1, round 2): clkmeter 3, 2; bram_rom 2, 3; crc_engine 2, 1; fir_dsp 3, 3; async_fifo 2, 3;
glitchfree_mux 1, 2.

### Graded secondary measures (no test)

Run by run in [graded.md](../results/361_rate_round2/graded.md).

| Measure | Round 1 to round 2 |
|---|---|
| Highest stage passed, pairs higher / lower / same | 5 / 8 / 21 |
| Gate visits, total | 485 to 477 |
| Share of hidden tests passed per development task (a run with no RTL counted as 0), higher / lower / same | 1 / 6 / 9; mean 0.785 to 0.658 |
| Hidden tests passed, over the runs where tests ran | 113 of 133 to 92 of 113 |
| Customer statements stated / carried / changed / lost | 1216 / 796 / 186 / 234 to 1300 / 868 / 185 / 247 |
| Stops | 26 paused at stage 9, 7 visit limit, 1 turn budget, to 25 paused and 9 visit limit |
| Agent wall time, total | 39.5 h to 42.7 h |
| Plan cost estimate, total | 216.5 USD to 216.4 USD |

## Failures of round 2

### Own gates failed (9 runs)

| Run | Stopped at | What stopped it | Hidden tests |
|---|---|---|---|
| `p1_clkmeter` r1 | stage 9 visit limit | customer requirements gate (CUST-54) | pilot |
| `p3_crc_engine` r1 | stage 3 visit limit | exception gate, a line of the flow-written `known_post.xdc` (EXC-IGNORED). Not diagnosed | pilot |
| `p3_crc_engine` r2 | stage 3 visit limit | the same kind of failure. Not diagnosed | pilot |
| `p6_glitchfree_mux` r3 | stage 3 visit limit | a flow fault in `known_post.xdc` used up the visits (below) | pilot |
| `t2_i2c_cmd_master` r1 | stage 2 visit limit | simulation | 7 of 9 |
| `t2_i2c_scanner` r1 | stage 2 visit limit | simulation | 5 of 6 |
| `t2_pdm_vu` r1 | stage 0 visit limit | spec sign-off gate (register map). Not diagnosed | no RTL |
| `t2_spi_master_modes` r1 | stage 0 visit limit | spec sign-off gate (compound requirement). Not diagnosed | no RTL |
| `t2_vga_sprite` r1 | stage 0 visit limit | spec sign-off gate (compound requirement). Not diagnosed | no RTL |

### Own gates passed, hidden tests failed (5 development tasks)

`t1_elevator_fsm` 4 of 9, `t1_pattern_sequencer` 5 of 11, `t2_adt7420_alarm` 4 of 8, `t2_qspi_sfdp` 4 of 5, `t2_sevenseg_marquee` 5 of 7.
The six passing both: `t1_bcd_updown`, `t1_debounce_bank`, `t1_gray_stepper`, `t1_lfsr_dice`, `t1_press_classifier`, `t1_sync_fifo_regs`.

### Flow-written constraints as a failure group

Three runs stopped on lines of `known_post.xdc`, the constraint file the flow writes from the role's `architecture.yaml`:

| Run | Flow fault confirmed? |
|---|---|
| `p6_glitchfree_mux` r3 | Yes |
| `p3_crc_engine` r1 | Not diagnosed |
| `p3_crc_engine` r2 | Not diagnosed |

For `p3_crc_engine` r1 and r2 the records show three visits of each run failing `post_synth_exceptions_clean` with EXC-IGNORED on a
flow-written `set_false_path` to the LED ports (the other visit did not run post-synthesis). That the runs stopped on those lines is
checked; whether the flow, the design or both were at fault is not.

### `p6_glitchfree_mux` r3

- The role declared the mux output with `clock_pin: u_core/u_mux/u_bufgctrl/O` and the two inputs as exclusive clocks. The flow then
  put two generated clocks on that pin (40 ns and 6.4 ns) and wrote, at lines 14 and 15, `set_max_delay` with
  `min([get_property PERIOD [get_clocks -of_objects [get_pins ...]]], ...)`. Vivado returned CRITICAL WARNING Common 17-1548,
  `expected floating-point number but got "40.000 6.400"`. **The flow's command was at fault**, not the role's declaration.
- Stage 3 failed on visits 1, 2 and 3, each only on that exception gate. The same builds also had two real design faults that stage 3
  did not gate on: DRC REQP-1929 (the GT reference buffer's `O` output driving fabric) and CDC-1 (32 critical crossings of the build
  stamp word). They would have had to be fixed later.
- On visit 3 the role asked for an architecture change, naming the flow's generated clock. Visit 4 passed stage 3, and the build routed
  with timing met (only the bitstream was absent, which that step does not ask for).
- The role then asked for a second architecture change (the reference clock path and the missing crossing, both fixed in RTL). That
  sent the run back to stage 1. Stage 3 keeps its visit count across an architecture change, so the next entry was the fifth and was
  refused. **The three visits the fault used are why the limit was reached.** What the run would have done next without the fault is
  not known.
- The stop text names the exception gate of visit 3, which had since passed.

**Ruling: it stays a failure in every count; not re-run.** The pre-registration says "A failure outside the agent (CLI, token, tool
server, slot, machine, flow harness) is recorded, re-run once". The words "flow harness" are ambiguous. The planner's reading is that
they mean what runs the agent, not what the agent ships: the constraint writer (`flow/known_constraints.py`) is code of the frozen
commit and runs on every run, so it is part of what the rate measures, from specification to verified bitstream by the whole system.
The round had been counted that way (the other stops on `known_post.xdc` above, and `t2_pdm_vu` r1, are failures), and round 1's
re-runs after a debug-build fault are not a precedent for a re-run at the same commit (that fault hit every Nexys task, and the owner
chose a fix and a new pin). An earlier reason, that the fault had not ended the run, was withdrawn when the records showed it had used
up the visits. The pre-registration also says that a flow fault needing an agent code change stops the set; this one was diagnosed
only after the last run, so nothing was stopped.

The ruling was made on 25 December 2026 (10:27), after `comparison.json` had been written at 10:24 with this run as a failure. The
planner had not opened that file or the run table, but was not blind: it knew this run's result, round 2's own-gates tally (25 of 34)
and round 1's published 24 of 34.

**Sensitivity, chosen after the fact and not a result.** Primary measure with `p6_glitchfree_mux` r3 left out of both rounds: 25 and 25
of 33 pairs, 5 improved, 5 regressed, p 1.0, not separable. With `p3_crc_engine` r1 and r2 left out as well: 24 and 25 of 31 pairs, 5 and
4, p 1.0, not separable. The key secondary has no pilot in it and does not change. The registered figures above are the headline.

## How verified

| Check | Command | Result |
|---|---|---|
| One agent commit, subscription only, one CLI | fields of the 34 `run_record.json` | all `63012fb12`; `apiKeySource` none; endpoints `claude_code`; CLI 2.1.321 (the one-shot document calls record no version, as in round 1) |
| Access-key copy gone | `ls _worktrees/361-round2/.env` | no such file; deleted 25 December 10:18:04 (first copy made 23 December 13:45:23 and deleted 14:53:22; second made 15:55:20) |
| No role reached a hidden or graded file | trace and saved-file audit over the 34 records, every hit read | none; paths with `..` were all refused |
| Constraint files | `check_xdc_safety` from a separate checkout of main (with `d23f9c978`), over 176 files | 63 written outside `build/` (the role-written ones are among them): none flagged. 45 under `build/` flagged (36 debug cores, 2 Vivado files, 7 flow-written `known_post.xdc`), none written by a role |
| Leak gate | `tools/prompts/leak_scan.py` over the records; `agent/tests/test_99_prompts.py` | scan after the last record: 0 files (25 December 10:15); tests pass |
| Comparison | `python3 results/361_rate_round2/compare.py` | the tables above |
| Seven-segment port names (the #503 fault) | tops of `t1_bcd_updown`, `t1_lfsr_dice`, `t2_sevenseg_marquee` | all declare `CA`..`CG`, `DP`, `AN[7:0]`; no `seg` |

## Departures from the pre-registration

- The set was stopped after a result had been seen, and restarted whole (above).
- During the restarted round one redaction pattern was added to the recorder, after the leak gate stopped on a record not yet committed
  (dated note in the pre-registration). No outcome field changed and nothing was re-run.
- `graded.py` was written after the runs. It adds no measure and no test.
- The hand-set stop class was not made, because the failures were not diagnosed (except `p6_glitchfree_mux` r3).
- The derived files (`graded.*`, `comparison.json`, `table.md`, `totals.json`) were made after the key copy was deleted, so they were
  checked by the prompt tests, not by the key-reading scan.

## Illustrative, not measured

The hardware was not touched: every passing run stops at the approval to program the board. A model played the customer. The rates say
nothing about held-out tasks, about `standard` or `strict` requirements, or about requests from real users.

## Known gaps and gotchas

- The flow's change record (`change.baseline.flow.dirty_files` in a run's trace) lists the names of other records in the same worktree,
  in 21 records. No role read it (only one read of a run's own record; no transcript names one of those files). Names only; to be fixed
  later.
- `p3_crc_engine` and the stage 0 failures are not diagnosed.
- The site is not rebuilt. Its build stops when a second set of rate records appears, until the dated judgement on the home page is
  reread; that rereading is left to the coordinating session.
- 34 runs can only confirm a change of about 30 points or more.

## Follow-ups

1. Flow: take one period per clock when a pin carries several clocks (`min()` over `get_property PERIOD` of a list).
2. Flow: the visit-limit stop text should not quote a gate that has since passed.
3. Flow: keep other records' names out of the change record.
4. Diagnose `p3_crc_engine` r1 and r2 (EXC-IGNORED on the flow's LED false path), and the three stage 0 stops.
5. Run the same-week control (brief 364) before attributing any difference.

## What the process taught us

- A pre-registration's re-run clause should name which code counts as outside the agent. "Flow harness" could be read two ways.
- A check of a fault's effect has to follow the visit counters, not only the last gate: the stop text was stale.
- A note built from board data is read by every role; a label that is not a port name cost a restart.

## Know-how candidates

- A mux output carrying several generated clocks makes `get_property PERIOD [get_clocks -of_objects ...]` return a list, which `min()`
  rejects (Common 17-1548).
- `IBUFDS_GTE4.O` drives only the transceiver; fabric use goes through `ODIV2` and `BUFG_GT` (REQP-1929, Route 35-54).

## Course impact

Possible example for a constraints lesson: clocks on a BUFGCTRL output, and why a constraint should name the clock it means.

## How to explain this in an interview

"I repeated a fixed set of 34 agent runs on one frozen version and compared them pair by pair with the earlier round. Neither measure
moved enough to tell apart, so I reported that, together with the restart, a flow bug that cost one run, and the control not yet run."
