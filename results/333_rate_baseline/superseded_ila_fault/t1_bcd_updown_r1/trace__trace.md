# Traceability matrix: t1_bcd_updown_r1

Generated 2026-12-21T14:10:44Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `ce0fdd6a61e1` (dirty tree); knowledge-bank pin `eaf6794`; 32 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** A debounced rising edge of BTNU adds the step to the count modulo 10000. | - | simulation | bcd_updown_bench.test_press_steps (tag): pass; bcd_updown_bench.test_debounce_latency (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-02** A debounced rising edge of BTND subtracts the step from the count modulo 10000. | - | simulation | bcd_updown_bench.test_press_steps (tag): pass; bcd_updown_bench.test_debounce_latency (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-03** SW[2:1] = 00, 01, 10, 11 select a step of 1, 2, 5, 10. | t1_bcd_updown_top | simulation | bcd_updown_bench.test_registers (tag): pass; bcd_updown_bench.test_press_steps (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | C_sw_step0 (pending), C_sw_step1 (pending), C_sw_step2 (pending), C_sw_step3 (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** A button input that bounces within DEBOUNCE_CYCLES clocks produces exactly one count move per press. | - | simulation | bcd_updown_bench.test_debounce_bounce (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-05** The count stays within 0 to 9999 at all times. | t1_bcd_updown_top | simulation | bcd_updown_bench.test_count_write_read (tag): pass; bcd_updown_bench.test_press_steps (tag): pass; bcd_updown_bench.test_wrap_cases (tag): pass; bcd_updown_bench.test_led (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | A_led_range (pass) |
|  |  | formal | bcd_updown_bench.test_wrap_cases (replan formal->simulation): pass | pass |  |
| **REQ-06** Counting up past 9999 continues from 0 and counting down past 0 continues from 9999. | t1_bcd_updown_top | simulation | bcd_updown_bench.test_wrap_cases (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | C_led_max (pending) |
|  |  | formal | bcd_updown_bench.test_wrap_cases (replan formal->simulation): pass | pass |  |
| **REQ-07** The 8-bit wrap count increments by 1 on each wrap. | - | simulation | bcd_updown_bench.test_wrap_cases (tag): pass; bcd_updown_bench.test_wraps_modulo_256 (tag): pass; bcd_updown_bench.test_wraps_clear (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bcd_updown_bench.test_wraps_modulo_256 (replan formal->simulation): pass | pass |  |
| **REQ-22** The wrap count returns to 0 after 255. | - | simulation | bcd_updown_bench.test_wraps_modulo_256 (tag): pass | pass | - |
|  |  | formal | bcd_updown_bench.test_wraps_modulo_256 (replan formal->simulation): pass | pass |  |
| **REQ-08** The four right-hand digits AN[3:0] show the count in decimal with leading zeros blanked. | t1_bcd_updown_top | simulation | bcd_updown_bench.test_display (tag): pass | pass | A_an_one_digit (pass), A_dp_off (pass), C_an0_lit (pending), C_an1_lit (pending), C_an2_lit (pending), C_an3_lit (pending) |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-09** A count of 0 shows a single 0. | t1_bcd_updown_top | simulation | bcd_updown_bench.test_display (tag): pass | pass | C_led_zero (pending) |
| **REQ-23** A count of 7 shows a single 7. | - | simulation | bcd_updown_bench.test_display (tag): pass | pass | - |
| **REQ-10** AN[7:4] are held high so the other four digits stay dark. | t1_bcd_updown_top | simulation | bcd_updown_bench.test_display (tag): pass | pass | A_an_hi_off (pass) |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-11** LED[13:0] equal the count in binary. | t1_bcd_updown_top | simulation | bcd_updown_bench.test_count_write_read (tag): pass; bcd_updown_bench.test_led (tag): pass | pass | A_led_top_zero (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** CPU_RESETN low sets the count to 0. | - | simulation | bcd_updown_bench.test_reset_values (tag): pass; bcd_updown_bench.test_reset_midrun (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** CPU_RESETN low sets the wrap count to 0. | - | simulation | bcd_updown_bench.test_reset_values (tag): pass; bcd_updown_bench.test_reset_midrun (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** The shell reads the count in binary over UART at 115200 baud. | t1_bcd_updown_top | simulation | bcd_updown_bench.test_count_write_read (tag): pass | pass | C_uart_tx_active (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** The shell reads the count as four BCD digits over UART at 115200 baud. | - | simulation | bcd_updown_bench.test_count_write_read (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** A shell write sets the count to the written value when it is 9999 or less. | - | simulation | bcd_updown_bench.test_count_write_read (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** The shell reads the wrap count. | - | simulation | bcd_updown_bench.test_wraps_clear (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** The shell reads the step selected by SW[2:1]. | - | simulation | bcd_updown_bench.test_registers (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** The design ID read through the shell is the ASCII string BCDU. | - | simulation | bcd_updown_bench.test_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** The top module is named t1_bcd_updown_top with ports named as in the board master XDC. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-19** The top module has parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, DEBOUNCE_CYCLES and REFRESH_BITS. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-20** Each display digit is lit for 2^REFRESH_BITS clocks. | - | simulation | bcd_updown_bench.test_display (tag): pass | pass | - |
| **REQ-21** A button level is accepted after it is stable for DEBOUNCE_CYCLES clocks. | - | simulation | bcd_updown_bench.test_debounce_bounce (tag): pass; bcd_updown_bench.test_debounce_latency (tag): pass | pass | - |
| **REQ-26** The registers COUNT, BCD, WRAPS, STEP sit at offsets 0x00, 0x01, 0x02, 0x03 with the access and bit fields of the register map. | - | simulation | bcd_updown_bench.test_reset_values (tag): pass; bcd_updown_bench.test_registers (tag): pass; bcd_updown_bench.test_count_write_read (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** A wrap in either direction (up press with sum >= 10000, down press with difference < 0) increments WRAPS by one. | - | simulation | bcd_updown_bench.test_wrap_cases (tag): pass; bcd_updown_bench.test_wraps_modulo_256 (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bcd_updown_bench.test_wrap_cases (replan formal->simulation): pass | pass |  |
| **REQ-28** A shell write of 10000 or more to COUNT leaves the count unchanged. | - | simulation | bcd_updown_bench.test_count_write_read (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bcd_updown_bench.test_count_write_read (replan formal->simulation): pass | pass |  |
| **REQ-29** A shell write of any value to WRAPS sets the wrap count to 0. | - | simulation | bcd_updown_bench.test_wraps_clear (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-30** When BTNU and BTND are both pressed, COUNT is unchanged. | t1_bcd_updown_top | simulation | bcd_updown_bench.test_both_buttons (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | C_both_btn (pending) |
|  |  | formal | bcd_updown_bench.test_both_buttons (replan formal->simulation): pass | pass |  |
| **REQ-31** When BTNU and BTND are both pressed, WRAPS is unchanged. | - | simulation | bcd_updown_bench.test_both_buttons (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bcd_updown_bench.test_both_buttons (replan formal->simulation): pass | pass |  |
| **REQ-32** A press is a 0 -> 1 change of the debounced level, so holding a button for any time yields one step event. | - | simulation | bcd_updown_bench.test_press_steps (tag): pass; bcd_updown_bench.test_debounce_bounce (tag): pass; bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bcd_updown_bench.test_press_steps (replan formal->simulation): pass | pass |  |
| **REQ-33** CPU_RESETN is an active-low button input. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-36** CPU_RESETN low restarts the running design without reprogramming the FPGA. | - | simulation | bcd_updown_bench.test_reset_midrun (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-34** CPU_RESETN low returns COUNT, WRAPS, every other register to 0. | - | simulation | bcd_updown_bench.test_reset_values (tag): pass; bcd_updown_bench.test_reset_midrun (tag): pass | pass | - |
|  |  | formal | bcd_updown_bench.test_reset_midrun (replan formal->simulation): pass | pass |  |
| **REQ-35** CPU_RESETN low returns the debounced button levels to 0. | - | simulation | bcd_updown_bench.test_reset_midrun (tag): pass | pass | - |
|  |  | formal | bcd_updown_bench.test_reset_midrun (replan formal->simulation): pass | pass |  |

Artefacts: 31 (31 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T14:10:44Z: text changed none; evidence changed none; stale none; added none; removed none.
