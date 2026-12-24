# Traceability matrix: t2_i2c_cmd_master_r1

Generated 2026-12-24T02:40:23Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `a3ac9fe65126` (dirty tree); knowledge-bank pin `eaf6794`; 31 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The four commands START, WRITE, READ, STOP are accepted through the test shell, one bus operation per command. | - | simulation | i2c_bench.test_start_stop_ops (tag): fail; i2c_bench.test_write_ack_nack (tag): fail; i2c_bench.test_busy_and_busy_writes (tag): fail; i2c_bench.test_random_traffic (tag): fail | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** START issued when the master holds the bus produces a repeated START on TMP_SDA and TMP_SCL. | - | simulation | i2c_bench.test_start_stop_ops (tag): fail; i2c_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-03** After a WRITE the STATUS NACK bit is 1 if SDA was high in the ninth bit. | - | simulation | i2c_bench.test_write_ack_nack (tag): fail; i2c_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-04** After a WRITE the STATUS NACK bit is 0 if SDA was low in the ninth bit. | - | simulation | i2c_bench.test_write_ack_nack (tag): fail; i2c_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-05** READ drives the ninth bit low when CMD[16] is 0. | - | simulation | i2c_bench.test_read_ack_nack (tag): fail; i2c_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-06** READ releases the ninth bit when CMD[16] is 1. | - | simulation | i2c_bench.test_read_ack_nack (tag): fail; i2c_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-07** STATUS BUSY bit is 1 from command acceptance until the operation completes. | - | simulation | i2c_bench.test_busy_and_busy_writes (tag): fail; i2c_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-08** RXDATA holds the 8 bits received by the last READ. | - | simulation | i2c_bench.test_read_ack_nack (tag): fail; i2c_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-09** TMP_SCL is never driven to logic 1 by the FPGA output. | - | formal | i2c_bench.test_open_drain (replan formal->simulation): fail | fail | - |
|  |  | simulation | i2c_bench.test_open_drain (tag): fail | fail |  |
| **REQ-10** TMP_SDA is never driven to logic 1 by the FPGA output. | - | formal | i2c_bench.test_open_drain (replan formal->simulation): fail | fail | - |
|  |  | simulation | i2c_bench.test_open_drain (tag): fail | fail |  |
| **REQ-11** While a slave holds SCL low the master does not start the high half of SCL until SCL reads high. | - | simulation | i2c_bench.test_clock_stretch (tag): fail; i2c_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-12** SCL period is 4*QUARTER clocks with a high half and a low half of 2*QUARTER clocks each. | - | simulation | i2c_bench.test_scl_timing (tag): fail | fail | - |
| **REQ-13** QUARTER defaults to 250 giving a 100 kHz SCL from CLK100MHZ. | - | simulation | i2c_bench.test_register_map (tag): fail; i2c_bench.test_scl_timing (tag): fail | fail | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-14** The top module is named t2_i2c_cmd_master_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-15** The top module has these ports: TMP_SCL, TMP_SDA, UART_TXD_IN, UART_RXD_OUT, CLK100MHZ, CPU_RESETN. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-16** The top module has these parameters: CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, QUARTER. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-17** DESIGN_ID reads the ASCII string I2CM. | - | simulation | i2c_bench.test_design_id (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** The register map is CMD at 0x00 (WO), STATUS at 0x01 (RO), RXDATA at 0x02 (RO), INFO at 0x03 (RO), with the bit fields of the answered map. | - | simulation | i2c_bench.test_reset_values (tag): pass; i2c_bench.test_register_map (tag): fail | fail | - |
| **REQ-19** Offsets 0x04 to 0x7F read 0. | - | simulation | i2c_bench.test_register_map (tag): fail | fail | - |
| **REQ-32** A write to an offset from 0x04 to 0x7F changes no register. | - | simulation | i2c_bench.test_register_map (tag): fail | fail | - |
| **REQ-33** A write to an RO register (STATUS, RXDATA, INFO) changes no register. | - | simulation | i2c_bench.test_register_map (tag): fail | fail | - |
| **REQ-20** CPU_RESETN is active low. | - | simulation | i2c_bench.test_reset_values (tag): pass; i2c_bench.test_reset_async (tag): fail | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-21** Reset assertion takes effect at once without a clock edge. | - | simulation | i2c_bench.test_reset_async (tag): fail | fail | - |
| **REQ-22** Reset release is synchronised so that it releases on CLK100MHZ. | - | simulation | i2c_bench.test_reset_async (tag): fail | fail | - |
|  |  | analysis | post_route:setup (testplan proof): pending | pending |  |
| **REQ-23** Reset returns registers to their reset values. | - | simulation | i2c_bench.test_reset_values (tag): pass; i2c_bench.test_reset_async (tag): fail | fail | - |
| **REQ-24** Reset releases both TMP_SCL and TMP_SDA. | - | simulation | i2c_bench.test_open_drain (tag): fail; i2c_bench.test_reset_async (tag): fail | fail | - |
|  |  | formal | i2c_bench.test_reset_async (replan formal->simulation): fail | fail |  |
| **REQ-25** Reset leaves STATUS OWNED at 0. | - | simulation | i2c_bench.test_reset_values (tag): pass; i2c_bench.test_start_stop_ops (tag): fail; i2c_bench.test_reset_async (tag): fail | fail | - |
| **REQ-26** STATUS reads 0 after reset. | - | simulation | i2c_bench.test_reset_values (tag): pass; i2c_bench.test_reset_async (tag): fail | fail | - |
| **REQ-27** OP is CMD[2:0] with 1 START, 2 WRITE, 3 READ, 4 STOP. | - | simulation | i2c_bench.test_start_stop_ops (tag): fail; i2c_bench.test_ignored_commands (tag): fail; i2c_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-28** A CMD write with OP 0, 5, 6 or 7 causes no bus activity and no register change. | - | simulation | i2c_bench.test_busy_and_busy_writes (tag): fail; i2c_bench.test_ignored_commands (tag): fail; i2c_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-29** WRITE data is CMD[15:8]. | - | simulation | i2c_bench.test_write_ack_nack (tag): fail; i2c_bench.test_random_traffic (tag): fail | fail | - |
| **REQ-30** A CMD write while BUSY is 1 causes no bus activity and no register change. | - | simulation | i2c_bench.test_busy_and_busy_writes (tag): fail; i2c_bench.test_random_traffic (tag): fail | fail | - |
|  |  | formal | i2c_bench.test_busy_and_busy_writes (replan formal->simulation): fail | fail |  |
| **REQ-31** A WRITE, READ or STOP issued while OWNED is 0 causes no bus activity and no register change. | - | simulation | i2c_bench.test_ignored_commands (tag): fail; i2c_bench.test_random_traffic (tag): fail | fail | - |
|  |  | formal | i2c_bench.test_ignored_commands (replan formal->simulation): fail | fail |  |

Artefacts: 13 (13 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-01:simulation=fail, REQ-02:simulation=fail, REQ-03:simulation=fail, REQ-04:simulation=fail, REQ-05:simulation=fail, REQ-06:simulation=fail, REQ-07:simulation=fail, REQ-08:simulation=fail, REQ-09:formal=fail, REQ-09:simulation=fail, REQ-10:formal=fail, REQ-10:simulation=fail (+22 more) (REQ-01:simulation: i2c_bench.test_start_stop_ops failed or missing on seed1; i2c_bench.test_write_ack_nack failed or missing on seed1; i2c_bench.test_busy_and_busy_writes failed or missing on seed1; i2c_bench.test_random_traffic failed or missing on seed1 \| REQ-02:simulation: i2c_bench.test_start_stop_ops failed or missing on seed1; i2c_bench.test_random_traffic failed or missing on seed1 \| REQ-03:simulation: i2c_bench.test_write_ack_nack failed or missing on seed1; i2c_bench.test_random_traffic failed or missing on seed1 \| REQ-04:simulation: i2c_bench.test_write_ack_nack failed or missing on seed1; i2c_bench.test_random_traffic failed or missing on seed1 \| REQ-05:simulation: i2c_bench.test_read_ack_nack failed or missing on seed1; i2c_bench.test_random_traffic failed or missing on seed1 \| REQ-06:simulation: i2c_bench.test_read_ack_nack failed or missing on seed1; i2c_bench.test_random_traffic failed or missing on seed1). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T02:40:23Z: text changed none; evidence changed none; stale none; added none; removed none.
