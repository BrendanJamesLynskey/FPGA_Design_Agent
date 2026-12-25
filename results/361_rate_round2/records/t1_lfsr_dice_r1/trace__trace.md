# Traceability matrix: t1_lfsr_dice_r1

Generated 2026-12-23T20:38:53Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `c0b15ae46e98` (dirty tree); knowledge-bank pin `eaf6794`; 28 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The LFSR is a 16-bit Galois LFSR. | - | simulation | dice_bench.test_single_press (tag): pass; dice_bench.test_seed_taps_write (tag): pass; dice_bench.test_zero_state_guard (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | dice_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-02** One debounced BTNC press steps the LFSR exactly once. | - | simulation | dice_bench.test_single_press (tag): pass; dice_bench.test_debounce (tag): pass; dice_bench.test_press_during_burst (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-03** Each roll equals (state mod 6) + 1, a value from 1 to 6. | - | simulation | dice_bench.test_single_press (tag): pass; dice_bench.test_history_shift (tag): pass; dice_bench.test_all_roll_values (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | dice_bench.test_all_roll_values (replan formal->simulation): pass | pass |  |
| **REQ-04** The rightmost digit AN[0] shows the last roll. | - | simulation | dice_bench.test_single_press (tag): pass; dice_bench.test_display_timing (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04b** AN[7:1] stay high (off) at all times. | - | simulation | dice_bench.test_reset_defaults (tag): pass; dice_bench.test_display_timing (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** TAPS resets to 0xB400. | - | simulation | dice_bench.test_reset_defaults (tag): pass; dice_bench.test_reset_midrun (tag): pass; dice_bench.test_single_press (tag): pass | pass | - |
| **REQ-05b** A host write to TAPS changes the feedback taps to wdata[15:0]. | - | simulation | dice_bench.test_seed_taps_write (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** A host write of SEED loads the LFSR state with wdata[15:0]. | - | simulation | dice_bench.test_seed_taps_write (tag): pass; dice_bench.test_seed_ends_burst (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** A host STEP write of N steps the LFSR N times with no roll. | - | simulation | dice_bench.test_step_burst (tag): pass; dice_bench.test_step_latency_and_max (tag): pass; dice_bench.test_step_replace (tag): pass; dice_bench.test_press_during_burst (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** The LFSR state is never 0. | - | formal | dice_bench.test_random_traffic (replan formal->simulation): pass | pass | - |
|  |  | simulation | dice_bench.test_seed_taps_write (tag): pass; dice_bench.test_zero_state_guard (tag): pass; dice_bench.test_step_burst (tag): pass; dice_bench.test_random_traffic (tag): pass | pass |  |
| **REQ-08b** A SEED write of 0 loads S = 0x0001. | - | simulation | dice_bench.test_seed_taps_write (tag): pass; dice_bench.test_zero_state_guard (tag): pass | pass | - |
|  |  | formal | dice_bench.test_zero_state_guard (replan formal->simulation): pass | pass |  |
| **REQ-08c** A step that would make S = 0 sets S to 0x0001. | - | simulation | dice_bench.test_zero_state_guard (tag): pass | pass | - |
|  |  | formal | dice_bench.test_zero_state_guard (replan formal->simulation): pass | pass |  |
| **REQ-09** HISTORY holds the last four rolls, newest in bits [3:0], then [7:4], [11:8], oldest in [15:12]. | - | simulation | dice_bench.test_single_press (tag): pass; dice_bench.test_history_shift (tag): pass; dice_bench.test_all_roll_values (tag): pass; dice_bench.test_random_traffic (tag): pass; dice_bench.test_rolls_wrap (tag): pass | pass | - |
| **REQ-10** ROLLS increments by 1 on each roll. | - | simulation | dice_bench.test_single_press (tag): pass; dice_bench.test_debounce (tag): pass; dice_bench.test_history_shift (tag): pass; dice_bench.test_all_roll_values (tag): pass; dice_bench.test_press_during_burst (tag): pass; dice_bench.test_random_traffic (tag): pass; dice_bench.test_rolls_wrap (tag): pass | pass | - |
| **REQ-10b** ROLLS is 16 bits wide. | - | simulation | dice_bench.test_rolls_wrap (tag): pass | pass | - |
| **REQ-10c** ROLLS wraps from 65535 to 0. | - | simulation | dice_bench.test_rolls_wrap (tag): pass | pass | - |
| **REQ-11** CPU_RESETN low sets the LFSR state to 0xACE1. | - | simulation | dice_bench.test_reset_defaults (tag): pass; dice_bench.test_reset_midrun (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11b** CPU_RESETN low sets ROLL to 0. | - | simulation | dice_bench.test_reset_defaults (tag): pass; dice_bench.test_reset_midrun (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11d** CPU_RESETN low sets HISTORY to 0. | - | simulation | dice_bench.test_reset_defaults (tag): pass; dice_bench.test_reset_midrun (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11e** CPU_RESETN low sets ROLLS to 0. | - | simulation | dice_bench.test_reset_defaults (tag): pass; dice_bench.test_reset_midrun (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11c** After reset digit 0 is dark (all AN high in its slot) until the first roll. | - | simulation | dice_bench.test_reset_defaults (tag): pass; dice_bench.test_reset_midrun (tag): pass; dice_bench.test_display_timing (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** The host reads STATE over the test shell at 115200 baud. | - | simulation | dice_bench.test_reset_defaults (tag): pass; dice_bench.test_unmapped_and_ro_writes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12b** The host reads ROLL over the test shell. | - | simulation | dice_bench.test_reset_defaults (tag): pass; dice_bench.test_history_shift (tag): pass; dice_bench.test_single_press (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12c** The host reads HISTORY over the test shell. | - | simulation | dice_bench.test_reset_defaults (tag): pass; dice_bench.test_history_shift (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12d** The host reads ROLLS over the test shell. | - | simulation | dice_bench.test_reset_defaults (tag): pass; dice_bench.test_history_shift (tag): pass; dice_bench.test_rolls_wrap (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** The host writes SEED over the test shell. | - | simulation | dice_bench.test_seed_taps_write (tag): pass; dice_bench.test_seed_ends_burst (tag): pass; dice_bench.test_unmapped_and_ro_writes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13a** The host writes TAPS over the test shell. | - | simulation | dice_bench.test_seed_taps_write (tag): pass; dice_bench.test_unmapped_and_ro_writes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13d** The host writes STEP over the test shell. | - | simulation | dice_bench.test_step_burst (tag): pass; dice_bench.test_step_latency_and_max (tag): pass; dice_bench.test_unmapped_and_ro_writes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13b** A STEP write during a running burst replaces the steps left. | - | simulation | dice_bench.test_step_replace (tag): pass; dice_bench.test_seed_ends_burst (tag): pass | pass | - |
| **REQ-13c** A BTNC press during a step burst causes no step and no roll. | - | simulation | dice_bench.test_press_during_burst (tag): pass; dice_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-14** The design ID register reads DICE. | - | simulation | dice_bench.test_design_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** The top module is t1_lfsr_dice_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-15b** The top module has the parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, DEBOUNCE_CYCLES, REFRESH_BITS. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-16** Each display digit is lit for 2^REFRESH_BITS clocks. | - | simulation | dice_bench.test_display_timing (tag): pass | pass | - |
| **REQ-17** BTNC must be stable for DEBOUNCE_CYCLES clocks to be accepted. | - | simulation | dice_bench.test_debounce (tag): pass | pass | - |

Artefacts: 19 (19 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-23T20:29:55Z: text changed none; evidence changed none; stale none; added none; removed none.
