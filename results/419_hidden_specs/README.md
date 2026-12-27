# The development tasks' hidden specifications, read against their public requests (briefs 418, 419 and 423)

Each task has a public request (`spec.md`) and a hidden specification, from which the simulated customer answers the agent's questions and which the
hidden tests follow. This record says where the two disagreed and what was done. The hidden specification contradicted the public request in 5 of 22 tasks.

**No recorded run is rescored.** Rounds 1 and 2 of the success-rate set ([333](../333_rate_baseline/README.md), [361](../361_rate_round2/README.md)) were run
and graded on the files as they were before 2026-12-26, and their published counts stand.

## Records

| File | Holds |
|---|---|
| `kept_designs.json` | One row for each kept design: its recorded hidden-test count, its count under the corrected tests, and the tests it fails |

## Which tasks

22 = the 16 development tasks of the fixed set and its 6 pilots:

- `t1_bcd_updown`, `t1_debounce_bank`, `t1_elevator_fsm`, `t1_gray_stepper`, `t1_lfsr_dice`, `t1_pattern_sequencer`, `t1_press_classifier`, `t1_sync_fifo_regs`
- `t2_adt7420_alarm`, `t2_i2c_cmd_master`, `t2_i2c_scanner`, `t2_pdm_vu`, `t2_qspi_sfdp`, `t2_sevenseg_marquee`, `t2_spi_master_modes`, `t2_vga_sprite`
- `p1_clkmeter`, `p2_bram_rom`, `p3_crc_engine`, `p4_fir_dsp`, `p5_async_fifo`, `p6_glitchfree_mux`

## The contradictions

| Task | The request | The hidden specification said | Now |
|---|---|---|---|
| `p2_bram_rom` | "Afterwards the RAM must hold all zeros" | all-zero background, then all-one: the RAM ends all ones | order corrected |
| `t1_gray_stepper` | a press "gives one step of its own" in automatic mode | a press on the clock of an automatic step gives one step in all | two steps; new test |
| `t1_lfsr_dice` | "Each press of BTNC [...] rolls a number" | a press during a burst of steps is lost | held, then rolls; test rewritten |
| `t1_pattern_sequencer` | "CPU_RESETN resets everything" | the sixteen entries are not changed by reset | reset clears them; new test |
| `t2_i2c_cmd_master` | "equal high and low halves" | the high half is longer by the 2 to 3 clocks of seeing the line high | left: minor, and the test accepts both |

The changes, their checks and the new digests are in [AMENDMENTS.md](../../benchmark/AMENDMENTS.md) (entries of 2026-12-26). The same entries loosen three
points where a test was stricter than the request (`t1_elevator_fsm`, `t1_pattern_sequencer`, `t2_pdm_vu`).

## How it was found

By reading: the requirements were listed from `spec.md` before anything under `hidden/` was opened, then each statement of the hidden specification was given
a verdict (same, left open by the request, against it, unsure). Doubtful points were simulated with a changed reference. The gray-stepper case was found
first, in brief 418; the other tasks were then read the same way.

## The kept designs under the corrected tests (`kept_designs.json`)

For information only. The designs kept from rounds 1 and 2 for the tasks with a new, rewritten or loosened test were run through today's hidden tests under
Icarus. `t2_pdm_vu` is not among them: neither round kept a design for it.

| Task | Round | Recorded then | Corrected tests | Fails |
|---|---|---|---|---|
| `t1_elevator_fsm` | 1 | 4 of 9 | 9 of 9 | none |
| `t1_elevator_fsm` | 2 | 4 of 9 | 9 of 9 | none |
| `t1_gray_stepper` | 1 | 9 of 9 | 10 of 10 | none |
| `t1_gray_stepper` | 2 | 9 of 9 | 9 of 10 | `test_press_on_automatic_step` |
| `t1_lfsr_dice` | 1 | 11 of 11 | 10 of 11 | `test_press_held_during_burst` |
| `t1_lfsr_dice` | 2 | 11 of 11 | 10 of 11 | `test_press_held_during_burst` |
| `t1_pattern_sequencer` | 1 | 11 of 11 | 11 of 12 | `test_reset_while_playing` |
| `t1_pattern_sequencer` | 2 | 5 of 11 | 6 of 12 | `test_loop_playback`, `test_one_shot_holds_last`, `test_zero_duration_is_256`, `test_start_is_from_entry_zero`, `test_reset_while_playing`, `test_random_program` |

The elevator designs failed 5 of 9 tests in both rounds on one clock of delay that the request does not forbid.

With all the corrected tests, run on these kept designs in one simulator, 6 and 5 of 16 development tasks would pass their own checks and every hidden test in
rounds 1 and 2, not the recorded 7 and 6: the elevator comes in in both, the dice and the sequencer drop out in round 1, the dice and the stepper in round 2.
No round is rescored.

## Reproduce

One design, from the repository root (needs Icarus Verilog and cocotb):

```bash
python benchmark/tools/run_task.py benchmark/tasks/t1_gray_stepper \
    --rtl results/361_rate_round2/records/t1_gray_stepper_r1/design/rtl --sim icarus --tag kept
```

## Known gaps and limits

- The verdicts are a reading; another reader could find more or fewer.
- Only the development tasks and pilots were read. Nothing is said here about the tasks kept aside.
- One simulator and one seed for each kept design.
