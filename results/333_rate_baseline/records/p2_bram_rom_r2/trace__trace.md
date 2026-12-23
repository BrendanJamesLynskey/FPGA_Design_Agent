# Traceability matrix: p2_bram_rom_r2

Generated 2026-12-21T06:16:00Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `ca622bbcda7d` (dirty tree); knowledge-bank pin `eaf6794`; 25 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The ROM holds 1024 words of 32 bits equal to the lines of data/rom_init.hex straight after configuration. | - | simulation | p2_bram_rom_r2_bench.test_rom_ram_init (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** RAM word i reads 0xC0DE0000 + i for i in 0..1023 straight after configuration before any write. | - | simulation | p2_bram_rom_r2_bench.test_rom_ram_init (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** A write to RAM_DATA at MEM_ADDR a then a read at a returns the written value. | - | simulation | p2_bram_rom_r2_bench.test_autoinc_ram (tag): pass; p2_bram_rom_r2_bench.test_random_host_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** With AUTOINC=1 each ROM_DATA read adds 1 to MEM_ADDR. | - | simulation | p2_bram_rom_r2_bench.test_rom_ram_init (tag): pass; p2_bram_rom_r2_bench.test_autoinc_ram (tag): pass; p2_bram_rom_r2_bench.test_random_host_traffic (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_r2_bench.test_autoinc_ram (replan formal->simulation): pass | pass |  |
| **REQ-31** With AUTOINC=1 a ROM_DATA read at MEM_ADDR 1023 sets MEM_ADDR to 0. | - | simulation | p2_bram_rom_r2_bench.test_rom_ram_init (tag): pass; p2_bram_rom_r2_bench.test_autoinc_ram (tag): pass; p2_bram_rom_r2_bench.test_random_host_traffic (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_r2_bench.test_autoinc_ram (replan formal->simulation): pass | pass |  |
| **REQ-05** With AUTOINC=1 each RAM_DATA read or write adds 1 to MEM_ADDR. | - | simulation | p2_bram_rom_r2_bench.test_rom_ram_init (tag): pass; p2_bram_rom_r2_bench.test_autoinc_ram (tag): pass; p2_bram_rom_r2_bench.test_random_host_traffic (tag): pass | pass | - |
| **REQ-06** With AUTOINC=0 MEM_ADDR does not change on data accesses. | - | simulation | p2_bram_rom_r2_bench.test_autoinc_ram (tag): pass; p2_bram_rom_r2_bench.test_random_host_traffic (tag): pass | pass | - |
| **REQ-07** MEM_ADDR is a 10-bit RW register at 0x010. | - | simulation | p2_bram_rom_r2_bench.test_regmap_unmapped (tag): pass; p2_bram_rom_r2_bench.test_random_host_traffic (tag): pass | pass | - |
| **REQ-08** ROM_DATA at 0x014 is read only. | - | simulation | p2_bram_rom_r2_bench.test_regmap_unmapped (tag): pass | pass | - |
| **REQ-32** A write to ROM_DATA changes no register and no memory word. | - | simulation | p2_bram_rom_r2_bench.test_regmap_unmapped (tag): pass | pass | - |
| **REQ-09** MEM_CTRL at 0x01C holds AUTOINC in bit 0. | - | simulation | p2_bram_rom_r2_bench.test_regmap_unmapped (tag): pass | pass | - |
| **REQ-10** Writing 1 to MARCH_CTRL bit 0 starts the test. | - | simulation | p2_bram_rom_r2_bench.test_march_basic (tag): pass; p2_bram_rom_r2_bench.test_march_clear_restart (tag): pass | pass | - |
| **REQ-33** Writing 1 to MARCH_CTRL bit 0 clears MARCH_ERRS. | - | simulation | p2_bram_rom_r2_bench.test_march_clear_restart (tag): pass | pass | - |
| **REQ-62** Writing 1 to MARCH_CTRL bit 0 clears the passes completed count. | - | simulation | p2_bram_rom_r2_bench.test_march_clear_restart (tag): pass | pass | - |
| **REQ-34** MARCH_CTRL bit 0 reads 0 on the clock after START is written. | - | simulation | p2_bram_rom_r2_bench.test_march_basic (tag): pass | pass | - |
| **REQ-11** MARCH_CTRL bit 1 INJECT_FAULT is RW. | - | simulation | p2_bram_rom_r2_bench.test_regmap_unmapped (tag): pass; p2_bram_rom_r2_bench.test_march_inject (tag): pass | pass | - |
| **REQ-35** MARCH_CTRL bit 1 INJECT_FAULT holds its written value. | - | simulation | p2_bram_rom_r2_bench.test_regmap_unmapped (tag): pass; p2_bram_rom_r2_bench.test_march_inject (tag): pass | pass | - |
| **REQ-12** MARCH_PASSES at 0x024 holds a 16-bit value from 1 to 65535. | - | simulation | p2_bram_rom_r2_bench.test_regmap_unmapped (tag): pass; p2_bram_rom_r2_bench.test_march_basic (tag): pass; p2_bram_rom_r2_bench.test_random_host_traffic (tag): pass | pass | - |
| **REQ-36** The test runs exactly MARCH_PASSES passes. | - | simulation | p2_bram_rom_r2_bench.test_march_basic (tag): pass; p2_bram_rom_r2_bench.test_march_inject (tag): pass; p2_bram_rom_r2_bench.test_march_clear_restart (tag): pass | pass | - |
| **REQ-56** A MARCH_PASSES value of 0 runs 1 pass. | - | simulation | p2_bram_rom_r2_bench.test_march_clear_restart (tag): pass; p2_bram_rom_r2_bench.test_busy_ignore (tag): pass | pass | - |
| **REQ-13** MARCH_STATUS bit 0 is 1 while the test runs. | p2_bram_rom_core | simulation | p2_bram_rom_r2_bench.test_march_basic (tag): pass; p2_bram_rom_r2_bench.test_busy_ignore (tag): pass | pass | A_led_not_both (pass), C_busy (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-37** MARCH_STATUS bit 1 is 1 after the last pass. | p2_bram_rom_core | simulation | p2_bram_rom_r2_bench.test_march_basic (tag): pass | pass | A_led_not_both (pass), C_done (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-38** MARCH_STATUS bits 31:16 count completed passes. | - | simulation | p2_bram_rom_r2_bench.test_march_basic (tag): pass; p2_bram_rom_r2_bench.test_march_inject (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** MARCH_ERRS counts reads that differ from the expected value since START. | - | simulation | p2_bram_rom_r2_bench.test_march_basic (tag): pass; p2_bram_rom_r2_bench.test_march_inject (tag): pass; p2_bram_rom_r2_bench.test_busy_ignore (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-39** MARCH_ERRS is 0 for a fault-free RAM. | - | simulation | p2_bram_rom_r2_bench.test_march_basic (tag): pass; p2_bram_rom_r2_bench.test_busy_ignore (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** MARCH_FIRST_ERR holds the address of the first wrong word. | - | simulation | p2_bram_rom_r2_bench.test_march_inject (tag): pass; p2_bram_rom_r2_bench.test_march_clear_restart (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-40** MARCH_FIRST_ERR reads 0xFFFFFFFF if there is no wrong word. | - | simulation | p2_bram_rom_r2_bench.test_march_basic (tag): pass; p2_bram_rom_r2_bench.test_march_clear_restart (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** A run of 200 passes with INJECT_FAULT=0 ends with MARCH_ERRS = 0. | - | simulation | p2_bram_rom_r2_bench.test_march_basic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** A run of 3 passes with INJECT_FAULT=1 ends with MARCH_ERRS greater than 0. | - | simulation | p2_bram_rom_r2_bench.test_march_inject (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** After a completed run all 1024 RAM words read 0. | - | simulation | p2_bram_rom_r2_bench.test_march_basic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** The design uses data/jtag_bus.sv unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-41** The design drives the h_rdata input of jtag_bus from the register block. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-20** h_addr is 12 bits of byte address. | - | simulation | p2_bram_rom_r2_bench.test_regmap_unmapped (tag): pass | pass | - |
| **REQ-60** Registers sit on 4-byte address steps. | - | simulation | p2_bram_rom_r2_bench.test_regmap_unmapped (tag): pass | pass | - |
| **REQ-42** All registers are 32 bits wide on the register port. | - | simulation | p2_bram_rom_r2_bench.test_reset_values (tag): pass; p2_bram_rom_r2_bench.test_regmap_unmapped (tag): pass | pass | - |
| **REQ-21** A register write takes effect 1 clock after h_we. | p2_bram_rom_core | simulation | p2_bram_rom_r2_bench.test_port_timing (tag): pass | pass | C_write (pending) |
|  |  | formal | p2_bram_rom_r2_bench.test_port_timing (replan formal->simulation): pass | pass |  |
| **REQ-22** After h_re, h_rdata shows the addressed register within 2 clocks. | p2_bram_rom_core | simulation | p2_bram_rom_r2_bench.test_port_timing (tag): pass | pass | A_rdata_hold (pass), C_read (pending) |
|  |  | formal | p2_bram_rom_r2_bench.test_port_timing (replan formal->simulation): pass | pass |  |
| **REQ-43** After h_re, h_rdata holds the addressed value until the next h_re. | p2_bram_rom_core | simulation | p2_bram_rom_r2_bench.test_port_timing (tag): pass | pass | A_rdata_hold (pass) |
|  |  | formal | p2_bram_rom_r2_bench.test_port_timing (replan formal->simulation): pass | pass |  |
| **REQ-23** Unmapped addresses read 0. | - | simulation | p2_bram_rom_r2_bench.test_regmap_unmapped (tag): pass; p2_bram_rom_r2_bench.test_random_host_traffic (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_r2_bench.test_regmap_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-44** A write to an unmapped address changes no register. | - | simulation | p2_bram_rom_r2_bench.test_regmap_unmapped (tag): pass; p2_bram_rom_r2_bench.test_random_host_traffic (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_r2_bench.test_regmap_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-24** ID at 0x000 reads 0x20920001. | - | simulation | p2_bram_rom_r2_bench.test_rom_ram_init (tag): pass; p2_bram_rom_r2_bench.test_reset_values (tag): pass; p2_bram_rom_r2_bench.test_regmap_unmapped (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** BUILD at 0x004 reads the USR_ACCESSE2 DATA word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-26** SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | p2_bram_rom_r2_bench.test_regmap_unmapped (tag): pass; p2_bram_rom_r2_bench.test_port_timing (tag): pass; p2_bram_rom_r2_bench.test_random_host_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-45** SCRATCH at 0x008 resets to 0. | - | simulation | p2_bram_rom_r2_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** The two user LEDs are the output port led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-28** The clock input is on pin C3 at 25 MHz. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-46** Timing is met at 25 MHz. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-29** sfp_tx_disable is driven to constant 1 at all times. | - | simulation | p2_bram_rom_r2_bench.test_reset_values (tag): pass; p2_bram_rom_r2_bench.test_march_basic (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-30** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-47** Reset values of MEM_ADDR, MEM_CTRL, MARCH_CTRL are 0. | - | simulation | p2_bram_rom_r2_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-57** Reset value of MARCH_PASSES is 1. | - | simulation | p2_bram_rom_r2_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-58** Reset value of MARCH_STATUS is 0. | p2_bram_rom_core | simulation | p2_bram_rom_r2_bench.test_reset_values (tag): pass | pass | A_rst_led (pass) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-61** Reset value of MARCH_ERRS is 0. | - | simulation | p2_bram_rom_r2_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-59** Reset value of MARCH_FIRST_ERR is 0xFFFFFFFF. | - | simulation | p2_bram_rom_r2_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-48** The register map follows the offsets and access types of spec.md 0x010 to 0x030 with MEM_ADDR 10 bits and MARCH_PASSES 16 bits. | - | simulation | p2_bram_rom_r2_bench.test_regmap_unmapped (tag): pass; p2_bram_rom_r2_bench.test_random_host_traffic (tag): pass | pass | - |
| **REQ-49** The top module is p2_bram_rom_top in rtl/p2_bram_rom_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-50** The register-port core is module p2_bram_rom_core in rtl/p2_bram_rom_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-51** One pass is March C- with the all-zero background then March C- with the all-one background with no extra final sweep. | - | simulation | p2_bram_rom_r2_bench.test_march_basic (tag): pass | pass | - |
| **REQ-52** With INJECT_FAULT=1 the checker compare sees exactly one wrong word per pass at address 5. | - | simulation | p2_bram_rom_r2_bench.test_march_inject (tag): pass | pass | - |
| **REQ-53** Each injected error adds 1 to MARCH_ERRS. | - | simulation | p2_bram_rom_r2_bench.test_march_inject (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-54** On the first pass with INJECT_FAULT=1 MARCH_FIRST_ERR becomes 5. | - | simulation | p2_bram_rom_r2_bench.test_march_inject (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-55** The fault injection never changes the stored RAM data. | - | simulation | p2_bram_rom_r2_bench.test_march_inject (tag): pass | pass | - |

Artefacts: 19 (19 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T06:15:00Z: text changed none; evidence changed none; stale none; added none; removed none.
