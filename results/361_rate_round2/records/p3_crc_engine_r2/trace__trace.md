# Traceability matrix: p3_crc_engine_r2

Generated 2026-12-24T16:09:35Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `cb8275e74b51` (dirty tree); knowledge-bank pin `eaf6794`; 26 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** CRC register equals zlib.crc32 of all bytes pushed since INIT for 1000 random messages, with lengths 0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65, a few hundred bytes, then random. | p3_crc_engine_core | simulation | p3_crc_engine_bench.test_push4_byte_order (tag): pass; p3_crc_engine_bench.test_random_messages (tag): pass; p3_crc_engine_bench.test_random_bus_traffic (tag): pass | pass | C_read_crc (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** BYTE_COUNT equals the number of bytes pushed since INIT for every message of the 1000-message check. | - | simulation | p3_crc_engine_bench.test_push_n_tail (tag): pass; p3_crc_engine_bench.test_random_messages (tag): pass; p3_crc_engine_bench.test_back_to_back_push4_counters (tag): pass; p3_crc_engine_bench.test_random_bus_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** CRC reads 0x00000000 after INIT with no bytes pushed. | - | simulation | p3_crc_engine_bench.test_reset_values (tag): pass; p3_crc_engine_bench.test_init_clears_state (tag): pass | pass | - |
|  |  | formal | p3_crc_engine_bench.test_init_clears_state (replan formal->simulation): pass | pass |  |
| **REQ-04** A message of N full words (PUSH4 only) gives BUSY_CYCLES equal to N. | - | simulation | p3_crc_engine_bench.test_random_messages (tag): pass; p3_crc_engine_bench.test_back_to_back_push4_counters (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** The datapath accepts one PUSH4 word in every clk cycle at 4 bytes per clk cycle. | p3_crc_engine_core | simulation | p3_crc_engine_bench.test_back_to_back_push4_counters (tag): pass | pass | C_push4_b2b (pending) |
| **REQ-06** The clk frequency is at least 100 MHz. | - | analysis | post_route:setup (testplan proof): pending | pending | - |
| **REQ-07** The post-route timing gate shows non-negative setup slack at the clk frequency. | - | analysis | post_route:setup (testplan proof): pending | pending | - |
| **REQ-08** CTRL bit 0 reads 0 on the clock after the INIT write. | - | simulation | p3_crc_engine_bench.test_scratch_tail_ctrl (tag): pass; p3_crc_engine_bench.test_init_clears_state (tag): pass | pass | - |
| **REQ-09** A PUSH4 write at offset 0x014 pushes the four bytes of the written word, bits 7:0 first. | p3_crc_engine_core | simulation | p3_crc_engine_bench.test_push4_byte_order (tag): pass | pass | C_push4_write (pending) |
| **REQ-10** A PUSH_N write at offset 0x018 pushes the low N bytes of the written word, bits 7:0 first, with N read from TAIL_LEN. | p3_crc_engine_core | simulation | p3_crc_engine_bench.test_push_n_tail (tag): pass | pass | C_pushn_write (pending) |
| **REQ-11** PUSH_N with TAIL_LEN equal to 0 changes neither CRC nor BYTE_COUNT nor BUSY_CYCLES. | - | simulation | p3_crc_engine_bench.test_push_n_tail (tag): pass; p3_crc_engine_bench.test_random_bus_traffic (tag): pass | pass | - |
|  |  | formal | p3_crc_engine_bench.test_push_n_tail (replan formal->simulation): pass | pass |  |
| **REQ-12** TAIL_LEN at offset 0x01C reads back the written value for values 0 to 3. | p3_crc_engine_core | simulation | p3_crc_engine_bench.test_scratch_tail_ctrl (tag): pass | pass | C_tail_write (pending) |
| **REQ-13** The registers CTRL, PUSH4, PUSH_N, TAIL_LEN, CRC, BYTE_COUNT, BUSY_CYCLES sit at offsets 0x010, 0x014, 0x018, 0x01C, 0x020, 0x024, 0x028. | - | simulation | p3_crc_engine_bench.test_reset_values (tag): pass; p3_crc_engine_bench.test_random_messages (tag): pass; p3_crc_engine_bench.test_unmapped_and_wo (tag): pass; p3_crc_engine_bench.test_random_bus_traffic (tag): pass | pass | - |
| **REQ-14** data/jtag_bus.sv is part of the design unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-15** The design provides h_rdata as an input to jtag_bus. | - | simulation | p3_crc_engine_bench.test_reset_values (tag): pass; p3_crc_engine_bench.test_random_messages (tag): pass; p3_crc_engine_bench.test_read_latency_and_hold (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** The design takes h_we, h_re, h_addr[11:0], h_wdata[31:0] from jtag_bus in the clk domain. | - | simulation | p3_crc_engine_bench.test_reset_values (tag): pass; p3_crc_engine_bench.test_random_messages (tag): pass; p3_crc_engine_bench.test_random_bus_traffic (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** After h_re, h_rdata shows the addressed register within 2 clk cycles. | - | simulation | p3_crc_engine_bench.test_read_latency_and_hold (tag): pass; p3_crc_engine_bench.test_random_bus_traffic (tag): pass | pass | - |
|  |  | formal | p3_crc_engine_bench.test_read_latency_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-18** After h_re, h_rdata holds its value until the next h_re. | p3_crc_engine_core | simulation | p3_crc_engine_bench.test_read_latency_and_hold (tag): pass; p3_crc_engine_bench.test_random_bus_traffic (tag): pass | pass | A_rdata_hold (pass) |
|  |  | formal | p3_crc_engine_bench.test_read_latency_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-19** A read of an unmapped address returns 0. | p3_crc_engine_core | simulation | p3_crc_engine_bench.test_reset_values (tag): pass; p3_crc_engine_bench.test_unmapped_and_wo (tag): pass; p3_crc_engine_bench.test_random_bus_traffic (tag): pass | pass | C_read_unmapped (pending) |
|  |  | formal | p3_crc_engine_bench.test_unmapped_and_wo (replan formal->simulation): pass | pass |  |
| **REQ-20** A write to an unmapped address changes no register. | p3_crc_engine_core | simulation | p3_crc_engine_bench.test_unmapped_and_wo (tag): pass; p3_crc_engine_bench.test_random_bus_traffic (tag): pass | pass | C_write_unmapped (pending) |
|  |  | formal | p3_crc_engine_bench.test_unmapped_and_wo (replan formal->simulation): pass | pass |  |
| **REQ-21** A write takes effect 1 clk cycle after h_we. | - | simulation | p3_crc_engine_bench.test_scratch_tail_ctrl (tag): pass; p3_crc_engine_bench.test_random_bus_traffic (tag): pass | pass | - |
|  |  | formal | p3_crc_engine_bench.test_scratch_tail_ctrl (replan formal->simulation): pass | pass |  |
| **REQ-22** ID at offset 0x000 reads 0x20930001. | - | simulation | p3_crc_engine_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-23** BUILD at offset 0x004 reads the USR_ACCESS word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-24** SCRATCH at offset 0x008 reads back the written 32-bit value. | p3_crc_engine_core | simulation | p3_crc_engine_bench.test_scratch_tail_ctrl (tag): pass | pass | C_scratch_write (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** SCRATCH reads 0 after reset. | - | simulation | p3_crc_engine_bench.test_reset_values (tag): pass; p3_crc_engine_bench.test_scratch_tail_ctrl (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** The two user LEDs are the output port led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-27** The clock input is on pin C3 at 25 MHz. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-28** The design uses no GT transceiver channel. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-29** The design never drives sfp_tx_disable low. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-30** The top-level module is p3_crc_engine_top in rtl/p3_crc_engine_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-31** The register-port core is module p3_crc_engine_core in rtl/p3_crc_engine_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-32** The clk frequency is 156.25 MHz. | - | analysis | post_route:setup (testplan proof): pending | pending | - |
| **REQ-33** Each PUSH_N with N from 1 to 3 adds 1 to BUSY_CYCLES. | - | simulation | p3_crc_engine_bench.test_push_n_tail (tag): pass; p3_crc_engine_bench.test_random_messages (tag): pass; p3_crc_engine_bench.test_random_bus_traffic (tag): pass | pass | - |
| **REQ-34** A write to TAIL_LEN stores only bits 1:0, so a written value reads back reduced modulo 4. | - | simulation | p3_crc_engine_bench.test_scratch_tail_ctrl (tag): pass; p3_crc_engine_bench.test_random_bus_traffic (tag): pass | pass | - |
|  |  | formal | p3_crc_engine_bench.test_scratch_tail_ctrl (replan formal->simulation): pass | pass |  |
| **REQ-35** BYTE_COUNT is 32 bits wide. | - | simulation | p3_crc_engine_bench.test_back_to_back_push4_counters (tag): pass | pass | - |
|  |  | formal | p3_crc_engine_bench.test_back_to_back_push4_counters (replan formal->simulation): pass | pass |  |
| **REQ-36** BYTE_COUNT wraps from 0xFFFFFFFF to 0 at 2^32 with no other limit. | - | simulation | p3_crc_engine_bench.test_back_to_back_push4_counters (tag): pass | pass | - |
|  |  | formal | p3_crc_engine_bench.test_back_to_back_push4_counters (replan formal->simulation): pass | pass |  |
| **REQ-37** Writing 1 to CTRL bit 0 sets the CRC state to 0xFFFFFFFF. | p3_crc_engine_core | simulation | p3_crc_engine_bench.test_init_clears_state (tag): pass | pass | C_init_write (pending) |
|  |  | formal | p3_crc_engine_bench.test_init_clears_state (replan formal->simulation): pass | pass |  |
| **REQ-38** Writing 1 to CTRL bit 0 sets BYTE_COUNT to 0. | - | simulation | p3_crc_engine_bench.test_init_clears_state (tag): pass | pass | - |
|  |  | formal | p3_crc_engine_bench.test_init_clears_state (replan formal->simulation): pass | pass |  |
| **REQ-39** Writing 1 to CTRL bit 0 sets BUSY_CYCLES to 0. | - | simulation | p3_crc_engine_bench.test_init_clears_state (tag): pass | pass | - |
|  |  | formal | p3_crc_engine_bench.test_init_clears_state (replan formal->simulation): pass | pass |  |
| **REQ-40** BUSY_CYCLES is 32 bits wide. | - | simulation | p3_crc_engine_bench.test_back_to_back_push4_counters (tag): pass | pass | - |
|  |  | formal | p3_crc_engine_bench.test_back_to_back_push4_counters (replan formal->simulation): pass | pass |  |
| **REQ-41** BUSY_CYCLES wraps from 0xFFFFFFFF to 0 at 2^32 with no other limit. | - | simulation | p3_crc_engine_bench.test_back_to_back_push4_counters (tag): pass | pass | - |
|  |  | formal | p3_crc_engine_bench.test_back_to_back_push4_counters (replan formal->simulation): pass | pass |  |

Artefacts: 22 (22 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T16:09:35Z: text changed none; evidence changed none; stale none; added none; removed none.
