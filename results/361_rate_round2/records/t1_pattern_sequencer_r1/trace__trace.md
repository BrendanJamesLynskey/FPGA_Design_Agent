# Traceability matrix: t1_pattern_sequencer_r1

Generated 2026-12-23T22:03:24Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `a3ac9fe65126` (dirty tree); knowledge-bank pin `eaf6794`; 30 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The design holds 16 entries, each with a 16-bit PATTERN and an 8-bit DUR. | - | simulation | t1_pattern_sequencer_bench.test_powerup_defaults (tag): pass; t1_pattern_sequencer_bench.test_playback_loop (tag): pass; t1_pattern_sequencer_bench.test_length_rules (tag): pass; t1_pattern_sequencer_bench.test_register_map (tag): pass | pass | - |
| **REQ-02** Each entry is shown on LED for DUR x TICK_CYCLES clocks. | - | simulation | t1_pattern_sequencer_bench.test_playback_loop (tag): pass; t1_pattern_sequencer_bench.test_dur_zero_and_limits (tag): pass; t1_pattern_sequencer_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-03** DUR = 0 shows the entry for 256 x TICK_CYCLES clocks. | - | simulation | t1_pattern_sequencer_bench.test_dur_zero_and_limits (tag): pass | pass | - |
| **REQ-04** A start command begins playback at entry 0. | - | simulation | t1_pattern_sequencer_bench.test_playback_loop (tag): pass; t1_pattern_sequencer_bench.test_oneshot_done (tag): pass; t1_pattern_sequencer_bench.test_restart_and_stop (tag): pass | pass | - |
|  |  | formal | t1_pattern_sequencer_bench.test_restart_and_stop (replan formal->simulation): pass | pass |  |
| **REQ-05** With ONESHOT = 0 playback returns to entry 0 after entry LENGTH-1. | - | simulation | t1_pattern_sequencer_bench.test_playback_loop (tag): pass; t1_pattern_sequencer_bench.test_length_rules (tag): pass; t1_pattern_sequencer_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** With ONESHOT = 1 playback stops on entry LENGTH-1. | - | simulation | t1_pattern_sequencer_bench.test_oneshot_done (tag): pass; t1_pattern_sequencer_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** With ONESHOT = 1 STATUS bit 2 DONE reads 1 after the last entry has been shown. | - | simulation | t1_pattern_sequencer_bench.test_oneshot_done (tag): pass; t1_pattern_sequencer_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** BTNC is debounced for DEBOUNCE_CYCLES clocks before it is accepted. | - | simulation | t1_pattern_sequencer_bench.test_pause_resume (tag): pass; t1_pattern_sequencer_bench.test_debounce (tag): pass | pass | - |
| **REQ-09** Each debounced BTNC press toggles PAUSED while RUN = 1. | - | simulation | t1_pattern_sequencer_bench.test_pause_resume (tag): pass; t1_pattern_sequencer_bench.test_debounce (tag): pass; t1_pattern_sequencer_bench.test_button_stopped_or_done (tag): pass; t1_pattern_sequencer_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** A debounced BTNC press while RUN = 0 leaves PAUSED unchanged. | - | simulation | t1_pattern_sequencer_bench.test_button_stopped_or_done (tag): pass | pass | - |
| **REQ-11** While PAUSED = 1 the tick counter holds its value. | - | simulation | t1_pattern_sequencer_bench.test_pause_resume (tag): pass | pass | - |
|  |  | formal | t1_pattern_sequencer_bench.test_pause_resume (replan formal->simulation): pass | pass |  |
| **REQ-35** While PAUSED = 1 the prescaler holds its value. | - | simulation | t1_pattern_sequencer_bench.test_pause_resume (tag): pass | pass | - |
|  |  | formal | t1_pattern_sequencer_bench.test_pause_resume (replan formal->simulation): pass | pass |  |
| **REQ-12** A pause adds exactly the clocks between the two presses to the step time. | - | simulation | t1_pattern_sequencer_bench.test_pause_resume (tag): pass | pass | - |
| **REQ-13** A write to the PATTERN of the playing entry changes LED within 2 clocks. | - | simulation | t1_pattern_sequencer_bench.test_pattern_write_live (tag): pass; t1_pattern_sequencer_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-14** CPU_RESETN low sets RUN, PAUSED, DONE, ONESHOT, INDEX and LOOPS to 0. | - | simulation | t1_pattern_sequencer_bench.test_powerup_defaults (tag): pass; t1_pattern_sequencer_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-30** CPU_RESETN low sets LENGTH to 4. | - | simulation | t1_pattern_sequencer_bench.test_powerup_defaults (tag): pass; t1_pattern_sequencer_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** LED is 0 after reset. | - | simulation | t1_pattern_sequencer_bench.test_powerup_defaults (tag): pass; t1_pattern_sequencer_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** The 16 entries are not changed by reset. | - | simulation | t1_pattern_sequencer_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-36** The 16 entries power up as 0. | - | simulation | t1_pattern_sequencer_bench.test_powerup_defaults (tag): pass | pass | - |
| **REQ-17** Registers are accessed over the USB-UART shell at 115200 baud at the offsets of the register map. | - | simulation | t1_pattern_sequencer_bench.test_playback_loop (tag): pass; t1_pattern_sequencer_bench.test_register_map (tag): pass; t1_pattern_sequencer_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** A write of 0 or 17..31 to LENGTH is ignored. | - | simulation | t1_pattern_sequencer_bench.test_length_rules (tag): pass; t1_pattern_sequencer_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-19** Offsets 0x05-0x0F read 0. | - | simulation | t1_pattern_sequencer_bench.test_powerup_defaults (tag): pass; t1_pattern_sequencer_bench.test_register_map (tag): pass | pass | - |
| **REQ-31** Offsets 0x20-0x7F read 0. | - | simulation | t1_pattern_sequencer_bench.test_register_map (tag): pass | pass | - |
| **REQ-37** Writes to offsets 0x05-0x0F are ignored. | - | simulation | t1_pattern_sequencer_bench.test_register_map (tag): pass | pass | - |
| **REQ-38** Writes to offsets 0x20-0x7F are ignored. | - | simulation | t1_pattern_sequencer_bench.test_register_map (tag): pass | pass | - |
| **REQ-20** Writes to RO registers are ignored. | - | simulation | t1_pattern_sequencer_bench.test_register_map (tag): pass | pass | - |
| **REQ-21** STATUS bit 0 reads RUN. | - | simulation | t1_pattern_sequencer_bench.test_playback_loop (tag): pass; t1_pattern_sequencer_bench.test_register_map (tag): pass; t1_pattern_sequencer_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-32** STATUS bit 1 reads PAUSED. | - | simulation | t1_pattern_sequencer_bench.test_pause_resume (tag): pass; t1_pattern_sequencer_bench.test_debounce (tag): pass; t1_pattern_sequencer_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** STATUS bit 2 reads DONE. | - | simulation | t1_pattern_sequencer_bench.test_oneshot_done (tag): pass; t1_pattern_sequencer_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** INDEX reads the entry playing, or the last one played when DONE or stopped. | - | simulation | t1_pattern_sequencer_bench.test_playback_loop (tag): pass; t1_pattern_sequencer_bench.test_oneshot_done (tag): pass; t1_pattern_sequencer_bench.test_restart_and_stop (tag): pass; t1_pattern_sequencer_bench.test_register_map (tag): pass; t1_pattern_sequencer_bench.test_reset_behaviour (tag): pass; t1_pattern_sequencer_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-23** LOOPS is a 16-bit count of completed passes. | - | simulation | t1_pattern_sequencer_bench.test_playback_loop (tag): pass; t1_pattern_sequencer_bench.test_oneshot_done (tag): pass; t1_pattern_sequencer_bench.test_restart_and_stop (tag): pass; t1_pattern_sequencer_bench.test_register_map (tag): pass; t1_pattern_sequencer_bench.test_reset_behaviour (tag): pass; t1_pattern_sequencer_bench.test_random_traffic (tag): pass; t1_pattern_sequencer_bench.test_loops_wrap (tag): pass | pass | - |
| **REQ-24** LOOPS wraps from 65535 to 0. | - | simulation | t1_pattern_sequencer_bench.test_loops_wrap (tag): pass | pass | - |
|  |  | formal | t1_pattern_sequencer_bench.test_loops_wrap (replan formal->simulation): pass | pass |  |
| **REQ-25** The design ID reads the ASCII string PSEQ. | - | simulation | t1_pattern_sequencer_bench.test_design_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** The top module is named t1_pattern_sequencer_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-34** The top module has the parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, DEBOUNCE_CYCLES and TICK_CYCLES. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-27** The design meets timing at 100 MHz on CLK100MHZ. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-28** When DONE = 1 LED shows the PATTERN of the last entry. | - | simulation | t1_pattern_sequencer_bench.test_oneshot_done (tag): pass | pass | - |
| **REQ-29** When RUN = 0 and DONE = 0 LED is 0. | - | simulation | t1_pattern_sequencer_bench.test_powerup_defaults (tag): pass; t1_pattern_sequencer_bench.test_restart_and_stop (tag): pass; t1_pattern_sequencer_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |

Artefacts: 16 (16 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-23T21:47:44Z: text changed none; evidence changed none; stale none; added none; removed none.
