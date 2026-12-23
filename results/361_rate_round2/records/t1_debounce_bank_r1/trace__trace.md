# Traceability matrix: t1_debounce_bank_r1

Generated 2026-12-23T18:14:57Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `c0b15ae46e98` (dirty tree); knowledge-bank pin `eaf6794`; 30 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Input 0 is BTNC. | t1_debounce_bank_top | simulation | bench_debounce.test_input_mapping (tag): pass | pass | C_led_btnc (pending) |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-15** Input k is SW[k] for k from 1 to 15. | t1_debounce_bank_top | simulation | bench_debounce.test_input_mapping (tag): pass | pass | C_led_sw15 (pending) |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-02** Each input has its own synchroniser and its own debounce counter. | - | simulation | bench_debounce.test_input_mapping (tag): pass; bench_debounce.test_bounce_and_isolation (tag): pass; bench_debounce.test_random_traffic (tag): pass | pass | - |
| **REQ-03** The clean level of an input changes only after the synchronised input has differed from it for DEBOUNCE_CYCLES consecutive clocks. | - | simulation | bench_debounce.test_debounce_boundary (tag): pass; bench_debounce.test_bounce_and_isolation (tag): pass; bench_debounce.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_debounce.test_debounce_boundary (replan formal->simulation): pass | pass |  |
| **REQ-04** A pulse on one input shorter than DEBOUNCE_CYCLES clocks leaves its clean level unchanged. | - | simulation | bench_debounce.test_debounce_boundary (tag): pass; bench_debounce.test_bounce_and_isolation (tag): pass; bench_debounce.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_debounce.test_bounce_and_isolation (replan formal->simulation): pass | pass |  |
| **REQ-16** A pulse on one input leaves the clean level of every other input unchanged. | - | simulation | bench_debounce.test_bounce_and_isolation (tag): pass; bench_debounce.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_debounce.test_bounce_and_isolation (replan formal->simulation): pass | pass |  |
| **REQ-05** LED[k] equals the clean level of input k for k from 0 to 15. | t1_debounce_bank_top | simulation | bench_debounce.test_input_mapping (tag): pass; bench_debounce.test_debounce_boundary (tag): pass; bench_debounce.test_random_traffic (tag): pass | pass | C_led_btnc (pending), C_led_sw15 (pending), C_led_all_high (pending), C_led_nonzero (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-06** Each input's change counter increments by 1 on every change of its clean level. | - | simulation | bench_debounce.test_edges_and_counts (tag): pass; bench_debounce.test_count_wrap (tag): pass; bench_debounce.test_random_traffic (tag): pass | pass | - |
| **REQ-07** An edge flag is set when a clean-level edge of a kind selected for that input occurs. | - | simulation | bench_debounce.test_edges_and_counts (tag): pass; bench_debounce.test_same_clock_set_wins (tag): pass; bench_debounce.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_debounce.test_edges_and_counts (replan formal->simulation): pass | pass |  |
| **REQ-08** Writing a 1 to a bit of EDGES clears that flag. | - | simulation | bench_debounce.test_edges_and_counts (tag): pass; bench_debounce.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_debounce.test_edges_and_counts (replan formal->simulation): pass | pass |  |
| **REQ-17** Writing a 0 to a bit of EDGES leaves that flag unchanged. | - | simulation | bench_debounce.test_edges_and_counts (tag): pass; bench_debounce.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_debounce.test_edges_and_counts (replan formal->simulation): pass | pass |  |
| **REQ-09** Each input has a rising-edge select bit RISE_EN[k] and a falling-edge select bit FALL_EN[k], with both set meaning both edges. | - | simulation | bench_debounce.test_edges_and_counts (tag): pass; bench_debounce.test_random_traffic (tag): pass | pass | - |
| **REQ-10** CPU_RESETN low resets all registers, counters, flags and synchronisers. | t1_debounce_bank_top | simulation | bench_debounce.test_reset_behaviour (tag): pass | pass | A_led_clear_after_reset (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** The LEVEL, COUNT0..COUNT3 and EDGES registers are readable over the test shell at 115200 baud. | - | simulation | bench_debounce.test_reset_values_and_design_id (tag): pass; bench_debounce.test_input_mapping (tag): pass; bench_debounce.test_count_wrap (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** The edge flags are clearable over the test shell by writing 1s to EDGES. | - | simulation | bench_debounce.test_edges_and_counts (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** The counts are clearable over the test shell by writing COUNT0..COUNT3. | - | simulation | bench_debounce.test_edges_and_counts (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** RISE_EN is writable over the test shell. | - | simulation | bench_debounce.test_edges_and_counts (tag): pass; bench_debounce.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** FALL_EN is writable over the test shell. | - | simulation | bench_debounce.test_edges_and_counts (tag): pass; bench_debounce.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** The DESIGN_ID register reads the ASCII value DBNK (0x44424E4B). | - | simulation | bench_debounce.test_reset_values_and_design_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** The top module is named t1_debounce_bank_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-20** The top module has the parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP and DEBOUNCE_CYCLES. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-21** The register map is LEVEL 0x00 RO, EDGES 0x01 RW, RISE_EN 0x02 RW, FALL_EN 0x03 RW, COUNT0 0x04 RW, COUNT1 0x05 RW, COUNT2 0x06 RW, COUNT3 0x07 RW. | - | simulation | bench_debounce.test_reset_values_and_design_id (tag): pass; bench_debounce.test_edges_and_counts (tag): pass; bench_debounce.test_unmapped_and_readonly (tag): pass | pass | - |
| **REQ-22** Offsets 0x08 to 0x7F read 0. | - | simulation | bench_debounce.test_unmapped_and_readonly (tag): pass | pass | - |
| **REQ-32** Writes to offsets 0x08 to 0x7F are ignored. | - | simulation | bench_debounce.test_unmapped_and_readonly (tag): pass | pass | - |
| **REQ-33** Writes to LEVEL are ignored. | - | simulation | bench_debounce.test_unmapped_and_readonly (tag): pass | pass | - |
| **REQ-23** After reset the clean levels are 0. | t1_debounce_bank_top | simulation | bench_debounce.test_reset_values_and_design_id (tag): pass; bench_debounce.test_reset_behaviour (tag): pass | pass | A_led_clear_after_reset (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** After reset EDGES is 0, every count is 0, RISE_EN is 0xFFFF, FALL_EN is 0x0000. | - | simulation | bench_debounce.test_reset_values_and_design_id (tag): pass; bench_debounce.test_reset_behaviour (tag): pass | pass | - |
| **REQ-25** The default value of DEBOUNCE_CYCLES is 2000000 (20 ms at 100 MHz). | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | simulation | bench_debounce.test_default_parameters (tag): pass | pass |  |
| **REQ-26** A write to COUNT0..COUNT3 leaves EDGES unchanged. | - | simulation | bench_debounce.test_edges_and_counts (tag): pass; bench_debounce.test_random_traffic (tag): pass | pass | - |
| **REQ-27** Any write to COUNT0, COUNT1, COUNT2 or COUNT3 sets the four COUNT[k] fields of that register to 0. | - | simulation | bench_debounce.test_edges_and_counts (tag): pass; bench_debounce.test_random_traffic (tag): pass | pass | - |
| **REQ-28** COUNT[k] is 8 bits wide. | - | simulation | bench_debounce.test_count_wrap (tag): pass; bench_debounce.test_default_parameters (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-34** COUNT[k] wraps to 0 after 255. | - | simulation | bench_debounce.test_count_wrap (tag): pass | pass | - |
|  |  | formal | bench_debounce.test_count_wrap (replan formal->simulation): pass | pass |  |
| **REQ-29** When a set event and a clear write of EDGES[k] fall on the same clock, EDGES[k] is 1 afterwards. | - | simulation | bench_debounce.test_same_clock_set_wins (tag): pass | pass | - |
|  |  | formal | bench_debounce.test_same_clock_set_wins (replan formal->simulation): pass | pass |  |
| **REQ-30** CPU_RESETN is an active-low asynchronous input with synchronised release that resets the running design. | t1_debounce_bank_top | simulation | bench_debounce.test_reset_behaviour (tag): pass | pass | A_led_clear_after_reset (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |

Artefacts: 16 (16 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-23T17:58:32Z: text changed none; evidence changed none; stale none; added none; removed none.
