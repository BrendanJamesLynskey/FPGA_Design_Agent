# Traceability matrix: p1_clkmeter_r1

Generated 2026-12-20T12:21:16Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `51108d2372ee` (dirty tree); knowledge-bank pin `eaf6794`; 24 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The design counts rising edges of the C3 clock over a gate of GATE_LEN clk_ref cycles of the 156.25 MHz GT reference clock. | - | simulation | clkmeter_bench.test_measure_basic (tag): pass; clkmeter_bench.test_meas_done_multi (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** GATE_LEN resets to 156250000. | - | simulation | clkmeter_bench.test_reset_values (tag): pass; clkmeter_bench.test_reset_mid_run (tag): pass | pass | - |
| **REQ-03** After a write of GATE_LEN below 1000, GATE_LEN reads back 1000. | - | simulation | clkmeter_bench.test_gate_len_clamp (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-41** After a write of GATE_LEN below 1000, the next gate lasts 1000 clk_ref cycles. | - | simulation | clkmeter_bench.test_gate_len_clamp (tag): pass | pass | - |
| **REQ-31** A write of GATE_LEN while BUSY is 1 is ignored, so the register keeps its previous value. | - | simulation | clkmeter_bench.test_busy_ignore (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_busy_ignore (replan formal->simulation): pass | pass |  |
| **REQ-42** The running gate keeps the GATE_LEN value latched at START. | - | simulation | clkmeter_bench.test_busy_ignore (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_busy_ignore (replan formal->simulation): pass | pass |  |
| **REQ-04** Writing CTRL bit 0 while BUSY is 0 runs exactly one measurement. | - | simulation | clkmeter_bench.test_measure_basic (tag): pass; clkmeter_bench.test_busy_ignore (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measure_basic (replan formal->simulation): pass | pass |  |
| **REQ-05** Writing CTRL bit 0 while BUSY is 1 has no effect on the running measurement. | - | simulation | clkmeter_bench.test_busy_ignore (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_busy_ignore (replan formal->simulation): pass | pass |  |
| **REQ-06** CTRL bit 0 reads 0 after any write. | - | simulation | clkmeter_bench.test_reset_values (tag): pass; clkmeter_bench.test_measure_basic (tag): pass | pass | - |
| **REQ-07** At the end of a gate COUNT holds the C3 rising edges counted in that gate. | - | simulation | clkmeter_bench.test_measure_basic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** At the end of a gate GATE_ACTUAL equals the GATE_LEN value used for that gate. | - | simulation | clkmeter_bench.test_gate_len_clamp (tag): pass; clkmeter_bench.test_measure_basic (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measure_basic (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** STATUS bit 0 BUSY is 1 from START until the result registers are valid. | - | simulation | clkmeter_bench.test_measure_basic (tag): pass; clkmeter_bench.test_meas_done_multi (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measure_basic (replan formal->simulation): pass | pass |  |
| **REQ-10** STATUS bit 1 DONE clears when START is accepted. | - | simulation | clkmeter_bench.test_measure_basic (tag): pass; clkmeter_bench.test_meas_done_multi (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measure_basic (replan formal->simulation): pass | pass |  |
| **REQ-32** STATUS bit 1 DONE sets when COUNT and GATE_ACTUAL are valid. | - | simulation | clkmeter_bench.test_measure_basic (tag): pass; clkmeter_bench.test_meas_done_multi (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_measure_basic (replan formal->simulation): pass | pass |  |
| **REQ-11** MEAS_DONE increments by 1 per completed measurement. | - | simulation | clkmeter_bench.test_meas_done_multi (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** MEAS_DONE is 0 after reset. | - | simulation | clkmeter_bench.test_reset_values (tag): pass; clkmeter_bench.test_reset_mid_run (tag): pass | pass | - |
| **REQ-43** MEAS_DONE returns to 0 only by reset or by wrapping at 2^32. | - | simulation | clkmeter_bench.test_meas_done_multi (tag): pass | pass | - |
| **REQ-12** COUNT x 156.25 MHz / GATE_ACTUAL is within 100 ppm of 25 MHz on the board. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-13** The frequency computed from five one-second measurements spreads by at most 1 ppm. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-14** Measurements with gates other than one second return GATE_ACTUAL equal to the GATE_LEN set. | - | simulation | clkmeter_bench.test_gate_len_clamp (tag): pass; clkmeter_bench.test_meas_done_multi (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** led[0] toggles every 12500000 clk_c3 cycles when LED_EN is 1. | - | simulation | clkmeter_bench.test_led_blink (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-16** led[1] toggles every 78125000 clk_ref cycles when LED_EN is 1. | - | simulation | clkmeter_bench.test_led_blink (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-17** Both LEDs are 0 while CTRL bit 1 LED_EN is 0. | - | simulation | clkmeter_bench.test_led_blink (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_led_blink (replan formal->simulation): pass | pass |  |
| **REQ-18** CTRL bit 1 LED_EN is 0 after reset. | - | simulation | clkmeter_bench.test_reset_values (tag): pass; clkmeter_bench.test_led_blink (tag): pass; clkmeter_bench.test_reset_mid_run (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_reset_values (replan formal->simulation): pass | pass |  |
| **REQ-19** The register map follows the request, with each register from 0x010 at the address and access type listed in the request. | - | simulation | clkmeter_bench.test_reset_values (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-20** The design uses data/jtag_bus.sv unchanged as the host register bus. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-21** The register port uses the signals h_we, h_re, h_addr[11:0], h_wdata[31:0], h_rdata[31:0] in the clk domain. | - | simulation | clkmeter_bench.test_regport_timing (tag): pass | pass | - |
| **REQ-22** Every register is 32 bits wide at a 4-byte address step. | - | simulation | clkmeter_bench.test_regport_timing (tag): pass | pass | - |
| **REQ-23** A write takes effect 1 clock after h_we. | - | simulation | clkmeter_bench.test_regport_timing (tag): pass; clkmeter_bench.test_measure_basic (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_regport_timing (replan formal->simulation): pass | pass |  |
| **REQ-24** h_rdata shows the addressed register at most 2 clocks after h_re. | - | simulation | clkmeter_bench.test_regport_timing (tag): pass; clkmeter_bench.test_measure_basic (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_regport_timing (replan formal->simulation): pass | pass |  |
| **REQ-34** h_rdata holds the addressed register value until the next h_re. | - | simulation | clkmeter_bench.test_regport_timing (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_regport_timing (replan formal->simulation): pass | pass |  |
| **REQ-25** Unmapped addresses read 0. | - | simulation | clkmeter_bench.test_unmapped_access (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_unmapped_access (replan formal->simulation): pass | pass |  |
| **REQ-35** Writes to unmapped addresses are ignored. | - | simulation | clkmeter_bench.test_unmapped_access (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_unmapped_access (replan formal->simulation): pass | pass |  |
| **REQ-26** ID at 0x000 reads 0x20910001. | - | simulation | clkmeter_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** BUILD at 0x004 reads the USR_ACCESS word from the USR_ACCESSE2 primitive. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-28** SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | clkmeter_bench.test_regport_timing (tag): pass; clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_regport_timing (replan formal->simulation): pass | pass |  |
| **REQ-36** SCRATCH resets to 0. | - | simulation | clkmeter_bench.test_reset_values (tag): pass; clkmeter_bench.test_reset_mid_run (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_reset_values (replan formal->simulation): pass | pass |  |
| **REQ-29** sfp_tx_disable is 1 at all times. | - | simulation | clkmeter_bench.test_reset_values (tag): pass; clkmeter_bench.test_led_blink (tag): pass | pass | - |
|  |  | formal | clkmeter_bench.test_reset_values (replan formal->simulation): pass | pass |  |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-30** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-37** The core rst port is active high. | - | simulation | clkmeter_bench.test_reset_mid_run (tag): pass | pass | - |
| **REQ-38** The top-level module is named p1_clkmeter_top in rtl/p1_clkmeter_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-39** The register bus clock is the 156.25 MHz reference clock clk_ref. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-40** The clock pair clk_ref / clk_c3 is declared asynchronous. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-44** The C3 count crosses to clk_ref through a handshake. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-45** The gate enable crosses to clk_c3 through a 3-stage synchroniser. | - | analysis | post_route:setup (testplan proof): pass | pass | - |

Artefacts: 10 (10 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-20T12:20:09Z: text changed none; evidence changed none; stale none; added none; removed none.
