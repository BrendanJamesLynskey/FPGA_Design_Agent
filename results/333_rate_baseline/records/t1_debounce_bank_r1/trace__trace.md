# Traceability matrix: t1_debounce_bank_r1

Generated 2026-12-21T15:25:57Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `faad89981ced` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The design has 16 inputs numbered 0 to 15. | - | simulation | debounce_bank_bench.test_input_mapping (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** Input 0 is BTNC. | - | simulation | debounce_bank_bench.test_input_mapping (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** Input k is SW[k] for k 1 to 15. | - | simulation | debounce_bank_bench.test_input_mapping (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** Each input has its own 2-flop synchroniser. | - | simulation | debounce_bank_bench.test_latency (tag): pass | pass | - |
| **REQ-05** Each input has its own debounce counter. | - | simulation | debounce_bank_bench.test_independence (tag): pass | pass | - |
| **REQ-06** A clean level changes only after the synchronised input has held the new level for DEBOUNCE_CYCLES consecutive clocks. | - | simulation | debounce_bank_bench.test_latency (tag): pass; debounce_bank_bench.test_debounce_boundary (tag): pass; debounce_bank_bench.test_random_activity (tag): pass | pass | - |
|  |  | formal | debounce_bank_bench.test_debounce_boundary (replan formal->simulation): pass | pass |  |
| **REQ-07** A pulse shorter than DEBOUNCE_CYCLES clocks never changes the clean level, whatever its alignment with other inputs. | - | simulation | debounce_bank_bench.test_debounce_boundary (tag): pass; debounce_bank_bench.test_independence (tag): pass; debounce_bank_bench.test_random_activity (tag): pass | pass | - |
|  |  | formal | debounce_bank_bench.test_independence (replan formal->simulation): pass | pass |  |
| **REQ-08** Each input has an 8-bit counter COUNT[k] that increments by 1 on each change of its clean level. | - | simulation | debounce_bank_bench.test_counters_wrap (tag): pass; debounce_bank_bench.test_count_clear (tag): pass; debounce_bank_bench.test_random_activity (tag): pass | pass | - |
| **REQ-09** COUNT[k] wraps from 255 to 0. | - | simulation | debounce_bank_bench.test_counters_wrap (tag): pass | pass | - |
| **REQ-10** EDGES bit k is set by a rising clean edge on input k when RISE_EN bit k is 1. | - | simulation | debounce_bank_bench.test_edges_select (tag): pass; debounce_bank_bench.test_random_activity (tag): pass | pass | - |
| **REQ-11** EDGES bit k is set by a falling clean edge on input k when FALL_EN bit k is 1. | - | simulation | debounce_bank_bench.test_edges_select (tag): pass; debounce_bank_bench.test_random_activity (tag): pass | pass | - |
| **REQ-12** Writing a 1 to EDGES bit k clears bit k, other bits stay unchanged. | - | simulation | debounce_bank_bench.test_edges_select (tag): pass; debounce_bank_bench.test_random_activity (tag): pass | pass | - |
|  |  | formal | debounce_bank_bench.test_edges_select (replan formal->simulation): pass | pass |  |
| **REQ-13** CPU_RESETN low clears the levels to 0, EDGES to 0, every count to 0, RISE_EN to 0xFFFF, FALL_EN to 0x0000. | - | simulation | debounce_bank_bench.test_reset_defaults (tag): pass; debounce_bank_bench.test_reset_mid_activity (tag): pass; debounce_bank_bench.test_reset_up_switch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** A switch already up at reset gives a rising edge DEBOUNCE_CYCLES clocks after reset. | - | simulation | debounce_bank_bench.test_reset_up_switch (tag): pass | pass | - |
| **REQ-15** The test shell at 115200 baud reads LEVEL, COUNT0..COUNT3 and EDGES. | - | simulation | debounce_bank_bench.test_shell_regs (tag): pass; debounce_bank_bench.test_random_activity (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** The test shell clears EDGES bits by writing ones. | - | simulation | debounce_bank_bench.test_edges_select (tag): pass; debounce_bank_bench.test_shell_regs (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** The test shell writes RISE_EN and FALL_EN. | - | simulation | debounce_bank_bench.test_edges_select (tag): pass; debounce_bank_bench.test_shell_regs (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** The design ID reads as the ASCII string DBNK. | - | simulation | debounce_bank_bench.test_reset_defaults (tag): pass; debounce_bank_bench.test_shell_regs (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** The top module is named t1_debounce_bank_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-20** The top module has parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, DEBOUNCE_CYCLES. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-21** LED[15:0] show the sixteen clean levels. | - | simulation | debounce_bank_bench.test_input_mapping (tag): pass; debounce_bank_bench.test_latency (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** The register map is LEVEL 0x00, EDGES 0x01, RISE_EN 0x02, FALL_EN 0x03, COUNT0 0x04, COUNT1 0x05, COUNT2 0x06, COUNT3 0x07. | - | simulation | debounce_bank_bench.test_reset_defaults (tag): pass; debounce_bank_bench.test_unmapped (tag): pass; debounce_bank_bench.test_shell_regs (tag): pass | pass | - |
| **REQ-23** Offsets 0x08-0x7F read 0, writes to them and to LEVEL are ignored. | - | simulation | debounce_bank_bench.test_unmapped (tag): pass | pass | - |
| **REQ-24** Any write to COUNT0, COUNT1, COUNT2 or COUNT3 clears its four counters. | - | simulation | debounce_bank_bench.test_count_clear (tag): pass; debounce_bank_bench.test_random_activity (tag): pass | pass | - |
| **REQ-25** The ports are CLK100MHZ, CPU_RESETN, SW[15:0], BTNC, LED[15:0], UART_TXD_IN, UART_RXD_OUT with the stated directions. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-26** DEBOUNCE_CYCLES defaults to 2000000 clocks. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-27** The design meets timing at 100 MHz on CLK100MHZ. | - | analysis | post_route:setup (testplan proof): pending | pending | - |

Artefacts: 13 (13 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T15:25:57Z: text changed none; evidence changed none; stale none; added none; removed none.
