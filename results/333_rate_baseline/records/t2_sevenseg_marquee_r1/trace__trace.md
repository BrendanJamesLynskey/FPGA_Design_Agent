# Traceability matrix: t2_sevenseg_marquee_r1

Generated 2026-12-22T14:17:46Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `8bf77e2efcee` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The message buffer is 16 bytes at test-shell window offsets 0x10 to 0x1F, one byte per character. | - | simulation | marquee_bench.test_register_rw (tag): pass; marquee_bench.test_display_explicit (tag): pass; marquee_bench.test_display_model (tag): pass; marquee_bench.test_random_registers (tag): pass | pass | - |
| **REQ-02** Bit 0 to bit 6 of a character drive segments a to g with 1 meaning lit. | - | simulation | marquee_bench.test_display_explicit (tag): pass; marquee_bench.test_display_model (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** Bit 7 of a character drives DP with 1 meaning lit. | - | simulation | marquee_bench.test_display_explicit (tag): pass; marquee_bench.test_display_model (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** Digit k (0 to 7) shows buffer[(POS + k) mod LENGTH]. | t2_sevenseg_marquee_top | simulation | marquee_bench.test_display_explicit (tag): pass; marquee_bench.test_display_model (tag): pass; marquee_bench.test_random_registers (tag): pass | pass | C_an_digit0_lit (pending), C_an_digit1_lit (pending), C_an_digit2_lit (pending), C_an_digit3_lit (pending), C_an_digit4_lit (pending), C_an_digit5_lit (pending), C_an_digit6_lit (pending), C_an_digit7_lit (pending) |
| **REQ-05** A LENGTH below 8 repeats the message across the 8 digits. | - | simulation | marquee_bench.test_display_explicit (tag): pass; marquee_bench.test_display_model (tag): pass; marquee_bench.test_scroll_wrap_short (tag): pass; marquee_bench.test_random_registers (tag): pass | pass | - |
| **REQ-06** With CTRL.SCROLL 1, POS changes by 1 every SCROLL_CYCLES clocks. | - | simulation | marquee_bench.test_scroll_inc (tag): pass; marquee_bench.test_scroll_dec (tag): pass; marquee_bench.test_scroll_wrap_short (tag): pass; marquee_bench.test_scroll_counter_reset (tag): pass | pass | - |
| **REQ-07** CTRL.DIR 0 increments POS modulo LENGTH at each scroll step. | - | simulation | marquee_bench.test_scroll_inc (tag): pass; marquee_bench.test_scroll_wrap_short (tag): pass | pass | - |
| **REQ-08** POS is readable and writable through the test shell. | - | simulation | marquee_bench.test_register_rw (tag): pass; marquee_bench.test_scroll_inc (tag): pass; marquee_bench.test_scroll_dec (tag): pass; marquee_bench.test_random_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** AN[k] is low for the first (DIM + 1) * 2^(REFRESH_BITS - 3) clocks of the slot of digit k. | - | simulation | marquee_bench.test_dim_sweep (tag): pass | pass | - |
| **REQ-10** The brightness register is named DIM. | - | simulation | marquee_bench.test_register_rw (tag): pass; marquee_bench.test_dim_sweep (tag): pass; marquee_bench.test_random_registers (tag): pass | pass | - |
| **REQ-11** DIM 0 lights the digit for 1/8 of its slot. | t2_sevenseg_marquee_top | simulation | marquee_bench.test_dim_sweep (tag): pass | pass | C_an_all_off (pending) |
| **REQ-12** DIM 7 lights the digit for the whole slot. | - | simulation | marquee_bench.test_dim_sweep (tag): pass; marquee_bench.test_slot_length (tag): pass | pass | - |
| **REQ-13** Exactly one AN bit is low in every slot at DIM 7. | - | formal | marquee_bench.test_slot_length (replan formal->simulation): pass | pass | - |
|  |  | simulation | marquee_bench.test_slot_length (tag): pass; marquee_bench.test_reset_scan_restart (tag): pass; marquee_bench.test_random_registers (tag): pass | pass |  |
| **REQ-14** At most one AN bit is low at any time. | t2_sevenseg_marquee_top | formal | marquee_bench.test_slot_length (replan formal->simulation): pass | pass | A_an_at_most_one_low (pass) |
|  |  | simulation | marquee_bench.test_reset_defaults (tag): pass; marquee_bench.test_slot_length (tag): pass; marquee_bench.test_unmapped_low (tag): pass; marquee_bench.test_unmapped_high (tag): pass; marquee_bench.test_random_registers (tag): pass | pass |  |
| **REQ-15** The design ID reads the 32-bit word 0x4D415251. | - | simulation | marquee_bench.test_design_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** The top module is named t2_sevenseg_marquee_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-17** The top module has the ports CA, CB, CC, CD, CE, CF, CG, DP, AN, UART_TXD_IN, UART_RXD_OUT, CLK100MHZ, CPU_RESETN. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-18** The top module has the parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, SCROLL_CYCLES, REFRESH_BITS. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-19** Each digit time slot lasts 2^REFRESH_BITS clocks. | - | simulation | marquee_bench.test_slot_length (tag): pass | pass | - |
| **REQ-20** The board parameter values are CLKS_PER_BIT 868, TIMEOUT_CYCLES 100000, SCROLL_CYCLES 25000000, REFRESH_BITS 17. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-21** BUILD_STAMP defaults to 0. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-22** The register map has CTRL at 0x00, LENGTH at 0x01, POS at 0x02, DIM at 0x03, MSG0 to MSG15 at 0x10 to 0x1F, all RW. | - | simulation | marquee_bench.test_reset_defaults (tag): pass; marquee_bench.test_register_rw (tag): pass; marquee_bench.test_unmapped_low (tag): pass; marquee_bench.test_unmapped_high (tag): pass; marquee_bench.test_random_registers (tag): pass | pass | - |
| **REQ-23** Offsets 0x04 to 0x0F read 0. | - | simulation | marquee_bench.test_unmapped_low (tag): pass | pass | - |
| **REQ-24** After reset CTRL is 0, LENGTH is 8, POS is 0, DIM is 7. | - | simulation | marquee_bench.test_reset_defaults (tag): pass; marquee_bench.test_register_rw (tag): pass; marquee_bench.test_reset_scan_restart (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** Reset clears MSG0 to MSG15 to 0. | - | simulation | marquee_bench.test_reset_defaults (tag): pass; marquee_bench.test_reset_scan_restart (tag): pass | pass | - |
| **REQ-26** The reset input CPU_RESETN is an active-low asynchronous button on pin C12 that resets the running design. | - | simulation | marquee_bench.test_reset_defaults (tag): pass; marquee_bench.test_reset_scan_restart (tag): pass; marquee_bench.test_scroll_counter_reset (tag): pass; marquee_bench.test_random_registers (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-27** Reset clears the scroll counter to 0. | - | simulation | marquee_bench.test_scroll_counter_reset (tag): pass | pass | - |
| **REQ-28** The design meets timing at 100 MHz. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-29** Writes to offsets 0x04 to 0x0F are ignored. | - | simulation | marquee_bench.test_unmapped_low (tag): pass | pass | - |
| **REQ-30** Reset restarts the display scan at digit 0. | - | simulation | marquee_bench.test_reset_scan_restart (tag): pass | pass | - |
| **REQ-31** CTRL.DIR 1 decrements POS modulo LENGTH at each scroll step. | - | simulation | marquee_bench.test_scroll_dec (tag): pass; marquee_bench.test_scroll_wrap_short (tag): pass | pass | - |
| **REQ-32** Writes to offsets 0x20 to 0x7F are ignored. | - | simulation | marquee_bench.test_unmapped_high (tag): pass | pass | - |
| **REQ-33** Offsets 0x20 to 0x7F read 0. | - | simulation | marquee_bench.test_unmapped_high (tag): pass | pass | - |

Artefacts: 28 (28 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-22T13:55:14Z: text changed none; evidence changed none; stale none; added none; removed none.
