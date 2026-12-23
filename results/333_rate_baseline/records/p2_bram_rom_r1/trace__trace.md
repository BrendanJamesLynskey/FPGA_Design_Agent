# Traceability matrix: p2_bram_rom_r1

Generated 2026-12-20T21:55:03Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `14f933fc65f2` (dirty tree); knowledge-bank pin `eaf6794`; 25 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** ROM holds 1024 words of 32 bits equal to data/rom_init.hex loaded via $readmemh. | - | simulation | bench_p2_bram_rom.test_rom (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** RAM word i reads 0xC0DE0000 + i for i in 0..1023 after configuration before any write. | - | simulation | bench_p2_bram_rom.test_ram (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** MEM_ADDR at 0x010 is RW. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass; bench_p2_bram_rom.test_rom (tag): pass; bench_p2_bram_rom.test_ram (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-03b** MEM_ADDR holds 10 bits. | - | simulation | bench_p2_bram_rom.test_rom (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-04** ROM_DATA at 0x014 is RO. | - | simulation | bench_p2_bram_rom.test_rom (tag): pass; bench_p2_bram_rom.test_unmapped_and_ro (tag): pass | pass | - |
| **REQ-04b** ROM_DATA read returns the ROM word at MEM_ADDR. | - | simulation | bench_p2_bram_rom.test_rom (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** With AUTOINC=1 each ROM_DATA read adds 1 to MEM_ADDR. | - | simulation | bench_p2_bram_rom.test_rom (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_rom (replan formal->simulation): pass | pass |  |
| **REQ-05b** With AUTOINC=1 MEM_ADDR 1023 wraps to 0 after an access. | - | simulation | bench_p2_bram_rom.test_rom (tag): pass; bench_p2_bram_rom.test_ram (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_rom (replan formal->simulation): pass | pass |  |
| **REQ-06** RAM_DATA at 0x018 reads the RAM word at MEM_ADDR. | - | simulation | bench_p2_bram_rom.test_ram (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-06b** RAM_DATA at 0x018 write stores the word at MEM_ADDR. | - | simulation | bench_p2_bram_rom.test_ram (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-07** With AUTOINC=1 each RAM_DATA read or write adds 1 to MEM_ADDR. | - | simulation | bench_p2_bram_rom.test_ram (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-08** MEM_CTRL at 0x01C bit 0 is AUTOINC, RW. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass; bench_p2_bram_rom.test_ram (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-09** Writing MARCH_CTRL bit 0 as 1 starts the March C- test. | - | simulation | bench_p2_bram_rom.test_march_clean (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-09b** MARCH_CTRL bit 0 START reads back 0. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass; bench_p2_bram_rom.test_march_clean (tag): pass | pass | - |
| **REQ-09c** START clears MARCH_ERRS to 0 and passes completed to 0. | - | simulation | bench_p2_bram_rom.test_march_inject_fault (tag): pass; bench_p2_bram_rom.test_start_while_busy (tag): pass | pass | - |
| **REQ-10** MARCH_CTRL bit 1 INJECT_FAULT is RW. | - | simulation | bench_p2_bram_rom.test_march_inject_fault (tag): pass | pass | - |
| **REQ-10b** INJECT_FAULT=1 makes one wrong value appear in each pass. | - | simulation | bench_p2_bram_rom.test_march_inject_fault (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** MARCH_PASSES at 0x024 is RW and accepts 1 to 65535. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass; bench_p2_bram_rom.test_march_clean (tag): pass; bench_p2_bram_rom.test_passes_zero (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-11b** MARCH_PASSES = 0 runs as 1 pass (max(1, value)) while the register keeps 0. | - | simulation | bench_p2_bram_rom.test_passes_zero (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-11c** START written while BUSY is ignored. | - | simulation | bench_p2_bram_rom.test_start_while_busy (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_start_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-12** MARCH_STATUS at 0x028 bit 0 is BUSY. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass; bench_p2_bram_rom.test_march_clean (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12b** MARCH_STATUS bit 1 is DONE. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass; bench_p2_bram_rom.test_march_clean (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12c** MARCH_STATUS bits 31:16 are passes completed. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass; bench_p2_bram_rom.test_march_clean (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** MARCH_ERRS at 0x02C counts the words that read wrong since START. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass; bench_p2_bram_rom.test_march_clean (tag): pass; bench_p2_bram_rom.test_march_inject_fault (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** MARCH_FIRST_ERR at 0x030 holds the address of the first wrong word. | - | simulation | bench_p2_bram_rom.test_march_inject_fault (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14b** MARCH_FIRST_ERR reads 0xFFFFFFFF when there is no wrong word. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass; bench_p2_bram_rom.test_march_clean (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** A 200-pass run without fault ends with MARCH_ERRS equal to 0. | - | simulation | bench_p2_bram_rom.test_march_clean (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15b** A 200-pass run without fault ends with passes completed equal to 200. | - | simulation | bench_p2_bram_rom.test_march_clean (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** A 3-pass run with INJECT_FAULT ends with MARCH_ERRS greater than 0. | - | simulation | bench_p2_bram_rom.test_march_inject_fault (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** After a completed march run every RAM word reads 0. | - | simulation | bench_p2_bram_rom.test_march_clean (tag): pass; bench_p2_bram_rom.test_march_inject_fault (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** The design instantiates data/jtag_bus.sv unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-19** The register port uses h_we, h_re, h_addr[11:0], h_wdata[31:0] and h_rdata[31:0] in the clk domain. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass; bench_p2_bram_rom.test_scratch_and_bus_timing (tag): pass | pass | - |
| **REQ-20** All registers are 32 bits wide at 4-byte address steps. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass; bench_p2_bram_rom.test_scratch_and_bus_timing (tag): pass; bench_p2_bram_rom.test_unmapped_and_ro (tag): pass | pass | - |
| **REQ-21** A write takes effect 1 clock after h_we. | - | simulation | bench_p2_bram_rom.test_scratch_and_bus_timing (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_scratch_and_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-22** h_rdata shows the addressed register at most 2 clocks after h_re. | - | simulation | bench_p2_bram_rom.test_scratch_and_bus_timing (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_scratch_and_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-22b** h_rdata holds its value after it shows the addressed register. | - | simulation | bench_p2_bram_rom.test_scratch_and_bus_timing (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_scratch_and_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-23** Unmapped addresses read 0. | - | simulation | bench_p2_bram_rom.test_unmapped_and_ro (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_unmapped_and_ro (replan formal->simulation): pass | pass |  |
| **REQ-23b** Writes to unmapped addresses are ignored. | - | simulation | bench_p2_bram_rom.test_unmapped_and_ro (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_unmapped_and_ro (replan formal->simulation): pass | pass |  |
| **REQ-24** ID at 0x000 reads 0x20920001. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-26** SCRATCH at 0x008 reads back the value written. | - | simulation | bench_p2_bram_rom.test_scratch_and_bus_timing (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26b** SCRATCH resets to 0. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** The output led[1:0] is a 2-bit port on the board user LEDs. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-28** The clk port is 25 MHz on pin C3. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-29** sfp_tx_disable is constant 1 when driven. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-30** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-31** Timing closes at 25 MHz with WNS at or above 0 ns. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-32** The top module is p2_bram_rom_top in rtl/p2_bram_rom_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-32b** The register-port core is p2_bram_rom_core in rtl/p2_bram_rom_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-33** The injected fault is at address 5. | - | simulation | bench_p2_bram_rom.test_march_inject_fault (tag): pass | pass | - |
| **REQ-33b** With INJECT_FAULT the test sees one wrong word per pass at address 5 counted in MARCH_ERRS. | - | simulation | bench_p2_bram_rom.test_march_inject_fault (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33c** On the first pass with INJECT_FAULT MARCH_FIRST_ERR is set to 5. | - | simulation | bench_p2_bram_rom.test_march_inject_fault (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33d** The injected fault exists only in the checker compare. | - | simulation | bench_p2_bram_rom.test_march_inject_fault (tag): pass | pass | - |
| **REQ-33e** The injected fault is never stored in the RAM. | - | simulation | bench_p2_bram_rom.test_march_inject_fault (tag): pass | pass | - |
| **REQ-34** RAM_DATA writes are ignored while BUSY=1. | - | simulation | bench_p2_bram_rom.test_ram_access_while_busy (tag): pass | pass | - |
| **REQ-34b** RAM_DATA reads return 0 while BUSY=1. | - | simulation | bench_p2_bram_rom.test_ram_access_while_busy (tag): pass | pass | - |

Artefacts: 11 (11 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-20T21:54:11Z: text changed none; evidence changed none; stale none; added none; removed none.
