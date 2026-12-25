# Traceability matrix: p1_clkmeter_r1

Generated 2026-12-24T07:01:20Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `9dff3c3a0a4c` (dirty tree); knowledge-bank pin `eaf6794`; 25 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** COUNT holds the number of c3_clk rising edges seen during the last completed gate. | - | simulation | bench_p1_clkmeter.test_measurement (tag): pass; bench_p1_clkmeter.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-02** The gate length is counted in cycles of the 156.25 MHz MGTREFCLK0 clock. | - | simulation | bench_p1_clkmeter.test_measurement (tag): pass; bench_p1_clkmeter.test_gate_duration (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-03** GATE_LEN resets to 156250000. | - | simulation | bench_p1_clkmeter.test_reset_values (tag): pass; bench_p1_clkmeter.test_gate_len_clamp (tag): pass; bench_p1_clkmeter.test_reset_mid_operation (tag): pass | pass | - |
| **REQ-04** A gate length below 1000 runs as 1000 reference cycles. | - | simulation | bench_p1_clkmeter.test_gate_len_clamp (tag): pass; bench_p1_clkmeter.test_clamped_gate_runs_1000 (tag): pass | pass | - |
| **REQ-05** Writing 1 to CTRL bit 0 while BUSY is 0 runs exactly one measurement. | - | simulation | bench_p1_clkmeter.test_measurement (tag): pass; bench_p1_clkmeter.test_start_and_gate_len_while_busy (tag): pass; bench_p1_clkmeter.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_start_and_gate_len_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-06** Writing 1 to CTRL bit 0 while BUSY is 1 has no effect. | - | simulation | bench_p1_clkmeter.test_start_and_gate_len_while_busy (tag): pass; bench_p1_clkmeter.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_start_and_gate_len_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-07** CTRL bit 0 reads 0 on the clock after a write. | - | simulation | bench_p1_clkmeter.test_measurement (tag): pass | pass | - |
| **REQ-08** GATE_ACTUAL equals the GATE_LEN value used for the gate. | - | simulation | bench_p1_clkmeter.test_measurement (tag): pass; bench_p1_clkmeter.test_start_and_gate_len_while_busy (tag): pass; bench_p1_clkmeter.test_gate_duration (tag): pass; bench_p1_clkmeter.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_measurement (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** MEAS_DONE increments by 1 at each completed measurement. | - | simulation | bench_p1_clkmeter.test_measurement (tag): pass; bench_p1_clkmeter.test_start_and_gate_len_while_busy (tag): pass; bench_p1_clkmeter.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** led[0] toggles every 12500000 c3_clk cycles when LED_EN is 1. | - | simulation | bench_p1_clkmeter.test_leds (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-11** led[1] toggles every 78125000 ref_clk cycles when LED_EN is 1. | - | simulation | bench_p1_clkmeter.test_leds (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-12** Both LEDs are 0 whenever CTRL bit 1 LED_EN is 0. | - | simulation | bench_p1_clkmeter.test_leds (tag): pass; bench_p1_clkmeter.test_reset_mid_operation (tag): pass; bench_p1_clkmeter.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_leds (replan formal->simulation): pass | pass |  |
| **REQ-13** LED_EN resets to 0, so both LEDs are off after reset. | - | simulation | bench_p1_clkmeter.test_reset_values (tag): pass; bench_p1_clkmeter.test_leds (tag): pass; bench_p1_clkmeter.test_reset_mid_operation (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_reset_values (replan formal->simulation): pass | pass |  |
| **REQ-14** The registers sit at offsets 0x010 GATE_LEN, 0x014 CTRL, 0x018 STATUS, 0x01C COUNT, 0x020 GATE_ACTUAL, 0x024 MEAS_DONE. | - | simulation | bench_p1_clkmeter.test_reset_values (tag): pass; bench_p1_clkmeter.test_register_access (tag): pass; bench_p1_clkmeter.test_random_traffic (tag): pass | pass | - |
| **REQ-15** STATUS bit 0 BUSY is 1 from the START write until the result registers are valid. | - | simulation | bench_p1_clkmeter.test_measurement (tag): pass; bench_p1_clkmeter.test_start_and_gate_len_while_busy (tag): pass; bench_p1_clkmeter.test_gate_duration (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_gate_duration (replan formal->simulation): pass | pass |  |
| **REQ-16** STATUS bit 1 DONE is cleared by START. | - | simulation | bench_p1_clkmeter.test_measurement (tag): pass; bench_p1_clkmeter.test_gate_duration (tag): pass; bench_p1_clkmeter.test_start_and_gate_len_while_busy (testplan proof): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_start_and_gate_len_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-31** STATUS bit 1 DONE is set when COUNT and GATE_ACTUAL are valid. | - | simulation | bench_p1_clkmeter.test_measurement (tag): pass; bench_p1_clkmeter.test_gate_duration (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_gate_duration (replan formal->simulation): pass | pass |  |
| **REQ-17** The measured c3_clk frequency COUNT x 156.25 MHz / GATE_ACTUAL is within 100 ppm of 25 MHz on the board. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-18** Five consecutive one-second measurements give COUNT values that agree within 10 ppm of each other. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-19** data/jtag_bus.sv is used unchanged as the host register bus. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-20** The register port uses h_we, h_re, h_addr[11:0], h_wdata[31:0] and h_rdata[31:0] in the clk domain. | - | simulation | bench_p1_clkmeter.test_reset_values (tag): pass | pass | - |
| **REQ-21** A write takes effect 1 clock after h_we. | - | simulation | bench_p1_clkmeter.test_register_access (tag): pass; bench_p1_clkmeter.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_register_access (replan formal->simulation): pass | pass |  |
| **REQ-22** h_rdata shows the addressed register within 2 clocks after h_re. | - | simulation | bench_p1_clkmeter.test_register_access (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_register_access (replan formal->simulation): pass | pass |  |
| **REQ-32** h_rdata holds the addressed register value until the next h_re. | - | simulation | bench_p1_clkmeter.test_register_access (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_register_access (replan formal->simulation): pass | pass |  |
| **REQ-23** An unmapped address reads 0. | - | simulation | bench_p1_clkmeter.test_register_access (tag): pass; bench_p1_clkmeter.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_register_access (replan formal->simulation): pass | pass |  |
| **REQ-33** A write to an unmapped address changes no register. | - | simulation | bench_p1_clkmeter.test_register_access (tag): pass; bench_p1_clkmeter.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_register_access (replan formal->simulation): pass | pass |  |
| **REQ-24** ID at 0x000 reads 0x20910001. | - | simulation | bench_p1_clkmeter.test_reset_values (tag): pass; bench_p1_clkmeter.test_register_access (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** BUILD at 0x004 reads the USR_ACCESS word from the USR_ACCESSE2 primitive. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-26** SCRATCH at 0x008 resets to 0. | - | simulation | bench_p1_clkmeter.test_reset_values (tag): pass; bench_p1_clkmeter.test_reset_mid_operation (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_reset_values (replan formal->simulation): pass | pass |  |
| **REQ-34** SCRATCH at 0x008 reads back the last value written. | - | simulation | bench_p1_clkmeter.test_register_access (tag): pass; bench_p1_clkmeter.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_register_access (replan formal->simulation): pass | pass |  |
| **REQ-27** The two user LEDs are led[1:0] on the KR260. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-28** The clock under test is the 25 MHz clock on pin C3. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-29** sfp_tx_disable is driven to 1 at all times. | - | simulation | bench_p1_clkmeter.test_reset_values (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_reset_values (replan formal->simulation): pass | pass |  |
| **REQ-30** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-35** The top-level module is p1_clkmeter_top in rtl/p1_clkmeter_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-36** The register bus clock is the reference clock ref_clk at 156.25 MHz. | - | simulation | bench_p1_clkmeter.test_reset_values (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-37** A GATE_LEN write below 1000 is stored as 1000. | - | simulation | bench_p1_clkmeter.test_gate_len_clamp (tag): pass; bench_p1_clkmeter.test_clamped_gate_runs_1000 (tag): pass; bench_p1_clkmeter.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_gate_len_clamp (replan formal->simulation): pass | pass |  |
| **REQ-41** GATE_LEN reads back 1000 after a write of a value below 1000. | - | simulation | bench_p1_clkmeter.test_gate_len_clamp (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_gate_len_clamp (replan formal->simulation): pass | pass |  |
| **REQ-38** A GATE_LEN write while BUSY is 1 is ignored. | - | simulation | bench_p1_clkmeter.test_gate_len_clamp (tag): pass; bench_p1_clkmeter.test_start_and_gate_len_while_busy (tag): pass; bench_p1_clkmeter.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p1_clkmeter.test_start_and_gate_len_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-39** led[0] is active high, so a 1 turns the LED on. | - | simulation | bench_p1_clkmeter.test_leds (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-42** led[1] is active high, so a 1 turns the LED on. | - | simulation | bench_p1_clkmeter.test_leds (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-40** ref_clk is declared asynchronous to c3_clk. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |
| **REQ-43** Every crossing between ref_clk, c3_clk goes through a synchroniser. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |

Artefacts: 10 (10 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-40:analysis=fail, REQ-43:analysis=fail (REQ-40:analysis: post_route:cdc gate post_route:cdc = None \| REQ-43:analysis: post_route:cdc gate post_route:cdc = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T07:01:19Z: text changed none; evidence changed none; stale none; added none; removed none.
