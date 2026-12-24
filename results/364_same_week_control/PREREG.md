# 364: round 1's agent run again on the same tasks (same-week control): pre-registration

Written and pushed before the first run of this set, and before the comparison of round 2 with round 1 ([361](../361_rate_round2/)) is computed or read. The date of the commit that adds this file is the record of that.

**Known at the time of writing:** round 2 is still running (21 of 34 runs recorded), and the author has seen how single runs of it ended, among them five development tasks that stopped early. The paired comparison has not been run. So this is not blind to round 2.

## Question

If nothing in the agent changes, how many development tasks change their result on a second try? That is the part of any difference between round 1 and round 2 that needs no fix to explain it.

## Freeze

| What | Value |
|---|---|
| Agent code | `0577d90a6a8620b4f0fa2452227c638555b6acff`, the commit of 14 of round 1's 16 development runs. The other two (`t1_debounce_bank`, `t1_press_classifier`) ran at `ad5cce61e`; for them this is a repeat at a commit with the flow-fault fixes made during round 1, and they are marked in every table. |
| Prompts, settings, models, efforts, customer model, CLI, tools, login | Round 1's, as in [333's pre-registration](../333_rate_baseline/PREREG.md); hashes and versions checked before every launch and written in the run records. |
| Recorder and grader | Those of round 2, so that all three sets are read by the same rules. |

## The set

The 16 benchmark v1 development tasks, one run each, on the Nexys A7. No pilot and no held-out task. All of it is development evidence.

- **Part 1, first in the queue:** the nine that failed "both" (own gates and hidden tests) in round 1 as scored again: `t1_debounce_bank`, `t1_elevator_fsm`, `t1_press_classifier`, `t2_adt7420_alarm`, `t2_i2c_cmd_master`, `t2_i2c_scanner`, `t2_pdm_vu`, `t2_sevenseg_marquee`, `t2_vga_sprite`.
- **Part 2:** the seven that passed "both": `t1_bcd_updown`, `t1_gray_stepper`, `t1_lfsr_dice`, `t1_pattern_sequencer`, `t1_sync_fifo_regs`, `t2_qspi_sfdp`, `t2_spi_master_modes`.

If the set has to stop early, what is missing is listed, and a count is given only for a part that is complete.

## Outcomes

Measures are round 2's: "both", and own gates alone. Reported for each, with 95 % Wilson intervals:

1. Part 1: how many of 9 now pass (gained with no change).
2. Part 2: how many of 7 now fail (lost with no change).
3. The control's total of 16 beside round 1's and round 2's.
4. Round 2 against the control, paired by task, exact McNemar, two-sided. **Descriptive:** it is printed with its p value and is not a claim, whatever it shows.

**Expected before the runs:** 2 to 4 of the 9 pass, and 1 or 2 of the 7 fail.

**What it changes.** Round 2's bar and its verdict stay as registered there. If the control gains as many tasks as round 2 does, the report says beside round 2's result that the gain is no larger than a second try gives.

## Not claimed

- With one run per task it cannot separate chance from a change in the model service since round 1.
- 9 and 7 are small: 3 of 9 has an interval of 12 to 65 %.
- Nothing about the pilots, the held-out tasks, or which fix did what.

## Stops

As in round 2: a failure outside the agent is recorded and re-run once, and a second one is NOT RUN with evidence. No run is repeated or dropped for a better result. The usage stop is read before each run. The temporary access-key copy is deleted at the end or at any stop, and both times are logged. No board is touched.
