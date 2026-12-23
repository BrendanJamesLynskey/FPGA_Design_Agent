# Traceability matrix: t1_bcd_updown_r1

Generated 2026-12-21T23:52:19Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `5d6c990fac0c` (dirty tree); knowledge-bank pin `eaf6794`; 30 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** An accepted BTNU press adds STEP to count modulo 10000. | - | simulation | bcd_updown_bench.test_step_select (tag): pass; bcd_updown_bench.test_press_up_down (tag): pass; bcd_updown_bench.test_press_latency (tag): pass; bcd_updown_bench.test_hold_no_repeat (tag): pass; bcd_updown_bench.test_bounce_single_press (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-02** An accepted BTND press subtracts STEP from count modulo 10000. | - | simulation | bcd_updown_bench.test_step_select (tag): pass; bcd_updown_bench.test_press_up_down (tag): pass; bcd_updown_bench.test_press_latency (tag): pass; bcd_updown_bench.test_bounce_single_press (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-03** STEP is 1, 2, 5, 10 for SW[2:1] = 00, 01, 10, 11. | - | simulation | bcd_updown_bench.test_step_select (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** A button level shorter than DEBOUNCE_CYCLES clocks causes no count change. | - | simulation | bcd_updown_bench.test_debounce_short_pulse (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-05** One press with contact bounce changes count exactly once. | - | simulation | bcd_updown_bench.test_bounce_single_press (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-06** count stays within 0 to 9999. | t1_bcd_updown_top | simulation | bcd_updown_bench.test_wrap_up_down (tag): pass; bcd_updown_bench.test_led_binary (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | A_led_range (pass), C_cnt_max (pending) |
|  |  | formal | bcd_updown_bench.test_wrap_up_down (replan formal->simulation): pass | pass |  |
| **REQ-07** Going up past 9999 continues from the bottom. | - | simulation | bcd_updown_bench.test_wrap_up_down (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-26** Going down past 0 continues from the top. | - | simulation | bcd_updown_bench.test_wrap_up_down (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** WRAPS is 8 bits wide. | - | simulation | bcd_updown_bench.test_wraps_8bit (tag): pass | pass | - |
| **REQ-27** WRAPS increments by 1 on each wrap in either direction. | - | simulation | bcd_updown_bench.test_wrap_up_down (tag): pass; bcd_updown_bench.test_wraps_8bit (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-09** WRAPS goes from 255 to 0. | - | simulation | bcd_updown_bench.test_wraps_8bit (tag): pass | pass | - |
| **REQ-10** AN[3:0] show the decimal digits of count with leading zeros blanked. | t1_bcd_updown_top | simulation | bcd_updown_bench.test_display_digits (tag): pass | pass | A_dp_off (pass), A_an_onehot (pass), C_dig0_lit (pending), C_dig1_lit (pending), C_dig2_lit (pending), C_dig3_lit (pending) |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-11** Count 0 shows a single 0 on AN[0]. | t1_bcd_updown_top | simulation | bcd_updown_bench.test_display_digits (tag): pass | pass | C_cnt_zero (pending), C_single_digit (pending) |
| **REQ-28** Count 7 shows a single 7 on AN[0]. | - | simulation | bcd_updown_bench.test_display_digits (tag): pass | pass | - |
| **REQ-12** AN[7:4] are held high (dark). | t1_bcd_updown_top | simulation | bcd_updown_bench.test_display_digits (tag): pass | pass | A_an_hi_off (pass) |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-13** Each digit is lit for 2^REFRESH_BITS clocks. | - | simulation | bcd_updown_bench.test_display_digits (tag): pass | pass | - |
| **REQ-14** LED[13:0] equal count in binary. | t1_bcd_updown_top | simulation | bcd_updown_bench.test_led_binary (tag): pass | pass | A_led_hi_zero (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** CPU_RESETN low sets count to 0. | t1_bcd_updown_top | simulation | bcd_updown_bench.test_reset_values (tag): pass; bcd_updown_bench.test_reset_async (tag): pass; bcd_updown_bench.test_reset_debounce_levels (tag): pass | pass | A_rst_led_zero (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29** CPU_RESETN low sets WRAPS to 0. | - | simulation | bcd_updown_bench.test_reset_values (tag): pass; bcd_updown_bench.test_reset_async (tag): pass; bcd_updown_bench.test_reset_debounce_levels (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** The shell reads count in binary. | - | simulation | bcd_updown_bench.test_shell_count_bcd (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** The shell reads count as four BCD digits. | - | simulation | bcd_updown_bench.test_shell_count_bcd (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** The shell writes count. | - | simulation | bcd_updown_bench.test_shell_count_bcd (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** The shell reads WRAPS. | - | simulation | bcd_updown_bench.test_random_traffic (tag): pass; bcd_updown_bench.test_shell_wraps_step_id (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-20** The shell reads the step selected by SW[2:1]. | - | simulation | bcd_updown_bench.test_step_select (tag): pass; bcd_updown_bench.test_step_no_reset (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass; bcd_updown_bench.test_shell_wraps_step_id (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-21** The design ID reads as BCDU. | - | simulation | bcd_updown_bench.test_shell_wraps_step_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** The top module is named t1_bcd_updown_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-23** Top-level parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, DEBOUNCE_CYCLES, REFRESH_BITS exist. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-24** Port names match the Nexys A7-100T master XDC. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-25** The shell UART runs at 115200 baud. | - | simulation | bcd_updown_bench.test_uart_baud (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-30** The register map is COUNT at 0x00 RW, BCD at 0x01 RO, WRAPS at 0x02 RW, STEP at 0x03 RO, with protocol shell/PROTOCOL.md version 1.0. | - | simulation | bcd_updown_bench.test_reset_values (tag): pass; bcd_updown_bench.test_shell_wraps_step_id (tag): pass; bcd_updown_bench.test_shell_count_bcd (tag): pass; bcd_updown_bench.test_shell_unmapped (tag): pass | pass | - |
| **REQ-31** Offsets 0x04-0x7F read 0. | - | simulation | bcd_updown_bench.test_shell_unmapped (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-32** Writes to offsets 0x04-0x7F are ignored. | - | simulation | bcd_updown_bench.test_shell_unmapped (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-33** Writes to RO registers are ignored. | - | simulation | bcd_updown_bench.test_shell_unmapped (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass; bcd_updown_bench.test_shell_wraps_step_id (testplan proof): pass | pass | - |
| **REQ-34** Any write to WRAPS sets it to 0. | - | simulation | bcd_updown_bench.test_random_traffic (tag): pass; bcd_updown_bench.test_shell_wraps_step_id (testplan proof): pass | pass | - |
| **REQ-35** COUNT bits [31:14] read 0. | - | simulation | bcd_updown_bench.test_reset_values (tag): pass; bcd_updown_bench.test_shell_count_bcd (tag): pass | pass | - |
| **REQ-36** BCD bits [31:16] read 0. | - | simulation | bcd_updown_bench.test_reset_values (tag): pass; bcd_updown_bench.test_shell_count_bcd (tag): pass | pass | - |
| **REQ-37** The reset is not synchronous, CPU_RESETN low takes effect with no clock edge. | - | simulation | bcd_updown_bench.test_reset_async (tag): pass | pass | - |
|  |  | formal | bcd_updown_bench.test_reset_async (replan formal->simulation): pass | pass |  |
| **REQ-38** CPU_RESETN release is synchronised to CLK100MHZ. | - | simulation | bcd_updown_bench.test_reset_async (tag): pass; bcd_updown_bench.test_reset_release_phases (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-39** On reset every register other than STEP returns to 0. | - | simulation | bcd_updown_bench.test_reset_values (tag): pass; bcd_updown_bench.test_reset_async (tag): pass; bcd_updown_bench.test_reset_debounce_levels (tag): pass | pass | - |
| **REQ-40** On reset the debounced levels return to 0. | - | simulation | bcd_updown_bench.test_reset_debounce_levels (tag): pass | pass | - |
| **REQ-41** STEP has a null reset value, it is not in the zero set. | - | simulation | bcd_updown_bench.test_reset_values (tag): pass; bcd_updown_bench.test_step_no_reset (tag): pass | pass | - |
| **REQ-42** A shell write of 10000 or more to COUNT leaves COUNT unchanged. | - | simulation | bcd_updown_bench.test_shell_count_bcd (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bcd_updown_bench.test_shell_count_bcd (replan formal->simulation): pass | pass |  |
| **REQ-43** STEP reads 1, 2, 5 or 10, not the raw SW[2:1] code. | - | simulation | bcd_updown_bench.test_step_select (tag): pass; bcd_updown_bench.test_step_no_reset (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-44** DEBOUNCE_CYCLES is 1000000. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-45** REFRESH_BITS is 17. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-46** CLKS_PER_BIT is 868. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-47** TIMEOUT_CYCLES is 100000. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-48** When BTNU is accepted in the same clock as BTND, COUNT is unchanged. | - | simulation | bcd_updown_bench.test_simultaneous_presses (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bcd_updown_bench.test_simultaneous_presses (replan formal->simulation): pass | pass |  |
| **REQ-49** When BTNU is accepted in the same clock as BTND, WRAPS is unchanged. | - | simulation | bcd_updown_bench.test_simultaneous_presses (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bcd_updown_bench.test_simultaneous_presses (replan formal->simulation): pass | pass |  |
| **REQ-50** CPU_RESETN is on pin C12, active low. | - | analysis | post_route:setup (testplan proof): pass | pass | - |

Artefacts: 35 (35 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T23:43:59Z: text changed none; evidence changed none; stale none; added none; removed none.
