# Traceability matrix: p3_crc_engine_r2

Generated 2026-12-21T07:06:54Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `0372d40054f2` (dirty tree); knowledge-bank pin `eaf6794`; 24 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** CRC register equals zlib.crc32 of the bytes pushed since INIT (poly 0x04C11DB7, reflected, init 0xFFFFFFFF, final XOR 0xFFFFFFFF) for 1000 random messages. | - | simulation | crc_bench.test_known_lengths (tag): pass; crc_bench.test_random_messages (tag): pass; crc_bench.test_push4_byte_order (tag): pass; crc_bench.test_random_bus_traffic (tag): pass | pass | - |
| **REQ-02** BYTE_COUNT equals the number of bytes pushed since INIT for every message. | - | simulation | crc_bench.test_known_lengths (tag): pass; crc_bench.test_random_messages (tag): pass; crc_bench.test_push_n_bytes (tag): pass; crc_bench.test_back_to_back_16_push4 (tag): pass; crc_bench.test_random_bus_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_random_messages (replan formal->simulation): pass | pass |  |
| **REQ-03** Message lengths 0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65 bytes, a few hundred bytes give the zlib.crc32 value. | - | simulation | crc_bench.test_known_lengths (tag): pass | pass | - |
| **REQ-04** CRC reads 0x00000000 after INIT with no bytes pushed. | - | simulation | crc_bench.test_reset_smoke (tag): pass; crc_bench.test_init_behaviour (tag): pass; crc_bench.test_random_bus_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_init_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-05** PUSH4 consumes h_wdata[7:0] first, h_wdata[31:24] last. | - | simulation | crc_bench.test_known_lengths (tag): pass; crc_bench.test_push4_byte_order (tag): pass | pass | - |
| **REQ-06** PUSH_N consumes the low TAIL_LEN bytes of h_wdata, bits 7:0 first. | p3_crc_engine_core | simulation | crc_bench.test_known_lengths (tag): pass; crc_bench.test_push_n_bytes (tag): pass | pass | C_push_n_write (pending) |
| **REQ-07** PUSH_N with TAIL_LEN 0 leaves the CRC register value unchanged. | - | simulation | crc_bench.test_push_n_zero (tag): pass; crc_bench.test_random_bus_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_push_n_zero (replan formal->simulation): pass | pass |  |
| **REQ-26** PUSH_N with TAIL_LEN 0 leaves BYTE_COUNT unchanged. | - | simulation | crc_bench.test_push_n_zero (tag): pass | pass | - |
|  |  | formal | crc_bench.test_push_n_zero (replan formal->simulation): pass | pass |  |
| **REQ-27** PUSH_N with TAIL_LEN 0 leaves BUSY_CYCLES unchanged. | - | simulation | crc_bench.test_push_n_zero (tag): pass | pass | - |
|  |  | formal | crc_bench.test_push_n_zero (replan formal->simulation): pass | pass |  |
| **REQ-28** PUSH_N with TAIL_LEN 1..3 increases BUSY_CYCLES by 1. | - | simulation | crc_bench.test_push_n_bytes (tag): pass | pass | - |
|  |  | formal | crc_bench.test_push_n_bytes (replan formal->simulation): pass | pass |  |
| **REQ-08** TAIL_LEN is RW with a reset value of 0. | - | simulation | crc_bench.test_reset_smoke (tag): pass; crc_bench.test_tail_len_register (tag): pass | pass | - |
| **REQ-29** TAIL_LEN reads back the written value for writes of 0 to 3. | - | simulation | crc_bench.test_tail_len_register (tag): pass | pass | - |
| **REQ-30** A write to TAIL_LEN stores only h_wdata[1:0], upper bits are ignored. | - | simulation | crc_bench.test_register_map_access (tag): pass; crc_bench.test_tail_len_register (tag): pass | pass | - |
|  |  | formal | crc_bench.test_tail_len_register (replan formal->simulation): pass | pass |  |
| **REQ-31** TAIL_LEN bits 31:2 read 0. | - | simulation | crc_bench.test_register_map_access (tag): pass; crc_bench.test_tail_len_register (tag): pass | pass | - |
|  |  | formal | crc_bench.test_tail_len_register (replan formal->simulation): pass | pass |  |
| **REQ-09** Writing CTRL bit 0 = 1 sets the CRC state to 0xFFFFFFFF. | p3_crc_engine_core | simulation | crc_bench.test_init_behaviour (tag): pass; crc_bench.test_random_bus_traffic (tag): pass | pass | C_init_write (pending) |
|  |  | formal | crc_bench.test_init_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-32** Writing CTRL bit 0 = 1 sets BYTE_COUNT to 0. | - | simulation | crc_bench.test_init_behaviour (tag): pass | pass | - |
|  |  | formal | crc_bench.test_init_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-33** Writing CTRL bit 0 = 1 sets BUSY_CYCLES to 0. | - | simulation | crc_bench.test_init_behaviour (tag): pass | pass | - |
|  |  | formal | crc_bench.test_init_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-10** CTRL bit 0 reads 0 one clock after the INIT write. | - | simulation | crc_bench.test_init_behaviour (tag): pass | pass | - |
|  |  | formal | crc_bench.test_init_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-11** BUSY_CYCLES equals N after N PUSH4 pushes of a full-word message since INIT. | - | simulation | crc_bench.test_known_lengths (tag): pass; crc_bench.test_random_messages (tag): pass; crc_bench.test_back_to_back_16_push4 (tag): pass | pass | - |
| **REQ-12** The datapath accepts a PUSH4 on each of 16 consecutive clocks with correct CRC. | p3_crc_engine_core | simulation | crc_bench.test_back_to_back_16_push4 (tag): pass | pass | C_push4_b2b (pending) |
| **REQ-13** The clk frequency is 156.25 MHz. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-34** The timing report has non-negative setup slack on clk at 156.25 MHz. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-14** Registers sit at offsets 0x010 CTRL, 0x014 PUSH4, 0x018 PUSH_N, 0x01C TAIL_LEN, 0x020 CRC, 0x024 BYTE_COUNT, 0x028 BUSY_CYCLES, each 32 bits. | - | simulation | crc_bench.test_identity_and_scratch (tag): pass; crc_bench.test_register_map_access (tag): pass; crc_bench.test_address_decode_word_aligned (tag): pass | pass | - |
| **REQ-15** data/jtag_bus.sv is used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-35** The register port h_we, h_re, h_addr, h_wdata, h_rdata is driven by data/jtag_bus.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-16** A write takes effect on the clock after h_we. | p3_crc_engine_core | simulation | crc_bench.test_write_and_read_latency (tag): pass; crc_bench.test_random_bus_traffic (tag): pass | pass | C_write_seen (pending) |
|  |  | formal | crc_bench.test_write_and_read_latency (replan formal->simulation): pass | pass |  |
| **REQ-17** h_rdata shows the addressed register within 2 clocks after h_re. | p3_crc_engine_core | simulation | crc_bench.test_write_and_read_latency (tag): pass; crc_bench.test_rdata_hold (tag): pass | pass | C_read_seen (pending) |
|  |  | formal | crc_bench.test_write_and_read_latency (replan formal->simulation): pass | pass |  |
| **REQ-36** h_rdata holds its value until the next h_re. | p3_crc_engine_core | simulation | crc_bench.test_rdata_hold (tag): pass | pass | A_rdata_hold (pass) |
|  |  | formal | crc_bench.test_rdata_hold (replan formal->simulation): pass | pass |  |
| **REQ-18** Unmapped addresses read 0. | - | simulation | crc_bench.test_register_map_access (tag): pass; crc_bench.test_unmapped_addresses (tag): pass; crc_bench.test_address_decode_word_aligned (tag): pass; crc_bench.test_random_bus_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_unmapped_addresses (replan formal->simulation): pass | pass |  |
| **REQ-37** Writes to unmapped addresses change no register. | p3_crc_engine_core | simulation | crc_bench.test_register_map_access (tag): pass; crc_bench.test_unmapped_addresses (tag): pass; crc_bench.test_random_bus_traffic (tag): pass | pass | C_unmapped_write (pending) |
|  |  | formal | crc_bench.test_unmapped_addresses (replan formal->simulation): pass | pass |  |
| **REQ-19** ID reads 0x20930001. | - | simulation | crc_bench.test_reset_smoke (tag): pass; crc_bench.test_identity_and_scratch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-20** BUILD reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-38** BUILD matches the build record. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-21** SCRATCH reads back the written 32-bit value. | - | simulation | crc_bench.test_identity_and_scratch (tag): pass; crc_bench.test_random_bus_traffic (tag): pass | pass | - |
| **REQ-39** SCRATCH resets to 0. | - | simulation | crc_bench.test_reset_smoke (tag): pass | pass | - |
| **REQ-22** The two user LEDs are led[1:0] on the board pins. | - | analysis | post_route:drc (testplan proof): fail | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-23** The 25 MHz clock input is on pin C3. | - | analysis | post_route:drc (testplan proof): fail | fail | - |
| **REQ-24** sfp_tx_disable is 1 at all times. | - | simulation | crc_bench.test_reset_smoke (tag): pass; crc_bench.test_leds_and_sfp (tag): pass | pass | - |
|  |  | analysis | post_route:drc (testplan proof): fail | fail |  |
| **REQ-25** No GT transceiver channel is used. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-40** The top module is p3_crc_engine_top in rtl/p3_crc_engine_top.sv, the register-port core is p3_crc_engine_core in rtl/p3_crc_engine_core.sv, both in SystemVerilog. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 26 (26 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-22:analysis=fail, REQ-23:analysis=fail, REQ-24:analysis=fail (REQ-22:analysis: post_route:drc gate post_route:drc = None \| REQ-23:analysis: post_route:drc gate post_route:drc = None \| REQ-24:analysis: post_route:drc gate post_route:drc = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T07:06:53Z: text changed none; evidence changed none; stale none; added none; removed none.
