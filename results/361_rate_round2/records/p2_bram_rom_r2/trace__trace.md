# Traceability matrix: p2_bram_rom_r2

Generated 2026-12-24T15:24:20Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `cb8275e74b51` (dirty tree); knowledge-bank pin `eaf6794`; 25 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** ROM holds 1024 words of 32 bits read from data/rom_init.hex with $readmemh at configuration. | - | simulation | p2_bench.test_rom_reads (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** Straight after configuration RAM word i reads 0xC0DE0000 + i for every i from 0 to 1023. | - | simulation | p2_bench.test_ram_init_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** MEM_ADDR is a 10-bit RW register at 0x010 with reset 0. | - | simulation | p2_bench.test_common_and_control_regs (tag): pass; p2_bench.test_march_busy_host_access (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-04** A read of ROM_DATA at 0x014 returns the ROM word at MEM_ADDR. | p2_bram_rom_core | simulation | p2_bench.test_rom_reads (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | C_ROM_READ (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** With AUTOINC set a read of ROM_DATA adds 1 to MEM_ADDR. | - | simulation | p2_bench.test_rom_reads (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p2_bench.test_rom_reads (replan formal->simulation): pass | pass |  |
| **REQ-05b** With AUTOINC set a read of ROM_DATA at MEM_ADDR 1023 wraps MEM_ADDR to 0. | - | simulation | p2_bench.test_rom_reads (tag): pass | pass | - |
|  |  | formal | p2_bench.test_rom_reads (replan formal->simulation): pass | pass |  |
| **REQ-05c** Two back-to-back ROM_DATA reads with AUTOINC set advance MEM_ADDR by 2 from its last written value. | - | simulation | p2_bench.test_rom_reads (tag): pass | pass | - |
| **REQ-06** A write to RAM_DATA at 0x018 stores h_wdata at the word MEM_ADDR. | p2_bram_rom_core | simulation | p2_bench.test_ram_access (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | C_RAM_WRITE (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-06b** A read of RAM_DATA returns the word stored at MEM_ADDR. | p2_bram_rom_core | simulation | p2_bench.test_ram_init_values (tag): pass; p2_bench.test_ram_access (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | C_RAM_READ (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-07** With AUTOINC set each access to RAM_DATA adds 1 to MEM_ADDR. | - | simulation | p2_bench.test_ram_access (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p2_bench.test_ram_access (replan formal->simulation): pass | pass |  |
| **REQ-07b** With AUTOINC set an access to RAM_DATA at MEM_ADDR 1023 wraps MEM_ADDR to 0. | - | simulation | p2_bench.test_ram_access (tag): pass | pass | - |
|  |  | formal | p2_bench.test_ram_access (replan formal->simulation): pass | pass |  |
| **REQ-08** MEM_CTRL at 0x01C bit 0 is AUTOINC, RW, reset 0. | - | simulation | p2_bench.test_common_and_control_regs (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-09** MARCH_CTRL at 0x020 bit 0 START reads back 0. | p2_bram_rom_core | simulation | p2_bench.test_common_and_control_regs (tag): pass; p2_bench.test_march_clean_one_pass (tag): pass; p2_bench.test_march_restart_clears (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | C_START_WRITE (pending) |
| **REQ-09b** A write of 1 to START clears MARCH_ERRS to 0. | - | simulation | p2_bench.test_march_clean_one_pass (tag): pass; p2_bench.test_march_restart_clears (tag): pass | pass | - |
| **REQ-09c** A write of 1 to START sets MARCH_FIRST_ERR to 0xFFFFFFFF. | - | simulation | p2_bench.test_march_clean_one_pass (tag): pass; p2_bench.test_march_restart_clears (tag): pass | pass | - |
| **REQ-09d** A write of START while BUSY is 1 is ignored. | - | simulation | p2_bench.test_march_inject_three_passes (tag): pass; p2_bench.test_march_busy_host_access (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p2_bench.test_march_inject_three_passes (replan formal->simulation): pass | pass |  |
| **REQ-10** MARCH_CTRL bit 1 INJECT_FAULT is RW. | - | simulation | p2_bench.test_common_and_control_regs (tag): pass; p2_bench.test_march_inject_three_passes (tag): pass; p2_bench.test_march_restart_clears (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-10a** With INJECT_FAULT set the test sees a wrong value at RAM address 5 in every pass. | - | simulation | p2_bench.test_march_inject_three_passes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10b** With INJECT_FAULT set exactly one wrong word per pass is counted in MARCH_ERRS. | - | simulation | p2_bench.test_march_inject_three_passes (tag): pass; p2_bench.test_march_restart_clears (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10c** With INJECT_FAULT set MARCH_FIRST_ERR is 5 after the first pass. | - | simulation | p2_bench.test_march_inject_three_passes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10d** The injected fault alters only the checker compare, so the stored RAM data is unchanged. | - | simulation | p2_bench.test_march_inject_three_passes (tag): pass | pass | - |
| **REQ-11** MARCH_PASSES at 0x024 is a 16-bit RW register holding 1 to 65535 passes. | - | simulation | p2_bench.test_common_and_control_regs (tag): pass; p2_bench.test_march_inject_three_passes (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11b** A MARCH_PASSES value of 0 runs 1 pass. | - | simulation | p2_bench.test_march_clean_one_pass (tag): pass | pass | - |
| **REQ-11c** MARCH_PASSES reads back the value written. | - | simulation | p2_bench.test_common_and_control_regs (tag): pass | pass | - |
| **REQ-12** MARCH_STATUS at 0x028 reads BUSY in bit 0, DONE in bit 1 and passes completed in bits 31:16. | p2_bram_rom_core | simulation | p2_bench.test_march_clean_one_pass (tag): pass; p2_bench.test_march_inject_three_passes (tag): pass; p2_bench.test_march_restart_clears (tag): pass; p2_bench.test_reset_behaviour (tag): pass; p2_bench.test_march_long_run (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | C_STATUS_READ (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12b** Host writes to RAM_DATA are ignored while BUSY is 1. | - | simulation | p2_bench.test_march_busy_host_access (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-12c** Host reads of RAM_DATA return 0 while BUSY is 1. | - | simulation | p2_bench.test_march_busy_host_access (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-12d** MEM_ADDR accepts a write while BUSY is 1. | - | simulation | p2_bench.test_march_busy_host_access (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-13** The test runs March C- over all 1024 RAM words with all-zero and all-one backgrounds for the pass count. | - | simulation | p2_bench.test_march_clean_one_pass (tag): pass; p2_bench.test_march_busy_host_access (tag): pass; p2_bench.test_march_long_run (tag): pass | pass | - |
| **REQ-14** MARCH_ERRS at 0x02C counts the words that read wrong since START. | - | simulation | p2_bench.test_march_clean_one_pass (tag): pass; p2_bench.test_march_inject_three_passes (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14b** MARCH_ERRS is 0 after 200 passes without fault. | - | simulation | p2_bench.test_march_clean_one_pass (tag): pass; p2_bench.test_march_long_run (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** MARCH_FIRST_ERR at 0x030 holds the address of the first wrong word. | - | simulation | p2_bench.test_march_inject_three_passes (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15b** MARCH_FIRST_ERR is 0xFFFFFFFF when no word read wrong. | - | simulation | p2_bench.test_march_clean_one_pass (tag): pass; p2_bench.test_march_long_run (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** After 3 passes with INJECT_FAULT set MARCH_ERRS is 3. | - | simulation | p2_bench.test_march_inject_three_passes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** After a completed run all 1024 RAM words read 0. | - | simulation | p2_bench.test_march_clean_one_pass (tag): pass; p2_bench.test_march_inject_three_passes (tag): pass; p2_bench.test_march_busy_host_access (tag): pass; p2_bench.test_march_long_run (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** The design instantiates data/jtag_bus.sv without modification. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-19** The register file uses the jtag_bus port h_we, h_re, h_addr[11:0], h_wdata[31:0] plus h_rdata[31:0] in the clk domain. | - | simulation | p2_bench.test_bus_timing (tag): pass | pass | - |
| **REQ-19b** The core p2_bram_rom_core has an active-high rst port. | - | simulation | p2_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-19c** On rst every register returns to its reset value. | - | simulation | p2_bench.test_common_and_control_regs (tag): pass; p2_bench.test_reset_behaviour (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-19d** rst does not change the RAM contents. | - | simulation | p2_bench.test_ram_init_values (tag): pass; p2_bench.test_reset_behaviour (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-20** A write takes effect 1 clock after h_we. | - | simulation | p2_bench.test_bus_timing (tag): pass | pass | - |
|  |  | formal | p2_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-21** h_rdata shows the addressed register at most 2 clocks after h_re. | p2_bram_rom_core | simulation | p2_bench.test_bus_timing (tag): pass | pass | A_ID_READ (pass), A_UNMAPPED_READ (pass) |
|  |  | formal | p2_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-21b** h_rdata holds its value after it shows the addressed register. | p2_bram_rom_core | simulation | p2_bench.test_bus_timing (tag): pass | pass | A_RDATA_HOLD (pass) |
|  |  | formal | p2_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-22** Unmapped addresses read 0. | p2_bram_rom_core | simulation | p2_bench.test_unmapped_and_readonly (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | A_UNMAPPED_READ (pass), C_READ_UNMAPPED (pending) |
|  |  | formal | p2_bench.test_unmapped_and_readonly (replan formal->simulation): pass | pass |  |
| **REQ-22b** Writes to unmapped addresses are ignored. | p2_bram_rom_core | simulation | p2_bench.test_unmapped_and_readonly (tag): pass; p2_bench.test_march_inject_three_passes (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | C_WRITE_UNMAPPED (pending) |
|  |  | formal | p2_bench.test_unmapped_and_readonly (replan formal->simulation): pass | pass |  |
| **REQ-23** ID at 0x000 reads 0x20920001. | p2_bram_rom_core | simulation | p2_bench.test_common_and_control_regs (tag): pass; p2_bench.test_unmapped_and_readonly (tag): pass | pass | A_ID_READ (pass), C_READ_ID (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** BUILD at 0x004 reads the USR_ACCESS word from USR_ACCESSE2. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-25** SCRATCH at 0x008 is 32 bits RW. | p2_bram_rom_core | simulation | p2_bench.test_common_and_control_regs (tag): pass; p2_bench.test_random_traffic (tag): pass | pass | C_WRITE_SCRATCH (pending) |
| **REQ-25b** SCRATCH resets to 0. | - | simulation | p2_bench.test_common_and_control_regs (tag): pass; p2_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-26** The design exposes led[1:0] as 2 output bits. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-27** The clk input is on pin C3 at 25 MHz. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-27b** Timing is met at 25 MHz. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-28** sfp_tx_disable is driven to 1 at all times. | - | simulation | p2_bench.test_sfp_tx_disable (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-29** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 29 (29 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T15:23:15Z: text changed none; evidence changed none; stale none; added none; removed none.
