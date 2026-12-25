# Traceability matrix: p3_crc_engine_r3

Generated 2026-12-25T02:46:43Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `dd32368c173e` (dirty tree); knowledge-bank pin `eaf6794`; 24 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** CRC after any message equals zlib.crc32 of the bytes in push order (polynomial 0x04C11DB7 reflected, init 0xFFFFFFFF, final XOR 0xFFFFFFFF). | - | simulation | crc_bench.test_known_vectors (tag): pass; crc_bench.test_streaming_push4 (tag): pass; crc_bench.test_random_messages (tag): pass | pass | - |
|  |  | formal | crc_bench.test_known_vectors (replan formal->simulation): pass | pass |  |
|  |  | hardware | jtag_regs:crc (testplan proof): pending | pending |  |
| **REQ-02** CRC reads 0x00000000 after INIT with no bytes pushed. | - | simulation | crc_bench.test_a_reset_values (tag): pass; crc_bench.test_init (tag): pass | pass | - |
| **REQ-03** CRC can be read at any time. | p3_crc_engine_core | simulation | crc_bench.test_read_latency_hold (tag): pass; crc_bench.test_known_vectors (tag): pass; crc_bench.test_random_messages (tag): pass; crc_bench.test_random_register_traffic (tag): pass | pass | C_reg_read (pending) |
|  |  | hardware | jtag_regs:crc (testplan proof): pending | pending |  |
| **REQ-26** BYTE_COUNT can be read at any time. | - | simulation | crc_bench.test_read_latency_hold (tag): pass; crc_bench.test_random_messages (tag): pass; crc_bench.test_random_register_traffic (tag): pass | pass | - |
|  |  | hardware | jtag_regs:byte_count (testplan proof): pending | pending |  |
| **REQ-27** CRC always reads the value with the final XOR applied. | - | simulation | crc_bench.test_known_vectors (tag): pass; crc_bench.test_random_messages (tag): pass | pass | - |
|  |  | hardware | jtag_regs:crc (testplan proof): pending | pending |  |
| **REQ-04** BYTE_COUNT equals the number of bytes pushed since INIT for 1000 random messages of lengths 0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65, a few hundred, then random. | - | simulation | crc_bench.test_streaming_push4 (tag): pass; crc_bench.test_random_messages (tag): pass | pass | - |
|  |  | hardware | jtag_regs:byte_count (testplan proof): pending | pending |  |
| **REQ-05** A message of N full words gives BUSY_CYCLES equal to N. | - | simulation | crc_bench.test_streaming_push4 (tag): pass; crc_bench.test_random_messages (tag): pass | pass | - |
|  |  | hardware | jtag_regs:busy_cycles (testplan proof): pending | pending |  |
| **REQ-06** The datapath accepts one PUSH4 word every clock, 4 bytes per clock. | p3_crc_engine_core | simulation | crc_bench.test_streaming_push4 (tag): pass | pass | C_push4_write (pending) |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-07** The design clock is 156.25 MHz. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-28** Timing closes with non-negative setup slack at 156.25 MHz. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-08** The register map has the registers listed in the request, each 32 bits wide at the stated offsets from 0x010. | - | simulation | crc_bench.test_a_reset_values (tag): pass; crc_bench.test_register_map (tag): pass | pass | - |
| **REQ-09** Writing 1 to CTRL bit 0 sets the CRC to the start value 0xFFFFFFFF internally. | p3_crc_engine_core | simulation | crc_bench.test_init (tag): pass | pass | C_init_write (pending) |
|  |  | formal | crc_bench.test_init (replan formal->simulation): pass | pass |  |
| **REQ-29** Writing 1 to CTRL bit 0 clears BYTE_COUNT to 0. | - | simulation | crc_bench.test_init (tag): pass | pass | - |
|  |  | formal | crc_bench.test_init (replan formal->simulation): pass | pass |  |
| **REQ-30** Writing 1 to CTRL bit 0 clears BUSY_CYCLES to 0. | - | simulation | crc_bench.test_init (tag): pass | pass | - |
|  |  | formal | crc_bench.test_init (replan formal->simulation): pass | pass |  |
| **REQ-10** CTRL bit 0 reads 0 the clock after the INIT write. | - | simulation | crc_bench.test_init (tag): pass | pass | - |
| **REQ-11** A PUSH4 write consumes the four bytes of the word, bits 7:0 first. | - | simulation | crc_bench.test_known_vectors (tag): pass; crc_bench.test_streaming_push4 (tag): pass; crc_bench.test_random_messages (tag): pass | pass | - |
| **REQ-12** A PUSH_N write consumes the low TAIL_LEN bytes of the word, bits 7:0 first. | p3_crc_engine_core | simulation | crc_bench.test_known_vectors (tag): pass; crc_bench.test_push_n_tail (tag): pass; crc_bench.test_random_messages (tag): pass | pass | C_pushn_write (pending) |
| **REQ-13** A PUSH_N write with TAIL_LEN 0 leaves CRC unchanged. | - | simulation | crc_bench.test_push_n_tail (tag): pass | pass | - |
|  |  | formal | crc_bench.test_push_n_tail (replan formal->simulation): pass | pass |  |
| **REQ-31** A PUSH_N write with TAIL_LEN 0 leaves BYTE_COUNT unchanged. | - | simulation | crc_bench.test_push_n_tail (tag): pass | pass | - |
|  |  | formal | crc_bench.test_push_n_tail (replan formal->simulation): pass | pass |  |
| **REQ-14** TAIL_LEN stores the values 0 to 3. | - | simulation | crc_bench.test_register_map (tag): pass; crc_bench.test_push_n_tail (tag): pass | pass | - |
| **REQ-32** TAIL_LEN reads back the stored value 0 to 3. | - | simulation | crc_bench.test_register_map (tag): pass | pass | - |
| **REQ-33** TAIL_LEN stores only bits 1:0 of the written value, so writing 4 reads back 0. | - | simulation | crc_bench.test_register_map (tag): pass; crc_bench.test_random_register_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_register_map (replan formal->simulation): pass | pass |  |
| **REQ-34** A PUSH4 or a PUSH_N with TAIL_LEN 1 to 3 adds 1 to BUSY_CYCLES. | - | simulation | crc_bench.test_push_n_tail (tag): pass; crc_bench.test_streaming_push4 (tag): pass; crc_bench.test_random_messages (tag): pass | pass | - |
|  |  | formal | crc_bench.test_push_n_tail (replan formal->simulation): pass | pass |  |
| **REQ-35** A PUSH_N with TAIL_LEN 0 adds 0 to BUSY_CYCLES. | - | simulation | crc_bench.test_push_n_tail (tag): pass; crc_bench.test_random_messages (tag): pass | pass | - |
|  |  | formal | crc_bench.test_push_n_tail (replan formal->simulation): pass | pass |  |
| **REQ-36** A push in the same clock as an INIT write is dropped, so INIT wins. | - | simulation | crc_bench.test_init (tag): pass; crc_bench.test_random_register_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_init (replan formal->simulation): pass | pass |  |
| **REQ-37** After a push in the same clock as an INIT write, CRC reads 0x00000000, BYTE_COUNT reads 0 and BUSY_CYCLES reads 0. | - | simulation | crc_bench.test_init (tag): pass | pass | - |
|  |  | formal | crc_bench.test_init (replan formal->simulation): pass | pass |  |
| **REQ-38** A write to a read-only register is ignored. | - | simulation | crc_bench.test_register_map (tag): pass; crc_bench.test_random_register_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_register_map (replan formal->simulation): pass | pass |  |
| **REQ-39** BYTE_COUNT is a 32-bit counter that wraps at 2^32. | - | formal | crc_bench.test_streaming_push4 (replan formal->simulation): pass | pass | - |
| **REQ-40** BUSY_CYCLES is a 32-bit counter that wraps at 2^32. | - | formal | crc_bench.test_streaming_push4 (replan formal->simulation): pass | pass | - |
| **REQ-15** The design uses data/jtag_bus.sv unchanged as the register bus. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-16** The register port is h_we, h_re, h_addr[11:0], h_wdata[31:0], h_rdata[31:0] in the clk domain. | - | simulation | crc_bench.test_a_reset_values (tag): pass; crc_bench.test_register_map (tag): pass | pass | - |
| **REQ-17** A write takes effect 1 clock after h_we. | - | simulation | crc_bench.test_read_latency_hold (tag): pass; crc_bench.test_random_register_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-18** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | crc_bench.test_read_latency_hold (tag): pass; crc_bench.test_random_register_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-41** h_rdata holds the value until the next h_re. | - | simulation | crc_bench.test_read_latency_hold (tag): pass; crc_bench.test_random_register_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-19** Unmapped addresses read 0. | - | simulation | crc_bench.test_register_map (tag): pass; crc_bench.test_random_register_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_register_map (replan formal->simulation): pass | pass |  |
| **REQ-42** A write to an unmapped address changes no register. | - | simulation | crc_bench.test_register_map (tag): pass; crc_bench.test_random_register_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_register_map (replan formal->simulation): pass | pass |  |
| **REQ-20** Register ID at 0x000 reads 0x20930001. | - | simulation | crc_bench.test_a_reset_values (tag): pass; crc_bench.test_register_map (tag): pass | pass | - |
|  |  | hardware | jtag_regs:id (testplan proof): pending | pending |  |
| **REQ-21** Register BUILD at 0x004 reads the USR_ACCESS word from the USR_ACCESSE2 primitive. | - | hardware | jtag_regs:build (testplan proof): pending | pending | - |
| **REQ-22** Register SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | crc_bench.test_register_map (tag): pass; crc_bench.test_random_register_traffic (tag): pass | pass | - |
|  |  | hardware | jtag_regs:scratch (testplan proof): pending | pending |  |
| **REQ-43** Register SCRATCH at 0x008 holds 0 at configuration. | - | simulation | crc_bench.test_a_reset_values (tag): pass | pass | - |
|  |  | hardware | jtag_regs:scratch (testplan proof): pending | pending |  |
| **REQ-23** The two user LEDs are the output port led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-24** The design clock derives from the 25 MHz clock on pin C3. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-25** No GT transceiver channel is used. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-44** sfp_tx_disable is left undriven. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-45** The top-level module is p3_crc_engine_top in rtl/p3_crc_engine_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-46** The core module is p3_crc_engine_core in rtl/p3_crc_engine_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 15 (15 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-25T02:45:33Z: text changed none; evidence changed none; stale none; added none; removed none.
