# Traceability matrix: p3_crc_engine_r1

Generated 2026-12-20T22:37:57Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `14f933fc65f2` (dirty tree); knowledge-bank pin `eaf6794`; 26 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** CRC after a message equals zlib.crc32 of the bytes in the order pushed (polynomial 0x04C11DB7 reflected, initial 0xFFFFFFFF, final XOR 0xFFFFFFFF). | - | simulation | crc_bench.test_crc_vs_zlib (tag): pass; crc_bench.test_back_to_back_push4 (tag): pass; crc_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** CRC reads 0x00000000 after INIT with no bytes pushed. | - | simulation | crc_bench.test_reset_values_smoke (tag): pass; crc_bench.test_init (tag): pass | pass | - |
| **REQ-03** A write to PUSH4 processes the 4 bytes of the word, bits 7:0 first, in one clock. | - | simulation | crc_bench.test_reset_values_smoke (tag): pass; crc_bench.test_crc_vs_zlib (tag): pass; crc_bench.test_back_to_back_push4 (tag): pass; crc_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_back_to_back_push4 (replan formal->simulation): pass | pass |  |
| **REQ-04** A write to PUSH_N processes the low TAIL_LEN bytes of the word, bits 7:0 first. | - | simulation | crc_bench.test_crc_vs_zlib (tag): pass; crc_bench.test_push_n (tag): pass; crc_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_push_n (replan formal->simulation): pass | pass |  |
| **REQ-05** A write to PUSH_N with TAIL_LEN = 0 leaves CRC and BYTE_COUNT unchanged. | - | simulation | crc_bench.test_push_n (tag): pass; crc_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** TAIL_LEN stores the values 0 to 3. | - | simulation | crc_bench.test_tail_len (tag): pass | pass | - |
| **REQ-26** TAIL_LEN reads back the value written for the values 0 to 3. | - | simulation | crc_bench.test_tail_len (tag): pass | pass | - |
| **REQ-27** A TAIL_LEN write stores only bits 1:0, the upper bits are ignored, so TAIL_LEN never exceeds 3. | - | simulation | crc_bench.test_tail_len (tag): pass; crc_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_tail_len (replan formal->simulation): pass | pass |  |
| **REQ-07** BYTE_COUNT equals the number of bytes pushed since INIT. | - | simulation | crc_bench.test_crc_vs_zlib (tag): pass; crc_bench.test_push_n (tag): pass; crc_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** BUSY_CYCLES equals N for a message of N full words. | - | simulation | crc_bench.test_crc_vs_zlib (tag): pass; crc_bench.test_back_to_back_push4 (tag): pass; crc_bench.test_leds_pins (tag): pass; crc_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-28** A PUSH_N with N from 1 to 3 adds 1 to BUSY_CYCLES for the clock in which it is processed. | - | simulation | crc_bench.test_push_n (tag): pass; crc_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_push_n (replan formal->simulation): pass | pass |  |
| **REQ-29** A PUSH_N with N = 0 adds 0 to BUSY_CYCLES. | - | simulation | crc_bench.test_push_n (tag): pass; crc_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_push_n (replan formal->simulation): pass | pass |  |
| **REQ-09** A write to CTRL with bit 0 = 1 sets CRC to the start value, BYTE_COUNT to 0 and BUSY_CYCLES to 0. | - | simulation | crc_bench.test_init (tag): pass; crc_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_init (replan formal->simulation): pass | pass |  |
| **REQ-10** CTRL bit 0 reads 0 the clock after the INIT write. | - | simulation | crc_bench.test_init (tag): pass | pass | - |
| **REQ-11** The CRC datapath accepts one PUSH4 per clock for 4 bytes per clock. | - | simulation | crc_bench.test_crc_vs_zlib (tag): pass; crc_bench.test_back_to_back_push4 (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-12** The core clock clk is 156.25 MHz, at least the 100 MHz minimum. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-30** Timing closes with WNS >= 0 at the 156.25 MHz clk. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-13** ID reads 0x20930001. | - | simulation | crc_bench.test_reset_values_smoke (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** BUILD reads the USR_ACCESS word from the USR_ACCESSE2 primitive. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-15** SCRATCH reads back the last 32-bit value written. | - | simulation | crc_bench.test_scratch (tag): pass; crc_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** SCRATCH resets to 0. | - | simulation | crc_bench.test_reset_values_smoke (tag): pass; crc_bench.test_scratch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** data/jtag_bus.sv is instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-17** The register port uses clk, rst, h_we, h_re, h_addr[11:0], h_wdata[31:0] and h_rdata[31:0] with byte addresses on 4-byte steps. | - | simulation | crc_bench.test_reset_values_smoke (tag): pass | pass | - |
| **REQ-18** A write takes effect 1 clock after h_we. | - | simulation | crc_bench.test_back_to_back_push4 (tag): pass; crc_bench.test_scratch (tag): pass | pass | - |
|  |  | formal | crc_bench.test_scratch (replan formal->simulation): pass | pass |  |
| **REQ-19** h_rdata shows the addressed register at most 2 clocks after h_re. | - | simulation | crc_bench.test_read_latency_hold (tag): pass; crc_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-32** h_rdata holds its value until the next h_re. | - | simulation | crc_bench.test_read_latency_hold (tag): pass; crc_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | crc_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-20** Unmapped addresses read 0. | - | simulation | crc_bench.test_unmapped (tag): pass; crc_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-21** Writes to unmapped addresses change no register. | - | simulation | crc_bench.test_unmapped (tag): pass; crc_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-22** The two user LEDs are driven on led[1:0]. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-23** The clock input is the 25 MHz clock on pin C3. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-24** sfp_tx_disable is 1 at all times. | - | simulation | crc_bench.test_reset_values_smoke (tag): pass; crc_bench.test_leds_pins (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-33** The top module is named p3_crc_engine_top in rtl/p3_crc_engine_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 11 (11 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-20T22:36:51Z: text changed none; evidence changed none; stale none; added none; removed none.
