# Traceability matrix: t2_i2c_scanner_r1

Generated 2026-12-22T10:58:34Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `7619ce95775d` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The design scans the TMP_SCL and TMP_SDA bus of the Nexys A7-100T. | - | simulation | i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_reset_mid_scan (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** After a start command the scanner probes every address from 0x08 to 0x77 inclusive in ascending order. | - | simulation | i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_random_scan (tag): pass | pass | - |
| **REQ-03** Each probe is START then the address byte with R/W bit 0 then ACK sampling then STOP before the next address. | t2_i2c_tb | simulation | i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_stretch_and_timeout (tag): pass; i2c_bench.test_random_scan (tag): pass | pass | C_start_cond (pending), C_stop_cond (pending) |
| **REQ-04** An address whose ninth clock shows SDA low sets its map bit. | - | simulation | i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_random_scan (tag): pass | pass | - |
| **REQ-04B** An address whose ninth clock shows SDA high leaves its map bit 0. | - | simulation | i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_empty_scan_lowest_ff (tag): pass; i2c_bench.test_random_scan (tag): pass | pass | - |
| **REQ-05** Addresses 0x00 to 0x07 are never probed. | - | simulation | i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_random_scan (tag): pass | pass | - |
|  |  | formal | i2c_bench.test_scan_results_vs_model (replan formal->simulation): pass | pass |  |
| **REQ-05B** Addresses 0x78 to 0x7F are never probed. | - | simulation | i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_random_scan (tag): pass | pass | - |
|  |  | formal | i2c_bench.test_scan_results_vs_model (replan formal->simulation): pass | pass |  |
| **REQ-06** The scanner sends no byte after the address byte of a probe. | - | simulation | i2c_bench.test_scan_results_vs_model (tag): pass | pass | - |
|  |  | formal | i2c_bench.test_scan_results_vs_model (replan formal->simulation): pass | pass |  |
| **REQ-07** A 128-bit map holds one bit per address, bit n for address n. | - | simulation | i2c_bench.test_smoke_reset_regs (tag): pass; i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_start_ignored_when_busy_and_restart (tag): pass; i2c_bench.test_random_scan (tag): pass | pass | - |
| **REQ-08** The COUNT register equals the number of set map bits. | t2_i2c_tb | simulation | i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_start_ignored_when_busy_and_restart (tag): pass; i2c_bench.test_empty_scan_lowest_ff (tag): pass; i2c_bench.test_random_scan (tag): pass | pass | A_led_step (pass) |
| **REQ-09** The LOWEST register holds the lowest address whose map bit is set. | - | simulation | i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_start_ignored_when_busy_and_restart (tag): pass; i2c_bench.test_empty_scan_lowest_ff (tag): pass; i2c_bench.test_random_scan (tag): pass | pass | - |
| **REQ-10** The busy flag is 1 from the start command until the probe of 0x77 ends. | - | simulation | i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_start_ignored_when_busy_and_restart (tag): pass; i2c_bench.test_reset_mid_scan (tag): pass | pass | - |
| **REQ-10B** The done flag is 1 after the probe of 0x77 ends. | - | simulation | i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_start_ignored_when_busy_and_restart (tag): pass; i2c_bench.test_empty_scan_lowest_ff (tag): pass | pass | - |
| **REQ-11** A start command clears the map and the count before the first probe. | - | simulation | i2c_bench.test_start_ignored_when_busy_and_restart (tag): pass; i2c_bench.test_reset_mid_scan (tag): pass | pass | - |
| **REQ-12** LED[15:0] shows the COUNT value in binary, zero-extended to 16 bits. | t2_i2c_tb | simulation | i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_empty_scan_lowest_ff (tag): pass; i2c_bench.test_random_scan (tag): pass | pass | A_led_range (pass), A_led_step (pass), C_led_nonzero (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12B** LED changes in the same clock cycle as COUNT. | t2_i2c_tb | simulation | i2c_bench.test_scan_results_vs_model (tag): pass | pass | A_led_step (pass), C_led_inc (pending) |
| **REQ-13** TMP_SCL is driven low or released, never driven high. | t2_i2c_tb | simulation | i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_stretch_and_timeout (tag): pass; i2c_bench.test_reset_mid_scan (tag): pass | pass | A_bus_known (pass), C_scl_low (pending) |
|  |  | formal | i2c_bench.test_stretch_and_timeout (replan formal->simulation): pass | pass |  |
| **REQ-13B** TMP_SDA is driven low or released, never driven high. | t2_i2c_tb | simulation | i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_stretch_and_timeout (tag): pass; i2c_bench.test_reset_mid_scan (tag): pass | pass | A_bus_known (pass), C_sda_low (pending) |
|  |  | formal | i2c_bench.test_stretch_and_timeout (replan formal->simulation): pass | pass |  |
| **REQ-14** The master waits for the TMP_SCL input to read high before counting the SCL high phase. | - | simulation | i2c_bench.test_stretch_and_timeout (tag): pass; i2c_bench.test_random_scan (tag): pass | pass | - |
| **REQ-15** Each SCL period is 4*QUARTER clocks of CLK100MHZ when no slave stretches. | - | simulation | i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_stretch_and_timeout (tag): pass | pass | - |
| **REQ-16** QUARTER is 250 on the board, giving 100 kHz SCL. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-17** The design is reachable through the test shell. | - | simulation | i2c_bench.test_smoke_reset_regs (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17B** The ID register reads 0x5343414E, the ASCII value of SCAN. | - | simulation | i2c_bench.test_smoke_reset_regs (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** The top module is named t2_i2c_scanner_top with ports TMP_SCL, TMP_SDA, LED, CLK100MHZ, CPU_RESETN and the USB-UART pins. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-19** The top module has the parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP and QUARTER. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-20** CTRL at offset 0x00 is write-only with reset 0. | - | simulation | i2c_bench.test_smoke_reset_regs (tag): pass | pass | - |
| **REQ-20B** A write of 1 to CTRL bit 0 starts a scan. | - | simulation | i2c_bench.test_smoke_reset_regs (tag): pass; i2c_bench.test_scan_results_vs_model (tag): pass; i2c_bench.test_start_ignored_when_busy_and_restart (tag): pass; i2c_bench.test_random_scan (tag): pass | pass | - |
| **REQ-20C** A read of CTRL returns 0. | - | simulation | i2c_bench.test_smoke_reset_regs (tag): pass | pass | - |
| **REQ-21** STATUS at offset 0x01 is read-only with reset 0. | - | simulation | i2c_bench.test_smoke_reset_regs (tag): pass; i2c_bench.test_reset_mid_scan (tag): pass | pass | - |
| **REQ-21B** STATUS bit 0 is BUSY, bit 1 is DONE, bits [31:2] read 0. | - | simulation | i2c_bench.test_smoke_reset_regs (tag): pass; i2c_bench.test_scan_results_vs_model (tag): pass | pass | - |
| **REQ-22** COUNT at offset 0x02 is read-only with reset 0. | - | simulation | i2c_bench.test_smoke_reset_regs (tag): pass; i2c_bench.test_reset_mid_scan (tag): pass | pass | - |
| **REQ-22B** COUNT bits [7:0] hold the number of addresses that answered in this scan, bits [31:8] read 0. | - | simulation | i2c_bench.test_smoke_reset_regs (tag): pass; i2c_bench.test_scan_results_vs_model (tag): pass | pass | - |
| **REQ-23** LOWEST at offset 0x03 is read-only with reset 255. | - | simulation | i2c_bench.test_smoke_reset_regs (tag): pass; i2c_bench.test_reset_mid_scan (tag): pass | pass | - |
| **REQ-23B** LOWEST bits [7:0] hold the lowest address that answered, bits [31:8] read 0. | - | simulation | i2c_bench.test_smoke_reset_regs (tag): pass; i2c_bench.test_scan_results_vs_model (tag): pass | pass | - |
| **REQ-24** LOWEST reads 0xFF when no address has answered. | - | simulation | i2c_bench.test_smoke_reset_regs (tag): pass; i2c_bench.test_start_ignored_when_busy_and_restart (tag): pass; i2c_bench.test_empty_scan_lowest_ff (tag): pass | pass | - |

Artefacts: 16 (16 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-22T10:43:17Z: text changed none; evidence changed none; stale none; added none; removed none.
