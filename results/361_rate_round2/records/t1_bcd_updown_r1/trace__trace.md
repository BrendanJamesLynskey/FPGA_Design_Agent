# Traceability matrix: t1_bcd_updown_r1

Generated 2026-12-23T17:03:02Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `aaa49f7653fe` (dirty tree); knowledge-bank pin `eaf6794`; 31 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** One accepted BTNU press adds the selected step to the count exactly once. | - | simulation | t1_bcd_updown_bench.test_press_up_down_steps (tag): pass; t1_bcd_updown_bench.test_press_exactly_once (tag): pass; t1_bcd_updown_bench.test_bounce_no_event (tag): pass; t1_bcd_updown_bench.test_press_latency (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** One accepted BTND press subtracts the selected step from the count exactly once. | - | simulation | t1_bcd_updown_bench.test_press_up_down_steps (tag): pass; t1_bcd_updown_bench.test_press_exactly_once (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** SW[2:1] = 00, 01, 10, 11 select a step of 1, 2, 5, 10 respectively. | - | simulation | t1_bcd_updown_bench.test_press_up_down_steps (tag): pass; t1_bcd_updown_bench.test_step_sampled_at_accept (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** A button input that bounces for less than DEBOUNCE_CYCLES clocks produces no step event. | - | simulation | t1_bcd_updown_bench.test_bounce_no_event (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-05** The count stays in the range 0 to 9999. | t1_bcd_updown_top | simulation | t1_bcd_updown_bench.test_wrap_cases (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | A_led_range (pass), C_led_max (pending) |
|  |  | formal | t1_bcd_updown_bench.test_wrap_cases (replan formal->simulation): pass | pass |  |
| **REQ-21** Count arithmetic is modulo 10000 at both ends. | - | simulation | t1_bcd_updown_bench.test_wrap_cases (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_bcd_updown_bench.test_wrap_cases (replan formal->simulation): pass | pass |  |
| **REQ-06** The 8-bit wrap count increments by 1 on each press that crosses 9999 or 0. | - | simulation | t1_bcd_updown_bench.test_wrap_cases (tag): pass; t1_bcd_updown_bench.test_wrap_counter_rollover (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_bcd_updown_bench.test_wrap_cases (replan formal->simulation): pass | pass |  |
| **REQ-22** The wrap count goes from 255 to 0 on the next wrap. | - | simulation | t1_bcd_updown_bench.test_wrap_counter_rollover (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_bcd_updown_bench.test_wrap_counter_rollover (replan formal->simulation): pass | pass |  |
| **REQ-23** A press wraps when the sum is 10000 or more or the difference is below 0. | - | simulation | t1_bcd_updown_bench.test_wrap_cases (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_bcd_updown_bench.test_wrap_cases (replan formal->simulation): pass | pass |  |
| **REQ-07** AN[3:0] digits show the count in decimal without leading zeros. | t1_bcd_updown_top | simulation | t1_bcd_updown_bench.test_display_digits (tag): pass | pass | A_an_onecold (pass), C_an1_lit (pending), C_an2_lit (pending), C_an3_lit (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** Count 0 shows as a single 0 on AN[0]. | t1_bcd_updown_top | simulation | t1_bcd_updown_bench.test_display_digits (tag): pass | pass | C_an0_lit (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** AN[7:4] are off at all times. | t1_bcd_updown_top | simulation | t1_bcd_updown_bench.test_display_digits (tag): pass | pass | A_an_hi_off (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** LED[13:0] equal the count in binary. | t1_bcd_updown_top | simulation | t1_bcd_updown_bench.test_press_up_down_steps (tag): pass; t1_bcd_updown_bench.test_press_latency (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | A_led_hi_zero (pass), C_led_nonzero (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** CPU_RESETN low sets the count to 0. | t1_bcd_updown_top | simulation | t1_bcd_updown_bench.test_smoke_reset_values (tag): pass; t1_bcd_updown_bench.test_reset_behaviour (tag): pass | pass | A_rst_led (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** CPU_RESETN low sets the wrap count to 0. | - | simulation | t1_bcd_updown_bench.test_smoke_reset_values (tag): pass; t1_bcd_updown_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** CPU_RESETN low sets every other register to 0 while the design runs. | - | simulation | t1_bcd_updown_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-26** CPU_RESETN is an active-low asynchronous input that is synchronised, asserts at once, releases on the clock. | - | simulation | t1_bcd_updown_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-12** The shell reads the count in binary at register COUNT offset 0x00. | - | simulation | t1_bcd_updown_bench.test_smoke_reset_values (tag): pass; t1_bcd_updown_bench.test_shell_count_bcd (tag): pass; t1_bcd_updown_bench.test_shell_window (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** The shell reads the count as four BCD digits at register BCD offset 0x01. | - | simulation | t1_bcd_updown_bench.test_smoke_reset_values (tag): pass; t1_bcd_updown_bench.test_shell_count_bcd (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** A shell write of 0 to 9999 to COUNT sets the count to the written value. | - | simulation | t1_bcd_updown_bench.test_shell_count_bcd (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** A shell write of 10000 or more to COUNT is ignored with the count unchanged. | - | simulation | t1_bcd_updown_bench.test_shell_count_bcd (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_bcd_updown_bench.test_shell_count_bcd (replan formal->simulation): pass | pass |  |
| **REQ-15** The shell reads the wrap count at register WRAPS offset 0x02. | - | simulation | t1_bcd_updown_bench.test_smoke_reset_values (tag): pass; t1_bcd_updown_bench.test_wrap_counter_rollover (tag): pass; t1_bcd_updown_bench.test_shell_window (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-34** Any shell write to WRAPS sets the wrap count to 0. | - | simulation | t1_bcd_updown_bench.test_shell_window (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** The shell reads the step selected by SW[2:1] at register STEP offset 0x03. | - | simulation | t1_bcd_updown_bench.test_smoke_reset_values (tag): pass; t1_bcd_updown_bench.test_shell_window (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-28** Offsets 0x04 to 0x7F read 0, writes to them are ignored, writes to RO registers are ignored. | - | simulation | t1_bcd_updown_bench.test_shell_window (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-17** The design ID reads as BCDU. | - | simulation | t1_bcd_updown_bench.test_smoke_reset_values (tag): pass; t1_bcd_updown_bench.test_shell_window (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** The shell link runs at 115200 baud. | - | simulation | t1_bcd_updown_bench.test_uart_baud (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** The top module is named t1_bcd_updown_top with ports as in the board master XDC. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-20** CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, DEBOUNCE_CYCLES, REFRESH_BITS are top-level parameters. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-29** Each display digit is lit 2^REFRESH_BITS clocks. | - | simulation | t1_bcd_updown_bench.test_display_digits (tag): pass | pass | - |
| **REQ-30** DEBOUNCE_CYCLES defaults to 1000000 clocks. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-31** If an up press and a down press land on the same clock, neither acts. | t1_bcd_updown_top | simulation | t1_bcd_updown_bench.test_simultaneous_press (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | C_both_buttons (pending) |
|  |  | formal | t1_bcd_updown_bench.test_simultaneous_press (replan formal->simulation): pass | pass |  |
| **REQ-32** A simultaneous up press and down press leaves COUNT unchanged. | - | simulation | t1_bcd_updown_bench.test_simultaneous_press (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_bcd_updown_bench.test_simultaneous_press (replan formal->simulation): pass | pass |  |
| **REQ-33** WRAPS keeps its value when BTNU and BTND are accepted on the same clock. | - | simulation | t1_bcd_updown_bench.test_simultaneous_press (tag): pass; t1_bcd_updown_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | t1_bcd_updown_bench.test_simultaneous_press (replan formal->simulation): pass | pass |  |

Artefacts: 28 (28 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-23T16:48:47Z: text changed none; evidence changed none; stale none; added none; removed none.
