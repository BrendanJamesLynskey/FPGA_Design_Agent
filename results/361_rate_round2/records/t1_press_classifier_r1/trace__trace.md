# Traceability matrix: t1_press_classifier_r1

Generated 2026-12-23T22:13:16Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `a3ac9fe65126` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** BTNC is accepted at a new level only after it is stable for DEBOUNCE_CYCLES clocks. | - | simulation | press_bench.test_debounce_window (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | press_bench.test_debounce_window (replan formal->simulation): pass | pass |  |
| **REQ-02** A press released after at least LONG_CYCLES clocks of debounced hold is classed LONG. | - | simulation | press_bench.test_press_classification (tag): pass; press_bench.test_length_sweep (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | press_bench.test_length_sweep (replan formal->simulation): pass | pass |  |
| **REQ-03** A press released after fewer than LONG_CYCLES clocks of debounced hold is classed SHORT. | - | simulation | press_bench.test_press_classification (tag): pass; press_bench.test_length_sweep (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | press_bench.test_length_sweep (replan formal->simulation): pass | pass |  |
| **REQ-04** No count or LED[1:0] changes while the debounced level is high. | - | simulation | press_bench.test_hold_stable (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | press_bench.test_hold_stable (replan formal->simulation): pass | pass |  |
| **REQ-05** Each SHORT press adds 1 to SHORT_COUNT. | - | simulation | press_bench.test_press_classification (tag): pass; press_bench.test_count_wrap (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** Each LONG press adds 1 to LONG_COUNT. | - | simulation | press_bench.test_press_classification (tag): pass; press_bench.test_count_wrap (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** LAST is floor(H / TICK_CYCLES) where H is the number of clocks with the debounced level at 1 during the press. | - | simulation | press_bench.test_length_sweep (tag): pass; press_bench.test_saturation (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** LED[0] toggles on every SHORT press. | t1_press_classifier_top | simulation | press_bench.test_press_classification (tag): pass; press_bench.test_random_traffic (tag): pass | pass | C_led0_on (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** LED[1] toggles on every LONG press. | t1_press_classifier_top | simulation | press_bench.test_press_classification (tag): pass; press_bench.test_random_traffic (tag): pass | pass | C_led1_on (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** LED[15:8] equal the low byte of SHORT_COUNT. | t1_press_classifier_top | simulation | press_bench.test_press_classification (tag): pass; press_bench.test_count_wrap (tag): pass; press_bench.test_random_traffic (tag): pass | pass | C_count_byte_nonzero (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** LED[7:2] are 0. | t1_press_classifier_top | simulation | press_bench.test_press_classification (tag): pass | pass | A_led_mid_off (pass) |
|  |  | formal | press_bench.test_press_classification (replan formal->simulation): pass | pass |  |
| **REQ-12** CPU_RESETN low sets every register to its reset value. | t1_press_classifier_top | simulation | press_bench.test_reset_and_ids (tag): pass; press_bench.test_reset_behaviour (tag): pass | pass | A_led_after_reset (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** SHORT_COUNT is readable over the test shell at 115200 baud. | - | simulation | press_bench.test_press_classification (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13B** LONG_COUNT is readable over the test shell at 115200 baud. | - | simulation | press_bench.test_press_classification (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** A shell write to SHORT_COUNT clears it to 0. | - | simulation | press_bench.test_write_clear (tag): pass | pass | - |
| **REQ-14B** A shell write to LONG_COUNT clears it to 0. | - | simulation | press_bench.test_write_clear (tag): pass | pass | - |
| **REQ-15** LAST bits [15:0] are readable over the test shell. | - | simulation | press_bench.test_length_sweep (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15B** LAST bit 16 (LAST_LONG) is 1 after a LONG press and 0 after a SHORT press. | - | simulation | press_bench.test_press_classification (tag): pass; press_bench.test_length_sweep (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** STATUS bit 0 is the debounced BTNC level. | - | simulation | press_bench.test_hold_stable (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16B** STATUS bit 1 is LED[0]. | - | simulation | press_bench.test_press_classification (tag): pass; press_bench.test_hold_stable (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16C** STATUS bit 2 is LED[1]. | - | simulation | press_bench.test_press_classification (tag): pass; press_bench.test_hold_stable (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** The design ID reads "PRSC". | - | simulation | press_bench.test_reset_and_ids (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** The top module is named t1_press_classifier_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-18B** The top module has parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, DEBOUNCE_CYCLES, LONG_CYCLES, TICK_CYCLES. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-19** The design meets timing at 100 MHz on the nexys_a7_100t. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-20** CPU_RESETN is active low. | - | simulation | press_bench.test_reset_and_ids (tag): pass; press_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-20B** CPU_RESETN is the only reset. | - | simulation | press_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-21** CPU_RESETN assertion clears the registers at once without a clock edge. | - | simulation | press_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-22** CPU_RESETN release is synchronised to CLK100MHZ. | - | simulation | press_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-23** The shell register map is SHORT_COUNT 0x00, LONG_COUNT 0x01, LAST 0x02, STATUS 0x03. | - | simulation | press_bench.test_reset_and_ids (tag): pass | pass | - |
| **REQ-24** Offsets 0x04-0x7F read 0. | - | simulation | press_bench.test_reset_and_ids (tag): pass | pass | - |
| **REQ-25** Writes to RO registers are ignored. | - | simulation | press_bench.test_write_clear (tag): pass | pass | - |
| **REQ-25B** Writes to unmapped offsets are ignored. | - | simulation | press_bench.test_write_clear (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-26** DEBOUNCE_CYCLES is 1000000 on the board. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-27** LAST saturates at 0xFFFF. | - | simulation | press_bench.test_saturation (tag): pass | pass | - |
|  |  | formal | press_bench.test_saturation (replan formal->simulation): pass | pass |  |
| **REQ-28** SHORT_COUNT wraps at 65536. | - | simulation | press_bench.test_count_wrap (tag): pass | pass | - |
| **REQ-29** LONG_COUNT wraps at 65536. | - | simulation | press_bench.test_count_wrap (tag): pass | pass | - |

Artefacts: 15 (15 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-23T21:48:20Z: text changed none; evidence changed none; stale none; added none; removed none.
