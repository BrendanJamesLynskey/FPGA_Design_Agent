# Traceability matrix: p3_crc_engine_r1

Generated 2026-12-24T08:05:14Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `9dff3c3a0a4c` (dirty tree); knowledge-bank pin `eaf6794`; 24 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** CRC reads the CRC-32 (polynomial 0x04C11DB7, reflected, initial 0xFFFFFFFF, final XOR 0xFFFFFFFF) of the bytes pushed since INIT, equal to zlib.crc32. | - | simulation | test_crc_engine.test_push4_stream (tag): pass; test_crc_engine.test_random_messages (tag): pass; test_crc_engine.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** CRC reads 0x00000000 after INIT with no bytes pushed. | - | simulation | test_crc_engine.test_reset_values (tag): pass; test_crc_engine.test_ctrl_init (tag): pass | pass | - |
| **REQ-03** BYTE_COUNT reads the number of bytes pushed since INIT. | - | simulation | test_crc_engine.test_push4_stream (tag): pass; test_crc_engine.test_push_n (tag): pass; test_crc_engine.test_random_messages (tag): pass; test_crc_engine.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** PUSH4 adds the four bytes of the written word, bits 7:0 first, to the CRC. | - | simulation | test_crc_engine.test_push4_stream (tag): pass; test_crc_engine.test_random_messages (tag): pass | pass | - |
| **REQ-27** PUSH4 adds 4 to BYTE_COUNT. | - | simulation | test_crc_engine.test_push4_stream (tag): pass; test_crc_engine.test_random_messages (tag): pass | pass | - |
| **REQ-05** PUSH_N adds the low N bytes of the written word, bits 7:0 first, to the CRC with N read from TAIL_LEN. | - | simulation | test_crc_engine.test_push_n (tag): pass; test_crc_engine.test_random_messages (tag): pass | pass | - |
| **REQ-28** PUSH_N adds N to BYTE_COUNT. | - | simulation | test_crc_engine.test_push_n (tag): pass; test_crc_engine.test_random_messages (tag): pass | pass | - |
| **REQ-06** PUSH_N with TAIL_LEN equal to 0 leaves CRC and BYTE_COUNT unchanged. | - | simulation | test_crc_engine.test_push_n (tag): pass | pass | - |
| **REQ-07** TAIL_LEN is read and write with values 0 to 3. | - | simulation | test_crc_engine.test_register_map (tag): pass | pass | - |
| **REQ-08** Writing 1 to CTRL bit 0 sets the CRC state to the start value 0xFFFFFFFF. | - | simulation | test_crc_engine.test_ctrl_init (tag): pass | pass | - |
|  |  | formal | test_crc_engine.test_ctrl_init (replan formal->simulation): pass | pass |  |
| **REQ-29** Writing 1 to CTRL bit 0 clears BYTE_COUNT to 0. | - | simulation | test_crc_engine.test_ctrl_init (tag): pass | pass | - |
|  |  | formal | test_crc_engine.test_ctrl_init (replan formal->simulation): pass | pass |  |
| **REQ-30** Writing 1 to CTRL bit 0 clears BUSY_CYCLES to 0. | - | simulation | test_crc_engine.test_ctrl_init (tag): pass | pass | - |
|  |  | formal | test_crc_engine.test_ctrl_init (replan formal->simulation): pass | pass |  |
| **REQ-09** CTRL bit 0 reads 0 on the clock after the INIT write. | - | simulation | test_crc_engine.test_ctrl_init (tag): pass | pass | - |
| **REQ-10** BUSY_CYCLES reads N after INIT and N PUSH4 words. | - | simulation | test_crc_engine.test_push4_stream (tag): pass; test_crc_engine.test_push_n (tag): pass; test_crc_engine.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** The datapath accepts one PUSH4 word every clk cycle. | - | simulation | test_crc_engine.test_push4_stream (tag): pass | pass | - |
|  |  | formal | test_crc_engine.test_push4_stream (replan formal->simulation): pass | pass |  |
| **REQ-12** The design clk runs at 156.25 MHz. | - | analysis | post_route:setup (testplan proof): pending | pending | - |
| **REQ-31** Timing closes on clk with a worst setup slack of 0 ns or more. | - | analysis | post_route:setup (testplan proof): pending | pending | - |
| **REQ-13** A script of 1000 random messages (lengths 0, 1, 2, 3, 4, 5, 7, 8, 63, 64, 65, several hundred bytes, then random) gives CRC and BYTE_COUNT equal to zlib.crc32 and the length each time. | - | simulation | test_crc_engine.test_random_messages (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** The register map has the offsets 0x000 to 0x028 of the request, each 32 bits on 4-byte steps. | - | simulation | test_crc_engine.test_reset_values (tag): pass; test_crc_engine.test_register_map (tag): pass; test_crc_engine.test_random_traffic (tag): pass | pass | - |
| **REQ-15** jtag_bus from data/jtag_bus.sv is used without change. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-16** The design uses the jtag_bus ports clk, rst, h_we, h_re, h_addr[11:0], h_wdata[31:0] and h_rdata[31:0] in the clk domain. | - | simulation | test_crc_engine.test_register_map (tag): pass; test_crc_engine.test_bus_timing (tag): pass | pass | - |
| **REQ-17** A write takes effect 1 clk after h_we. | - | simulation | test_crc_engine.test_bus_timing (tag): pass; test_crc_engine.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_crc_engine.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-18** h_rdata shows the addressed register within 2 clk after h_re. | - | simulation | test_crc_engine.test_bus_timing (tag): pass; test_crc_engine.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_crc_engine.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-32** h_rdata holds the value until the next h_re. | - | simulation | test_crc_engine.test_bus_timing (tag): pass; test_crc_engine.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_crc_engine.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-19** Unmapped addresses read 0. | - | simulation | test_crc_engine.test_reset_values (tag): pass; test_crc_engine.test_register_map (tag): pass; test_crc_engine.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_crc_engine.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-33** A write to an unmapped address changes no register. | - | simulation | test_crc_engine.test_register_map (tag): pass; test_crc_engine.test_random_traffic (tag): pass | pass | - |
|  |  | formal | test_crc_engine.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-20** ID at 0x000 reads 0x20930001. | - | simulation | test_crc_engine.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-21** BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-22** SCRATCH reads back the 32-bit value written. | - | simulation | test_crc_engine.test_register_map (tag): pass; test_crc_engine.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-34** SCRATCH reads 0 after reset. | - | simulation | test_crc_engine.test_reset_values (tag): pass | pass | - |
| **REQ-23** The two user LEDs are the port led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-35** led[1:0] are driven 0. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-24** The 25 MHz input clock is on pin C3. | - | analysis | post_route:setup (testplan proof): pending | pending | - |
| **REQ-25** sfp_tx_disable is driven 1 at all times. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-36** No GT transceiver channel is used. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-37** The top-level module is p3_crc_engine_top in rtl/p3_crc_engine_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-38** A PUSH_N with N from 1 to 3 adds 1 to BUSY_CYCLES. | - | simulation | test_crc_engine.test_push_n (tag): pass | pass | - |
| **REQ-39** A PUSH_N with N equal to 0 adds 0 to BUSY_CYCLES. | - | simulation | test_crc_engine.test_push_n (tag): pass | pass | - |
| **REQ-40** TAIL_LEN stores bits 1:0 of the written value, so the stored value is the written value mod 4. | - | simulation | test_crc_engine.test_register_map (tag): pass; test_crc_engine.test_random_traffic (tag): pass | pass | - |
| **REQ-41** BYTE_COUNT is 32 bits wide. | - | simulation | test_crc_engine.test_counter_wrap (tag): pass | pass | - |
|  |  | formal | test_crc_engine.test_counter_wrap (replan formal->simulation): pass | pass |  |
| **REQ-44** BYTE_COUNT wraps to 0 when an increment passes 0xFFFFFFFF. | - | simulation | test_crc_engine.test_counter_wrap (tag): pass | pass | - |
|  |  | formal | test_crc_engine.test_counter_wrap (replan formal->simulation): pass | pass |  |
| **REQ-42** BUSY_CYCLES is 32 bits wide. | - | simulation | test_crc_engine.test_counter_wrap (tag): pass | pass | - |
|  |  | formal | test_crc_engine.test_counter_wrap (replan formal->simulation): pass | pass |  |
| **REQ-45** BUSY_CYCLES wraps to 0 when an increment passes 0xFFFFFFFF. | - | simulation | test_crc_engine.test_counter_wrap (tag): pass | pass | - |
|  |  | formal | test_crc_engine.test_counter_wrap (replan formal->simulation): pass | pass |  |
| **REQ-43** The design has an active-high rst input. | - | simulation | test_crc_engine.test_reset_values (tag): pass; test_crc_engine.test_random_traffic (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |

Artefacts: 9 (9 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T08:05:14Z: text changed none; evidence changed none; stale none; added none; removed none.
