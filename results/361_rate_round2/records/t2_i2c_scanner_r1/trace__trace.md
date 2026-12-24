# Traceability matrix: t2_i2c_scanner_r1

Generated 2026-12-24T05:09:23Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `6549d0f4c2e1` (dirty tree); knowledge-bank pin `eaf6794`; 30 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The scanner drives TMP_SCL and TMP_SDA, the temperature-sensor bus. | - | simulation | t2_i2c_scanner_bench.test_reset_values_and_design_id (tag): pass; t2_i2c_scanner_bench.test_scan_sequence_model (tag): fail; t2_i2c_scanner_bench.test_top_interface (tag): pass | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** A scan probes every address from 0x08 to 0x77 inclusive, in ascending order, 112 probes. | - | simulation | t2_i2c_scanner_bench.test_scan_sequence_model (tag): fail; t2_i2c_scanner_bench.test_probe_range_only (tag): fail; t2_i2c_scanner_bench.test_busy_ignores_ctrl (tag): fail; t2_i2c_scanner_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-03** Each probe sends START, one address byte with the R/W bit 0, reads the ACK bit, then sends STOP. | - | simulation | t2_i2c_scanner_bench.test_scan_sequence_model (tag): fail; t2_i2c_scanner_bench.test_clock_stretch_positions (tag): fail; t2_i2c_scanner_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-04** Addresses 0x00 to 0x07 are never probed. | - | simulation | t2_i2c_scanner_bench.test_probe_range_only (tag): fail; t2_i2c_scanner_bench.test_stuck_sda_low (tag): fail | fail | - |
|  |  | formal | t2_i2c_scanner_bench.test_probe_range_only (replan formal->simulation): fail | fail |  |
| **REQ-04b** Addresses 0x78 to 0x7F are never probed. | - | simulation | t2_i2c_scanner_bench.test_probe_range_only (tag): fail; t2_i2c_scanner_bench.test_stuck_sda_low (tag): fail | fail | - |
|  |  | formal | t2_i2c_scanner_bench.test_probe_range_only (replan formal->simulation): fail | fail |  |
| **REQ-05** No byte other than the address byte is sent on TMP_SDA in a scan. | - | simulation | t2_i2c_scanner_bench.test_scan_sequence_model (tag): fail; t2_i2c_scanner_bench.test_probe_range_only (tag): fail; t2_i2c_scanner_bench.test_clock_stretch_positions (tag): fail | fail | - |
|  |  | formal | t2_i2c_scanner_bench.test_scan_sequence_model (replan formal->simulation): fail | fail |  |
| **REQ-06** TMP_SCL is only ever driven low or released, never driven high. | t2_i2c_scanner_top | simulation | t2_i2c_scanner_bench.test_scan_sequence_model (tag): fail; t2_i2c_scanner_bench.test_stuck_sda_low (tag): fail; t2_i2c_scanner_bench.test_clock_stretch_positions (tag): fail; t2_i2c_scanner_bench.test_stretch_unbounded (testplan proof): fail | fail | C_scl_low (pending) |
|  |  | formal | t2_i2c_scanner_bench.test_stretch_unbounded (replan formal->simulation): fail | fail |  |
| **REQ-06b** TMP_SDA is only ever driven low or released, never driven high. | t2_i2c_scanner_top | simulation | t2_i2c_scanner_bench.test_scan_sequence_model (tag): fail; t2_i2c_scanner_bench.test_stuck_sda_low (tag): fail | fail | C_sda_low (pending) |
|  |  | formal | t2_i2c_scanner_bench.test_stuck_sda_low (replan formal->simulation): fail | fail |  |
| **REQ-07** After releasing SCL the scanner does not advance until TMP_SCL reads high, with no limit on the wait. | - | simulation | t2_i2c_scanner_bench.test_clock_stretch_positions (tag): fail; t2_i2c_scanner_bench.test_stretch_unbounded (tag): fail; t2_i2c_scanner_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-08** The SCL period is 4*QUARTER clocks of CLK100MHZ. | - | simulation | t2_i2c_scanner_bench.test_scan_sequence_model (tag): fail; t2_i2c_scanner_bench.test_random_traffic (tag): fail | fail | - |
|  |  | analysis | post_route:setup (testplan proof): pending | pending |  |
| **REQ-09** QUARTER is 250 on the board, giving 100 kHz. | - | analysis | post_route:setup (testplan proof): pending | pending | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-10** The test shell register DESIGN_ID reads the ASCII string SCAN, 0x53434E41. | - | simulation | t2_i2c_scanner_bench.test_reset_values_and_design_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** The top module is named t2_i2c_scanner_top with ports TMP_SCL, TMP_SDA, LED, UART_TXD_IN, UART_RXD_OUT, CLK100MHZ, CPU_RESETN. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-12** The top module has parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, QUARTER. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-13** The 128-bit map has bit n set when address n answered with ACK, clear otherwise. | t2_i2c_scanner_top | simulation | t2_i2c_scanner_bench.test_scan_sequence_model (tag): fail; t2_i2c_scanner_bench.test_probe_range_only (tag): fail; t2_i2c_scanner_bench.test_rescan_clears_and_ctrl_bits (tag): fail; t2_i2c_scanner_bench.test_stuck_sda_low (tag): fail; t2_i2c_scanner_bench.test_clock_stretch_positions (tag): fail; t2_i2c_scanner_bench.test_random_traffic (tag): fail | fail | A_led_bounded (fail), C_led_full (pending) |
| **REQ-14** Starting a scan clears the map before the first probe. | - | simulation | t2_i2c_scanner_bench.test_rescan_clears_and_ctrl_bits (tag): fail; t2_i2c_scanner_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-15** LED[15:0] equals COUNT zero-extended to 16 bits. | t2_i2c_scanner_top | simulation | t2_i2c_scanner_bench.test_reset_values_and_design_id (tag): pass; t2_i2c_scanner_bench.test_scan_sequence_model (tag): fail; t2_i2c_scanner_bench.test_probe_range_only (tag): fail; t2_i2c_scanner_bench.test_rescan_clears_and_ctrl_bits (tag): fail; t2_i2c_scanner_bench.test_busy_ignores_ctrl (tag): fail; t2_i2c_scanner_bench.test_random_traffic (tag): fail | fail | A_reset_led_zero (fail), A_led_bounded (fail), C_led_nonzero (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** Register CTRL is at offset 0x00, STATUS at 0x01, COUNT at 0x02, LOWEST at 0x03, MAP0 to MAP3 at 0x04 to 0x07, with the access, reset values and fields of the register map. | - | simulation | t2_i2c_scanner_bench.test_reset_values_and_design_id (tag): pass; t2_i2c_scanner_bench.test_scan_sequence_model (tag): fail; t2_i2c_scanner_bench.test_rescan_clears_and_ctrl_bits (tag): fail; t2_i2c_scanner_bench.test_busy_ignores_ctrl (tag): fail; t2_i2c_scanner_bench.test_idle_register_access (tag): pass | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** Offsets 0x08 to 0x7F read 0. | - | simulation | t2_i2c_scanner_bench.test_reset_values_and_design_id (tag): pass; t2_i2c_scanner_bench.test_idle_register_access (tag): pass; t2_i2c_scanner_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-17b** Writes to offsets 0x08 to 0x7F are ignored. | - | simulation | t2_i2c_scanner_bench.test_idle_register_access (tag): pass; t2_i2c_scanner_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-18** Writes to RO registers are ignored. | - | simulation | t2_i2c_scanner_bench.test_busy_ignores_ctrl (tag): fail; t2_i2c_scanner_bench.test_idle_register_access (tag): pass; t2_i2c_scanner_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-19** CPU_RESETN on port C12 is active low, asynchronous on assertion, synchronised to CLK100MHZ on release. | - | simulation | t2_i2c_scanner_bench.test_reset_midscan (tag): fail | fail | - |
|  |  | analysis | post_route:setup (testplan proof): pending | pending |  |
| **REQ-20** While reset is asserted no scan runs. | - | simulation | t2_i2c_scanner_bench.test_reset_values_and_design_id (tag): pass; t2_i2c_scanner_bench.test_reset_midscan (tag): fail | fail | - |
|  |  | formal | t2_i2c_scanner_bench.test_reset_midscan (replan formal->simulation): fail | fail |  |
| **REQ-20b** While reset is asserted MAP0 to MAP3 read 0. | - | simulation | t2_i2c_scanner_bench.test_reset_values_and_design_id (tag): pass; t2_i2c_scanner_bench.test_reset_midscan (tag): fail | fail | - |
|  |  | formal | t2_i2c_scanner_bench.test_reset_midscan (replan formal->simulation): fail | fail |  |
| **REQ-20c** While reset is asserted COUNT reads 0. | t2_i2c_scanner_top | simulation | t2_i2c_scanner_bench.test_reset_values_and_design_id (tag): pass; t2_i2c_scanner_bench.test_reset_midscan (tag): fail | fail | A_reset_led_zero (fail) |
|  |  | formal | t2_i2c_scanner_bench.test_reset_midscan (replan formal->simulation): fail | fail |  |
| **REQ-20d** While reset is asserted DONE reads 0. | - | simulation | t2_i2c_scanner_bench.test_reset_values_and_design_id (tag): pass; t2_i2c_scanner_bench.test_reset_midscan (tag): fail | fail | - |
|  |  | formal | t2_i2c_scanner_bench.test_reset_midscan (replan formal->simulation): fail | fail |  |
| **REQ-21** While reset is asserted LOWEST reads 0xFF. | - | simulation | t2_i2c_scanner_bench.test_reset_values_and_design_id (tag): pass; t2_i2c_scanner_bench.test_reset_midscan (tag): fail | fail | - |
|  |  | formal | t2_i2c_scanner_bench.test_reset_midscan (replan formal->simulation): fail | fail |  |
| **REQ-22** While reset is asserted TMP_SCL is released. | - | simulation | t2_i2c_scanner_bench.test_reset_values_and_design_id (tag): pass; t2_i2c_scanner_bench.test_reset_midscan (tag): fail | fail | - |
|  |  | formal | t2_i2c_scanner_bench.test_reset_midscan (replan formal->simulation): fail | fail |  |
| **REQ-22b** While reset is asserted TMP_SDA is released. | - | simulation | t2_i2c_scanner_bench.test_reset_values_and_design_id (tag): pass; t2_i2c_scanner_bench.test_reset_midscan (tag): fail | fail | - |
|  |  | formal | t2_i2c_scanner_bench.test_reset_midscan (replan formal->simulation): fail | fail |  |
| **REQ-23** LOWEST reads 0xFF when no device has answered, not 0x00. | - | simulation | t2_i2c_scanner_bench.test_probe_range_only (tag): fail; t2_i2c_scanner_bench.test_rescan_clears_and_ctrl_bits (tag): fail; t2_i2c_scanner_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-24** A write of 1 to CTRL bit 0 while BUSY is 0 starts a scan. | - | simulation | t2_i2c_scanner_bench.test_scan_sequence_model (tag): fail; t2_i2c_scanner_bench.test_rescan_clears_and_ctrl_bits (tag): fail; t2_i2c_scanner_bench.test_reset_midscan (tag): fail; t2_i2c_scanner_bench.test_random_traffic (tag): fail | fail | - |
|  |  | formal | t2_i2c_scanner_bench.test_rescan_clears_and_ctrl_bits (replan formal->simulation): fail | fail |  |
| **REQ-25** A write to CTRL while BUSY is 1 is ignored. | - | simulation | t2_i2c_scanner_bench.test_busy_ignores_ctrl (tag): fail; t2_i2c_scanner_bench.test_random_traffic (tag): fail | fail | - |
|  |  | formal | t2_i2c_scanner_bench.test_busy_ignores_ctrl (replan formal->simulation): fail | fail |  |
| **REQ-26** Starting a scan clears COUNT to 0, so LED[15:0] reads 0 from the scan start. | - | simulation | t2_i2c_scanner_bench.test_scan_sequence_model (tag): fail; t2_i2c_scanner_bench.test_rescan_clears_and_ctrl_bits (tag): fail | fail | - |

Artefacts: 18 (18 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-01:simulation=fail, REQ-02:simulation=fail, REQ-03:simulation=fail, REQ-04:simulation=fail, REQ-04:formal=fail, REQ-04b:simulation=fail, REQ-04b:formal=fail, REQ-05:simulation=fail, REQ-05:formal=fail, REQ-06:simulation=fail, REQ-06:formal=fail, REQ-06b:simulation=fail (+31 more) (REQ-01:simulation: t2_i2c_scanner_bench.test_reset_values_and_design_id passed on 1 seed(s); t2_i2c_scanner_bench.test_scan_sequence_model failed or missing on seed1; t2_i2c_scanner_bench.test_top_interface passed on 1 seed(s) \| REQ-02:simulation: t2_i2c_scanner_bench.test_scan_sequence_model failed or missing on seed1; t2_i2c_scanner_bench.test_probe_range_only failed or missing on seed1; t2_i2c_scanner_bench.test_busy_ignores_ctrl failed or missing on seed1; t2_i2c_scanner_bench.test_random_traffic failed or missing on seed1 \| REQ-03:simulation: t2_i2c_scanner_bench.test_scan_sequence_model failed or missing on seed1; t2_i2c_scanner_bench.test_clock_stretch_positions failed or missing on seed1; t2_i2c_scanner_bench.test_random_traffic failed or missing on seed1 \| REQ-04:simulation: t2_i2c_scanner_bench.test_probe_range_only failed or missing on seed1; t2_i2c_scanner_bench.test_stuck_sda_low failed or missing on seed1 \| REQ-04:formal: t2_i2c_scanner_bench.test_probe_range_only re-planned (no formal tool is installed, so the never-probed claim is checked by a bus-monitored full scan against responders at every excluded address) \| REQ-04b:simulation: t2_i2c_scanner_bench.test_probe_range_only failed or missing on seed1; t2_i2c_scanner_bench.test_stuck_sda_low failed or missing on seed1). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T05:09:22Z: text changed none; evidence changed none; stale none; added none; removed none.
