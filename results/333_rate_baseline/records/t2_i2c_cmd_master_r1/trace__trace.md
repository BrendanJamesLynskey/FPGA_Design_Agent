# Traceability matrix: t2_i2c_cmd_master_r1

Generated 2026-12-22T09:52:24Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `6067ac629703` (dirty tree); knowledge-bank pin `eaf6794`; 30 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The design talks to the on-board I2C bus on TMP_SCL and TMP_SDA one bus operation per command. | - | simulation | i2c_bench.test_ro_and_unmapped_registers (tag): pass; i2c_bench.test_start_stop (tag): pass; i2c_bench.test_write_ack_nack (tag): pass; i2c_bench.test_read_ack_nack_rxdata (tag): pass; i2c_bench.test_repeated_start (tag): pass; i2c_bench.test_cmd_ignored_while_busy (tag): pass; i2c_bench.test_cmd_fields (tag): pass; i2c_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-02** The test shell accepts the four commands START, WRITE, READ and STOP. | t2_i2c_cmd_master_top | simulation | i2c_bench.test_start_stop (tag): pass; i2c_bench.test_write_ack_nack (tag): pass; i2c_bench.test_repeated_start (tag): pass; i2c_bench.test_cmd_fields (tag): pass; i2c_bench.test_random_traffic (tag): pass | pass | C_uart_tx_active (pending), C_uart_rx_active (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** A START issued while the master holds the bus produces a repeated START. | - | simulation | i2c_bench.test_repeated_start (tag): pass; i2c_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-04** A WRITE samples the slave ACK bit on the ninth SCL clock and records it in the NACK status bit. | - | simulation | i2c_bench.test_write_ack_nack (tag): pass; i2c_bench.test_cmd_fields (tag): pass; i2c_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** A READ drives SDA low on the ninth clock when told ACK. | - | simulation | i2c_bench.test_read_ack_nack_rxdata (tag): pass; i2c_bench.test_cmd_fields (tag): pass; i2c_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** A READ releases SDA on the ninth clock when told NACK. | - | simulation | i2c_bench.test_read_ack_nack_rxdata (tag): pass; i2c_bench.test_cmd_fields (tag): pass; i2c_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** STATUS bit 0 reads 1 while a command executes and 0 otherwise. | - | simulation | i2c_bench.test_start_stop (tag): pass; i2c_bench.test_write_ack_nack (tag): pass; i2c_bench.test_cmd_ignored_while_busy (tag): pass; i2c_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** STATUS bit 1 reads 1 when the last written byte was NACKed. | - | simulation | i2c_bench.test_write_ack_nack (tag): pass; i2c_bench.test_cmd_ignored_while_busy (tag): pass; i2c_bench.test_reset_mid_command (tag): pass; i2c_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-09** The RXDATA register holds the last byte read. | - | simulation | i2c_bench.test_read_ack_nack_rxdata (tag): pass; i2c_bench.test_cmd_ignored_while_busy (tag): pass; i2c_bench.test_reset_mid_command (tag): pass; i2c_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** TMP_SCL is never driven to logic 1. | - | formal | i2c_bench.test_open_drain_lines (replan formal->simulation): pass | pass | - |
|  |  | simulation | i2c_bench.test_clock_stretch (tag): pass; i2c_bench.test_open_drain_lines (tag): pass; i2c_bench.test_reset_mid_command (tag): pass | pass |  |
| **REQ-18** TMP_SDA is never driven to logic 1. | - | formal | i2c_bench.test_open_drain_lines (replan formal->simulation): pass | pass | - |
|  |  | simulation | i2c_bench.test_open_drain_lines (tag): pass; i2c_bench.test_reset_mid_command (tag): pass | pass |  |
| **REQ-11** The master holds the SCL high count until the TMP_SCL input reads high when a slave stretches the clock. | - | simulation | i2c_bench.test_clock_stretch (tag): pass; i2c_bench.test_cmd_ignored_while_busy (tag): pass; i2c_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | i2c_bench.test_clock_stretch (replan formal->simulation): pass | pass |  |
| **REQ-12** One SCL period is 4*QUARTER clocks with high and low halves of 2*QUARTER clocks each. | - | simulation | i2c_bench.test_start_stop (tag): pass; i2c_bench.test_write_ack_nack (tag): pass; i2c_bench.test_read_ack_nack_rxdata (tag): pass; i2c_bench.test_scl_timing (tag): pass; i2c_bench.test_clock_stretch (tag): pass; i2c_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-13** QUARTER defaults to 250 giving a 100 kHz SCL from the 100 MHz CLK100MHZ. | - | simulation | i2c_bench.test_reset_values_and_id (tag): pass; i2c_bench.test_scl_timing (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-14** The top module is named t2_i2c_cmd_master_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-15** The top module has the ports TMP_SCL, TMP_SDA, UART_TXD_IN, UART_RXD_OUT, CLK100MHZ and CPU_RESETN. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-16** The top module has the parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP and QUARTER. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-17** The design ID I2CM is readable as ASCII 0x4932434D from the ID register. | - | simulation | i2c_bench.test_reset_values_and_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** CMD is at offset 0x00, write-only, with reset value 0. | - | simulation | i2c_bench.test_reset_values_and_id (tag): pass; i2c_bench.test_ro_and_unmapped_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-32** CMD bits [2:0] hold OP with 1 START, 2 WRITE, 3 READ and 4 STOP. | - | simulation | i2c_bench.test_start_stop (tag): pass; i2c_bench.test_write_ack_nack (tag): pass; i2c_bench.test_read_ack_nack_rxdata (tag): pass; i2c_bench.test_cmd_fields (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** CMD bits [15:8] hold the WRITE data byte. | - | simulation | i2c_bench.test_write_ack_nack (tag): pass; i2c_bench.test_cmd_fields (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-34** CMD bit [16] set makes a READ answer NACK. | - | simulation | i2c_bench.test_read_ack_nack_rxdata (tag): pass; i2c_bench.test_cmd_fields (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-35** A read of CMD returns 0. | - | simulation | i2c_bench.test_reset_values_and_id (tag): pass; i2c_bench.test_ro_and_unmapped_registers (tag): pass | pass | - |
| **REQ-20** STATUS is at offset 0x01, read-only, reset 0, with BUSY in bit 0, NACK in bit 1 and OWNED in bit 2 (between START and STOP). | - | simulation | i2c_bench.test_reset_values_and_id (tag): pass; i2c_bench.test_start_stop (tag): pass; i2c_bench.test_write_ack_nack (tag): pass; i2c_bench.test_cmd_ignored_while_busy (tag): pass; i2c_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-36** STATUS bits [31:3] read 0. | - | simulation | i2c_bench.test_reset_values_and_id (tag): pass; i2c_bench.test_read_ack_nack_rxdata (tag): pass | pass | - |
| **REQ-21** RXDATA is at offset 0x02, read-only, reset 0, with the last READ byte in bits [7:0] and bits [31:8] reading 0. | - | simulation | i2c_bench.test_reset_values_and_id (tag): pass; i2c_bench.test_read_ack_nack_rxdata (tag): pass; i2c_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** INFO is at offset 0x03, read-only, with QUARTER in bits [15:0] and bits [31:16] reading 0. | - | simulation | i2c_bench.test_reset_values_and_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-23** Offsets 0x04-0x7F read 0. | - | simulation | i2c_bench.test_ro_and_unmapped_registers (tag): pass | pass | - |
| **REQ-37** Writes to offsets 0x04-0x7F are ignored. | - | simulation | i2c_bench.test_ro_and_unmapped_registers (tag): pass | pass | - |
| **REQ-38** Writes to read-only registers are ignored. | - | simulation | i2c_bench.test_ro_and_unmapped_registers (tag): pass | pass | - |
| **REQ-24** CPU_RESETN is active low, asserts at once and releases synchronised to CLK100MHZ. | t2_i2c_cmd_master_top | simulation | i2c_bench.test_reset_mid_command (tag): pass | pass | A_uart_idle_after_reset (pass) |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-25** Reset returns every register to its reset value. | t2_i2c_cmd_master_top | simulation | i2c_bench.test_reset_values_and_id (tag): pass; i2c_bench.test_reset_mid_command (tag): pass | pass | A_uart_idle_after_reset (pass) |
| **REQ-26** Reset releases both TMP_SCL and TMP_SDA. | - | simulation | i2c_bench.test_open_drain_lines (tag): pass; i2c_bench.test_reset_mid_command (tag): pass | pass | - |
|  |  | formal | i2c_bench.test_reset_mid_command (replan formal->simulation): pass | pass |  |
| **REQ-27** Reset leaves STATUS bit OWNED at 0. | - | simulation | i2c_bench.test_reset_values_and_id (tag): pass; i2c_bench.test_start_stop (tag): pass; i2c_bench.test_reset_mid_command (tag): pass | pass | - |
| **REQ-28** UART_TXD_IN is an input on pin C4. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-29** UART_RXD_OUT is an output on pin D4. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-30** A CMD write while BUSY = 1 causes no bus activity. | - | simulation | i2c_bench.test_cmd_ignored_while_busy (tag): pass | pass | - |
|  |  | formal | i2c_bench.test_cmd_ignored_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-31** A CMD write while BUSY = 1 causes no register change. | - | simulation | i2c_bench.test_cmd_ignored_while_busy (tag): pass | pass | - |
|  |  | formal | i2c_bench.test_cmd_ignored_while_busy (replan formal->simulation): pass | pass |  |

Artefacts: 16 (16 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-22T09:38:24Z: text changed none; evidence changed none; stale none; added none; removed none.
