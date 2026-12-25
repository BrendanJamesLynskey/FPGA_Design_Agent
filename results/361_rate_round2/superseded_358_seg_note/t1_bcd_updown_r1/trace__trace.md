# Traceability matrix: t1_bcd_updown_r1

Generated 2026-12-23T14:46:05Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `35abf31f62bb` (dirty tree); knowledge-bank pin `eaf6794`; 32 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** One debounced BTNU press adds the selected step to the count exactly once. | t1_bcd_updown_top | simulation | bench_t1_bcd_updown.test_button_up_down (tag): pass; bench_t1_bcd_updown.test_step_select (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | C_btnu (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** One debounced BTND press subtracts the selected step from the count exactly once. | t1_bcd_updown_top | simulation | bench_t1_bcd_updown.test_button_up_down (tag): pass; bench_t1_bcd_updown.test_step_select (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | C_btnd (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** SW[2:1] = 00, 01, 10, 11 select a step of 1, 2, 5, 10 respectively. | - | simulation | bench_t1_bcd_updown.test_step_select (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | - |
| **REQ-04** A button level shorter than DEBOUNCE_CYCLES clocks produces no count change. | - | simulation | bench_t1_bcd_updown.test_debounce_short_pulse (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | - |
| **REQ-05** The count stays in 0 to 9999. | t1_bcd_updown_top | simulation | bench_t1_bcd_updown.test_button_up_down (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass; bench_t1_bcd_updown.test_wrap_count (testplan proof): pass | pass | A_led_range (pass), C_led_max (pending) |
|  |  | formal | bench_t1_bcd_updown.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-05b** Going up the count becomes (COUNT + STEP) mod 10000, so 9998 + 5 gives 3. | - | simulation | bench_t1_bcd_updown.test_button_up_down (tag): pass; bench_t1_bcd_updown.test_wrap_count (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_t1_bcd_updown.test_wrap_count (replan formal->simulation): pass | pass |  |
| **REQ-05c** Going down the count wraps from below 0 to the top of the range modulo 10000. | - | simulation | bench_t1_bcd_updown.test_button_up_down (tag): pass; bench_t1_bcd_updown.test_wrap_count (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_t1_bcd_updown.test_wrap_count (replan formal->simulation): pass | pass |  |
| **REQ-06** An 8-bit wrap count adds one per wrap in either direction. | - | simulation | bench_t1_bcd_updown.test_wrap_count (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_t1_bcd_updown.test_wrap_count (replan formal->simulation): pass | pass |  |
| **REQ-06b** The wrap count rolls from 255 to 0. | - | simulation | bench_t1_bcd_updown.test_wrap_count (tag): pass | pass | - |
|  |  | formal | bench_t1_bcd_updown.test_wrap_count (replan formal->simulation): pass | pass |  |
| **REQ-07** AN[3:0] show the count in decimal without leading zeros, with 0 shown as a single 0. | t1_bcd_updown_top | simulation | bench_t1_bcd_updown.test_display (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | A_an_onehot (pass), C_an0_lit (pending), C_an3_lit (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** AN[7:4] are driven off at all times. | t1_bcd_updown_top | simulation | bench_t1_bcd_updown.test_display (tag): pass | pass | A_an_hi_off (pass) |
|  |  | formal | bench_t1_bcd_updown.test_display (replan formal->simulation): pass | pass |  |
| **REQ-09** LED[13:0] equal the count in binary. | - | simulation | bench_t1_bcd_updown.test_shell_registers (tag): pass; bench_t1_bcd_updown.test_button_up_down (tag): pass; bench_t1_bcd_updown.test_display (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09b** LED[15:14] are 0 at all times. | t1_bcd_updown_top | simulation | bench_t1_bcd_updown.test_button_up_down (tag): pass; bench_t1_bcd_updown.test_display (tag): pass | pass | A_led_hi_zero (pass) |
|  |  | formal | bench_t1_bcd_updown.test_display (replan formal->simulation): pass | pass |  |
| **REQ-10** CPU_RESETN low sets the count to 0. | t1_bcd_updown_top | simulation | bench_t1_bcd_updown.test_reset_values_and_id (tag): pass; bench_t1_bcd_updown.test_reset_async (tag): pass | pass | A_rst_led_zero (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10b** CPU_RESETN low sets the wrap count to 0. | - | simulation | bench_t1_bcd_updown.test_reset_values_and_id (tag): pass; bench_t1_bcd_updown.test_reset_async (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10c** CPU_RESETN low sets every other register to 0. | - | simulation | bench_t1_bcd_updown.test_reset_values_and_id (tag): pass; bench_t1_bcd_updown.test_reset_async (tag): pass | pass | - |
| **REQ-10f** CPU_RESETN low sets the debounced button levels to 0. | - | simulation | bench_t1_bcd_updown.test_reset_async (tag): pass | pass | - |
| **REQ-10d** CPU_RESETN is active low. | - | simulation | bench_t1_bcd_updown.test_reset_async (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-10e** CPU_RESETN asserts asynchronously at once, the release is on the rising edge of CLK100MHZ. | - | simulation | bench_t1_bcd_updown.test_reset_async (tag): pass | pass | - |
|  |  | formal | bench_t1_bcd_updown.test_reset_async (replan formal->simulation): pass | pass |  |
| **REQ-11** The test shell reads the count in binary as COUNT at offset 0x00. | - | simulation | bench_t1_bcd_updown.test_reset_values_and_id (tag): pass; bench_t1_bcd_updown.test_shell_registers (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11b** The test shell reads the count as four BCD digits in BCD at offset 0x01. | - | simulation | bench_t1_bcd_updown.test_reset_values_and_id (tag): pass; bench_t1_bcd_updown.test_shell_registers (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** A shell write of 0 to 9999 to COUNT sets the count. | - | simulation | bench_t1_bcd_updown.test_shell_registers (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12b** A shell write of 10000 or more to COUNT leaves the count unchanged. | - | simulation | bench_t1_bcd_updown.test_shell_registers (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_t1_bcd_updown.test_shell_registers (replan formal->simulation): pass | pass |  |
| **REQ-13** The test shell reads the wrap count as WRAPS at offset 0x02. | - | simulation | bench_t1_bcd_updown.test_reset_values_and_id (tag): pass; bench_t1_bcd_updown.test_shell_registers (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13b** Any shell write to WRAPS sets the wrap count to 0. | - | simulation | bench_t1_bcd_updown.test_shell_registers (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** The test shell reads the step selected by SW[2:1] as STEP at offset 0x03. | - | simulation | bench_t1_bcd_updown.test_reset_values_and_id (tag): pass; bench_t1_bcd_updown.test_shell_registers (tag): pass; bench_t1_bcd_updown.test_step_select (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14b** Offsets 0x04 to 0x7F read 0. | - | simulation | bench_t1_bcd_updown.test_shell_registers (tag): pass | pass | - |
| **REQ-14c** Writes to offsets 0x04 to 0x7F are ignored. | - | simulation | bench_t1_bcd_updown.test_shell_registers (tag): pass | pass | - |
| **REQ-14d** Writes to RO registers are ignored. | - | simulation | bench_t1_bcd_updown.test_shell_registers (tag): pass | pass | - |
| **REQ-15** The design ID read over the test shell is BCDU. | - | simulation | bench_t1_bcd_updown.test_reset_values_and_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** The top module is named t1_bcd_updown_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-16b** The top module has the parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, DEBOUNCE_CYCLES, REFRESH_BITS. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-16c** The board build sets DEBOUNCE_CYCLES to 1000000 (10 ms). | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-16d** The board build sets REFRESH_BITS to 17 (1.31 ms a digit). | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-17** Each display digit is lit for 2^REFRESH_BITS clocks. | - | simulation | bench_t1_bcd_updown.test_display (tag): pass | pass | - |
| **REQ-18** The serial link of the test shell runs at 115200 baud. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-19** Top-level port names match the board master XDC. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-20** If an up press lands on the same clock as a down press, neither acts. | t1_bcd_updown_top | simulation | bench_t1_bcd_updown.test_same_clock_presses (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | C_both_btn (pending) |
|  |  | formal | bench_t1_bcd_updown.test_same_clock_presses (replan formal->simulation): pass | pass |  |
| **REQ-20b** On a same-clock BTNU/BTND press pair the count is unchanged. | - | simulation | bench_t1_bcd_updown.test_same_clock_presses (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_t1_bcd_updown.test_same_clock_presses (replan formal->simulation): pass | pass |  |
| **REQ-20c** On a same-clock BTNU/BTND press pair WRAPS is unchanged. | - | simulation | bench_t1_bcd_updown.test_same_clock_presses (tag): pass; bench_t1_bcd_updown.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_t1_bcd_updown.test_same_clock_presses (replan formal->simulation): pass | pass |  |

Artefacts: 21 (21 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-23T14:37:45Z: text changed none; evidence changed none; stale none; added none; removed none.
