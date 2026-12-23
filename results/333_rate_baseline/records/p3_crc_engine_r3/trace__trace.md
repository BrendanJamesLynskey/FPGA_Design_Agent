# Traceability matrix: p3_crc_engine_r3

Generated 2026-12-22T23:09:36Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `b55dbbff7fc8` (dirty tree); knowledge-bank pin `eaf6794`; 24 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** CRC reads 0x00000000 after INIT with no bytes pushed. | - | simulation | test_p3_crc_engine_bench.test_reset_values (tag): pass; test_p3_crc_engine_bench.test_init_clears (tag): pass | pass | - |
|  |  | formal | test_p3_crc_engine_bench.test_init_clears (replan formal->simulation): pass | pass |  |
| **REQ-02** CRC register equals zlib.crc32 of the bytes pushed since INIT for 1000 random messages. | - | simulation | test_p3_crc_engine_bench.test_lengths (tag): pass; test_p3_crc_engine_bench.test_random_messages (tag): pass; test_p3_crc_engine_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** Messages of 0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65 bytes give the zlib.crc32 value. | - | simulation | test_p3_crc_engine_bench.test_lengths (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** BYTE_COUNT equals the number of bytes pushed since INIT. | - | simulation | test_p3_crc_engine_bench.test_lengths (tag): pass; test_p3_crc_engine_bench.test_push_n (tag): pass; test_p3_crc_engine_bench.test_back_to_back (tag): pass; test_p3_crc_engine_bench.test_random_messages (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** BUSY_CYCLES equals N for a message of N full words pushed with PUSH4. | - | simulation | test_p3_crc_engine_bench.test_back_to_back (tag): pass; test_p3_crc_engine_bench.test_random_messages (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-06** The CRC datapath accepts one PUSH4 per clock on 4 consecutive clocks with the correct CRC. | p3_crc_engine_core | simulation | test_p3_crc_engine_bench.test_back_to_back (tag): pass | pass | C_push4_consecutive (pending) |
|  |  | formal | test_p3_crc_engine_bench.test_back_to_back (replan formal->simulation): pass | pass |  |
| **REQ-07** Core clock frequency is 156.25 MHz. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-08** Timing closes with WNS at or above 0 ns on clk. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-09** The 25 MHz clock input is on pin C3. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-10** Writing CTRL bit 0 as 1 sets CRC state to 0xFFFFFFFF one clock after h_we. | p3_crc_engine_core | simulation | test_p3_crc_engine_bench.test_init_clears (tag): pass | pass | C_init_write (pending) |
|  |  | formal | test_p3_crc_engine_bench.test_init_clears (replan formal->simulation): pass | pass |  |
| **REQ-11** Writing CTRL bit 0 as 1 sets BYTE_COUNT to 0 one clock after h_we. | - | simulation | test_p3_crc_engine_bench.test_init_clears (tag): pass | pass | - |
|  |  | formal | test_p3_crc_engine_bench.test_init_clears (replan formal->simulation): pass | pass |  |
| **REQ-12** Writing CTRL bit 0 as 1 sets BUSY_CYCLES to 0 one clock after h_we. | - | simulation | test_p3_crc_engine_bench.test_init_clears (tag): pass | pass | - |
|  |  | formal | test_p3_crc_engine_bench.test_init_clears (replan formal->simulation): pass | pass |  |
| **REQ-13** CTRL bit 0 reads 0 on the clock after INIT. | - | simulation | test_p3_crc_engine_bench.test_init_clears (tag): pass | pass | - |
| **REQ-14** A write to PUSH4 pushes bytes 7:0, 15:8, 23:16, 31:24 in this order. | p3_crc_engine_core | simulation | test_p3_crc_engine_bench.test_lengths (tag): pass; test_p3_crc_engine_bench.test_byte_order (tag): pass | pass | C_push4_write (pending) |
| **REQ-15** A write to PUSH_N pushes the low TAIL_LEN bytes of the word, bits 7:0 first. | p3_crc_engine_core | simulation | test_p3_crc_engine_bench.test_lengths (tag): pass; test_p3_crc_engine_bench.test_push_n (tag): pass | pass | C_pushn_write (pending) |
| **REQ-16** PUSH_N with TAIL_LEN 0 leaves CRC, BYTE_COUNT, BUSY_CYCLES unchanged. | - | simulation | test_p3_crc_engine_bench.test_push_n (tag): pass; test_p3_crc_engine_bench.test_random_messages (tag): pass | pass | - |
|  |  | formal | test_p3_crc_engine_bench.test_push_n (replan formal->simulation): pass | pass |  |
| **REQ-17** PUSH_N with TAIL_LEN 1 to 3 adds 1 to BUSY_CYCLES per push. | - | simulation | test_p3_crc_engine_bench.test_push_n (tag): pass; test_p3_crc_engine_bench.test_random_messages (tag): pass | pass | - |
|  |  | formal | test_p3_crc_engine_bench.test_push_n (replan formal->simulation): pass | pass |  |
| **REQ-18** TAIL_LEN reads back the value written for values 0 to 3. | - | simulation | test_p3_crc_engine_bench.test_tail_len (tag): pass | pass | - |
| **REQ-19** A write to TAIL_LEN stores only bits 1:0, so bits 31:2 read 0. | - | simulation | test_p3_crc_engine_bench.test_tail_len (tag): pass | pass | - |
|  |  | formal | test_p3_crc_engine_bench.test_tail_len (replan formal->simulation): pass | pass |  |
| **REQ-20** A push on the same clock as an INIT is dropped, so INIT wins. | p3_crc_engine_core | simulation | test_p3_crc_engine_bench.test_init_push_adjacent (tag): pass; test_p3_crc_engine_bench.test_random_traffic (tag): pass | pass | C_init_after_push (pending) |
|  |  | formal | test_p3_crc_engine_bench.test_init_push_adjacent (replan formal->simulation): pass | pass |  |
| **REQ-21** A dropped push on the same clock as an INIT leaves CRC, BYTE_COUNT, BUSY_CYCLES at their INIT values. | - | simulation | test_p3_crc_engine_bench.test_init_clears (tag): pass; test_p3_crc_engine_bench.test_init_push_adjacent (tag): pass | pass | - |
|  |  | formal | test_p3_crc_engine_bench.test_init_push_adjacent (replan formal->simulation): pass | pass |  |
| **REQ-22** Writes to CRC are ignored. | - | simulation | test_p3_crc_engine_bench.test_ro_and_unmapped_writes (tag): pass; test_p3_crc_engine_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-23** Writes to BYTE_COUNT are ignored. | - | simulation | test_p3_crc_engine_bench.test_ro_and_unmapped_writes (tag): pass | pass | - |
| **REQ-24** Writes to BUSY_CYCLES are ignored. | - | simulation | test_p3_crc_engine_bench.test_ro_and_unmapped_writes (tag): pass | pass | - |
| **REQ-25** The register map has CTRL at 0x010, PUSH4 at 0x014, PUSH_N at 0x018, TAIL_LEN at 0x01C, CRC at 0x020, BYTE_COUNT at 0x024, BUSY_CYCLES at 0x028. | - | simulation | test_p3_crc_engine_bench.test_unmapped_reads_and_map (tag): pass | pass | - |
| **REQ-26** Every register is 32 bits wide on 4-byte address steps. | - | simulation | test_p3_crc_engine_bench.test_unmapped_reads_and_map (tag): pass | pass | - |
| **REQ-27** jtag_bus from data/jtag_bus.sv is instantiated without modification. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-28** The register port has clk, rst, h_we, h_re, h_addr[11:0], h_wdata[31:0], h_rdata[31:0] in the clk domain. | - | simulation | test_p3_crc_engine_bench.test_reset_values (tag): pass; test_p3_crc_engine_bench.test_read_timing (testplan proof): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-29** A write takes effect 1 clock after h_we. | - | simulation | test_p3_crc_engine_bench.test_init_clears (tag): pass; test_p3_crc_engine_bench.test_read_timing (tag): pass; test_p3_crc_engine_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_p3_crc_engine_bench.test_read_timing (replan formal->simulation): pass | pass |  |
| **REQ-30** h_rdata shows the addressed register within 2 clocks of h_re. | p3_crc_engine_core | simulation | test_p3_crc_engine_bench.test_read_timing (tag): pass | pass | A_rdata_hold (pass) |
|  |  | formal | test_p3_crc_engine_bench.test_read_timing (replan formal->simulation): pass | pass |  |
| **REQ-31** h_rdata holds its value until the next h_re. | p3_crc_engine_core | simulation | test_p3_crc_engine_bench.test_read_timing (tag): pass | pass | A_rdata_hold (pass) |
|  |  | formal | test_p3_crc_engine_bench.test_read_timing (replan formal->simulation): pass | pass |  |
| **REQ-32** Unmapped addresses read 0. | p3_crc_engine_core | simulation | test_p3_crc_engine_bench.test_unmapped_reads_and_map (tag): pass; test_p3_crc_engine_bench.test_random_traffic (tag): pass | pass | C_unmapped_read (pending) |
|  |  | formal | test_p3_crc_engine_bench.test_unmapped_reads_and_map (replan formal->simulation): pass | pass |  |
| **REQ-33** Writes to unmapped addresses change no register. | p3_crc_engine_core | simulation | test_p3_crc_engine_bench.test_ro_and_unmapped_writes (tag): pass; test_p3_crc_engine_bench.test_scratch (tag): pass; test_p3_crc_engine_bench.test_random_traffic (tag): pass | pass | C_unmapped_write (pending) |
|  |  | formal | test_p3_crc_engine_bench.test_ro_and_unmapped_writes (replan formal->simulation): pass | pass |  |
| **REQ-34** ID at 0x000 reads 0x20930001. | - | simulation | test_p3_crc_engine_bench.test_reset_values (tag): pass; test_p3_crc_engine_bench.test_ro_and_unmapped_writes (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-35** BUILD at 0x004 reads the USR_ACCESSE2 DATA word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-36** SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | test_p3_crc_engine_bench.test_scratch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-37** SCRATCH reads 0 after reset. | - | simulation | test_p3_crc_engine_bench.test_reset_values (tag): pass; test_p3_crc_engine_bench.test_scratch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-38** led[1:0] is a 2-bit output on the board user LEDs. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-39** sfp_tx_disable is driven to 1 at all times. | - | simulation | test_p3_crc_engine_bench.test_reset_values (tag): pass; test_p3_crc_engine_bench.test_outputs (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-40** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-41** The CRC register shows the finished value (final XOR applied) of all bytes pushed so far, at any read time. | - | simulation | test_p3_crc_engine_bench.test_lengths (tag): pass; test_p3_crc_engine_bench.test_random_messages (tag): pass; test_p3_crc_engine_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-42** The CRC datapath processes 4 bytes per clock at 156.25 MHz, shown by BUSY_CYCLES equal to N for N words. | - | simulation | test_p3_crc_engine_bench.test_back_to_back (tag): pass; test_p3_crc_engine_bench.test_random_messages (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-43** The top-level module is p3_crc_engine_top in rtl/p3_crc_engine_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-44** The core module is p3_crc_engine_core in rtl/p3_crc_engine_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 23 (23 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-22T23:07:29Z: text changed none; evidence changed none; stale none; added none; removed none.
