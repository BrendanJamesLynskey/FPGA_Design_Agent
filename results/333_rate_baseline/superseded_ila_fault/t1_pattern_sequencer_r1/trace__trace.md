# Traceability matrix: t1_pattern_sequencer_r1

Generated 2026-12-21T19:39:16Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `cb174ae316f7` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The entry table holds 16 entries, each with a 16-bit PATTERN. | - | simulation | pseq_bench.test_register_map (tag): pass | pass | - |
| **REQ-02** Each entry has an 8-bit DUR field, so the largest directly written value is 255. | - | simulation | pseq_bench.test_register_map (tag): pass; pseq_bench.test_dur_boundaries (tag): pass | pass | - |
| **REQ-03** Each entry is shown for DUR x TICK_CYCLES clocks. | - | simulation | pseq_bench.test_loop_playback (tag): pass; pseq_bench.test_dur_boundaries (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-04** DUR = 0 is shown for 256 x TICK_CYCLES clocks. | - | simulation | pseq_bench.test_dur_boundaries (tag): pass | pass | - |
| **REQ-05** No step lasts more than 256 x TICK_CYCLES clocks. | - | simulation | pseq_bench.test_loop_playback (tag): pass; pseq_bench.test_dur_boundaries (tag): pass | pass | - |
|  |  | formal | pseq_bench.test_dur_boundaries (replan formal->simulation): pass | pass |  |
| **REQ-06** A CTRL write with RUN = 1 while stopped begins at entry 0. | - | simulation | pseq_bench.test_loop_playback (tag): pass; pseq_bench.test_once_mode (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | pseq_bench.test_loop_playback (replan formal->simulation): pass | pass |  |
| **REQ-07** A CTRL write with RUN = 1 while stopped sets PAUSED = 0. | - | simulation | pseq_bench.test_pause_debounce (tag): pass | pass | - |
| **REQ-08** A CTRL write with RUN = 1 while stopped sets DONE = 0. | - | simulation | pseq_bench.test_once_mode (tag): pass | pass | - |
| **REQ-09** In loop mode the sequence returns to entry 0 after entry LENGTH-1. | - | simulation | pseq_bench.test_loop_playback (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-10** In once mode the sequence stops on entry LENGTH-1 with DONE = 1. | - | simulation | pseq_bench.test_dur_boundaries (tag): pass; pseq_bench.test_once_mode (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** In once mode LED holds the PATTERN of entry LENGTH-1 while DONE = 1. | - | simulation | pseq_bench.test_dur_boundaries (tag): pass; pseq_bench.test_once_mode (tag): pass | pass | - |
| **REQ-12** LOOPS increments by 1 at the end of entry LENGTH-1 in loop mode. | - | simulation | pseq_bench.test_loop_playback (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-13** LOOPS becomes 1 at the end of the single pass in once mode. | - | simulation | pseq_bench.test_dur_boundaries (tag): pass; pseq_bench.test_once_mode (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-14** LED is 0 while RUN = 0 with DONE = 0. | - | simulation | pseq_bench.test_powerup_reset_values (tag): pass; pseq_bench.test_loop_playback (tag): pass | pass | - |
|  |  | formal | pseq_bench.test_loop_playback (replan formal->simulation): pass | pass |  |
| **REQ-15** LED is 0 before the first start. | - | simulation | pseq_bench.test_powerup_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** LED is 0 after a CTRL write with RUN = 0. | - | simulation | pseq_bench.test_loop_playback (tag): pass; pseq_bench.test_once_mode (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-17** BTNC is debounced for DEBOUNCE_CYCLES clocks before it is accepted. | - | simulation | pseq_bench.test_pause_debounce (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** Each debounced BTNC press toggles PAUSED. | - | simulation | pseq_bench.test_pause_debounce (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** A write to the PATTERN of the playing entry changes LED within 2 clocks. | - | simulation | pseq_bench.test_live_update (tag): pass | pass | - |
| **REQ-20** CPU_RESETN is active low. | - | simulation | pseq_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-21** CPU_RESETN is an input on pin C12. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-22** Reset sets RUN, PAUSED, DONE to 0. | - | simulation | pseq_bench.test_powerup_reset_values (tag): pass; pseq_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-23** Reset sets ONESHOT, INDEX, LOOPS, LED to 0. | - | simulation | pseq_bench.test_powerup_reset_values (tag): pass; pseq_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** Reset sets LENGTH to 4. | - | simulation | pseq_bench.test_powerup_reset_values (tag): pass; pseq_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** Reset leaves the sixteen entries unchanged. | - | simulation | pseq_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-26** After configuration the sixteen entries read 0. | - | simulation | pseq_bench.test_powerup_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** CTRL reads 0 after reset. | - | simulation | pseq_bench.test_powerup_reset_values (tag): pass; pseq_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-28** The shell at 115200 baud writes the entry fields PATTERN, DUR. | - | simulation | pseq_bench.test_register_map (tag): pass; pseq_bench.test_live_update (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29** The shell writes LENGTH. | - | simulation | pseq_bench.test_length_unmapped_ro (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-30** The shell writes the CTRL register (bit 0 RUN, bit 1 ONESHOT). | - | simulation | pseq_bench.test_loop_playback (tag): pass; pseq_bench.test_once_mode (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** INDEX reads the entry playing. | - | simulation | pseq_bench.test_loop_playback (tag): pass; pseq_bench.test_once_mode (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-32** STATUS bits [2:0] read RUN, PAUSED, DONE. | - | simulation | pseq_bench.test_loop_playback (tag): pass; pseq_bench.test_once_mode (tag): pass; pseq_bench.test_pause_debounce (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** LOOPS reads the number of completed passes in bits 15:0. | - | simulation | pseq_bench.test_loop_playback (tag): pass; pseq_bench.test_once_mode (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-34** Register offsets are CTRL 0x00, LENGTH 0x01, INDEX 0x02, STATUS 0x03, LOOPS 0x04, ENTRY0 0x10, entries 1..15 at 0x11..0x1F. | - | simulation | pseq_bench.test_register_map (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-35** Offsets 0x05-0x0F read 0. | - | simulation | pseq_bench.test_length_unmapped_ro (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-36** Writes to RO registers are ignored. | - | simulation | pseq_bench.test_length_unmapped_ro (tag): pass; pseq_bench.test_once_mode (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-37** The design ID "PSEQ" is a constant (design_id), not a register. | - | simulation | pseq_bench.test_length_unmapped_ro (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-38** The top module is named t1_pattern_sequencer_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-39** The top has the parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, DEBOUNCE_CYCLES, TICK_CYCLES. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-40** Top-level ports use the names of the board master XDC. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-41** Offsets 0x20-0x7F read 0. | - | simulation | pseq_bench.test_length_unmapped_ro (tag): pass | pass | - |
| **REQ-42** Writes to offsets 0x05-0x0F are ignored. | - | simulation | pseq_bench.test_length_unmapped_ro (tag): pass | pass | - |
| **REQ-43** Writes to offsets 0x20-0x7F are ignored. | - | simulation | pseq_bench.test_length_unmapped_ro (tag): pass | pass | - |
| **REQ-44** A LENGTH write of 0 or 17..31 leaves LENGTH unchanged. | - | simulation | pseq_bench.test_length_unmapped_ro (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-45** CPU_RESETN assertion resets the design asynchronously. | - | simulation | pseq_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-46** CPU_RESETN release is synchronised to CLK100MHZ. | - | simulation | pseq_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |

Artefacts: 10 (10 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T19:39:15Z: text changed none; evidence changed none; stale none; added none; removed none.
