# Traceability matrix: t1_lfsr_dice_r1

Generated 2026-12-22T04:03:07Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `7ae9eb8be45d` (dirty tree); knowledge-bank pin `eaf6794`; 31 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The design is a dice on the Nexys A7-100T driven by a 16-bit Galois LFSR. | - | simulation | t1_dice_bench.test_lfsr_step_algorithm (tag): pass; t1_dice_bench.test_button_roll (tag): pass | pass | - |
| **REQ-02** A BTNC level change shorter than DEBOUNCE_CYCLES clocks causes no roll. | - | simulation | t1_dice_bench.test_button_debounce (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-03** Each debounced BTNC press steps the LFSR exactly once. | - | simulation | t1_dice_bench.test_button_roll (tag): pass; t1_dice_bench.test_button_debounce (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** Each press rolls (state mod 6) + 1, a value from 1 to 6, using the state after the step. | - | simulation | t1_dice_bench.test_zero_state_rule (tag): pass; t1_dice_bench.test_button_roll (tag): pass; t1_dice_bench.test_display_digits (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_dice_bench.test_zero_state_rule (replan formal->simulation): pass | pass |  |
| **REQ-05** The ROLL value shows on the rightmost 7-segment digit AN[0]. | - | simulation | t1_dice_bench.test_display_digits (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-06** Digits AN[7:1] stay dark. | - | simulation | t1_dice_bench.test_display_digits (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-07** Each display digit is lit for 2^REFRESH_BITS clocks. | - | simulation | t1_dice_bench.test_display_digits (tag): pass | pass | - |
| **REQ-08** The TAPS register resets to 0xB400 (46080). | - | simulation | t1_dice_bench.test_reset_values (tag): pass; t1_dice_bench.test_lfsr_step_algorithm (tag): pass; t1_dice_bench.test_reset_during_burst (tag): pass | pass | - |
| **REQ-09** A write to SEED loads the LFSR state with wdata[15:0]. | - | simulation | t1_dice_bench.test_register_access (tag): pass; t1_dice_bench.test_seed_write (tag): pass; t1_dice_bench.test_seed_ends_burst (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-10** A STEP write of n starts a burst of n = wdata[15:0] LFSR steps, one per clock, from the next clock. | - | simulation | t1_dice_bench.test_lfsr_step_algorithm (tag): pass; t1_dice_bench.test_step_burst (tag): pass; t1_dice_bench.test_step_rate_and_readback (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** A STEP burst leaves ROLL, HISTORY and ROLLS unchanged. | - | simulation | t1_dice_bench.test_lfsr_step_algorithm (tag): pass; t1_dice_bench.test_step_burst (tag): pass; t1_dice_bench.test_button_during_burst (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-12** The LFSR state is never 0 after reset, a SEED write or any step. | - | formal | t1_dice_bench.test_random_traffic (replan formal->simulation): pass | pass | - |
|  |  | simulation | t1_dice_bench.test_seed_write (tag): pass; t1_dice_bench.test_zero_state_rule (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass |  |
| **REQ-13** A SEED write of 0 loads the state 0x0001. | - | simulation | t1_dice_bench.test_seed_write (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-14** A step whose result would be 0 sets the state to 0x0001. | - | simulation | t1_dice_bench.test_zero_state_rule (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_dice_bench.test_zero_state_rule (replan formal->simulation): pass | pass |  |
| **REQ-15** The behaviour with TAPS = 0 is not specified by the zero-state rule. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-16** HISTORY holds the last four rolls, newest in bits [3:0]. | - | simulation | t1_dice_bench.test_button_roll (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-17** ROLLS increments by 1 on each button roll. | - | simulation | t1_dice_bench.test_button_roll (tag): pass; t1_dice_bench.test_rolls_wrap (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-18** CPU_RESETN low sets STATE and SEED to 0xACE1. | - | simulation | t1_dice_bench.test_reset_values (tag): pass; t1_dice_bench.test_reset_during_burst (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_dice_bench.test_reset_values (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** CPU_RESETN low sets ROLL, HISTORY and ROLLS to 0. | - | simulation | t1_dice_bench.test_reset_values (tag): pass; t1_dice_bench.test_reset_during_burst (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-20** CPU_RESETN low clears any STEP burst. | - | simulation | t1_dice_bench.test_reset_values (tag): pass; t1_dice_bench.test_reset_during_burst (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-21** CPU_RESETN low darkens the display. | - | simulation | t1_dice_bench.test_reset_values (tag): pass; t1_dice_bench.test_reset_during_burst (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** CPU_RESETN is an active low input, asserted asynchronously and synchronised to CLK100MHZ. | - | simulation | t1_dice_bench.test_reset_during_burst (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-23** The test shell reads STATE, ROLL, HISTORY and ROLLS over USB-UART at 115200 baud. | - | simulation | t1_dice_bench.test_reset_values (tag): pass; t1_dice_bench.test_design_id (tag): pass; t1_dice_bench.test_button_roll (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** The test shell writes SEED, TAPS and STEP over USB-UART at 115200 baud. | - | simulation | t1_dice_bench.test_register_access (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** The register map has STATE at 0x00, SEED 0x01, TAPS 0x02, ROLL 0x03, HISTORY 0x04, STEP 0x05, ROLLS 0x06 with the access and reset values of the registers section. | - | simulation | t1_dice_bench.test_reset_values (tag): pass; t1_dice_bench.test_register_access (tag): pass | pass | - |
| **REQ-26** Offsets 0x07 to 0x7F read 0. | - | simulation | t1_dice_bench.test_register_access (tag): pass | pass | - |
| **REQ-27** A read of STEP returns the steps left, 0 when idle. | - | simulation | t1_dice_bench.test_reset_values (tag): pass; t1_dice_bench.test_step_burst (tag): pass; t1_dice_bench.test_step_rate_and_readback (tag): pass; t1_dice_bench.test_seed_ends_burst (tag): pass | pass | - |
| **REQ-28** A SEED write ends any running burst. | - | simulation | t1_dice_bench.test_seed_ends_burst (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-29** A button press during a STEP burst causes no step. | - | simulation | t1_dice_bench.test_button_during_burst (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-30** The design ID reads as the string DICE. | - | simulation | t1_dice_bench.test_design_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** The top module is named t1_lfsr_dice_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-32** Top-level ports carry the names of the board master XDC. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-33** CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, DEBOUNCE_CYCLES and REFRESH_BITS are top-level parameters. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-34** DEBOUNCE_CYCLES defaults to 1000000. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-35** REFRESH_BITS defaults to 17. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-36** ROLLS wraps from 65535 to 0 at 16 bits. | - | simulation | t1_dice_bench.test_rolls_wrap (tag): pass | pass | - |
| **REQ-37** Writes to offsets 0x07 to 0x7F are ignored. | - | simulation | t1_dice_bench.test_register_access (tag): pass | pass | - |
| **REQ-38** Writes to RO registers are ignored. | - | simulation | t1_dice_bench.test_register_access (tag): pass | pass | - |
| **REQ-39** A button press during a STEP burst causes no roll. | - | simulation | t1_dice_bench.test_button_during_burst (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-40** A button press during a STEP burst is not held, so no step or roll follows when the burst ends. | - | simulation | t1_dice_bench.test_button_during_burst (tag): pass; t1_dice_bench.test_random_traffic (tag): pass | pass | - |

Artefacts: 17 (17 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-22T03:42:37Z: text changed none; evidence changed none; stale none; added none; removed none.
