# Traceability matrix: p2_bram_rom_r3

Generated 2026-12-25T04:43:05Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `dd32368c173e` (dirty tree); knowledge-bank pin `eaf6794`; 25 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** ROM holds 1,024 words of 32 bits loaded from data/rom_init.hex with $readmemh at configuration. | - | simulation | bench_p2.test_rom (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** Before any write, RAM word i reads 0xC0DE0000 + i for every i from 0 to 1023. | - | simulation | bench_p2.test_ram (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** Before any write, ROM word i reads equal to line i of data/rom_init.hex for every i from 0 to 1023. | - | simulation | bench_p2.test_rom (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** MEM_ADDR is a 10-bit RW register at 0x010 that selects the word for ROM_DATA and RAM_DATA. | - | simulation | bench_p2.test_rom (tag): pass; bench_p2.test_ram (tag): pass; bench_p2.test_random_traffic (tag): pass | pass | - |
| **REQ-05** A read of ROM_DATA at 0x014 returns the ROM word at MEM_ADDR. | - | simulation | bench_p2.test_rom (tag): pass; bench_p2.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2.test_rom (replan formal->simulation): pass | pass |  |
| **REQ-05B** A read of ROM_DATA adds 1 to MEM_ADDR when AUTOINC is 1, wrapping 1023 to 0. | - | simulation | bench_p2.test_rom (tag): pass | pass | - |
|  |  | formal | bench_p2.test_rom (replan formal->simulation): pass | pass |  |
| **REQ-06** A read or write of RAM_DATA at 0x018 accesses the RAM word at MEM_ADDR when the test is not BUSY. | - | simulation | bench_p2.test_ram (tag): pass; bench_p2.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2.test_ram (replan formal->simulation): pass | pass |  |
| **REQ-06B** A read or write of RAM_DATA adds 1 to MEM_ADDR when AUTOINC is 1, wrapping 1023 to 0. | - | simulation | bench_p2.test_ram (tag): pass | pass | - |
|  |  | formal | bench_p2.test_ram (replan formal->simulation): pass | pass |  |
| **REQ-07** MEM_CTRL at 0x01C bit 0 is AUTOINC, RW, reset 0. | - | simulation | bench_p2.test_reset_values_and_scratch (tag): pass; bench_p2.test_random_traffic (tag): pass | pass | - |
| **REQ-08** Writing MARCH_CTRL at 0x020 bit 0 = 1 starts the March test. | - | simulation | bench_p2.test_march_clean (tag): pass; bench_p2.test_busy_behaviour (tag): pass | pass | - |
| **REQ-08B** Writing MARCH_CTRL bit 0 = 1 clears MARCH_ERRS to 0. | - | simulation | bench_p2.test_march_clean (tag): pass | pass | - |
| **REQ-08D** Writing MARCH_CTRL bit 0 = 1 sets MARCH_FIRST_ERR to 0xFFFFFFFF. | - | simulation | bench_p2.test_march_clean (tag): pass | pass | - |
| **REQ-08C** MARCH_CTRL bit 0 START reads back 0. | - | simulation | bench_p2.test_reset_values_and_scratch (tag): pass; bench_p2.test_march_clean (tag): pass | pass | - |
| **REQ-09** MARCH_CTRL bit 1 INJECT_FAULT is RW. | - | simulation | bench_p2.test_reset_values_and_scratch (tag): pass; bench_p2.test_march_fault (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09B** With INJECT_FAULT=1 the checker compare is wrong once per pass at address 5. | - | simulation | bench_p2.test_march_fault (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** MARCH_PASSES at 0x024 is RW. | - | simulation | bench_p2.test_reset_values_and_scratch (tag): pass; bench_p2.test_march_passes_zero (tag): pass; bench_p2.test_random_traffic (tag): pass | pass | - |
| **REQ-10B** The test runs exactly max(1, MARCH_PASSES) passes for values 0 to 65,535. | - | simulation | bench_p2.test_march_clean (tag): pass; bench_p2.test_march_passes_zero (tag): pass | pass | - |
| **REQ-11** MARCH_STATUS at 0x028 bit 0 reads BUSY. | - | simulation | bench_p2.test_march_clean (tag): pass; bench_p2.test_busy_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11B** MARCH_STATUS bit 1 reads DONE. | - | simulation | bench_p2.test_march_clean (tag): pass; bench_p2.test_busy_behaviour (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11C** MARCH_STATUS bits 31:16 read the passes completed. | - | simulation | bench_p2.test_march_clean (tag): pass; bench_p2.test_march_fault (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** The March test runs the March C- elements over all 1,024 RAM words, one RAM access per clock. | - | simulation | bench_p2.test_march_clean (tag): pass | pass | - |
|  |  | formal | bench_p2.test_march_clean (replan formal->simulation): pass | pass |  |
| **REQ-12B** One pass is the full March C- sequence with the all-zero background followed by the same sequence with the all-one background. | - | simulation | bench_p2.test_march_clean (tag): pass | pass | - |
| **REQ-13** MARCH_ERRS at 0x02C counts every word read back different from its expected value since START. | - | simulation | bench_p2.test_march_clean (tag): pass; bench_p2.test_march_fault (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** MARCH_FIRST_ERR at 0x030 holds the address of the first wrong word, or 0xFFFFFFFF if none. | - | simulation | bench_p2.test_march_clean (tag): pass; bench_p2.test_march_fault (tag): pass | pass | - |
|  |  | formal | bench_p2.test_march_fault (replan formal->simulation): pass | pass |  |
| **REQ-14B** With INJECT_FAULT=1 MARCH_FIRST_ERR reads 5 after the first pass. | - | simulation | bench_p2.test_march_fault (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** A 200-pass run with INJECT_FAULT=0 ends with MARCH_ERRS = 0. | - | simulation | bench_p2.test_march_clean (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** A 3-pass run with INJECT_FAULT=1 ends with MARCH_ERRS greater than 0. | - | simulation | bench_p2.test_march_fault (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** After a completed March test every RAM word reads 0x00000000, with or without INJECT_FAULT. | - | simulation | bench_p2.test_march_clean (tag): pass; bench_p2.test_march_fault (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** Host writes to RAM_DATA followed by reads return the written pattern. | - | simulation | bench_p2.test_ram (tag): pass; bench_p2.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** data/jtag_bus.sv is instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-19B** The jtag_bus module drives the register port of the design. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-20** Every register port signal (h_we, h_re, h_addr[11:0], h_wdata[31:0], h_rdata[31:0]) is synchronous to clk. | - | simulation | bench_p2.test_reset_values_and_scratch (tag): pass; bench_p2.test_random_traffic (tag): pass | pass | - |
| **REQ-21** All registers are 32 bits wide on 4-byte steps. | - | simulation | bench_p2.test_reset_values_and_scratch (tag): pass; bench_p2.test_unmapped_and_readonly (tag): pass; bench_p2.test_random_traffic (tag): pass | pass | - |
| **REQ-22** A write takes effect 1 clock after h_we. | - | simulation | bench_p2.test_reset_values_and_scratch (tag): pass | pass | - |
|  |  | formal | bench_p2.test_reset_values_and_scratch (replan formal->simulation): pass | pass |  |
| **REQ-23** h_rdata shows the addressed register within 2 clocks after h_re. | - | simulation | bench_p2.test_reset_values_and_scratch (tag): pass | pass | - |
|  |  | formal | bench_p2.test_reset_values_and_scratch (replan formal->simulation): pass | pass |  |
| **REQ-23B** h_rdata holds the addressed register value until the next h_re. | - | simulation | bench_p2.test_reset_values_and_scratch (tag): pass; bench_p2.test_unmapped_and_readonly (tag): pass | pass | - |
|  |  | formal | bench_p2.test_unmapped_and_readonly (replan formal->simulation): pass | pass |  |
| **REQ-24** Unmapped addresses read 0. | - | simulation | bench_p2.test_unmapped_and_readonly (tag): pass; bench_p2.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2.test_unmapped_and_readonly (replan formal->simulation): pass | pass |  |
| **REQ-24B** Writes to unmapped addresses are ignored. | - | simulation | bench_p2.test_unmapped_and_readonly (tag): pass | pass | - |
|  |  | formal | bench_p2.test_unmapped_and_readonly (replan formal->simulation): pass | pass |  |
| **REQ-25** ID at 0x000 reads 0x20920001. | - | simulation | bench_p2.test_reset_values_and_scratch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** BUILD at 0x004 reads the USR_ACCESS word from the USR_ACCESSE2 primitive. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-27** SCRATCH at 0x008 is a 32-bit RW register. | - | simulation | bench_p2.test_reset_values_and_scratch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27C** A read of SCRATCH returns the last value written. | - | simulation | bench_p2.test_reset_values_and_scratch (tag): pass; bench_p2.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27B** SCRATCH resets to 0. | - | simulation | bench_p2.test_reset_values_and_scratch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-28** The design has the 2-bit output led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-29** The design uses the 25 MHz clock on pin C3. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-29B** The built design has a non-negative worst slack at 25 MHz. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-30** sfp_tx_disable is held at 1 at all times. | - | simulation | bench_p2.test_reset_values_and_scratch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-32** The core rst input is active high. | - | simulation | bench_p2.test_reset_values_and_scratch (tag): pass; bench_p2.test_reset_keeps_ram (tag): pass | pass | - |
| **REQ-33** The top-level module is p2_bram_rom_top in rtl/p2_bram_rom_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-34** A bus reset through rst restores every register to its reset value. | - | simulation | bench_p2.test_reset_keeps_ram (tag): pass | pass | - |
| **REQ-35** A bus reset through rst keeps the RAM contents. | - | simulation | bench_p2.test_reset_keeps_ram (tag): pass | pass | - |
| **REQ-36** START written while BUSY is ignored. | - | simulation | bench_p2.test_busy_behaviour (tag): pass | pass | - |
| **REQ-37** While BUSY, a host write to RAM_DATA is ignored. | - | simulation | bench_p2.test_busy_behaviour (tag): pass | pass | - |
| **REQ-38** While BUSY, a host read of RAM_DATA returns 0. | - | simulation | bench_p2.test_busy_behaviour (tag): pass | pass | - |
| **REQ-39** MEM_ADDR can be written while BUSY. | - | simulation | bench_p2.test_busy_behaviour (tag): pass | pass | - |

Artefacts: 10 (10 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-25T04:41:31Z: text changed none; evidence changed none; stale none; added none; removed none.
