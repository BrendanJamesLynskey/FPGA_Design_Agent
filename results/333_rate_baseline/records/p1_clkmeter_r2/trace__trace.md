# Traceability matrix: p1_clkmeter_r2

Generated 2026-12-21T05:21:12Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `dd26e01a8bd8` (dirty tree); knowledge-bank pin `eaf6794`; 24 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** COUNT counts the rising edges of the c3clk (pin C3) inside the gate. | - | simulation | p1_clkmeter_bench.test_measurement_gates (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-02** The gate length is counted in cycles of the 156.25 MHz GT reference clock MGTREFCLK0, which is the ruler. | - | simulation | p1_clkmeter_bench.test_measurement_gates (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-03** GATE_LEN resets to 156250000 cycles. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_gate_len_clamp (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-04** A write of GATE_LEN below 1000 is stored as 1000. | - | simulation | p1_clkmeter_bench.test_gate_len_clamp (tag): pass; p1_clkmeter_bench.test_gate_len_write_while_busy (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-45** A read of GATE_LEN after a write below 1000 returns 1000. | - | simulation | p1_clkmeter_bench.test_gate_len_clamp (tag): pass | pass | - |
| **REQ-05** Writing CTRL bit 0 = 1 while STATUS.BUSY = 0 runs exactly one measurement. | - | simulation | p1_clkmeter_bench.test_measurement_gates (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-06** A START written while STATUS.BUSY = 1 has no effect on the running measurement. | - | simulation | p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_start_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-07** CTRL bit 0 reads 0 after a write (self-clearing). | - | simulation | p1_clkmeter_bench.test_register_access (tag): pass; p1_clkmeter_bench.test_measurement_gates (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** CTRL bit 1 LED_EN resets to 0. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_leds (tag): pass | pass | - |
| **REQ-09** STATUS.BUSY is 1 from START until the gate ends. | - | simulation | p1_clkmeter_bench.test_measurement_gates (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_measurement_gates (replan formal->simulation): pass | pass |  |
| **REQ-10** STATUS.DONE is cleared by START. | - | simulation | p1_clkmeter_bench.test_measurement_gates (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_measurement_gates (replan formal->simulation): pass | pass |  |
| **REQ-11** COUNT holds the c3clk rising edges of the last completed gate. | - | simulation | p1_clkmeter_bench.test_measurement_gates (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-12** GATE_ACTUAL equals the GATE_LEN value in force at START. | - | simulation | p1_clkmeter_bench.test_gate_len_clamp (tag): pass; p1_clkmeter_bench.test_measurement_gates (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_measurement_gates (replan formal->simulation): pass | pass |  |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-13** MEAS_DONE increments by 1 at each completed measurement. | - | simulation | p1_clkmeter_bench.test_measurement_gates (tag): pass; p1_clkmeter_bench.test_start_while_busy (tag): pass; p1_clkmeter_bench.test_meas_done_wrap (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-14** The frequency COUNT x 156.25 MHz / GATE_ACTUAL of the C3 clock is within 100 ppm of 25 MHz on the board. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-16** With LED_EN = 1, led[0] toggles every 12500000 c3clk cycles. | p1_clkmeter_core | simulation | p1_clkmeter_bench.test_leds (tag): pass | pass | C_led0_high (pending) |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-17** With LED_EN = 1, led[1] toggles every 78125000 refclk cycles. | p1_clkmeter_core | simulation | p1_clkmeter_bench.test_leds (tag): pass | pass | C_led1_high (pending) |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-18** led[1:0] = 0 whenever LED_EN = 0. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_leds (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_leds (replan formal->simulation): pass | pass |  |
| **REQ-19** led[1:0] = 0 after reset until LED_EN is written 1. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_leds (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_reset_values (replan formal->simulation): pass | pass |  |
| **REQ-20** The register map has GATE_LEN at 0x010, CTRL at 0x014, STATUS at 0x018, COUNT at 0x01C, GATE_ACTUAL at 0x020 and MEAS_DONE at 0x024. | - | simulation | p1_clkmeter_bench.test_register_access (tag): pass; p1_clkmeter_bench.test_measurement_gates (tag): pass | pass | - |
| **REQ-21** The data/jtag_bus.sv module is instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-22** The design uses the register port h_we, h_re, h_addr[11:0], h_wdata[31:0] and h_rdata[31:0] in the clk domain of jtag_bus. | - | simulation | p1_clkmeter_bench.test_register_access (tag): pass; p1_clkmeter_bench.test_structural_ports (tag): pass | pass | - |
| **REQ-23** A write takes effect 1 clock after h_we. | p1_clkmeter_core | simulation | p1_clkmeter_bench.test_register_access (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | C_h_we_seen (pending) |
|  |  | formal | p1_clkmeter_bench.test_register_access (replan formal->simulation): pass | pass |  |
| **REQ-24** h_rdata shows the addressed register within 2 clocks after h_re. | p1_clkmeter_core | simulation | p1_clkmeter_bench.test_register_access (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | C_h_re_seen (pending), C_rdata_nonzero (pending) |
|  |  | formal | p1_clkmeter_bench.test_register_access (replan formal->simulation): pass | pass |  |
| **REQ-25** Unmapped addresses read 0. | p1_clkmeter_core | simulation | p1_clkmeter_bench.test_register_access (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | C_unmapped_read (pending) |
|  |  | formal | p1_clkmeter_bench.test_register_access (replan formal->simulation): pass | pass |  |
| **REQ-26** ID at 0x000 reads 0x20910001. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_register_access (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** BUILD at 0x004 reads the USR_ACCESS word of USR_ACCESSE2. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-28** SCRATCH at 0x008 reads back the 32 bits written. | - | simulation | p1_clkmeter_bench.test_register_access (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29** The outputs led[1:0] are on the two KR260 user LED pins. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-30** The measured clock input is on pin C3. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-31** sfp_tx_disable is 1 at all times. | p1_clkmeter_core | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_sfp_tx_disable_always (tag): pass | pass | A_sfp_tx_disable_high (pass) |
|  |  | formal | p1_clkmeter_bench.test_sfp_tx_disable_always (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-32** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-33** The design uses 1 GT reference clock buffer. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-34** Unmapped addresses ignore writes. | - | simulation | p1_clkmeter_bench.test_register_access (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_register_access (replan formal->simulation): pass | pass |  |
| **REQ-35** SCRATCH resets to 0. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass | pass | - |
| **REQ-36** STATUS.BUSY, STATUS.DONE, COUNT, GATE_ACTUAL and MEAS_DONE read 0 after reset and before the first measurement. | - | simulation | p1_clkmeter_bench.test_reset_values (tag): pass; p1_clkmeter_bench.test_measurement_gates (tag): pass | pass | - |
| **REQ-37** COUNT is 32 bits wide. | - | simulation | p1_clkmeter_bench.test_measurement_gates (tag): pass | pass | - |
| **REQ-38** MEAS_DONE wraps from 0xFFFFFFFF to 0 at 32 bits. | - | simulation | p1_clkmeter_bench.test_meas_done_wrap (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_meas_done_wrap (replan formal->simulation): pass | pass |  |
| **REQ-39** The clamp of GATE_LEN to 1000 happens at the write, not at START. | - | simulation | p1_clkmeter_bench.test_gate_len_clamp (tag): pass | pass | - |
| **REQ-40** A GATE_LEN write while STATUS.BUSY = 1 is not stored. | - | simulation | p1_clkmeter_bench.test_gate_len_write_while_busy (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_gate_len_write_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-46** A GATE_LEN write while STATUS.BUSY = 1 does not apply at the next START. | - | simulation | p1_clkmeter_bench.test_gate_len_write_while_busy (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p1_clkmeter_bench.test_gate_len_write_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-41** COUNT differs by at most 1 edge from the true number of c3clk rising edges in the gate. | - | simulation | p1_clkmeter_bench.test_measurement_gates (tag): pass; p1_clkmeter_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-42** The top module is p1_clkmeter_top in rtl/p1_clkmeter_top.sv, with the register-port core p1_clkmeter_core in rtl/p1_clkmeter_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-43** The clock pair (refclk, c3clk) is declared asynchronous. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-44** The C3 clock crossing into the refclk domain uses a two-flop synchroniser. | - | analysis | post_route:setup (testplan proof): pass | pass | - |

Artefacts: 18 (18 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T05:20:16Z: text changed none; evidence changed none; stale none; added none; removed none.
