# Traceability matrix: t1_lfsr_dice_r1

Generated 2026-12-21T18:20:48Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `1be09dfe2db1` (dirty tree); knowledge-bank pin `eaf6794`; 28 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The LFSR is a 16-bit Galois LFSR with step S = (S >> 1) ^ (S[0] ? TAPS : 0). | - | simulation | dice_bench.test_lfsr_steps_and_taps (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | dice_bench.test_lfsr_steps_and_taps (replan formal->simulation): pass | pass |  |
| **REQ-02** One debounced press of BTNC steps the LFSR exactly once. | - | simulation | dice_bench.test_roll_button (tag): pass; dice_bench.test_short_press_no_roll (tag): pass; dice_bench.test_roll_to_display_latency (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** A BTNC level shorter than DEBOUNCE_CYCLES clocks gives no roll. | - | simulation | dice_bench.test_short_press_no_roll (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-04** ROLL equals (S mod 6) + 1 with S taken after the step, a value 1 to 6. | - | simulation | dice_bench.test_roll_button (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | dice_bench.test_roll_button (replan formal->simulation): pass | pass |  |
| **REQ-05** Digit 0 (AN[0] low) shows ROLL as the digit 1 to 6 after a roll. | t1_lfsr_dice_top | simulation | dice_bench.test_display (tag): pass; dice_bench.test_roll_to_display_latency (tag): pass | pass | C_digit0_lit (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-06** AN[7:1] are held at 1 so digits 1 to 7 are always dark. | t1_lfsr_dice_top | simulation | dice_bench.test_display (tag): pass | pass | A_an_high_off (pass) |
|  |  | formal | dice_bench.test_display (replan formal->simulation): pass | pass |  |
| **REQ-07** Digit 0 is dark while ROLL = 0 (no roll since reset). | t1_lfsr_dice_top | simulation | dice_bench.test_display (tag): pass | pass | A_dp_off (pass), C_all_dark (pending) |
| **REQ-08** Each display digit is lit for 2^REFRESH_BITS clocks. | - | simulation | dice_bench.test_display (tag): pass | pass | - |
| **REQ-09** TAPS resets to 0xB400. | - | simulation | dice_bench.test_reset_values (tag): pass | pass | - |
| **REQ-10** A SEED write loads S = wdata[15:0] without changing HISTORY or ROLLS. | - | simulation | dice_bench.test_regs_rw_and_ro (tag): pass; dice_bench.test_roll_button (tag): pass; dice_bench.test_seed_and_steps_keep_history (tag): pass; dice_bench.test_seed_write_ends_burst (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** A write of N to STEP steps the LFSR N times without rolling. | - | simulation | dice_bench.test_lfsr_steps_and_taps (tag): pass; dice_bench.test_seed_and_steps_keep_history (tag): pass; dice_bench.test_burst_rate_and_press_in_burst (tag): pass; dice_bench.test_press_burst_window_sweep (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-12** S is never 0 after reset, a SEED write or any step. | - | formal | dice_bench.test_zero_guard (replan formal->simulation): pass | pass | - |
|  |  | simulation | dice_bench.test_lfsr_steps_and_taps (tag): pass; dice_bench.test_zero_guard (tag): pass; dice_bench.test_random_traffic (tag): pass | pass |  |
| **REQ-13** A SEED write of 0 loads S = 0x0001. | - | simulation | dice_bench.test_zero_guard (tag): pass | pass | - |
| **REQ-14** A step that would make S = 0 leaves S = 0x0001. | - | simulation | dice_bench.test_zero_guard (tag): pass | pass | - |
|  |  | formal | dice_bench.test_zero_guard (replan formal->simulation): pass | pass |  |
| **REQ-15** HISTORY holds the last four rolls with the newest in bits [3:0]. | - | simulation | dice_bench.test_roll_button (tag): pass; dice_bench.test_seed_and_steps_keep_history (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-16** ROLLS is 16 bits wide and increments by 1 per roll. | - | simulation | dice_bench.test_roll_button (tag): pass; dice_bench.test_seed_and_steps_keep_history (tag): pass; dice_bench.test_rolls_wrap (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-17** Steps without rolling leave ROLLS unchanged. | - | simulation | dice_bench.test_seed_and_steps_keep_history (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-18** CPU_RESETN is an active-low asynchronous input synchronised to CLK100MHZ. | - | simulation | dice_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-19** Reset sets STATE = SEED = 0xACE1. | - | simulation | dice_bench.test_reset_values (tag): pass; dice_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-20** Reset sets ROLL = HISTORY = ROLLS = 0. | - | simulation | dice_bench.test_reset_values (tag): pass; dice_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-21** The register map has STATE 0x00, SEED 0x01, TAPS 0x02, ROLL 0x03, HISTORY 0x04, STEP 0x05, ROLLS 0x06 with the access and reset values of registers.map. | - | simulation | dice_bench.test_reset_values (tag): pass; dice_bench.test_regs_rw_and_ro (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** Offsets 0x07 to 0x7F read 0. | - | simulation | dice_bench.test_unmapped_offsets (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-23** A press during a step burst gives no step and no roll. | - | simulation | dice_bench.test_burst_rate_and_press_in_burst (tag): pass; dice_bench.test_press_burst_window_sweep (tag): pass | pass | - |
| **REQ-24** The test shell runs at 115200 baud, 8N1, with CLKS_PER_BIT clocks per bit. | - | simulation | dice_bench.test_design_id_and_baud (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** The design ID reads as the string DICE. | - | simulation | dice_bench.test_design_id_and_baud (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** The top module is named t1_lfsr_dice_top with ports named as in the master XDC. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-27** The top module has the parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, DEBOUNCE_CYCLES, REFRESH_BITS. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | simulation | dice_bench.test_top_interface_structural (tag): pass; dice_bench.test_display (tag): pass | pass |  |
| **REQ-28** TIMEOUT_CYCLES defaults to 100000. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-29** REFRESH_BITS defaults to 17. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-30** The design meets timing at 100 MHz with worst setup slack of 0 ns or more. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-31** A write to TAPS changes the taps used by the next step. | - | simulation | dice_bench.test_regs_rw_and_ro (tag): pass; dice_bench.test_lfsr_steps_and_taps (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-32** ROLLS wraps from 65535 to 0. | - | simulation | dice_bench.test_rolls_wrap (tag): pass | pass | - |
| **REQ-33** Writes to offsets 0x07 to 0x7F are ignored. | - | simulation | dice_bench.test_unmapped_offsets (tag): pass | pass | - |
| **REQ-34** Writes to RO registers are ignored. | - | simulation | dice_bench.test_regs_rw_and_ro (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-35** Reset sets TAPS = 0xB400. | - | simulation | dice_bench.test_reset_values (tag): pass; dice_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-36** Reset ends any step burst. | - | simulation | dice_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-37** Reset darkens the display. | - | simulation | dice_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-38** DEBOUNCE_CYCLES defaults to 1000000. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 22 (22 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T18:20:48Z: text changed none; evidence changed none; stale none; added none; removed none.
