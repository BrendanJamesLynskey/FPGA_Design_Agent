# Traceability matrix: p1_clkmeter_r1

Generated 2026-12-19T10:59:31Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `e3216f408958` (dirty tree); knowledge-bank pin `eaf6794`; 24 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** COUNT counts the rising edges of the clk25 (C3) clock while the gate is open. | - | simulation | p1_clkmeter_bench.test_measure_1000 (tag): pass; p1_clkmeter_bench.test_consecutive_measurements (tag): pass; p1_clkmeter_bench.test_count_156250 (tag): pass; p1_clkmeter_bench.test_count_not_gated_by_led_en (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-02** The gate length is a number of cycles of the 156.25 MHz GT reference clock MGTREFCLK0 of the SFP quad. | - | simulation | p1_clkmeter_bench.test_measure_1000 (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-03** GATE_LEN resets to 156250000. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_reset_mid_measurement (tag): pass | pass | - |
| **REQ-04** A START write while BUSY is 0 runs exactly one measurement. | - | simulation | p1_clkmeter_bench.test_measure_1000 (tag): pass; p1_clkmeter_bench.test_consecutive_measurements (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_consecutive_measurements (replan formal->simulation): pass | pass |  |
| **REQ-05** A START write while BUSY is 1 is ignored. | - | simulation | p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_start_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-06** CTRL bit 0 reads 0 after the write that set it. | - | simulation | p1_clkmeter_bench.test_register_access (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass | pass | - |
| **REQ-07** A GATE_LEN write with a value below 1000 is stored as 1000. | - | simulation | p1_clkmeter_bench.test_gate_len_clamp (tag): pass; p1_clkmeter_bench.test_measure_1000 (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_gate_len_clamp (replan formal->simulation): pass | pass |  |
| **REQ-38** GATE_LEN reads 1000 after a write with a value below 1000. | - | simulation | p1_clkmeter_bench.test_gate_len_clamp (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_gate_len_clamp (replan formal->simulation): pass | pass |  |
| **REQ-08** GATE_ACTUAL equals the GATE_LEN value latched at START for every completed measurement. | - | simulation | p1_clkmeter_bench.test_measure_1000 (tag): pass; p1_clkmeter_bench.test_consecutive_measurements (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_count_156250 (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_measure_1000 (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** STATUS bit 0 BUSY is 1 from START until the result registers are valid. | - | simulation | p1_clkmeter_bench.test_measure_1000 (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_measure_1000 (replan formal->simulation): pass | pass |  |
| **REQ-10** STATUS bit 1 DONE is cleared by START. | - | simulation | p1_clkmeter_bench.test_measure_1000 (tag): pass; p1_clkmeter_bench.test_consecutive_measurements (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_consecutive_measurements (replan formal->simulation): pass | pass |  |
| **REQ-11** DONE is set in the same clock in which the result registers become valid. | - | simulation | p1_clkmeter_bench.test_measure_1000 (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_measure_1000 (replan formal->simulation): pass | pass |  |
| **REQ-12** MEAS_DONE increments by 1 per completed measurement. | - | simulation | p1_clkmeter_bench.test_measure_1000 (tag): pass; p1_clkmeter_bench.test_consecutive_measurements (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_consecutive_measurements (replan formal->simulation): pass | pass |  |
| **REQ-13** MEAS_DONE resets to 0. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_reset_mid_measurement (tag): pass | pass | - |
| **REQ-14** led[0] toggles every 12500000 clk25 cycles when LED_EN is 1. | p1_clkmeter_core | simulation | p1_clkmeter_bench.test_count_not_gated_by_led_en (tag): pass; p1_clkmeter_bench.test_leds (tag): pass | pass | C_led_on (pending), C_led0_on (pending) |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-15** led[1] toggles every 78125000 clk cycles when LED_EN is 1. | p1_clkmeter_core | simulation | p1_clkmeter_bench.test_leds (tag): pass | pass | C_led_on (pending), C_led1_on (pending) |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-16** Both LEDs are 0 while LED_EN is 0. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_count_not_gated_by_led_en (tag): pass; p1_clkmeter_bench.test_leds (tag): pass; p1_clkmeter_bench.test_reset_mid_measurement (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_leds (replan formal->simulation): pass | pass |  |
| **REQ-17** LED_EN resets to 0 so both LEDs are 0 after reset. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_leds (tag): pass; p1_clkmeter_bench.test_reset_mid_measurement (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_reset_mid_measurement (replan formal->simulation): pass | pass |  |
| **REQ-18** The register map places GATE_LEN at 0x010 (RW), CTRL at 0x014 (RW), STATUS at 0x018 (RO), COUNT at 0x01C (RO), GATE_ACTUAL at 0x020 (RO), MEAS_DONE at 0x024 (RO). | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_register_access (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-19** The frequency COUNT x 156.25 MHz / GATE_ACTUAL of a one-second measurement is within 100 ppm of 25 MHz on the board. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-20** Five consecutive one-second measurements differ by at most 2 counts in COUNT. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-21** COUNT is within +-2 of the ideal edge count in simulation for gate lengths 1000 and 156250. | - | simulation | p1_clkmeter_bench.test_measure_1000 (tag): pass; p1_clkmeter_bench.test_count_156250 (tag): pass | pass | - |
| **REQ-22** data/jtag_bus.sv is used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-23** Every register is 32 bits wide on a 4-byte step. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_register_access (tag): pass | pass | - |
| **REQ-24** A write takes effect 1 clk cycle after h_we. | p1_clkmeter_core | simulation | p1_clkmeter_bench.test_register_access (tag): pass; p1_clkmeter_bench.test_measure_1000 (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | C_write_seen (pending) |
|  |  | formal | p1_clkmeter_bench.test_register_access (replan formal->simulation): pass | pass |  |
| **REQ-25** h_rdata shows the addressed register within 2 clk cycles after h_re. | p1_clkmeter_core | simulation | p1_clkmeter_bench.test_register_access (tag): pass; p1_clkmeter_bench.test_measure_1000 (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | C_read_seen (pending) |
|  |  | formal | p1_clkmeter_bench.test_register_access (replan formal->simulation): pass | pass |  |
| **REQ-26** Unmapped addresses read 0. | - | simulation | p1_clkmeter_bench.test_unmapped_addresses (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_unmapped_addresses (replan formal->simulation): pass | pass |  |
| **REQ-27** Writes to unmapped addresses change no register. | - | simulation | p1_clkmeter_bench.test_unmapped_addresses (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_unmapped_addresses (replan formal->simulation): pass | pass |  |
| **REQ-28** ID at 0x000 reads 0x20910001. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_register_access (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29** BUILD at 0x004 reads the USR_ACCESSE2 DATA word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-30** SCRATCH at 0x008 reads back the last value written. | - | simulation | p1_clkmeter_bench.test_register_access (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** SCRATCH resets to 0. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_reset_mid_measurement (tag): pass | pass | - |
| **REQ-32** sfp_tx_disable is 1 at all times. | p1_clkmeter_core | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_reset_mid_measurement (tag): pass | pass | A_sfp_tx_disable_one (pass), A_sfp_tx_disable_after_rst (pass) |
|  |  | formal | p1_clkmeter_bench.test_reset_values (replan formal->simulation): pass | pass |  |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-33** The design instantiates no GT transceiver channel. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-34** The led[1:0] top-module port sits on the two user LED pins. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-39** The clk25 top-module port sits on pin C3. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-35** data/jtag_bus.sv drives the register port h_we, h_re, h_addr, h_wdata. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | simulation | p1_clkmeter_bench.test_register_access (tag): pass | pass |  |
| **REQ-36** h_rdata holds the addressed register value until the next h_re. | - | simulation | p1_clkmeter_bench.test_register_access (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_register_access (replan formal->simulation): pass | pass |  |
| **REQ-37** The design instantiates at most one GT reference clock buffer. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 19 (19 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-34:analysis=fail, REQ-39:analysis=fail (REQ-34:analysis: post_route:setup gate post_route:setup = None \| REQ-39:analysis: post_route:setup gate post_route:setup = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-19T10:56:17Z: text changed none; evidence changed ['REQ-02', 'REQ-22', 'REQ-32', 'REQ-33', 'REQ-35', 'REQ-37']; stale none; added none; removed none.
