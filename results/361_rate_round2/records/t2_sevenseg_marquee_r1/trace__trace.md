# Traceability matrix: t2_sevenseg_marquee_r1

Generated 2026-12-24T06:14:15Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `9dff3c3a0a4c` (dirty tree); knowledge-bank pin `eaf6794`; 32 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The message buffer holds 16 bytes at window offsets 0x10 to 0x1F of the test shell. | - | simulation | test_t2_sevenseg_marquee_bench.test_reset_defaults (tag): pass; test_t2_sevenseg_marquee_bench.test_register_rw (tag): pass; test_t2_sevenseg_marquee_bench.test_display_map (tag): pass; test_t2_sevenseg_marquee_bench.test_reset_clears (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** Each buffer byte drives the segments unchanged with bit 0 = segment a through bit 6 = segment g and bit 7 = DP, 1 = lit. | - | simulation | test_t2_sevenseg_marquee_bench.test_register_rw (tag): pass; test_t2_sevenseg_marquee_bench.test_display_map (tag): pass; test_t2_sevenseg_marquee_bench.test_segment_bits (tag): pass; test_t2_sevenseg_marquee_bench.test_random_config (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** Digit k shows MSG[(POS + 7 - k) mod LENGTH] for LENGTH 1 to 16. | t2_sevenseg_marquee_top | simulation | test_t2_sevenseg_marquee_bench.test_display_map (tag): pass; test_t2_sevenseg_marquee_bench.test_random_config (tag): pass | pass | C_an_digit0 (pending) |
|  |  | formal | test_t2_sevenseg_marquee_bench.test_display_map (replan formal->simulation): pass | pass |  |
| **REQ-04** Digit 7 (leftmost, AN[7]) shows MSG[POS]. | t2_sevenseg_marquee_top | simulation | test_t2_sevenseg_marquee_bench.test_display_map (tag): pass; test_t2_sevenseg_marquee_bench.test_random_config (tag): pass | pass | C_an_digit7 (pending) |
| **REQ-05** With LENGTH below 8 the message repeats across the eight digits. | - | simulation | test_t2_sevenseg_marquee_bench.test_display_map (tag): pass; test_t2_sevenseg_marquee_bench.test_random_config (tag): pass | pass | - |
| **REQ-06** With CTRL.SCROLL = 1 POS moves by one every SCROLL_CYCLES clocks with no stop condition. | - | simulation | test_t2_sevenseg_marquee_bench.test_scroll_forward (tag): pass; test_t2_sevenseg_marquee_bench.test_scroll_reverse (tag): pass | pass | - |
| **REQ-07** DIR = 0 increments POS per step. | - | simulation | test_t2_sevenseg_marquee_bench.test_scroll_forward (tag): pass | pass | - |
| **REQ-08** DIR = 1 decrements POS per step modulo LENGTH. | - | simulation | test_t2_sevenseg_marquee_bench.test_scroll_reverse (tag): pass | pass | - |
| **REQ-09** With CTRL.SCROLL = 0 POS does not change. | - | simulation | test_t2_sevenseg_marquee_bench.test_scroll_hold (tag): pass | pass | - |
|  |  | formal | test_t2_sevenseg_marquee_bench.test_scroll_hold (replan formal->simulation): pass | pass |  |
| **REQ-10** POS can be read and written through the test shell. | - | simulation | test_t2_sevenseg_marquee_bench.test_register_rw (tag): pass; test_t2_sevenseg_marquee_bench.test_length_pos_rules (tag): pass; test_t2_sevenseg_marquee_bench.test_scroll_hold (tag): pass; test_t2_sevenseg_marquee_bench.test_random_config (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** AN[k] is low for the first (DIM + 1) * 2^(REFRESH_BITS - 3) clocks of its slot. | t2_sevenseg_marquee_top | simulation | test_t2_sevenseg_marquee_bench.test_dim_timing (tag): pass; test_t2_sevenseg_marquee_bench.test_random_config (tag): pass | pass | C_an_some_low (pending), C_an_all_off (pending) |
| **REQ-12** DIM = 0 gives 1/8 of the slot lit. | - | simulation | test_t2_sevenseg_marquee_bench.test_dim_timing (tag): pass; test_t2_sevenseg_marquee_bench.test_param_timing (tag): pass | pass | - |
| **REQ-13** DIM = 7 lights the whole slot. | - | simulation | test_t2_sevenseg_marquee_bench.test_dim_timing (tag): pass; test_t2_sevenseg_marquee_bench.test_param_timing (tag): pass | pass | - |
| **REQ-14** At most one AN bit is low at any time. | t2_sevenseg_marquee_top | simulation | test_t2_sevenseg_marquee_bench.test_display_map (tag): pass; test_t2_sevenseg_marquee_bench.test_dim_timing (tag): pass | pass | A_an_at_most_one_low (pass) |
|  |  | formal | test_t2_sevenseg_marquee_bench.test_dim_timing (replan formal->simulation): pass | pass |  |
| **REQ-15** The DESIGN_ID register reads the ASCII string MARQ. | - | simulation | test_t2_sevenseg_marquee_bench.test_reset_defaults (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** The top module is named t2_sevenseg_marquee_top with ports CA to CG, DP, AN, the USB-UART pins, CLK100MHZ and CPU_RESETN. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-17** The top module has parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, SCROLL_CYCLES and REFRESH_BITS. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | simulation | test_t2_sevenseg_marquee_bench.test_param_timing (tag): pass | pass |  |
| **REQ-18** The registers CTRL (0x00, reset 0), LENGTH (0x01, reset 8), POS (0x02, reset 0) and DIM (0x03, reset 7) are RW with the bit fields of the register map. | - | simulation | test_t2_sevenseg_marquee_bench.test_reset_defaults (tag): pass; test_t2_sevenseg_marquee_bench.test_register_rw (tag): pass; test_t2_sevenseg_marquee_bench.test_unmapped_ignored (tag): pass; test_t2_sevenseg_marquee_bench.test_reset_clears (tag): pass; test_t2_sevenseg_marquee_bench.test_random_config (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** The parameter defaults are SCROLL_CYCLES = 25000000 and REFRESH_BITS = 17. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | simulation | test_t2_sevenseg_marquee_bench.test_param_timing (tag): pass | pass |  |
| **REQ-20** The parameter default CLKS_PER_BIT is 868. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-21** The brightness register is named DIM with field [2:0] range 0..7. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | simulation | test_t2_sevenseg_marquee_bench.test_reset_defaults (tag): pass; test_t2_sevenseg_marquee_bench.test_register_rw (tag): pass | pass |  |
| **REQ-22** A write of LENGTH 0 or above 16 leaves LENGTH unchanged. | - | simulation | test_t2_sevenseg_marquee_bench.test_length_pos_rules (tag): pass; test_t2_sevenseg_marquee_bench.test_random_config (tag): pass | pass | - |
|  |  | formal | test_t2_sevenseg_marquee_bench.test_length_pos_rules (replan formal->simulation): pass | pass |  |
| **REQ-23** A write to POS with a value >= LENGTH leaves POS unchanged. | - | simulation | test_t2_sevenseg_marquee_bench.test_length_pos_rules (tag): pass; test_t2_sevenseg_marquee_bench.test_random_config (tag): pass | pass | - |
|  |  | formal | test_t2_sevenseg_marquee_bench.test_length_pos_rules (replan formal->simulation): pass | pass |  |
| **REQ-24** CTRL resets to 0 so CTRL.SCROLL is 0 after reset. | - | simulation | test_t2_sevenseg_marquee_bench.test_reset_defaults (tag): pass; test_t2_sevenseg_marquee_bench.test_scroll_forward (tag): pass; test_t2_sevenseg_marquee_bench.test_reset_clears (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |

Artefacts: 18 (18 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T06:06:25Z: text changed none; evidence changed none; stale none; added none; removed none.
