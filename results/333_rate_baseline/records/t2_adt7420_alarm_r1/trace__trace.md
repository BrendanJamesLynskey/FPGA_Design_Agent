# Traceability matrix: t2_adt7420_alarm_r1

Generated 2026-12-22T08:08:44Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `91007693e610` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The design talks to the ADT7420 at 7-bit I2C address 0x4B on TMP_SCL and TMP_SDA. | - | simulation | bench_adt7420.test_configure_sequence (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-02** A configure command writes 0x90 to sensor register 0x03. | - | simulation | bench_adt7420.test_configure_sequence (tag): pass | pass | - |
| **REQ-03** A configure command writes THIGH to sensor register 0x04, MSB first, unmodified. | - | simulation | bench_adt7420.test_configure_sequence (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-04** A 2-byte read starting at sensor register 0x00 begins every PERIOD_CYCLES clocks after a completed configure. | - | simulation | bench_adt7420.test_configure_sequence (tag): pass; bench_adt7420.test_periodic_reads_and_extremes (tag): pass; bench_adt7420.test_nack_handling (tag): pass; bench_adt7420.test_config_nack (tag): pass | pass | - |
| **REQ-05** TEMP holds the raw 16-bit value of the latest successful reading. | - | simulation | bench_adt7420.test_periodic_reads_and_extremes (tag): pass; bench_adt7420.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-06** MAX holds the highest signed reading since the last configure. | - | simulation | bench_adt7420.test_periodic_reads_and_extremes (tag): pass; bench_adt7420.test_random_traffic (tag): pass | pass | - |
| **REQ-07** MIN holds the lowest signed reading since the last configure. | - | simulation | bench_adt7420.test_periodic_reads_and_extremes (tag): pass; bench_adt7420.test_random_traffic (tag): pass | pass | - |
| **REQ-08** SAMPLES increments by 1 for each successful reading. | - | simulation | bench_adt7420.test_periodic_reads_and_extremes (tag): pass; bench_adt7420.test_random_traffic (tag): pass | pass | - |
| **REQ-09** SAMPLES is 0 after configure. | - | simulation | bench_adt7420.test_configure_sequence (tag): pass; bench_adt7420.test_periodic_reads_and_extremes (tag): pass | pass | - |
| **REQ-10** Configure clears MAX to 0 and MIN to 0, not 0x8000 or 0x7FFF. | - | simulation | bench_adt7420.test_configure_sequence (tag): pass; bench_adt7420.test_periodic_reads_and_extremes (tag): pass | pass | - |
| **REQ-11** The first successful reading after a configure sets MAX and MIN both equal to that reading. | - | simulation | bench_adt7420.test_periodic_reads_and_extremes (tag): pass | pass | - |
| **REQ-12** The STATUS ALARM bit is 1 when TMP_INT is low. | t2_adt7420_alarm_top | simulation | bench_adt7420.test_alarm_led_status (tag): pass | pass | A_led_follows_low (pass), C_alarm_active (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** The STATUS ALARM bit is 0 when TMP_INT is high. | t2_adt7420_alarm_top | simulation | bench_adt7420.test_alarm_led_status (tag): pass | pass | A_led_follows_high (pass), C_alarm_idle (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** LED bit 0 equals the STATUS ALARM bit. | t2_adt7420_alarm_top | simulation | bench_adt7420.test_alarm_led_status (tag): pass; bench_adt7420.test_random_traffic (tag): pass | pass | A_led_upper_zero (pass), A_led_follows_low (pass), A_led_follows_high (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** A missing acknowledge sets the sticky STATUS NACK bit. | - | simulation | bench_adt7420.test_nack_handling (tag): pass; bench_adt7420.test_config_nack (tag): pass; bench_adt7420.test_random_traffic (tag): pass | pass | - |
| **REQ-16** After a NACKed byte the master sends STOP. | - | simulation | bench_adt7420.test_nack_handling (tag): pass; bench_adt7420.test_config_nack (tag): pass | pass | - |
| **REQ-17** A NACK discards the current reading, leaving TEMP, MAX, MIN and SAMPLES unchanged. | - | simulation | bench_adt7420.test_nack_handling (tag): pass; bench_adt7420.test_random_traffic (tag): pass | pass | - |
| **REQ-18** A NACK does not stop periodic reading. | - | simulation | bench_adt7420.test_nack_handling (tag): pass; bench_adt7420.test_random_traffic (tag): pass | pass | - |
| **REQ-19** TMP_SCL is only driven low or released, never driven high. | - | formal | bench_adt7420.test_clock_stretch (replan formal->simulation): pass | pass | - |
|  |  | simulation | bench_adt7420.test_configure_sequence (tag): pass; bench_adt7420.test_nack_handling (tag): pass; bench_adt7420.test_clock_stretch (tag): pass | pass |  |
| **REQ-20** TMP_SDA is only driven low or released, never driven high. | - | formal | bench_adt7420.test_nack_handling (replan formal->simulation): pass | pass | - |
|  |  | simulation | bench_adt7420.test_configure_sequence (tag): pass; bench_adt7420.test_nack_handling (tag): pass; bench_adt7420.test_clock_stretch (tag): pass | pass |  |
| **REQ-21** The master waits for TMP_SCL to read high after releasing it before counting the SCL high time. | - | simulation | bench_adt7420.test_clock_stretch (tag): pass | pass | - |
| **REQ-22** The SCL period is 4*QUARTER clocks, 1000 clocks when QUARTER is 250. | - | simulation | bench_adt7420.test_configure_sequence (tag): pass; bench_adt7420.test_clock_stretch (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-23** The ID register reads 0x54414C4D, ASCII TALM, through the test shell. | - | simulation | bench_adt7420.test_reset_defaults_and_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** The top module is named t2_adt7420_alarm_top with ports TMP_SCL, TMP_SDA, TMP_INT, LED, CLK100MHZ, CPU_RESETN, UART_TXD_IN, UART_RXD_OUT. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-25** The top module has parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, QUARTER, PERIOD_CYCLES. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-26** The design meets timing at 100 MHz on CLK100MHZ. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-27** The registers have the offsets, access and reset values of the register map. | - | simulation | bench_adt7420.test_reset_defaults_and_id (tag): pass; bench_adt7420.test_rw_registers_and_ctrl (tag): pass; bench_adt7420.test_unmapped_and_ro_writes (tag): pass; bench_adt7420.test_configure_sequence (tag): pass; bench_adt7420.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-28** CPU_RESETN is active low. | - | simulation | bench_adt7420.test_reset_defaults_and_id (tag): pass; bench_adt7420.test_reset_behaviour (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-29** CPU_RESETN asserts asynchronously at once. | - | simulation | bench_adt7420.test_reset_behaviour (tag): pass | pass | - |
|  |  | formal | bench_adt7420.test_reset_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-30** Reset sets every register to its reset value. | t2_adt7420_alarm_top | simulation | bench_adt7420.test_reset_defaults_and_id (tag): pass; bench_adt7420.test_reset_behaviour (tag): pass | pass | A_led_reset (pass) |
|  |  | formal | bench_adt7420.test_reset_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-31** Reset releases TMP_SCL and TMP_SDA. | - | simulation | bench_adt7420.test_reset_behaviour (tag): pass | pass | - |
|  |  | formal | bench_adt7420.test_reset_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-32** After reset there is no I2C traffic until a configure command. | - | simulation | bench_adt7420.test_reset_defaults_and_id (tag): pass; bench_adt7420.test_reset_behaviour (tag): pass | pass | - |
|  |  | formal | bench_adt7420.test_reset_defaults_and_id (replan formal->simulation): pass | pass |  |
| **REQ-33** The default parameters are CLKS_PER_BIT 868, TIMEOUT_CYCLES 100000, QUARTER 250, PERIOD_CYCLES 25000000. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-34** QUARTER, PERIOD_CYCLES, TIMEOUT_CYCLES are top-level parameters that the bench overrides at elaboration with smaller positive integers. | - | simulation | bench_adt7420.test_params_override (tag): pass | pass | - |
| **REQ-35** The CT pin is not used by the design. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-36** A write to offsets 0x08-0x7F is ignored. | - | simulation | bench_adt7420.test_unmapped_and_ro_writes (tag): pass; bench_adt7420.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-37** A read of offsets 0x08-0x7F returns 0. | - | simulation | bench_adt7420.test_unmapped_and_ro_writes (tag): pass; bench_adt7420.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-38** A write to a RO register is ignored. | - | simulation | bench_adt7420.test_unmapped_and_ro_writes (tag): pass; bench_adt7420.test_periodic_reads_and_extremes (tag): pass; bench_adt7420.test_random_traffic (tag): pass | pass | - |
| **REQ-39** The release of CPU_RESETN is synchronised to CLK100MHZ. | - | simulation | bench_adt7420.test_reset_behaviour (tag): pass | pass | - |
|  |  | formal | bench_adt7420.test_reset_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-40** A configure command writes TLOW to sensor register 0x06, MSB first, unmodified. | - | simulation | bench_adt7420.test_configure_sequence (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |

Artefacts: 18 (18 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-22T07:53:01Z: text changed none; evidence changed none; stale none; added none; removed none.
