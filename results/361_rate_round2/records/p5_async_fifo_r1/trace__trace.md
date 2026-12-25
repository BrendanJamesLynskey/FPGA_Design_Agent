# Traceability matrix: p5_async_fifo_r1

Generated 2026-12-24T09:47:50Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `9dff3c3a0a4c` (dirty tree); knowledge-bank pin `eaf6794`; 28 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The writer runs on the 25 MHz C3 clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | simulation | p5_bench.test_fast_run_drain (tag): pass | pass |  |
| **REQ-02** The reader runs on the 156.25 MHz GT reference clock (MGTREFCLK0) with no GT transceiver channel. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** The FIFO holds 512 words of 32 bits between the two clocks. | - | simulation | p5_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-04** The writer produces PRBS-31 (x^31 + x^28 + 1) words of 32 new bits from seed 0x7FFFFFFF. | - | simulation | p5_bench.test_fast_run_drain (tag): pass | pass | - |
| **REQ-05** While RUN is 1 and the FIFO is not full, the writer writes one word on every writer clock. | - | simulation | p5_bench.test_ctrl_leds_sfp (tag): pass; p5_bench.test_fast_run_drain (tag): pass; p5_bench.test_slow_read_fill (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-06** While RUN is 1 and the FIFO is not empty, the reader takes a word and compares it with its own PRBS-31 copy started from seed 0x7FFFFFFF when RUN begins. | - | simulation | p5_bench.test_fast_run_drain (tag): pass; p5_bench.test_inject (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** The design keeps counters WORDS_W, WORDS_R, DATA_ERRS, OVERFLOWS, UNDERFLOWS, STALL_W, OCC_MAX. | - | simulation | p5_bench.test_fast_run_drain (tag): pass; p5_bench.test_counter_wrap (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** OVERFLOWS reads 0 after a 10-minute run. | - | hardware | uart_tests (testplan proof): pending | pending | - |
|  |  | formal | p5_bench.test_slow_read_fill (replan formal->simulation): pass | pass |  |
| **REQ-09** UNDERFLOWS reads 0 after a 10-minute run. | - | hardware | uart_tests (testplan proof): pending | pending | - |
|  |  | formal | p5_bench.test_fast_run_drain (replan formal->simulation): pass | pass |  |
| **REQ-10** DATA_ERRS reads 0 after a 10-minute run. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-11** With SLOW_READ = 1 the reader takes at most one word in eight reader clocks. | - | simulation | p5_bench.test_slow_read_fill (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-12** With SLOW_READ = 1 the FIFO fills to 512 words and STALL_W increments. | - | simulation | p5_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** A write of 1 to CTRL bit 3 (INJECT) flips one bit of exactly one received word before the check. | - | simulation | p5_bench.test_inject (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** CTRL bit 3 (INJECT) self-clears after one word is flipped. | - | simulation | p5_bench.test_inject (tag): pass | pass | - |
| **REQ-15** A write to SNAPSHOT latches all seven counters at one instant. | - | simulation | p5_bench.test_snapshot_coherence (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_bench.test_snapshot_coherence (replan formal->simulation): pass | pass |  |
| **REQ-16** Each counter wraps at 32 bits. | - | simulation | p5_bench.test_counter_wrap (tag): pass | pass | - |
| **REQ-17** CTRL (0x010) is RW with bit 0 RUN and bit 1 SLOW_READ. | - | simulation | p5_bench.test_registers_reset_values (tag): pass; p5_bench.test_ctrl_leds_sfp (tag): pass | pass | - |
| **REQ-18** CTRL bit 2 CLEAR restarts the counters only while RUN is 0. | - | simulation | p5_bench.test_clear (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-18b** CTRL bit 2 CLEAR restarts both sequences only while RUN is 0. | - | simulation | p5_bench.test_clear (tag): pass | pass | - |
| **REQ-19** CTRL bit 2 CLEAR self-clears. | - | simulation | p5_bench.test_clear (tag): pass | pass | - |
| **REQ-20** WORDS_W reads the snapshot of words written at 0x014. | - | simulation | p5_bench.test_registers_reset_values (tag): pass; p5_bench.test_fast_run_drain (tag): pass; p5_bench.test_snapshot_coherence (tag): pass | pass | - |
| **REQ-21** WORDS_R reads the snapshot of words read and checked at 0x018. | - | simulation | p5_bench.test_registers_reset_values (tag): pass; p5_bench.test_fast_run_drain (tag): pass; p5_bench.test_snapshot_coherence (tag): pass | pass | - |
| **REQ-22** DATA_ERRS reads the snapshot of mismatched words at 0x01C. | - | simulation | p5_bench.test_registers_reset_values (tag): pass; p5_bench.test_fast_run_drain (tag): pass; p5_bench.test_inject (tag): pass; p5_bench.test_snapshot_coherence (tag): pass | pass | - |
| **REQ-23** OVERFLOWS reads the snapshot at 0x020. | - | simulation | p5_bench.test_registers_reset_values (tag): pass; p5_bench.test_fast_run_drain (tag): pass; p5_bench.test_snapshot_coherence (tag): pass | pass | - |
| **REQ-24** UNDERFLOWS reads the snapshot at 0x024. | - | simulation | p5_bench.test_registers_reset_values (tag): pass; p5_bench.test_fast_run_drain (tag): pass; p5_bench.test_snapshot_coherence (tag): pass | pass | - |
| **REQ-25** STALL_W reads the snapshot of writer clocks held off by a full FIFO at 0x028. | - | simulation | p5_bench.test_registers_reset_values (tag): pass; p5_bench.test_fast_run_drain (tag): pass; p5_bench.test_slow_read_fill (tag): pass; p5_bench.test_snapshot_coherence (tag): pass | pass | - |
| **REQ-26** OCC_MAX reads the snapshot of the highest fill seen, in words, at 0x02C. | - | simulation | p5_bench.test_registers_reset_values (tag): pass; p5_bench.test_fast_run_drain (tag): pass; p5_bench.test_snapshot_coherence (tag): pass; p5_bench.test_slow_read_fill (testplan proof): pass | pass | - |
| **REQ-27** SNAPSHOT (0x030) is write-only. | - | simulation | p5_bench.test_registers_reset_values (tag): pass | pass | - |
| **REQ-27b** Any write to SNAPSHOT (0x030) latches 0x014 to 0x02C. | p5_async_fifo_core | simulation | p5_bench.test_snapshot_coherence (tag): pass | pass | C_snapshot_write (pending) |
| **REQ-28** Over a 10-minute run the WORDS_W increase between snapshots matches the 25 MHz writer clock rate. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-29** The build constrains and reports the clock-domain crossings between clk_25 and gt_refclk. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-30** The design instantiates data/jtag_bus.sv unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-31** The register port has h_we, h_re, h_addr[11:0], h_wdata[31:0] and h_rdata[31:0] in the clk domain. | - | simulation | p5_bench.test_registers_reset_values (tag): pass; p5_bench.test_bus_timing (tag): pass | pass | - |
| **REQ-32** All registers are 32 bits on 4-byte steps. | - | simulation | p5_bench.test_registers_reset_values (tag): pass | pass | - |
| **REQ-33** A write takes effect the clock after h_we. | p5_async_fifo_core | simulation | p5_bench.test_bus_timing (tag): pass | pass | C_write (pending) |
|  |  | formal | p5_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-34** After h_re, h_rdata shows the addressed register within 2 clocks. | p5_async_fifo_core | simulation | p5_bench.test_bus_timing (tag): pass | pass | C_read (pending) |
|  |  | formal | p5_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-34b** After h_re, h_rdata holds the addressed register value until the next h_re. | p5_async_fifo_core | simulation | p5_bench.test_bus_timing (tag): pass | pass | A_rdata_hold (pass) |
|  |  | formal | p5_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-35** Unmapped addresses read 0. | - | simulation | p5_bench.test_registers_reset_values (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-36** Unmapped addresses ignore writes. | - | simulation | p5_bench.test_registers_reset_values (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-37** ID (0x000) is RO. | - | simulation | p5_bench.test_registers_reset_values (tag): pass | pass | - |
| **REQ-37b** ID (0x000) reads 0x20950001. | - | simulation | p5_bench.test_registers_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-38** BUILD (0x004) is RO. | - | simulation | p5_bench.test_registers_reset_values (tag): pass | pass | - |
| **REQ-38b** BUILD (0x004) reads the USR_ACCESS word from the USR_ACCESSE2 primitive. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-39** SCRATCH (0x008) reads back the 32 bits written. | - | simulation | p5_bench.test_registers_reset_values (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-40** SCRATCH resets to 0. | - | simulation | p5_bench.test_registers_reset_values (tag): pass; p5_bench.test_reset_midrun (tag): pass | pass | - |
| **REQ-41** The two user LEDs are the output port led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-42** sfp_tx_disable, if driven, is held at 1 at all times. | - | simulation | p5_bench.test_ctrl_leds_sfp (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-43** The design uses no GT transceiver channel, at most the GT reference clock buffer. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-44** The top module is p5_async_fifo_top in rtl/p5_async_fifo_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-45** A write of CTRL bit 2 CLEAR while RUN is 1 is ignored. | - | simulation | p5_bench.test_clear (tag): pass | pass | - |
| **REQ-46** When RUN falls the writer stops first. | - | simulation | p5_bench.test_fast_run_drain (tag): pass; p5_bench.test_slow_read_fill (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-47** After RUN falls the reader keeps reading until the FIFO is empty. | - | simulation | p5_bench.test_fast_run_drain (tag): pass; p5_bench.test_slow_read_fill (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-48** The counters keep their values until CLEAR. | - | simulation | p5_bench.test_fast_run_drain (tag): pass; p5_bench.test_clear (tag): pass; p5_bench.test_snapshot_coherence (tag): pass; p5_bench.test_reset_midrun (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-49** CLEAR empties the FIFO. | - | simulation | p5_bench.test_clear (tag): pass; p5_bench.test_reset_midrun (tag): pass | pass | - |
| **REQ-50** CLEAR restarts both sequences from the seed 0x7FFFFFFF. | - | simulation | p5_bench.test_clear (tag): pass | pass | - |
| **REQ-51** OCC_MAX is measured in the writer domain as occupancy seen from the writer side. | - | simulation | p5_bench.test_fast_run_drain (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-52** OCC_MAX never reads below the highest true FIFO fill (no undercount). | - | simulation | p5_bench.test_fast_run_drain (tag): pass; p5_bench.test_slow_read_fill (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_bench.test_slow_read_fill (replan formal->simulation): pass | pass |  |
| **REQ-53** OCC_MAX never reads above 512 words. | - | simulation | p5_bench.test_fast_run_drain (tag): pass; p5_bench.test_slow_read_fill (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_bench.test_slow_read_fill (replan formal->simulation): pass | pass |  |
| **REQ-54** Each clock domain releases reset synchronously after an asynchronous assert. | - | simulation | p5_bench.test_reset_midrun (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-55** The register-port core p5_async_fifo_core has an active-high rst port. | - | simulation | p5_bench.test_registers_reset_values (tag): pass; p5_bench.test_core_port_contract (tag): pass; p5_bench.test_reset_midrun (tag): pass | pass | - |

Artefacts: 16 (16 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T09:46:41Z: text changed none; evidence changed none; stale none; added none; removed none.
