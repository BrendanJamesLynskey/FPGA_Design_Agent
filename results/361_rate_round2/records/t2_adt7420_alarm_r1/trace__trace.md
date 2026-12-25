# Traceability matrix: t2_adt7420_alarm_r1

Generated 2026-12-24T02:43:12Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `a3ac9fe65126` (dirty tree); knowledge-bank pin `eaf6794`; 32 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The design talks to the ADT7420 at I2C address 0x4B on TMP_SCL and TMP_SDA. | - | simulation | tb_t2_alarm.test_configure_sequence (tag): pass; tb_t2_alarm.test_scl_period (tag): pass; tb_t2_alarm.test_random_scenarios (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-02** A configure command writes the sensor configuration register for 16-bit resolution, comparator mode and INT active low. | - | simulation | tb_t2_alarm.test_configure_sequence (tag): pass; tb_t2_alarm.test_random_scenarios (tag): pass | pass | - |
| **REQ-03** A configure command writes the sensor high and low limit registers with the raw values of the two limit registers. | - | simulation | tb_t2_alarm.test_configure_sequence (tag): pass; tb_t2_alarm.test_random_scenarios (tag): pass | pass | - |
| **REQ-04** After configuring, the design reads the 16-bit temperature every PERIOD_CYCLES clocks. | - | simulation | tb_t2_alarm.test_readings (tag): pass; tb_t2_alarm.test_random_scenarios (tag): pass | pass | - |
| **REQ-05** The design keeps the latest raw 16-bit reading. | - | simulation | tb_t2_alarm.test_readings (tag): pass; tb_t2_alarm.test_minmax_raw_order (tag): pass; tb_t2_alarm.test_nack_reading (tag): pass; tb_t2_alarm.test_random_scenarios (tag): pass | pass | - |
| **REQ-06** The design keeps the highest and lowest raw readings since configuring. | - | simulation | tb_t2_alarm.test_readings (tag): pass; tb_t2_alarm.test_minmax_raw_order (tag): pass; tb_t2_alarm.test_random_scenarios (tag): pass | pass | - |
| **REQ-07** The design counts the readings since configuring. | - | simulation | tb_t2_alarm.test_readings (tag): pass; tb_t2_alarm.test_nack_reading (tag): pass; tb_t2_alarm.test_random_scenarios (tag): pass | pass | - |
| **REQ-08** The TMP_INT level appears in a status bit, asserted when TMP_INT is low. | t2_adt7420_alarm_top | simulation | tb_t2_alarm.test_alarm_led (tag): pass | pass | A_led_alarm_on (pass), A_led_alarm_off (pass), C_int_low (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** LED[0] shows the alarm. | t2_adt7420_alarm_top | simulation | tb_t2_alarm.test_alarm_led (tag): pass | pass | A_led_alarm_on (pass), A_led_alarm_off (pass), C_alarm_led_on (pending), C_alarm_cleared (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09b** LED[15:1] stay 0. | t2_adt7420_alarm_top | simulation | tb_t2_alarm.test_alarm_led (tag): pass | pass | A_led_hi_zero (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** A missing acknowledge sets the NACK bit in the status. | - | simulation | tb_t2_alarm.test_nack_configure (tag): pass; tb_t2_alarm.test_nack_reading (tag): pass; tb_t2_alarm.test_random_scenarios (tag): pass | pass | - |
| **REQ-11** TMP_SCL is driven only low or released, never driven high. | - | simulation | tb_t2_alarm.test_configure_sequence (tag): pass; tb_t2_alarm.test_open_drain_idle_bus (tag): pass | pass | - |
|  |  | formal | tb_t2_alarm.test_open_drain_idle_bus (replan formal->simulation): pass | pass |  |
| **REQ-11b** TMP_SDA is driven only low or released, never driven high. | - | simulation | tb_t2_alarm.test_configure_sequence (tag): pass; tb_t2_alarm.test_open_drain_idle_bus (tag): pass | pass | - |
|  |  | formal | tb_t2_alarm.test_open_drain_idle_bus (replan formal->simulation): pass | pass |  |
| **REQ-12** The design waits while the sensor holds SCL low. | - | simulation | tb_t2_alarm.test_clock_stretch (tag): pass; tb_t2_alarm.test_random_scenarios (tag): pass | pass | - |
| **REQ-13** The SCL period is 4 x QUARTER clocks, with QUARTER 250 giving 100 kHz. | - | simulation | tb_t2_alarm.test_clock_stretch (tag): pass; tb_t2_alarm.test_scl_period (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-14** The design is reached through the test shell with DESIGN_ID "TALM". | - | simulation | tb_t2_alarm.test_smoke_ids_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** The top module is named t2_adt7420_alarm_top with the ports and parameters named in the request. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-16** The registers CTRL, STATUS, THIGH, TLOW, TEMP, MAX, MIN and SAMPLES sit at offsets 0x00 to 0x07 with the access and reset values of the register map. | - | simulation | tb_t2_alarm.test_smoke_ids_reset_values (tag): pass; tb_t2_alarm.test_register_map (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** Offsets 0x08 to 0x7F read 0. | - | simulation | tb_t2_alarm.test_register_map (tag): pass | pass | - |
| **REQ-18** A write to an unmapped offset is ignored. | - | simulation | tb_t2_alarm.test_register_map (tag): pass | pass | - |
| **REQ-18b** A write to an RO register is ignored. | - | simulation | tb_t2_alarm.test_register_map (tag): pass | pass | - |
| **REQ-19** CPU_RESETN on pin C12 is active low. | - | simulation | tb_t2_alarm.test_reset_async (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-20** CPU_RESETN asserts the internal reset at once. | - | simulation | tb_t2_alarm.test_reset_async (tag): pass | pass | - |
|  |  | formal | tb_t2_alarm.test_reset_async (replan formal->simulation): pass | pass |  |
| **REQ-20b** The release of CPU_RESETN is synchronised to CLK100MHZ. | - | simulation | tb_t2_alarm.test_reset_async (tag): pass | pass | - |
|  |  | formal | tb_t2_alarm.test_reset_async (replan formal->simulation): pass | pass |  |
| **REQ-21** Reset returns every register to its reset value. | - | simulation | tb_t2_alarm.test_smoke_ids_reset_values (tag): pass; tb_t2_alarm.test_reset_async (tag): pass | pass | - |
| **REQ-22** After reset the design produces no I2C traffic until a configure command. | - | simulation | tb_t2_alarm.test_register_map (tag): pass; tb_t2_alarm.test_open_drain_idle_bus (tag): pass; tb_t2_alarm.test_reset_async (tag): pass | pass | - |
|  |  | formal | tb_t2_alarm.test_reset_async (replan formal->simulation): pass | pass |  |
| **REQ-23** During reset TMP_SCL is released. | - | simulation | tb_t2_alarm.test_open_drain_idle_bus (tag): pass; tb_t2_alarm.test_reset_async (tag): pass | pass | - |
|  |  | formal | tb_t2_alarm.test_reset_async (replan formal->simulation): pass | pass |  |
| **REQ-23b** During reset TMP_SDA is released. | - | simulation | tb_t2_alarm.test_open_drain_idle_bus (tag): pass; tb_t2_alarm.test_reset_async (tag): pass | pass | - |
|  |  | formal | tb_t2_alarm.test_reset_async (replan formal->simulation): pass | pass |  |
| **REQ-24** STATUS bit 0 is BUSY, bit 1 CONFIGURED, bit 2 VALID, bit 3 NACK, bit 4 ALARM. | - | simulation | tb_t2_alarm.test_configure_sequence (tag): pass; tb_t2_alarm.test_readings (tag): pass; tb_t2_alarm.test_alarm_led (tag): pass; tb_t2_alarm.test_nack_configure (tag): pass; tb_t2_alarm.test_nack_reading (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** STATUS bits 31:5 read 0. | - | simulation | tb_t2_alarm.test_smoke_ids_reset_values (tag): pass; tb_t2_alarm.test_register_map (tag): pass; tb_t2_alarm.test_alarm_led (tag): pass | pass | - |
| **REQ-26** On a NACK the master sends STOP after the NACKed byte. | - | simulation | tb_t2_alarm.test_nack_configure (tag): pass; tb_t2_alarm.test_nack_reading (tag): pass; tb_t2_alarm.test_random_scenarios (tag): pass | pass | - |
| **REQ-27** On a NACK the NACK bit stays set until the next configure. | - | simulation | tb_t2_alarm.test_nack_configure (tag): pass; tb_t2_alarm.test_nack_reading (tag): pass; tb_t2_alarm.test_random_scenarios (tag): pass | pass | - |
| **REQ-28** On a NACK the reading is discarded. | - | simulation | tb_t2_alarm.test_nack_configure (tag): pass; tb_t2_alarm.test_nack_reading (tag): pass; tb_t2_alarm.test_random_scenarios (tag): pass | pass | - |
| **REQ-29** The SAMPLES register is 32 bits wide. | - | simulation | tb_t2_alarm.test_readings (tag): pass | pass | - |
| **REQ-30** A configure command clears MAX, MIN and SAMPLES. | - | simulation | tb_t2_alarm.test_readings (tag): pass; tb_t2_alarm.test_random_scenarios (tag): pass | pass | - |

Artefacts: 19 (19 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T02:34:38Z: text changed none; evidence changed none; stale none; added none; removed none.
