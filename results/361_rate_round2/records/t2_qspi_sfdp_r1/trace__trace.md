# Traceability matrix: t2_qspi_sfdp_r1

Generated 2026-12-24T05:18:18Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `6549d0f4c2e1` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** On a start command the design reads the 3-byte JEDEC ID with command 0x9F and then 16 SFDP bytes. | t2_qspi_sfdp_top | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass; t2_qspi_sfdp_bench.test_cpu_resetn_unused (tag): pass; t2_qspi_sfdp_bench.test_random_traffic (tag): pass | pass | C_csn_low (pending), C_csn_high (pending), C_csn_fall (pending), C_csn_rise (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** The SPI is single-bit mode 0, with the clock idle low and data sampled on the rising edge. | - | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass | pass | - |
| **REQ-03** The SPI clock reaches the flash only through a STARTUPE2 instance. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-04** QSPI_DQ2 is driven 0 at all times. | t2_qspi_sfdp_top | simulation | t2_qspi_sfdp_bench.test_dq2_dq3_constant (tag): pass | pass | A_dq2_low (pass) |
|  |  | formal | t2_qspi_sfdp_bench.test_dq2_dq3_constant (replan formal->simulation): pass | pass |  |
| **REQ-05** QSPI_DQ3 is driven 1 at all times. | t2_qspi_sfdp_top | simulation | t2_qspi_sfdp_bench.test_dq2_dq3_constant (tag): pass | pass | A_dq3_high (pass) |
|  |  | formal | t2_qspi_sfdp_bench.test_dq2_dq3_constant (replan formal->simulation): pass | pass |  |
| **REQ-06** The SFDP read sends command 0x5A, address 0x000000 and 8 dummy clocks before the first data bit. | - | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass | pass | - |
| **REQ-07** The SFDP read returns 16 bytes, held in four 32-bit registers SFDP0 to SFDP3. | - | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass; t2_qspi_sfdp_bench.test_restart_keeps_old_values (tag): pass; t2_qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** A register holds the 3 JEDEC ID bytes read from the flash. | - | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass; t2_qspi_sfdp_bench.test_restart_keeps_old_values (tag): pass; t2_qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** STATUS has a busy bit that is 1 from the start command until both transactions end. | - | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass; t2_qspi_sfdp_bench.test_restart_keeps_old_values (tag): pass; t2_qspi_sfdp_bench.test_start_while_busy_ignored (tag): pass; t2_qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-10** STATUS has a done bit that is 1 after both transactions end. | - | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass; t2_qspi_sfdp_bench.test_restart_keeps_old_values (tag): pass; t2_qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** STATUS bit sig_ok is 1 only when SFDP bytes 0 to 3 equal 0x53 0x46 0x44 0x50. | - | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass; t2_qspi_sfdp_bench.test_restart_keeps_old_values (tag): pass; t2_qspi_sfdp_bench.test_sig_ok_variants (tag): pass; t2_qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** The only command bytes sent on QSPI_DQ0 are 0x9F and 0x5A. | - | simulation | t2_qspi_sfdp_bench.test_only_read_commands (tag): pass | pass | - |
|  |  | formal | t2_qspi_sfdp_bench.test_only_read_commands (replan formal->simulation): pass | pass |  |
| **REQ-13** The SPI clock half period is the parameter HALF, counted in CLK100MHZ cycles. | - | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass | pass | - |
| **REQ-14** With HALF 10 the SPI clock is 5 MHz. | - | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-15** The design ID is "SFDP", 0x53464450 in ASCII. | - | simulation | t2_qspi_sfdp_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** The top module is named t2_qspi_sfdp_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-17** The top ports are named QSPI_CSN, QSPI_DQ0 to QSPI_DQ3, the USB-UART pins, CLK100MHZ and CPU_RESETN as in the master XDC. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-18** The top module has the parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP and HALF. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-19** CTRL at offset 0x00 is write-only with reset value 0. | - | simulation | t2_qspi_sfdp_bench.test_reset_values (tag): pass; t2_qspi_sfdp_bench.test_write_zero_no_start (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-20** A write of 1 to CTRL bit 0 starts the read. | - | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass; t2_qspi_sfdp_bench.test_restart_keeps_old_values (tag): pass; t2_qspi_sfdp_bench.test_start_while_busy_ignored (tag): pass; t2_qspi_sfdp_bench.test_write_zero_no_start (tag): pass; t2_qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-21** A read of CTRL returns 0. | - | simulation | t2_qspi_sfdp_bench.test_reset_values (tag): pass; t2_qspi_sfdp_bench.test_readonly_and_unmapped_writes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** STATUS at offset 0x01 is read-only with reset value 0. | t2_qspi_sfdp_top | simulation | t2_qspi_sfdp_bench.test_reset_values (tag): pass; t2_qspi_sfdp_bench.test_readonly_and_unmapped_writes (tag): pass | pass | C_uart_tx_active (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-23** STATUS bit 0 is BUSY, bit 1 is DONE, bit 2 is SIG_OK. | - | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass; t2_qspi_sfdp_bench.test_sig_ok_variants (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** STATUS bits 31:3 read 0. | - | simulation | t2_qspi_sfdp_bench.test_reset_values (tag): pass; t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass; t2_qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-25** ID at offset 0x02 is read-only with reset value 0. | - | simulation | t2_qspi_sfdp_bench.test_reset_values (tag): pass; t2_qspi_sfdp_bench.test_readonly_and_unmapped_writes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** ID bits 23:16 hold the first RDID byte, bits 15:8 the second, bits 7:0 the third. | - | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass; t2_qspi_sfdp_bench.test_restart_keeps_old_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** ID bits 31:24 read 0. | - | simulation | t2_qspi_sfdp_bench.test_reset_values (tag): pass; t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass; t2_qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-28** SFDP0 at offset 0x03 is read-only with reset value 0. | - | simulation | t2_qspi_sfdp_bench.test_reset_values (tag): pass; t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass; t2_qspi_sfdp_bench.test_readonly_and_unmapped_writes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29** SFDP0 holds SFDP bytes 0 to 3 with byte 0 in bits 7:0, so the signature reads 0x50444653. | - | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass; t2_qspi_sfdp_bench.test_restart_keeps_old_values (tag): pass; t2_qspi_sfdp_bench.test_sig_ok_variants (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-30** SFDP1 at offset 0x04 is read-only with reset value 0. | - | simulation | t2_qspi_sfdp_bench.test_reset_values (tag): pass; t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass; t2_qspi_sfdp_bench.test_readonly_and_unmapped_writes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** SFDP2 at offset 0x05 is read-only with reset value 0. | - | simulation | t2_qspi_sfdp_bench.test_reset_values (tag): pass; t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass; t2_qspi_sfdp_bench.test_readonly_and_unmapped_writes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-32** SFDP3 at offset 0x06 is read-only with reset value 0. | - | simulation | t2_qspi_sfdp_bench.test_reset_values (tag): pass; t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass; t2_qspi_sfdp_bench.test_readonly_and_unmapped_writes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** Reads of offsets 0x07 to 0x7F return 0. | - | simulation | t2_qspi_sfdp_bench.test_reset_values (tag): pass; t2_qspi_sfdp_bench.test_readonly_and_unmapped_writes (tag): pass; t2_qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-34** Writes to offsets 0x07 to 0x7F are ignored. | - | simulation | t2_qspi_sfdp_bench.test_readonly_and_unmapped_writes (tag): pass; t2_qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-35** Writes to read-only registers are ignored. | - | simulation | t2_qspi_sfdp_bench.test_readonly_and_unmapped_writes (tag): pass; t2_qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-36** SFDP1 holds SFDP bytes 4 to 7 with byte 4 in bits 7:0. | - | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-37** SFDP2 holds SFDP bytes 8 to 11 with byte 8 in bits 7:0. | - | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-38** SFDP3 holds SFDP bytes 12 to 15 with byte 12 in bits 7:0. | - | simulation | t2_qspi_sfdp_bench.test_jedec_sfdp_sequence (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |

Artefacts: 19 (19 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T05:01:22Z: text changed none; evidence changed none; stale none; added none; removed none.
