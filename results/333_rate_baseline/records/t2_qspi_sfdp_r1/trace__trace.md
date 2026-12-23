# Traceability matrix: t2_qspi_sfdp_r1

Generated 2026-12-22T12:38:20Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `7d143ef6094d` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** After a start command the design reads the 3-byte JEDEC ID into the ID register. | - | simulation | qspi_sfdp_bench.test_full_run_sfdp (tag): pass; qspi_sfdp_bench.test_repeat_start (tag): pass; qspi_sfdp_bench.test_start_ignored_while_busy (tag): pass; qspi_sfdp_bench.test_reset_behaviour (tag): pass; qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** After the JEDEC read the design reads 16 SFDP bytes from address 0x000000 into SFDP0..SFDP3. | - | simulation | qspi_sfdp_bench.test_full_run_sfdp (tag): pass; qspi_sfdp_bench.test_sig_ok_variants (tag): pass; qspi_sfdp_bench.test_repeat_start (tag): pass; qspi_sfdp_bench.test_reset_behaviour (tag): pass; qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** The SFDP read sends command 0x5A, 24 address bits, then exactly 8 dummy clocks before the first data bit. | - | simulation | qspi_sfdp_bench.test_full_run_sfdp (tag): pass; qspi_sfdp_bench.test_spi_signalling_timing (tag): pass; qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-04** The SPI bus is single-bit mode 0 with data on QSPI_DQ0 and QSPI_DQ1. | - | simulation | qspi_sfdp_bench.test_full_run_sfdp (tag): pass; qspi_sfdp_bench.test_spi_signalling_timing (tag): pass | pass | - |
| **REQ-05** SCK reaches the flash only through a STARTUPE2 primitive. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | simulation | qspi_sfdp_bench.test_spi_signalling_timing (tag): pass | pass |  |
| **REQ-06** QSPI_DQ2 is driven to 0 at all times. | t2_qspi_sfdp_top | simulation | qspi_sfdp_bench.test_smoke_reset_values (tag): pass; qspi_sfdp_bench.test_full_run_sfdp (testplan proof): pass | pass | A_dq2_low (pass) |
|  |  | formal | qspi_sfdp_bench.test_full_run_sfdp (replan formal->simulation): pass | pass |  |
| **REQ-07** QSPI_DQ3 is driven to 1 at all times. | t2_qspi_sfdp_top | simulation | qspi_sfdp_bench.test_smoke_reset_values (tag): pass; qspi_sfdp_bench.test_full_run_sfdp (testplan proof): pass | pass | A_dq3_high (pass) |
|  |  | formal | qspi_sfdp_bench.test_full_run_sfdp (replan formal->simulation): pass | pass |  |
| **REQ-08** STATUS bit 0 is BUSY, bit 1 is DONE, bit 2 is SIG_OK, bits 31..3 read 0. | - | simulation | qspi_sfdp_bench.test_smoke_reset_values (tag): pass; qspi_sfdp_bench.test_full_run_sfdp (tag): pass; qspi_sfdp_bench.test_sig_ok_variants (tag): pass; qspi_sfdp_bench.test_repeat_start (tag): pass; qspi_sfdp_bench.test_register_access (tag): pass; qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-09** SIG_OK is 1 only when SFDP0 equals 0x50444653. | - | simulation | qspi_sfdp_bench.test_full_run_sfdp (tag): pass; qspi_sfdp_bench.test_sig_ok_variants (tag): pass; qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | qspi_sfdp_bench.test_sig_ok_variants (replan formal->simulation): pass | pass |  |
| **REQ-10** The only bytes sent on QSPI_DQ0 in a command phase are 0x9F then 0x5A. | - | formal | qspi_sfdp_bench.test_full_run_sfdp (replan formal->simulation): pass | pass | - |
|  |  | simulation | qspi_sfdp_bench.test_full_run_sfdp (tag): pass; qspi_sfdp_bench.test_spi_signalling_timing (tag): pass; qspi_sfdp_bench.test_random_traffic (tag): pass | pass |  |
| **REQ-11** SCK half period equals the HALF parameter in CLK100MHZ cycles. | - | simulation | qspi_sfdp_bench.test_spi_signalling_timing (tag): pass | pass | - |
| **REQ-12** The default HALF is 10, giving a 5 MHz SCK. | - | simulation | qspi_sfdp_bench.test_spi_signalling_timing (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-13** The design ID is 0x53464450 (ASCII SFDP), held as the parameter DESIGN_ID, with no register for it. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-14** The top module is named t2_qspi_sfdp_top. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-15** The top ports are named QSPI_CSN, QSPI_DQ0..QSPI_DQ3, the USB-UART pins, CLK100MHZ, CPU_RESETN as in the master XDC. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-16** The top has parameters CLKS_PER_BIT, TIMEOUT_CYCLES, BUILD_STAMP, HALF. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-17** The ID register is readable over the test shell at offset 0x02. | - | hardware | uart_tests (testplan proof): pending | pending | - |
|  |  | simulation | qspi_sfdp_bench.test_full_run_sfdp (tag): pass; qspi_sfdp_bench.test_register_access (tag): pass; qspi_sfdp_bench.test_random_traffic (tag): pass | pass |  |
| **REQ-19** The SFDP0..SFDP3 registers are readable over the test shell at offsets 0x03..0x06. | - | hardware | uart_tests (testplan proof): pending | pending | - |
|  |  | simulation | qspi_sfdp_bench.test_full_run_sfdp (tag): pass; qspi_sfdp_bench.test_register_access (tag): pass; qspi_sfdp_bench.test_random_traffic (tag): pass | pass |  |
| **REQ-18** The timing report shows no failing setup or hold path at 100 MHz. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-20** CTRL at offset 0x00 is write-only, bit 0 is the start bit, reads return 0. | - | simulation | qspi_sfdp_bench.test_smoke_reset_values (tag): pass; qspi_sfdp_bench.test_start_ignored_while_busy (tag): pass; qspi_sfdp_bench.test_register_access (tag): pass; qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-21** Offsets 0x07..0x7F read 0, writes to them are ignored. | - | simulation | qspi_sfdp_bench.test_register_access (tag): pass; qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-22** Writes to read-only registers are ignored. | - | simulation | qspi_sfdp_bench.test_register_access (tag): pass; qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-23** CPU_RESETN is active low, asserts asynchronously, releases synchronised to CLK100MHZ. | - | simulation | qspi_sfdp_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-24** Reset sets every register to its reset value. | - | simulation | qspi_sfdp_bench.test_smoke_reset_values (tag): pass; qspi_sfdp_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-25** Reset drives QSPI_CSN high, SCK low. | t2_qspi_sfdp_top | simulation | qspi_sfdp_bench.test_smoke_reset_values (tag): pass; qspi_sfdp_bench.test_reset_behaviour (tag): pass | pass | A_rst_csn_high (pass), C_csn_low (pending), C_csn_high (pending) |
|  |  | formal | qspi_sfdp_bench.test_reset_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-26** After reset release the design sends STARTUP_SCK_CYCLES start-up SCK cycles with QSPI_CSN high. | - | simulation | qspi_sfdp_bench.test_full_run_sfdp (tag): pass; qspi_sfdp_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-32** After reset QSPI_CSN stays high for at least 3 full SCK cycles before the first transaction begins. | - | simulation | qspi_sfdp_bench.test_full_run_sfdp (tag): pass; qspi_sfdp_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | formal | qspi_sfdp_bench.test_reset_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-27** A write to CTRL with bit 0 set while BUSY is 0 starts a run. | - | simulation | qspi_sfdp_bench.test_full_run_sfdp (tag): pass; qspi_sfdp_bench.test_repeat_start (tag): pass; qspi_sfdp_bench.test_start_ignored_while_busy (tag): pass; qspi_sfdp_bench.test_reset_behaviour (tag): pass; qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-28** A write to CTRL while BUSY is 1 is ignored. | - | simulation | qspi_sfdp_bench.test_start_ignored_while_busy (tag): pass; qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | qspi_sfdp_bench.test_start_ignored_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-29** The design has no register named CONTROL, no offset 0x18. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-30** A start while BUSY is 0 after done clears DONE, SIG_OK. | - | simulation | qspi_sfdp_bench.test_repeat_start (tag): pass; qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-31** A repeated start performs the RDID read then the RSFDP read again. | - | simulation | qspi_sfdp_bench.test_repeat_start (tag): pass; qspi_sfdp_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |

Artefacts: 15 (15 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-22T12:20:48Z: text changed none; evidence changed none; stale none; added none; removed none.
