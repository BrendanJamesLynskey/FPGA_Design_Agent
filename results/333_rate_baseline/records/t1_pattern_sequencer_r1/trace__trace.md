# Traceability matrix: t1_pattern_sequencer_r1

Generated 2026-12-22T05:35:20Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `7ae9eb8be45d` (dirty tree); knowledge-bank pin `eaf6794`; 28 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The sequencer stores 16 entries, each with a 16-bit PATTERN. | - | simulation | pseq_bench.test_powerup_and_id (tag): pass; pseq_bench.test_entry_rw (tag): pass; pseq_bench.test_playback_loop (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-02** Each entry stores an 8-bit DUR counted in ticks of TICK_CYCLES clocks. | - | simulation | pseq_bench.test_powerup_and_id (tag): pass; pseq_bench.test_entry_rw (tag): pass; pseq_bench.test_playback_loop (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-03** DUR = 0 gives a step duration of 256 ticks. | - | simulation | pseq_bench.test_dur_zero_256 (tag): pass | pass | - |
| **REQ-04** Each entry is shown for DUR ticks of TICK_CYCLES clocks. | - | simulation | pseq_bench.test_playback_loop (tag): pass; pseq_bench.test_dur_zero_256 (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-05** A LENGTH write of 1 to 16 sets the number of entries played. | - | simulation | pseq_bench.test_length_reg (tag): pass; pseq_bench.test_length_midrun (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** A LENGTH write of 0 or 17 to 31 is ignored. | - | simulation | pseq_bench.test_length_reg (tag): pass; pseq_bench.test_pause_debounce (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | pseq_bench.test_length_reg (replan formal->simulation): pass | pass |  |
| **REQ-07** A changed LENGTH takes effect at the next entry end. | - | simulation | pseq_bench.test_length_midrun (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** In loop mode the sequence returns to entry 0 after the last entry. | - | simulation | pseq_bench.test_playback_loop (tag): pass; pseq_bench.test_length_midrun (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-09** In loop mode LOOPS increments by 1 at the end of the last entry. | - | simulation | pseq_bench.test_playback_loop (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-10** In one-shot mode LOOPS increments by 1 at the end of the last entry. | - | simulation | pseq_bench.test_dur_zero_256 (tag): pass; pseq_bench.test_oneshot_done_restart (tag): pass; pseq_bench.test_start_while_running (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** In one-shot mode playback stops with DONE = 1 after the last entry. | - | simulation | pseq_bench.test_dur_zero_256 (tag): pass; pseq_bench.test_oneshot_done_restart (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-12** A CTRL write with RUN = 1 while idle sets INDEX to 0. | - | simulation | pseq_bench.test_playback_loop (tag): pass; pseq_bench.test_stop (tag): pass; pseq_bench.test_pause_debounce (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | pseq_bench.test_stop (replan formal->simulation): pass | pass |  |
| **REQ-13** A CTRL write with RUN = 1 while running does not restart the show from entry 0. | - | simulation | pseq_bench.test_start_while_running (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-14** A START does not clear LOOPS. | - | simulation | pseq_bench.test_oneshot_done_restart (tag): pass; pseq_bench.test_start_while_running (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-15** A CTRL write with RUN = 0 sets RUN, PAUSED and DONE to 0. | - | simulation | pseq_bench.test_oneshot_done_restart (tag): pass; pseq_bench.test_stop (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-16** A CTRL write with RUN = 0 sets LED to 0. | - | simulation | pseq_bench.test_stop (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-17** BTNC is accepted only after DEBOUNCE_CYCLES stable clocks. | - | simulation | pseq_bench.test_pause_debounce (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | pseq_bench.test_pause_debounce (replan formal->simulation): pass | pass |  |
| **REQ-18** Each debounced BTNC press toggles PAUSED while RUN is 1 and DONE is 0. | - | simulation | pseq_bench.test_oneshot_done_restart (tag): pass; pseq_bench.test_pause_debounce (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** A pattern write to the entry being shown changes LED 1 clock after the write is accepted. | - | simulation | pseq_bench.test_live_edit (tag): pass | pass | - |
| **REQ-20** CPU_RESETN is active-low, asserted asynchronously, released synchronously to CLK100MHZ. | - | simulation | pseq_bench.test_reset_behaviour (tag): pass; pseq_bench.test_reset_async_glitch (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-21** Reset sets RUN, PAUSED and DONE to 0. | - | simulation | pseq_bench.test_powerup_and_id (tag): pass; pseq_bench.test_stop (tag): pass; pseq_bench.test_reset_behaviour (tag): pass; pseq_bench.test_reset_async_glitch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** Reset sets ONESHOT to 0, LENGTH to 4, INDEX to 0 and LOOPS to 0. | - | simulation | pseq_bench.test_powerup_and_id (tag): pass; pseq_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-23** Reset sets LED to 0. | - | simulation | pseq_bench.test_powerup_and_id (tag): pass; pseq_bench.test_reset_behaviour (tag): pass; pseq_bench.test_reset_async_glitch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** Reset leaves the sixteen entries unchanged, they power up 0. | - | simulation | pseq_bench.test_powerup_and_id (tag): pass; pseq_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-25** The shell writes ENTRY0 to ENTRY15 PATTERN and DUR over UART at 115200 baud. | - | simulation | pseq_bench.test_entry_rw (tag): pass; pseq_bench.test_playback_loop (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** The shell writes LENGTH at offset 0x01 and CTRL at offset 0x00 with ONESHOT in bit 1. | - | simulation | pseq_bench.test_length_reg (tag): pass; pseq_bench.test_playback_loop (tag): pass; pseq_bench.test_start_while_running (tag): pass; pseq_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** STATUS at offset 0x03 reads RUN in bit 0, PAUSED in bit 1, DONE in bit 2. | - | simulation | pseq_bench.test_powerup_and_id (tag): pass; pseq_bench.test_unmapped_and_ro (tag): pass; pseq_bench.test_playback_loop (tag): pass; pseq_bench.test_oneshot_done_restart (tag): pass; pseq_bench.test_stop (tag): pass; pseq_bench.test_pause_debounce (tag): pass; pseq_bench.test_reset_behaviour (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-28** INDEX at offset 0x02 reads the entry playing in bits 3 to 0. | - | simulation | pseq_bench.test_powerup_and_id (tag): pass; pseq_bench.test_unmapped_and_ro (tag): pass; pseq_bench.test_playback_loop (tag): pass; pseq_bench.test_oneshot_done_restart (tag): pass; pseq_bench.test_stop (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29** LOOPS at offset 0x04 reads the 16-bit count of passes completed. | - | simulation | pseq_bench.test_powerup_and_id (tag): pass; pseq_bench.test_unmapped_and_ro (tag): pass; pseq_bench.test_playback_loop (tag): pass; pseq_bench.test_dur_zero_256 (tag): pass; pseq_bench.test_oneshot_done_restart (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-30** Offsets 0x05-0x0F and 0x20-0x7F read 0. | - | simulation | pseq_bench.test_unmapped_and_ro (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-31** A write to an unmapped offset changes no register. | - | simulation | pseq_bench.test_unmapped_and_ro (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-38** A write to an RO register changes no register. | - | simulation | pseq_bench.test_unmapped_and_ro (tag): pass; pseq_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-32** The design ID reads as PSEQ. | - | simulation | pseq_bench.test_powerup_and_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** The top module is named t1_pattern_sequencer_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-34** The top module has parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, DEBOUNCE_CYCLES, TICK_CYCLES. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-35** TIMEOUT_CYCLES is 100000. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-36** Port names match the board master XDC. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-37** The design meets timing at 100 MHz with worst setup slack of 0 ns or more. | - | analysis | post_route:setup (testplan proof): pass | pass | - |

Artefacts: 16 (16 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-22T05:18:25Z: text changed none; evidence changed none; stale none; added none; removed none.
