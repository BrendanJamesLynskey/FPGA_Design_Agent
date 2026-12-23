# Traceability matrix: p2_bram_rom_r1

Generated 2026-12-19T15:10:46Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `223e29182d4d` (dirty tree); knowledge-bank pin `eaf6794`; 25 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** ROM holds 1024 words of 32 bits equal to the lines of data/rom_init.hex straight after configuration. | - | simulation | p2_bram_rom_bench.test_rom_contents (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** RAM word i reads 0xC0DE0000 + i for i in 0 to 1023 straight after configuration and before any write. | - | simulation | p2_bram_rom_bench.test_ram_init (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** A write to RAM_DATA stores the word at the address held in MEM_ADDR. | - | simulation | p2_bram_rom_bench.test_ram_rw_autoinc (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-38** A read of RAM_DATA at an address previously written returns the value written. | - | simulation | p2_bram_rom_bench.test_ram_rw_autoinc (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** With AUTOINC set, each ROM_DATA read adds 1 to MEM_ADDR modulo 1024. | - | simulation | p2_bram_rom_bench.test_rom_contents (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_bench.test_rom_contents (replan formal->simulation): pass | pass |  |
| **REQ-05** With AUTOINC set, each RAM_DATA read or write adds 1 to MEM_ADDR modulo 1024. | - | simulation | p2_bram_rom_bench.test_ram_init (tag): pass; p2_bram_rom_bench.test_ram_rw_autoinc (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_bench.test_ram_rw_autoinc (replan formal->simulation): pass | pass |  |
| **REQ-06** With AUTOINC clear, MEM_ADDR is unchanged by ROM_DATA and RAM_DATA accesses. | - | simulation | p2_bram_rom_bench.test_rom_contents (tag): pass; p2_bram_rom_bench.test_ram_rw_autoinc (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** MEM_ADDR is a 10-bit read/write register at 0x010. | - | simulation | p2_bram_rom_bench.test_ram_rw_autoinc (tag): pass; p2_bram_rom_bench.test_register_fields (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** MEM_CTRL at 0x01C holds AUTOINC in bit 0. | - | simulation | p2_bram_rom_bench.test_ram_rw_autoinc (tag): pass; p2_bram_rom_bench.test_register_fields (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-09** ROM_DATA at 0x014 is read-only. | - | simulation | p2_bram_rom_bench.test_rom_contents (tag): pass; p2_bram_rom_bench.test_ro_and_unmapped (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-39** A write to ROM_DATA changes no register. | - | simulation | p2_bram_rom_bench.test_ro_and_unmapped (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-10** A write of 1 to MARCH_CTRL bit 0 starts the March test. | - | simulation | p2_bram_rom_bench.test_march_clean (tag): pass; p2_bram_rom_bench.test_march_restart (tag): pass | pass | - |
| **REQ-40** A write of 1 to MARCH_CTRL bit 0 clears MARCH_ERRS to 0. | - | simulation | p2_bram_rom_bench.test_march_clean (tag): pass; p2_bram_rom_bench.test_march_restart (tag): pass | pass | - |
| **REQ-41** A write of 1 to MARCH_CTRL bit 0 sets MARCH_FIRST_ERR to 0xFFFFFFFF. | - | simulation | p2_bram_rom_bench.test_march_clean (tag): pass; p2_bram_rom_bench.test_march_restart (tag): pass | pass | - |
| **REQ-11** MARCH_CTRL bit 0 (START) reads 0 the clock after it is written. | - | simulation | p2_bram_rom_bench.test_register_fields (tag): pass; p2_bram_rom_bench.test_march_clean (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_bench.test_march_clean (replan formal->simulation): pass | pass |  |
| **REQ-12** MARCH_CTRL bit 1 (INJECT_FAULT) reads back what was written. | - | simulation | p2_bram_rom_bench.test_register_fields (tag): pass; p2_bram_rom_bench.test_march_clean (tag): pass; p2_bram_rom_bench.test_march_fault (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-13** MARCH_PASSES at 0x024 holds a 16-bit pass count from 1 to 65535. | - | simulation | p2_bram_rom_bench.test_register_fields (tag): pass; p2_bram_rom_bench.test_march_passes_zero (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-14** The March test runs the March C- sequence up(w0), up(r0,w1), up(r1,w0), down(r0,w1), down(r1,w0), down(r0) in this order in each pass. | - | simulation | p2_bram_rom_bench.test_march_clean (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_bench.test_march_fault (replan formal->simulation): pass | pass |  |
| **REQ-42** Each March pass covers all 1024 RAM words. | - | simulation | p2_bram_rom_bench.test_march_clean (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_bench.test_march_clean (replan formal->simulation): pass | pass |  |
| **REQ-15** MARCH_STATUS bit 0 BUSY is 1 from START until the last pass ends. | p2_bram_rom_core | simulation | p2_bram_rom_bench.test_march_clean (tag): pass; p2_bram_rom_bench.test_march_restart (tag): pass; p2_bram_rom_bench.test_march_busy_access (tag): pass | pass | A_led_excl (pass), C_busy (pending) |
|  |  | formal | p2_bram_rom_bench.test_march_clean (replan formal->simulation): pass | pass |  |
| **REQ-16** MARCH_STATUS bit 1 DONE is 1 after the last pass completes and 0 after START. | p2_bram_rom_core | simulation | p2_bram_rom_bench.test_march_clean (tag): pass; p2_bram_rom_bench.test_march_restart (tag): pass | pass | A_led_excl (pass), C_done (pending) |
|  |  | formal | p2_bram_rom_bench.test_march_restart (replan formal->simulation): pass | pass |  |
| **REQ-17** MARCH_STATUS bits 31:16 count the passes completed since START. | - | simulation | p2_bram_rom_bench.test_march_clean (tag): pass; p2_bram_rom_bench.test_march_fault (tag): pass | pass | - |
| **REQ-18** MARCH_ERRS counts the words that read wrong since START. | - | simulation | p2_bram_rom_bench.test_march_clean (tag): pass; p2_bram_rom_bench.test_march_fault (tag): pass; p2_bram_rom_bench.test_march_busy_access (tag): pass | pass | - |
| **REQ-19** MARCH_FIRST_ERR holds the address of the first wrong word, and 0xFFFFFFFF if none. | - | simulation | p2_bram_rom_bench.test_march_clean (tag): pass; p2_bram_rom_bench.test_march_fault (tag): pass | pass | - |
| **REQ-20** A 200-pass run with INJECT_FAULT clear ends with MARCH_ERRS equal to 0. | - | simulation | p2_bram_rom_bench.test_march_clean (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-21** A 3-pass run with INJECT_FAULT set ends with MARCH_ERRS equal to 3. | - | simulation | p2_bram_rom_bench.test_march_fault (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-43** With INJECT_FAULT set the wrong word is at address 5, one wrong word per pass. | - | simulation | p2_bram_rom_bench.test_march_fault (tag): pass | pass | - |
| **REQ-44** With INJECT_FAULT set, only the first pass sets MARCH_FIRST_ERR, to 5. | - | simulation | p2_bram_rom_bench.test_march_fault (tag): pass | pass | - |
| **REQ-22** After a completed March run every RAM word reads 0. | - | simulation | p2_bram_rom_bench.test_march_clean (tag): pass; p2_bram_rom_bench.test_march_fault (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-23** The design instantiates data/jtag_bus.sv unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-24** The register port uses clk, rst, h_we, h_re, h_addr[11:0], h_wdata[31:0] and h_rdata[31:0]. | - | simulation | p2_bram_rom_bench.test_reset_values (tag): pass; p2_bram_rom_bench.test_bus_timing (tag): pass | pass | - |
| **REQ-25** All registers are 32 bits wide on 4-byte address steps. | - | simulation | p2_bram_rom_bench.test_register_fields (tag): pass; p2_bram_rom_bench.test_ro_and_unmapped (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-26** A register write takes effect 1 clock after h_we. | p2_bram_rom_core | simulation | p2_bram_rom_bench.test_bus_timing (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | C_we (pending) |
|  |  | formal | p2_bram_rom_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-27** h_rdata shows the addressed register within 2 clocks after h_re. | p2_bram_rom_core | simulation | p2_bram_rom_bench.test_bus_timing (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | A_rdata_hold (pass), C_re (pending) |
|  |  | formal | p2_bram_rom_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-45** h_rdata holds the addressed register value after it is shown until the next h_re. | p2_bram_rom_core | simulation | p2_bram_rom_bench.test_bus_timing (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | A_rdata_hold (pass) |
|  |  | formal | p2_bram_rom_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-28** Unmapped addresses read 0. | - | simulation | p2_bram_rom_bench.test_ro_and_unmapped (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-29** Writes to unmapped addresses change no register. | - | simulation | p2_bram_rom_bench.test_ro_and_unmapped (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-30** ID at 0x000 reads 0x20920001. | - | simulation | p2_bram_rom_bench.test_reset_values (tag): pass; p2_bram_rom_bench.test_ro_and_unmapped (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** BUILD at 0x004 reads the USR_ACCESSE2 word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-32** SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | p2_bram_rom_bench.test_register_fields (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** SCRATCH resets to 0. | - | simulation | p2_bram_rom_bench.test_reset_values (tag): pass | pass | - |
| **REQ-34** The two user LEDs are the output port led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-35** The clock input is on pin C3 at 25 MHz. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-36** sfp_tx_disable is driven to 1 at all times. | - | simulation | p2_bram_rom_bench.test_sfp_led_pins (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-37** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-46** Register reset values are MEM_ADDR 0, MEM_CTRL 0, MARCH_CTRL 0, MARCH_PASSES 1, MARCH_STATUS 0, MARCH_ERRS 0 and MARCH_FIRST_ERR 0xFFFFFFFF. | - | simulation | p2_bram_rom_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-47** The top module is named p2_bram_rom_top in rtl/p2_bram_rom_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-48** The register-port core is module p2_bram_rom_core in rtl/p2_bram_rom_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-49** While BUSY, a RAM_DATA write leaves the RAM unchanged. | - | simulation | p2_bram_rom_bench.test_march_busy_access (tag): pass | pass | - |
| **REQ-50** While BUSY, a RAM_DATA read returns 0. | - | simulation | p2_bram_rom_bench.test_march_busy_access (tag): pass | pass | - |
| **REQ-51** While BUSY, a write to MEM_ADDR updates MEM_ADDR. | - | simulation | p2_bram_rom_bench.test_march_busy_access (tag): pass | pass | - |
| **REQ-52** The pass count used is max(1, MARCH_PASSES), so a value of 0 runs 1 pass. | - | simulation | p2_bram_rom_bench.test_march_passes_zero (tag): pass | pass | - |
| **REQ-53** MARCH_PASSES reads back the value written, including 0. | - | simulation | p2_bram_rom_bench.test_register_fields (tag): pass; p2_bram_rom_bench.test_march_passes_zero (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-54** A ROM_DATA read returns the word at MEM_ADDR before the AUTOINC increment. | - | simulation | p2_bram_rom_bench.test_rom_contents (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_bench.test_rom_contents (replan formal->simulation): pass | pass |  |

Artefacts: 20 (20 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-19T15:09:11Z: text changed none; evidence changed none; stale none; added none; removed none.
