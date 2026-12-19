# Traceability matrix: p2_bram_rom_r1

Generated 2026-12-19T11:46:23Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `72c1f4b12097` (dirty tree); knowledge-bank pin `eaf6794`; 25 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** ROM holds 1024 words of 32 bits initialised from data/rom_init.hex with $readmemh. | - | simulation | bench_p2_bram_rom.test_rom_walk (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** ROM_DATA at MEM_ADDR=i reads word i of data/rom_init.hex. | - | simulation | bench_p2_bram_rom.test_rom_walk (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** RAM holds 1024 words of 32 bits. | - | simulation | bench_p2_bram_rom.test_ram_walk (tag): pass | pass | - |
| **REQ-04** RAM word i reads 0xC0DE0000 + i after configuration before any write. | - | simulation | bench_p2_bram_rom.test_ram_walk (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** MEM_ADDR is a 10-bit RW register at 0x010. | - | simulation | bench_p2_bram_rom.test_mem_addr (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-06** MEM_ADDR bits 31:10 read 0. | - | simulation | bench_p2_bram_rom.test_mem_addr (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-07** With AUTOINC=1 a ROM_DATA read adds 1 to MEM_ADDR. | - | simulation | bench_p2_bram_rom.test_rom_walk (tag): pass; bench_p2_bram_rom.test_mem_addr (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_rom_walk (replan formal->simulation): pass | pass |  |
| **REQ-08** With AUTOINC=1 a ROM_DATA read at MEM_ADDR=1023 sets MEM_ADDR to 0. | - | simulation | bench_p2_bram_rom.test_rom_walk (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_rom_walk (replan formal->simulation): pass | pass |  |
| **REQ-09** With AUTOINC=0 a ROM_DATA read leaves MEM_ADDR unchanged. | - | simulation | bench_p2_bram_rom.test_rom_walk (tag): pass; bench_p2_bram_rom.test_mem_addr (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-10** RAM_DATA write stores h_wdata at MEM_ADDR. | - | simulation | bench_p2_bram_rom.test_ram_walk (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** A RAM_DATA read at an address previously written returns the written value. | - | simulation | bench_p2_bram_rom.test_ram_walk (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** With AUTOINC=1 each RAM_DATA read or write adds 1 to MEM_ADDR. | - | simulation | bench_p2_bram_rom.test_ram_walk (tag): pass; bench_p2_bram_rom.test_mem_addr (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_ram_walk (replan formal->simulation): pass | pass |  |
| **REQ-13** With AUTOINC=1 a RAM_DATA access at MEM_ADDR=1023 sets MEM_ADDR to 0. | - | simulation | bench_p2_bram_rom.test_ram_walk (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_ram_walk (replan formal->simulation): pass | pass |  |
| **REQ-14** MEM_CTRL bit 0 is AUTOINC at 0x01C, RW, reset 0. | - | simulation | bench_p2_bram_rom.test_mem_addr (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-15** Writing MARCH_CTRL bit 0 START=1 starts the test. | - | simulation | bench_p2_bram_rom.test_march_single (tag): fail | fail | - |
| **REQ-16** MARCH_CTRL bit 0 START reads back 0 after the write. | - | simulation | bench_p2_bram_rom.test_march_single (tag): fail; bench_p2_bram_rom.test_march_restart (tag): pass | fail | - |
| **REQ-17** START clears MARCH_ERRS to 0. | - | simulation | bench_p2_bram_rom.test_march_restart (tag): pass | pass | - |
| **REQ-18** MARCH_CTRL bit 1 INJECT_FAULT reads back the value written. | - | simulation | bench_p2_bram_rom.test_march_fault (tag): pass | pass | - |
| **REQ-19** MARCH_PASSES at 0x024 is RW and 16 bits wide. | - | simulation | bench_p2_bram_rom.test_march_restart (tag): pass | pass | - |
| **REQ-20** The test runs exactly max(1, MARCH_PASSES) passes. | - | simulation | bench_p2_bram_rom.test_march_fault (tag): pass; bench_p2_bram_rom.test_march_restart (tag): pass; bench_p2_bram_rom.test_march_multi (tag): pass | pass | - |
| **REQ-21** MARCH_STATUS bit 0 is 1 while the test runs. | - | simulation | bench_p2_bram_rom.test_march_single (tag): fail | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** MARCH_STATUS bit 1 is 1 after the last pass completes. | - | simulation | bench_p2_bram_rom.test_march_single (tag): fail; bench_p2_bram_rom.test_march_fault (tag): pass | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-23** MARCH_STATUS bits 31:16 count completed passes. | - | simulation | bench_p2_bram_rom.test_march_single (tag): fail; bench_p2_bram_rom.test_march_fault (tag): pass; bench_p2_bram_rom.test_march_multi (tag): pass | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** Each pass performs the March C- elements in the order up(w0) then up(r0,w1) then up(r1,w0) then down(r0,w1) then down(r1,w0) then down(r0). | - | simulation | bench_p2_bram_rom.test_march_single (tag): fail; bench_p2_bram_rom.test_march_fault (testplan proof): pass | fail | - |
|  |  | formal | bench_p2_bram_rom.test_march_fault (replan formal->simulation): pass | pass |  |
| **REQ-25** Each pass covers all 1024 RAM words. | - | simulation | bench_p2_bram_rom.test_march_single (tag): fail | fail | - |
| **REQ-26** MARCH_ERRS counts the reads that differ from the expected value since START. | - | simulation | bench_p2_bram_rom.test_march_single (tag): fail; bench_p2_bram_rom.test_march_fault (tag): pass; bench_p2_bram_rom.test_march_multi (tag): pass | fail | - |
| **REQ-27** MARCH_FIRST_ERR holds the address of the first wrong read since START. | - | simulation | bench_p2_bram_rom.test_march_fault (tag): pass | pass | - |
| **REQ-28** MARCH_FIRST_ERR reads 0xFFFFFFFF when there is no wrong read. | - | simulation | bench_p2_bram_rom.test_march_single (tag): fail; bench_p2_bram_rom.test_march_restart (tag): pass; bench_p2_bram_rom.test_march_multi (tag): pass | fail | - |
| **REQ-29** A 200-pass run with INJECT_FAULT=0 ends with MARCH_ERRS=0. | - | simulation | bench_p2_bram_rom.test_march_multi (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-30** A 3-pass run with INJECT_FAULT=1 ends with MARCH_ERRS=3. | - | simulation | bench_p2_bram_rom.test_march_fault (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** With INJECT_FAULT=1 MARCH_FIRST_ERR is 5 after the first pass. | - | simulation | bench_p2_bram_rom.test_march_fault (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-32** After a completed March run every RAM word reads 0x00000000, including after a run with INJECT_FAULT=1. | - | simulation | bench_p2_bram_rom.test_march_single (tag): fail; bench_p2_bram_rom.test_march_fault (tag): pass; bench_p2_bram_rom.test_march_multi (tag): pass | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** During BUSY a RAM_DATA write is ignored. | - | simulation | bench_p2_bram_rom.test_march_single (tag): fail | fail | - |
| **REQ-34** During BUSY a RAM_DATA read returns 0. | - | simulation | bench_p2_bram_rom.test_march_single (tag): fail | fail | - |
| **REQ-35** jtag_bus from data/jtag_bus.sv is instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-36** jtag_bus drives the h_we, h_re, h_addr, h_wdata and h_rdata register port. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-37** A write to a mapped register takes effect 1 clock after h_we. | p2_bram_rom_core | simulation | bench_p2_bram_rom.test_register_port (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | C_write (pending) |
|  |  | formal | bench_p2_bram_rom.test_register_port (replan formal->simulation): pass | pass |  |
| **REQ-38** h_rdata shows the addressed register within 2 clocks of h_re. | p2_bram_rom_core | simulation | bench_p2_bram_rom.test_register_port (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | C_read (pending) |
|  |  | formal | bench_p2_bram_rom.test_register_port (replan formal->simulation): pass | pass |  |
| **REQ-39** h_rdata holds its value until the next h_re. | p2_bram_rom_core | simulation | bench_p2_bram_rom.test_register_port (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | A_rdata_hold (fail) |
|  |  | formal | bench_p2_bram_rom.test_register_port (replan formal->simulation): pass | pass |  |
| **REQ-40** Unmapped addresses read 0. | p2_bram_rom_core | simulation | bench_p2_bram_rom.test_register_port (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | A_unmapped_zero (fail), C_unmapped_read (pending) |
|  |  | formal | bench_p2_bram_rom.test_register_port (replan formal->simulation): pass | pass |  |
| **REQ-41** Writes to unmapped addresses change no register. | - | simulation | bench_p2_bram_rom.test_register_port (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p2_bram_rom.test_register_port (replan formal->simulation): pass | pass |  |
| **REQ-42** All registers are 32 bits at 4-byte steps. | - | simulation | bench_p2_bram_rom.test_register_port (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-43** ID at 0x000 reads 0x20920001. | p2_bram_rom_core | simulation | bench_p2_bram_rom.test_reset_values (tag): pass; bench_p2_bram_rom.test_register_port (tag): pass | pass | A_id_value (fail), C_id_read (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-44** ID is RO. | - | simulation | bench_p2_bram_rom.test_register_port (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-45** BUILD at 0x004 reads the USR_ACCESSE2 DATA word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-46** BUILD is RO. | - | simulation | bench_p2_bram_rom.test_register_port (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-47** SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | bench_p2_bram_rom.test_register_port (tag): pass; bench_p2_bram_rom.test_random_traffic (tag): pass | pass | - |
| **REQ-48** SCRATCH resets to 0. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass | pass | - |
| **REQ-49** led[1:0] are the two user LED outputs, led[0] showing BUSY and led[1] showing DONE. | - | hardware | ila_captures (testplan proof): pending | pending | - |
|  |  | analysis | post_route:setup (testplan proof): fail | fail |  |
| **REQ-50** The clock input clk is on pin C3 at 25 MHz. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-51** Timing is met at the 40 ns clock period. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-52** sfp_tx_disable is constant 1. | - | simulation | bench_p2_bram_rom.test_reset_values (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): fail | fail |  |
| **REQ-53** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-54** START clears DONE to 0. | - | simulation | bench_p2_bram_rom.test_march_restart (tag): pass | pass | - |
| **REQ-55** START clears passes completed to 0. | - | simulation | bench_p2_bram_rom.test_march_restart (tag): pass | pass | - |
| **REQ-56** START sets MARCH_FIRST_ERR to 0xFFFFFFFF. | - | simulation | bench_p2_bram_rom.test_march_restart (tag): pass | pass | - |
| **REQ-57** MARCH_STATUS bit 0 BUSY is 1 from the clock edge at which the START write takes effect, so a RAM_DATA read issued 1 clock later returns 0. | - | simulation | none | missing | - |

Artefacts: 17 (17 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-15:simulation=fail, REQ-16:simulation=fail, REQ-21:simulation=fail, REQ-22:simulation=fail, REQ-23:simulation=fail, REQ-24:simulation=fail, REQ-25:simulation=fail, REQ-26:simulation=fail, REQ-28:simulation=fail, REQ-32:simulation=fail, REQ-33:simulation=fail, REQ-34:simulation=fail (+8 more) (REQ-15:simulation: bench_p2_bram_rom.test_march_single failed or missing on seed1 \| REQ-16:simulation: bench_p2_bram_rom.test_march_single failed or missing on seed1; bench_p2_bram_rom.test_march_restart passed on 1 seed(s) \| REQ-21:simulation: bench_p2_bram_rom.test_march_single failed or missing on seed1 \| REQ-22:simulation: bench_p2_bram_rom.test_march_single failed or missing on seed1; bench_p2_bram_rom.test_march_fault passed on 1 seed(s) \| REQ-23:simulation: bench_p2_bram_rom.test_march_single failed or missing on seed1; bench_p2_bram_rom.test_march_fault passed on 1 seed(s); bench_p2_bram_rom.test_march_multi passed on 1 seed(s) \| REQ-24:simulation: bench_p2_bram_rom.test_march_single failed or missing on seed1; bench_p2_bram_rom.test_march_fault passed on 1 seed(s)). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-19T11:46:21Z: text changed none; evidence changed none; stale none; added none; removed none.
