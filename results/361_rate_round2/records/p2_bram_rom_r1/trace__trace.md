# Traceability matrix: p2_bram_rom_r1

Generated 2026-12-24T08:02:39Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `9dff3c3a0a4c` (dirty tree); knowledge-bank pin `eaf6794`; 25 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** ROM holds 1024 words of 32 bits initialised from data/rom_init.hex by $readmemh at configuration. | - | simulation | p2_bram_rom_bench.test_02_rom_access (tag): pass | pass | - |
|  |  | hardware | jtag_tests:rom_walk (testplan proof): pending | pending |  |
| **REQ-02** ROM_DATA at each MEM_ADDR 0..1023 reads the word of data/rom_init.hex at that line. | - | simulation | p2_bram_rom_bench.test_02_rom_access (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | jtag_tests:rom_walk (testplan proof): pending | pending |  |
| **REQ-03** RAM holds 1024 words of 32 bits. | - | simulation | p2_bram_rom_bench.test_01_reset_state (tag): pass; p2_bram_rom_bench.test_03_ram_access (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-04** RAM_DATA at each MEM_ADDR i reads 0xC0DE0000 + i straight after configuration before any write. | - | simulation | p2_bram_rom_bench.test_01_reset_state (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | jtag_tests:ram_init (testplan proof): pending | pending |  |
| **REQ-05** MEM_ADDR is a 10-bit RW register that reads back the written value. | - | simulation | p2_bram_rom_bench.test_01_reset_state (tag): pass; p2_bram_rom_bench.test_03_ram_access (tag): pass; p2_bram_rom_bench.test_04_bus_registers (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** With AUTOINC 1 each ROM_DATA read adds 1 to MEM_ADDR. | - | simulation | p2_bram_rom_bench.test_02_rom_access (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** With AUTOINC 1 MEM_ADDR 1023 wraps to 0 after a ROM_DATA read. | - | simulation | p2_bram_rom_bench.test_02_rom_access (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** With AUTOINC 0 a ROM_DATA read leaves MEM_ADDR unchanged. | - | simulation | p2_bram_rom_bench.test_02_rom_access (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-09** A RAM_DATA write stores the written value at RAM[MEM_ADDR]. | - | simulation | p2_bram_rom_bench.test_03_ram_access (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | jtag_tests:ram_rw (testplan proof): pending | pending |  |
| **REQ-10** A RAM_DATA read returns RAM[MEM_ADDR]. | - | simulation | p2_bram_rom_bench.test_03_ram_access (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | jtag_tests:ram_rw (testplan proof): pending | pending |  |
| **REQ-11** With AUTOINC 1 each RAM_DATA access adds 1 to MEM_ADDR with wrap from 1023 to 0. | - | simulation | p2_bram_rom_bench.test_03_ram_access (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-12** MEM_CTRL bit 0 is the RW bit AUTOINC. | - | simulation | p2_bram_rom_bench.test_01_reset_state (tag): pass; p2_bram_rom_bench.test_03_ram_access (tag): pass; p2_bram_rom_bench.test_04_bus_registers (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-62** MEM_CTRL bit 0 AUTOINC resets to 0. | - | simulation | p2_bram_rom_bench.test_01_reset_state (tag): pass | pass | - |
| **REQ-13** Writing MARCH_CTRL bit 0 while BUSY is 0 starts March C- over all 1024 RAM words. | - | simulation | p2_bram_rom_bench.test_05_march_busy_rules (tag): pass; p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | jtag_tests:march_1pass (testplan proof): pending | pending |  |
| **REQ-14** MARCH_CTRL bit 0 START reads back 0. | - | simulation | p2_bram_rom_bench.test_05_march_busy_rules (tag): pass; p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass | pass | - |
| **REQ-15** START sets MARCH_ERRS to 0. | - | simulation | p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass | pass | - |
| **REQ-16** START sets MARCH_FIRST_ERR to 0xFFFFFFFF. | - | simulation | p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass | pass | - |
| **REQ-17** START sets the passes-completed count to 0. | - | simulation | p2_bram_rom_bench.test_05_march_busy_rules (tag): pass; p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass | pass | - |
| **REQ-18** START sets DONE to 0. | - | simulation | p2_bram_rom_bench.test_05_march_busy_rules (tag): pass; p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass | pass | - |
| **REQ-19** MARCH_CTRL bit 1 INJECT_FAULT is a RW bit. | - | simulation | p2_bram_rom_bench.test_04_bus_registers (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-61** MARCH_CTRL bit 1 INJECT_FAULT reads back the written value. | - | simulation | p2_bram_rom_bench.test_04_bus_registers (tag): pass; p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass | pass | - |
| **REQ-20** MARCH_PASSES is a 16-bit RW register that reads back the written value. | - | simulation | p2_bram_rom_bench.test_04_bus_registers (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-21** The test runs exactly MARCH_PASSES passes when MARCH_PASSES is 1 to 65535. | - | simulation | p2_bram_rom_bench.test_05_march_busy_rules (tag): pass; p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass; p2_bram_rom_bench.test_07_march_200_passes (tag): pass | pass | - |
|  |  | hardware | jtag_tests:march_passes (testplan proof): pending | pending |  |
| **REQ-22** MARCH_PASSES resets to 1. | - | simulation | p2_bram_rom_bench.test_01_reset_state (tag): pass | pass | - |
| **REQ-23** START with MARCH_PASSES 0 runs exactly 1 pass. | - | simulation | p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass | pass | - |
| **REQ-24** MARCH_PASSES keeps the value 0 after a START that ran 1 pass. | - | simulation | p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass | pass | - |
| **REQ-25** START written while BUSY is 1 is ignored. | - | simulation | p2_bram_rom_bench.test_05_march_busy_rules (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_bench.test_05_march_busy_rules (replan formal->simulation): pass | pass |  |
| **REQ-26** One pass runs the full March C- sequence with the all-zero background, then the full March C- sequence with the all-one background. | - | simulation | p2_bram_rom_bench.test_05_march_busy_rules (tag): pass | pass | - |
| **REQ-27** MARCH_STATUS bit 0 BUSY is 1 while the test runs. | - | simulation | p2_bram_rom_bench.test_05_march_busy_rules (tag): pass; p2_bram_rom_bench.test_07_march_200_passes (tag): pass | pass | - |
|  |  | hardware | jtag_tests:march_1pass (testplan proof): pending | pending |  |
| **REQ-28** MARCH_STATUS bit 1 DONE is 1 when all passes have completed. | - | simulation | p2_bram_rom_bench.test_05_march_busy_rules (tag): pass; p2_bram_rom_bench.test_07_march_200_passes (tag): pass | pass | - |
|  |  | hardware | jtag_tests:march_1pass (testplan proof): pending | pending |  |
| **REQ-29** MARCH_STATUS bits 31:16 equal the number of passes completed. | - | simulation | p2_bram_rom_bench.test_05_march_busy_rules (tag): pass; p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass; p2_bram_rom_bench.test_07_march_200_passes (tag): pass | pass | - |
| **REQ-30** A 200-pass run with INJECT_FAULT 0 ends with MARCH_ERRS equal to 0. | - | simulation | p2_bram_rom_bench.test_07_march_200_passes (tag): pass | pass | - |
|  |  | hardware | jtag_tests:march_200 (testplan proof): pending | pending |  |
| **REQ-31** A 3-pass run with INJECT_FAULT 1 ends with MARCH_ERRS equal to 3. | - | simulation | p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass | pass | - |
|  |  | hardware | jtag_tests:march_inject_3 (testplan proof): pending | pending |  |
| **REQ-32** MARCH_ERRS counts each read that returns a value other than the expected one since START. | - | simulation | p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_bench.test_06_march_inject_and_clear (replan formal->simulation): pass | pass |  |
| **REQ-33** MARCH_FIRST_ERR holds the address of the first wrong word. | - | simulation | p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass | pass | - |
|  |  | hardware | jtag_tests:march_inject_3 (testplan proof): pending | pending |  |
| **REQ-34** MARCH_FIRST_ERR reads 0xFFFFFFFF when no wrong word was read. | - | simulation | p2_bram_rom_bench.test_01_reset_state (tag): pass; p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass; p2_bram_rom_bench.test_07_march_200_passes (tag): pass | pass | - |
|  |  | hardware | jtag_tests:march_1pass (testplan proof): pending | pending |  |
| **REQ-35** With INJECT_FAULT 1 the fault is injected only in the checker compare at address 5. | - | simulation | p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_bench.test_06_march_inject_and_clear (replan formal->simulation): pass | pass |  |
| **REQ-36** With INJECT_FAULT 1 the stored RAM data is never altered by the fault. | - | simulation | p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_bench.test_06_march_inject_and_clear (replan formal->simulation): pass | pass |  |
| **REQ-37** With INJECT_FAULT 1 each pass adds exactly 1 to MARCH_ERRS. | - | simulation | p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-38** With INJECT_FAULT 1 MARCH_FIRST_ERR reads 5 after the first pass. | - | simulation | p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass | pass | - |
|  |  | hardware | jtag_tests:march_inject_3 (testplan proof): pending | pending |  |
| **REQ-39** After a completed March run all 1024 RAM words read 0. | - | simulation | p2_bram_rom_bench.test_05_march_busy_rules (tag): pass; p2_bram_rom_bench.test_06_march_inject_and_clear (tag): pass; p2_bram_rom_bench.test_07_march_200_passes (tag): pass | pass | - |
|  |  | hardware | jtag_tests:march_1pass (testplan proof): pending | pending |  |
| **REQ-40** A RAM_DATA write while BUSY is 1 is ignored. | - | simulation | p2_bram_rom_bench.test_05_march_busy_rules (tag): pass | pass | - |
| **REQ-41** A RAM_DATA read while BUSY is 1 returns 0. | - | simulation | p2_bram_rom_bench.test_05_march_busy_rules (tag): pass | pass | - |
| **REQ-42** A MEM_ADDR write while BUSY is 1 updates MEM_ADDR. | - | simulation | p2_bram_rom_bench.test_05_march_busy_rules (tag): pass | pass | - |
| **REQ-43** data/jtag_bus.sv is instantiated unchanged as jtag_bus. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-44** The register port h_* runs in the clk domain of the 25 MHz clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-45** A write at h_we takes effect 1 clock later. | - | simulation | p2_bram_rom_bench.test_04_bus_registers (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_bench.test_04_bus_registers (replan formal->simulation): pass | pass |  |
| **REQ-46** After h_re, h_rdata shows the addressed register within 2 clocks. | - | simulation | p2_bram_rom_bench.test_04_bus_registers (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_bench.test_04_bus_registers (replan formal->simulation): pass | pass |  |
| **REQ-47** After h_re, h_rdata holds its value until the next h_re. | - | simulation | p2_bram_rom_bench.test_04_bus_registers (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_bench.test_04_bus_registers (replan formal->simulation): pass | pass |  |
| **REQ-48** All registers are 32 bits wide on 4-byte steps from the offsets in the register map. | - | simulation | p2_bram_rom_bench.test_04_bus_registers (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-49** Unmapped addresses read 0, namely offset 0x00C and every offset from 0x03C up. | - | simulation | p2_bram_rom_bench.test_04_bus_registers (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_bench.test_04_bus_registers (replan formal->simulation): pass | pass |  |
| **REQ-50** A write to an unmapped address changes no register. | - | simulation | p2_bram_rom_bench.test_04_bus_registers (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p2_bram_rom_bench.test_04_bus_registers (replan formal->simulation): pass | pass |  |
| **REQ-51** ID at 0x000 reads 0x20920001. | - | simulation | p2_bram_rom_bench.test_01_reset_state (tag): pass | pass | - |
|  |  | hardware | jtag_tests:id_build (testplan proof): pending | pending |  |
| **REQ-52** BUILD at 0x004 reads the USR_ACCESS word from the USR_ACCESSE2 primitive. | - | hardware | jtag_tests:id_build (testplan proof): pending | pending | - |
| **REQ-53** SCRATCH at 0x008 reads back the last value written. | - | simulation | p2_bram_rom_bench.test_04_bus_registers (tag): pass; p2_bram_rom_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | jtag_tests:scratch (testplan proof): pending | pending |  |
| **REQ-54** SCRATCH resets to 0. | - | simulation | p2_bram_rom_bench.test_01_reset_state (tag): pass | pass | - |
| **REQ-55** The design drives led[1:0] as the two user LEDs. | - | hardware | jtag_tests:march_1pass (testplan proof): pending | pending | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-56** The clock input is the 25 MHz clock on pin C3. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-57** sfp_tx_disable is driven to 1 at all times. | - | simulation | p2_bram_rom_bench.test_01_reset_state (tag): pass; p2_bram_rom_bench.test_04_bus_registers (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-58** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-59** The top module is p2_bram_rom_top in rtl/p2_bram_rom_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-60** The register-port core is p2_bram_rom_core in rtl/p2_bram_rom_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 8 (8 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T07:58:51Z: text changed none; evidence changed none; stale none; added none; removed none.
