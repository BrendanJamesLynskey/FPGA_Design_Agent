# Traceability matrix: p3_crc_engine_r1

Generated 2026-12-19T15:41:15Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `7dd9ade3d0ae` (dirty tree); knowledge-bank pin `eaf6794`; 24 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** CRC after INIT and any sequence of PUSH4 and PUSH_N equals zlib.crc32 of the bytes sent in order (poly 0x04C11DB7 reflected, init 0xFFFFFFFF, final XOR 0xFFFFFFFF). | - | simulation | crc_bench.test_crc_known_vectors (tag): pass; crc_bench.test_random_messages (tag): pass; crc_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | formal | crc_bench.test_random_messages (replan formal->simulation): pass | pass |  |
| **REQ-02** CRC register reads 0x00000000 after INIT with no bytes pushed. | - | simulation | crc_bench.test_smoke_reset_values (tag): pass; crc_bench.test_crc_known_vectors (tag): pass; crc_bench.test_init_behaviour (tag): pass; crc_bench.test_random_messages (tag): pass | pass | - |
| **REQ-03** CRC register read returns the finalized CRC at any time without altering the running state. | - | simulation | crc_bench.test_bus_timing_and_hold (tag): pass | pass | - |
| **REQ-04** BYTE_COUNT equals the number of bytes pushed since INIT (4 per PUSH4, TAIL_LEN per PUSH_N). | - | simulation | crc_bench.test_crc_known_vectors (tag): pass; crc_bench.test_throughput_and_busy (tag): pass; crc_bench.test_random_messages (tag): pass; crc_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | formal | crc_bench.test_random_messages (replan formal->simulation): pass | pass |  |
| **REQ-05** After INIT followed by N PUSH4 writes of a full-word message, BUSY_CYCLES equals N. | - | simulation | crc_bench.test_throughput_and_busy (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-06** The datapath accepts one PUSH4 word on each clock with no stall (4 bytes per clock). | - | simulation | crc_bench.test_throughput_and_busy (tag): pass | pass | - |
|  |  | formal | crc_bench.test_throughput_and_busy (replan formal->simulation): pass | pass |  |
| **REQ-07** The core clock clk runs at 156.25 MHz, above the 100 MHz minimum. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-40** The core clock clk is the register bus clock. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-25** Implementation meets timing at the 156.25 MHz clock with worst setup slack >= 0 ns. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-08** Register map: offsets 0x010 CTRL, 0x014 PUSH4, 0x018 PUSH_N, 0x01C TAIL_LEN, 0x020 CRC, 0x024 BYTE_COUNT, 0x028 BUSY_CYCLES with the stated access types, each 32 bits on 4-byte steps. | - | simulation | crc_bench.test_register_map_and_unmapped (tag): pass; crc_bench.test_random_register_ops (tag): pass | pass | - |
| **REQ-09** Writing CTRL bit 0 = 1 sets CRC to its start value. | - | simulation | crc_bench.test_init_behaviour (tag): pass; crc_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | formal | crc_bench.test_init_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-26** Writing CTRL bit 0 = 1 clears BYTE_COUNT to 0. | - | simulation | crc_bench.test_init_behaviour (tag): pass; crc_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | formal | crc_bench.test_init_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-27** Writing CTRL bit 0 = 1 clears BUSY_CYCLES to 0. | - | simulation | crc_bench.test_init_behaviour (tag): pass; crc_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | formal | crc_bench.test_init_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-28** CTRL bit 0 reads 0 on the clock after an INIT write. | - | simulation | crc_bench.test_init_behaviour (tag): pass | pass | - |
| **REQ-10** PUSH4 write feeds the four bytes of h_wdata, bits 7:0 first. | - | simulation | crc_bench.test_crc_known_vectors (tag): pass | pass | - |
| **REQ-11** PUSH_N write feeds the low TAIL_LEN bytes of h_wdata, bits 7:0 first. | - | simulation | crc_bench.test_crc_known_vectors (tag): pass; crc_bench.test_random_messages (tag): pass; crc_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | formal | crc_bench.test_random_register_ops (replan formal->simulation): pass | pass |  |
| **REQ-29** PUSH_N with TAIL_LEN = 0 pushes nothing. | - | simulation | crc_bench.test_crc_known_vectors (tag): pass; crc_bench.test_random_messages (tag): pass; crc_bench.test_random_register_ops (tag): pass; crc_bench.test_throughput_and_busy (testplan proof): pass | pass | - |
|  |  | formal | crc_bench.test_random_register_ops (replan formal->simulation): pass | pass |  |
| **REQ-12** TAIL_LEN is RW at 0x01C. | - | simulation | crc_bench.test_scratch_and_tail_len (tag): pass | pass | - |
| **REQ-30** TAIL_LEN holds the values 0 to 3. | - | simulation | crc_bench.test_scratch_and_tail_len (tag): pass | pass | - |
| **REQ-31** A write to TAIL_LEN stores only bits 1:0 of h_wdata, so values above 3 cannot be stored. | - | simulation | crc_bench.test_scratch_and_tail_len (tag): pass; crc_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | formal | crc_bench.test_random_register_ops (replan formal->simulation): pass | pass |  |
| **REQ-32** BUSY_CYCLES adds 1 for each PUSH_N with TAIL_LEN greater than 0. | - | simulation | crc_bench.test_throughput_and_busy (tag): pass; crc_bench.test_random_messages (tag): pass; crc_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | formal | crc_bench.test_random_register_ops (replan formal->simulation): pass | pass |  |
| **REQ-33** BUSY_CYCLES adds 0 for a PUSH_N with TAIL_LEN equal to 0. | - | simulation | crc_bench.test_throughput_and_busy (tag): pass; crc_bench.test_random_messages (tag): pass; crc_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | formal | crc_bench.test_random_register_ops (replan formal->simulation): pass | pass |  |
| **REQ-13** The script flow of 1,000 random messages (lengths 0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65, a few hundred, then random) matches zlib.crc32 and BYTE_COUNT every time. | - | simulation | crc_bench.test_crc_known_vectors (tag): pass; crc_bench.test_random_messages (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** jtag_bus from data/jtag_bus.sv is instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-34** The jtag_bus signals h_we, h_re, h_addr, h_wdata, h_rdata drive the register block on clk. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** A write takes effect 1 clock after h_we. | - | simulation | crc_bench.test_bus_timing_and_hold (tag): pass; crc_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | formal | crc_bench.test_bus_timing_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-16** After h_re, h_rdata shows the addressed register within 2 clocks. | - | simulation | crc_bench.test_bus_timing_and_hold (tag): pass; crc_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | formal | crc_bench.test_bus_timing_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-35** h_rdata holds its value until the next h_re. | - | simulation | crc_bench.test_bus_timing_and_hold (tag): pass; crc_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | formal | crc_bench.test_bus_timing_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-17** Unmapped addresses read 0. | - | simulation | crc_bench.test_register_map_and_unmapped (tag): pass; crc_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | formal | crc_bench.test_register_map_and_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-36** Writes to unmapped addresses change no register. | - | simulation | crc_bench.test_register_map_and_unmapped (tag): pass; crc_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | formal | crc_bench.test_register_map_and_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-18** ID at 0x000 reads 0x20930001. | - | simulation | crc_bench.test_smoke_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** BUILD at 0x004 reads the USR_ACCESSE2 word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-20** SCRATCH at 0x008 reads back the last written 32-bit value. | - | simulation | crc_bench.test_smoke_reset_values (tag): pass; crc_bench.test_scratch_and_tail_len (tag): pass; crc_bench.test_random_register_ops (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-37** SCRATCH resets to 0. | - | simulation | crc_bench.test_smoke_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-21** led[1:0] drive the two user LEDs of the board. | - | hardware | uart_tests (testplan proof): pending | pending | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-22** The 25 MHz input clock is constrained on pin C3. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-23** sfp_tx_disable is 1 at all times. | - | simulation | crc_bench.test_smoke_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-38** The top module is p3_crc_engine_top in rtl/p3_crc_engine_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-39** The register-port core is p3_crc_engine_core in rtl/p3_crc_engine_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 9 (9 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-07:analysis=fail, REQ-40:analysis=fail, REQ-25:analysis=fail, REQ-22:analysis=fail (REQ-07:analysis: post_route:setup gate post_route:setup = None \| REQ-40:analysis: post_route:setup gate post_route:setup = None \| REQ-25:analysis: post_route:setup gate post_route:setup = None \| REQ-22:analysis: post_route:setup gate post_route:setup = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-19T15:41:14Z: text changed none; evidence changed none; stale none; added none; removed none.
