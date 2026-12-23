# Traceability matrix: p2_bram_rom_r3

Generated 2026-12-22T22:05:56Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `7fd6a6fbe389` (dirty tree); knowledge-bank pin `eaf6794`; 26 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** ROM has 1024 words of 32 bits initialised by $readmemh from data/rom_init.hex. | - | simulation | bench_p2_bram_rom.test_rom_read_all (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** RAM word i reads 0xC0DE0000 + i for i in 0..1023 straight after configuration, before any write. | - | simulation | bench_p2_bram_rom.test_ram_initial_pattern (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** A read of ROM_DATA returns ROM[MEM_ADDR] for all 1024 addresses. | - | simulation | bench_p2_bram_rom.test_rom_read_all (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** A write then a read of RAM_DATA at MEM_ADDR returns the written word. | - | simulation | bench_p2_bram_rom.test_autoinc_rom_ram (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** MEM_ADDR is a 10-bit RW register that reads back the value written. | - | simulation | bench_p2_bram_rom.test_mem_addr_ctrl (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-06** With AUTOINC set, each ROM_DATA read adds 1 to MEM_ADDR modulo 1024. | - | simulation | bench_p2_bram_rom.test_rom_read_all (tag): pass; bench_p2_bram_rom.test_autoinc_rom_ram (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_autoinc_rom_ram (replan formal->simulation): pass | pass |  |
| **REQ-07** With AUTOINC set, each RAM_DATA read or write adds 1 to MEM_ADDR modulo 1024. | - | simulation | bench_p2_bram_rom.test_autoinc_rom_ram (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_autoinc_rom_ram (replan formal->simulation): pass | pass |  |
| **REQ-08** With AUTOINC clear, MEM_ADDR does not change on a ROM_DATA or RAM_DATA access. | - | simulation | bench_p2_bram_rom.test_mem_addr_ctrl (tag): pass; bench_p2_bram_rom.test_autoinc_rom_ram (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-09** MEM_CTRL bit 0 is AUTOINC, RW, reset 0. | - | simulation | bench_p2_bram_rom.test_mem_addr_ctrl (tag): pass; bench_p2_bram_rom.test_reset_values (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-10** The March test runs March C- over all 1024 RAM words with all-zero and all-one word backgrounds. | - | simulation | bench_p2_bram_rom.test_march_clean_dirty_ram (tag): pass | pass | - |
| **REQ-11** The March test repeats for MARCH_PASSES passes. | - | simulation | bench_p2_bram_rom.test_march_clean_dirty_ram (tag): pass; bench_p2_bram_rom.test_march_multi_pass_clean (tag): pass; bench_p2_bram_rom.test_march_fault_passes (tag): pass; bench_p2_bram_rom.test_march_passes_register (tag): pass; bench_p2_bram_rom.test_march_busy_host_access (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** MARCH_CTRL bit 0 START reads 0 the clock after it is written. | - | simulation | bench_p2_bram_rom.test_march_clean_dirty_ram (tag): pass; bench_p2_bram_rom.test_march_start_self_clears (tag): pass | pass | - |
| **REQ-13** MARCH_STATUS bit 0 BUSY is 1 while the test runs. | - | simulation | bench_p2_bram_rom.test_march_clean_dirty_ram (tag): pass; bench_p2_bram_rom.test_march_busy_host_access (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-14** MARCH_ERRS counts every RAM read that differs from the expected value since START. | - | simulation | bench_p2_bram_rom.test_march_clean_dirty_ram (tag): pass; bench_p2_bram_rom.test_march_fault_passes (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-15** MARCH_FIRST_ERR holds the address of the first wrong word. | - | simulation | bench_p2_bram_rom.test_march_fault_passes (tag): pass; bench_p2_bram_rom.test_march_restart_clears (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** A 200-pass run with INJECT_FAULT clear ends with MARCH_ERRS equal to 0. | - | simulation | bench_p2_bram_rom.test_march_multi_pass_clean (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** A 3-pass run with INJECT_FAULT set ends with MARCH_ERRS greater than 0. | - | simulation | bench_p2_bram_rom.test_march_fault_passes (tag): pass; bench_p2_bram_rom.test_march_restart_clears (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** After a completed March run all 1024 RAM words read 0. | - | simulation | bench_p2_bram_rom.test_march_clean_dirty_ram (tag): pass; bench_p2_bram_rom.test_march_multi_pass_clean (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** MARCH_PASSES is RW and accepts 1 to 65535. | - | simulation | bench_p2_bram_rom.test_march_passes_register (tag): pass | pass | - |
| **REQ-20** The register map matches the table with offsets 0x010 to 0x030, all 32 bits on 4-byte steps. | - | simulation | bench_p2_bram_rom.test_id_scratch_unmapped (tag): pass | pass | - |
| **REQ-21** The design uses data/jtag_bus.sv unchanged to drive h_we, h_re, h_addr, h_wdata and h_rdata. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-22** A register write takes effect 1 clock after h_we. | - | simulation | bench_p2_bram_rom.test_write_read_timing (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_write_read_timing (replan formal->simulation): pass | pass |  |
| **REQ-23** After h_re, h_rdata shows the addressed register within 2 clocks. | - | simulation | bench_p2_bram_rom.test_write_read_timing (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_write_read_timing (replan formal->simulation): pass | pass |  |
| **REQ-24** Reads of unmapped addresses return 0. | - | simulation | bench_p2_bram_rom.test_id_scratch_unmapped (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_id_scratch_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-25** ID at 0x000 reads 0x20920001. | - | simulation | bench_p2_bram_rom.test_id_scratch_unmapped (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-27** SCRATCH at 0x008 reads back the last written 32-bit value. | - | simulation | bench_p2_bram_rom.test_id_scratch_unmapped (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-28** led[1:0] are driven outputs. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-29** The clock input is the 25 MHz clock on pin C3. | - | analysis | post_route:setup (testplan proof): pending | pending | - |
| **REQ-30** sfp_tx_disable is 1 at all times. | - | simulation | bench_p2_bram_rom.test_core_ports_outputs (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-31** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-32** START clears MARCH_ERRS to 0. | - | simulation | bench_p2_bram_rom.test_march_clean_dirty_ram (tag): pass; bench_p2_bram_rom.test_march_restart_clears (tag): pass | pass | - |
| **REQ-33** START sets MARCH_FIRST_ERR to 0xFFFFFFFF. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass; bench_p2_bram_rom.test_march_clean_dirty_ram (tag): pass; bench_p2_bram_rom.test_march_restart_clears (tag): pass | pass | - |
| **REQ-34** MARCH_FIRST_ERR reads 0xFFFFFFFF if no word read wrong since START. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass; bench_p2_bram_rom.test_march_clean_dirty_ram (tag): pass; bench_p2_bram_rom.test_march_restart_clears (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-35** After h_re, h_rdata holds the addressed register value until the next h_re. | - | simulation | bench_p2_bram_rom.test_write_read_timing (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_write_read_timing (replan formal->simulation): pass | pass |  |
| **REQ-36** Writes to unmapped addresses change no register. | - | simulation | bench_p2_bram_rom.test_id_scratch_unmapped (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_id_scratch_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-37** SCRATCH resets to 0. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass | pass | - |
| **REQ-38** The top module is p2_bram_rom_top in rtl/p2_bram_rom_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-39** While MARCH_STATUS BUSY is 1, a host write to RAM_DATA leaves the RAM word unchanged. | - | simulation | bench_p2_bram_rom.test_march_busy_host_access (tag): pass | pass | - |
| **REQ-40** While MARCH_STATUS BUSY is 1, a host read of RAM_DATA returns 0. | - | simulation | bench_p2_bram_rom.test_march_busy_host_access (tag): pass | pass | - |
| **REQ-41** While MARCH_STATUS BUSY is 1, a write to MEM_ADDR takes effect. | - | simulation | bench_p2_bram_rom.test_march_busy_host_access (tag): pass | pass | - |
| **REQ-42** With INJECT_FAULT set, the checker's compare sees one wrong word at address 5 in each pass. | - | simulation | bench_p2_bram_rom.test_march_fault_passes (tag): pass | pass | - |
| **REQ-43** With INJECT_FAULT set, MARCH_ERRS increases by exactly 1 per pass. | - | simulation | bench_p2_bram_rom.test_march_fault_passes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-44** With INJECT_FAULT set, the first pass sets MARCH_FIRST_ERR to 5. | - | simulation | bench_p2_bram_rom.test_march_fault_passes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-45** Passes after the first leave MARCH_FIRST_ERR unchanged. | - | simulation | bench_p2_bram_rom.test_march_fault_passes (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-46** Upper bits [31:10] of a MEM_ADDR write are ignored. | - | simulation | bench_p2_bram_rom.test_mem_addr_ctrl (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-47** A ROM_DATA or RAM_DATA read with AUTOINC set returns the word at MEM_ADDR before the increment. | - | simulation | bench_p2_bram_rom.test_ram_initial_pattern (tag): pass; bench_p2_bram_rom.test_autoinc_rom_ram (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-48** p2_bram_rom_core has an active-high rst input. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass; bench_p2_bram_rom.test_core_ports_outputs (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-49** rst restores the register values to their reset values. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass | pass | - |
| **REQ-50** The core is p2_bram_rom_core in rtl/p2_bram_rom_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-51** MEM_ADDR reads back zero-extended to 32 bits. | - | simulation | bench_p2_bram_rom.test_mem_addr_ctrl (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-52** rst keeps the RAM contents. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass | pass | - |

Artefacts: 16 (16 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-22T22:05:56Z: text changed none; evidence changed none; stale none; added none; removed none.
