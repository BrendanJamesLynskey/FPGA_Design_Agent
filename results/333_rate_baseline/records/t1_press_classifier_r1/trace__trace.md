# Traceability matrix: t1_press_classifier_r1

Generated 2026-12-21T20:04:14Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `cb174ae316f7` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** BTNC is debounced so the debounced level changes only after the input has differed for DEBOUNCE_CYCLES consecutive clocks | - | simulation | press_bench.test_debounce (tag): pass; press_bench.test_status_register (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | press_bench.test_debounce (replan formal->simulation): pass | pass |  |
| **REQ-02** On release a press held for at least LONG_CYCLES clocks is classed LONG | - | simulation | press_bench.test_long_presses (tag): pass; press_bench.test_classification_boundary (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | press_bench.test_classification_boundary (replan formal->simulation): pass | pass |  |
| **REQ-03** On release a press held for fewer than LONG_CYCLES clocks is classed SHORT | - | simulation | press_bench.test_short_presses (tag): pass; press_bench.test_classification_boundary (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | press_bench.test_classification_boundary (replan formal->simulation): pass | pass |  |
| **REQ-04** No count or LED changes while the debounced button level is high | - | simulation | press_bench.test_no_change_while_held (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | press_bench.test_no_change_while_held (replan formal->simulation): pass | pass |  |
| **REQ-05** Each SHORT press increments SHORT_COUNT by 1 | - | simulation | press_bench.test_short_presses (tag): pass; press_bench.test_led_and_count_sequence (tag): pass; press_bench.test_press_latency (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** Each LONG press increments LONG_COUNT by 1 | - | simulation | press_bench.test_long_presses (tag): pass; press_bench.test_led_and_count_sequence (tag): pass; press_bench.test_press_latency (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** LAST equals floor(held clocks / TICK_CYCLES) | - | simulation | press_bench.test_short_presses (tag): pass; press_bench.test_long_presses (tag): pass; press_bench.test_last_saturation (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** LED[0] toggles once per SHORT press | - | simulation | press_bench.test_short_presses (tag): pass; press_bench.test_led_and_count_sequence (tag): pass; press_bench.test_press_latency (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-09** LED[1] toggles once per LONG press | - | simulation | press_bench.test_long_presses (tag): pass; press_bench.test_led_and_count_sequence (tag): pass; press_bench.test_press_latency (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-10** LED[15:8] equal the low byte of SHORT_COUNT | - | simulation | press_bench.test_short_presses (tag): pass; press_bench.test_led_and_count_sequence (tag): pass; press_bench.test_clear_by_write (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-11** LED[7:2] are 0 at all times | - | simulation | press_bench.test_led_and_count_sequence (testplan proof): pass | pass | - |
|  |  | formal | press_bench.test_led_and_count_sequence (replan formal->simulation): pass | pass |  |
| **REQ-12** CPU_RESETN low clears SHORT_COUNT, LONG_COUNT, LAST, the LED toggles, the debounced level and the hold counter to 0 | - | simulation | press_bench.test_reset_values (tag): pass; press_bench.test_reset (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** SHORT_COUNT, LONG_COUNT and LAST are readable over the test shell at 115200 baud | - | simulation | press_bench.test_reset_values (tag): pass; press_bench.test_design_id_and_unmapped (tag): pass; press_bench.test_shell_timeout_and_params (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** A shell write to SHORT_COUNT or LONG_COUNT clears that count to 0 | - | simulation | press_bench.test_clear_by_write (tag): pass; press_bench.test_write_release_coincidence (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-15** LAST_LONG and STATUS (debounced level, LED[0] state, LED[1] state) are readable over the test shell | - | simulation | press_bench.test_reset_values (tag): pass; press_bench.test_design_id_and_unmapped (tag): pass; press_bench.test_status_register (tag): pass; press_bench.test_short_presses (tag): pass; press_bench.test_long_presses (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** The design ID reads as PRSC (0x50525343) | - | simulation | press_bench.test_design_id_and_unmapped (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** The top module is named t1_press_classifier_top with ports named as in the board master XDC | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-18** Top-level parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, DEBOUNCE_CYCLES, LONG_CYCLES and TICK_CYCLES exist and take effect | - | simulation | press_bench.test_design_id_and_unmapped (tag): pass; press_bench.test_shell_timeout_and_params (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending |  |
| **REQ-19** The design meets timing at 100 MHz with worst negative slack of 0 ns or more | - | analysis | post_route:setup (testplan proof): pending | pending | - |
| **REQ-20** SHORT_COUNT is at offset 0x00 with access RW and reset value 0 | - | simulation | press_bench.test_reset_values (tag): pass; press_bench.test_clear_by_write (tag): pass | pass | - |
| **REQ-30** LONG_COUNT is at offset 0x01 with access RW and reset value 0 | - | simulation | press_bench.test_reset_values (tag): pass; press_bench.test_clear_by_write (tag): pass | pass | - |
| **REQ-31** Bits [31:16] of each count register read 0 | - | simulation | press_bench.test_reset_values (tag): pass; press_bench.test_short_presses (tag): pass; press_bench.test_led_and_count_sequence (tag): pass; press_bench.test_clear_by_write (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-21** LAST at offset 0x02 is RO with reset 0, bits [15:0] hold the length, bit [16] is LAST_LONG and bits [31:17] read 0 | - | simulation | press_bench.test_reset_values (tag): pass; press_bench.test_design_id_and_unmapped (tag): pass; press_bench.test_short_presses (tag): pass; press_bench.test_long_presses (tag): pass | pass | - |
| **REQ-22** STATUS at offset 0x03 is RO with reset 0, bit [0] is the debounced BTNC level, bits [2:1] are LED[1:0] and bits [31:3] read 0 | - | simulation | press_bench.test_reset_values (tag): pass; press_bench.test_design_id_and_unmapped (tag): pass; press_bench.test_status_register (tag): pass | pass | - |
| **REQ-23** The reset port is CPU_RESETN with polarity active low, on pin C12 | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-24** CPU_RESETN assertion takes effect with no CLK100MHZ edge needed | - | simulation | press_bench.test_reset (tag): pass | pass | - |
|  |  | formal | press_bench.test_reset (replan formal->simulation): pass | pass |  |
| **REQ-32** CPU_RESETN release is synchronised to CLK100MHZ | - | simulation | press_bench.test_reset (tag): pass | pass | - |
|  |  | formal | press_bench.test_reset (replan formal->simulation): pass | pass |  |
| **REQ-25** DEBOUNCE_CYCLES is 1000000 clocks (10 ms) | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-26** TIMEOUT_CYCLES is 100000 clocks | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-27** LAST saturates at 0xFFFF | - | simulation | press_bench.test_last_saturation (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | press_bench.test_last_saturation (replan formal->simulation): pass | pass |  |
| **REQ-28** A shell write to SHORT_COUNT or LONG_COUNT on the same clock as a release that would increment that count leaves the count at 0 | - | simulation | press_bench.test_write_release_coincidence (tag): pass; press_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | press_bench.test_write_release_coincidence (replan formal->simulation): pass | pass |  |
| **REQ-29** The design has a reset input and reset restarts the running design, with no reprogram model | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |

Artefacts: 16 (16 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T20:04:14Z: text changed none; evidence changed none; stale none; added none; removed none.
