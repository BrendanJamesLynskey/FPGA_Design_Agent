# Traceability matrix: p5_async_fifo_r2

Generated 2026-12-24T17:53:56Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `cb8275e74b51` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The writer runs on the 25 MHz clk_c3. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-02** The reader runs on the 156.25 MHz GT reference clock with no common source with clk_c3. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-03** The FIFO between the domains holds 512 words of 32 bits. | - | simulation | p5_async_fifo_bench.test_slow_read_full_stall (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-04** The writer produces PRBS-31 words, polynomial x^31 + x^28 + 1, 32 new bits per word, seed 0x7FFFFFFF. | - | simulation | p5_async_fifo_bench.test_run_fast_counts (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_run_fast_counts (replan formal->simulation): pass | pass |  |
| **REQ-05** The writer writes one word on every clk_c3 cycle in which RUN is 1 with the FIFO not full. | - | simulation | p5_async_fifo_bench.test_run_fast_counts (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** The reader takes a word on every clk_gt cycle in which the FIFO is not empty with SLOW_READ 0. | - | simulation | p5_async_fifo_bench.test_run_fast_counts (tag): pass; p5_async_fifo_bench.test_slow_read_full_stall (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** The reader compares each word with its own PRBS-31 copy started from seed 0x7FFFFFFF when RUN begins. | - | simulation | p5_async_fifo_bench.test_run_fast_counts (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** Counters exist for words written, words read and checked, data errors, overflows, underflows, writer stall cycles, highest fill. | - | simulation | p5_async_fifo_bench.test_run_fast_counts (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-09** OVERFLOWS counts a write while the FIFO is full, it stays 0 in normal operation. | - | simulation | p5_async_fifo_bench.test_run_fast_counts (tag): pass; p5_async_fifo_bench.test_slow_read_full_stall (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_slow_read_full_stall (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** UNDERFLOWS counts a read while the FIFO is empty, it stays 0 in normal operation. | - | simulation | p5_async_fifo_bench.test_run_fast_counts (tag): pass; p5_async_fifo_bench.test_slow_read_full_stall (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_slow_read_full_stall (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** With SLOW_READ 1 the reader takes at most one word in every 8 clk_gt cycles. | - | simulation | p5_async_fifo_bench.test_slow_read_full_stall (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-12** With SLOW_READ 1 the FIFO reaches full. | - | simulation | p5_async_fifo_bench.test_slow_read_full_stall (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** With SLOW_READ 1 STALL_W increases. | - | simulation | p5_async_fifo_bench.test_slow_read_full_stall (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** INJECT flips one bit of exactly one received word before the check. | - | simulation | p5_async_fifo_bench.test_inject (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** One INJECT raises DATA_ERRS by 1. | - | simulation | p5_async_fifo_bench.test_inject (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** A write to SNAPSHOT latches all seven counters at one instant. | - | simulation | p5_async_fifo_bench.test_snapshot_semantics (tag): pass; p5_async_fifo_bench.test_slow_read_full_stall (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_snapshot_semantics (replan formal->simulation): pass | pass |  |
| **REQ-17** Every counter wraps at 32 bits. | - | simulation | p5_async_fifo_bench.test_run_fast_counts (tag): pass | pass | - |
| **REQ-18** The register map has the addresses and names listed in the request from 0x010 to 0x030, on 4-byte steps. | - | simulation | p5_async_fifo_bench.test_reset_defaults (tag): pass | pass | - |
| **REQ-19** CTRL bit 0 is RUN. | - | simulation | p5_async_fifo_bench.test_ctrl_bits_and_led (tag): pass | pass | - |
| **REQ-20** CTRL bit 1 is SLOW_READ. | - | simulation | p5_async_fifo_bench.test_ctrl_bits_and_led (tag): pass | pass | - |
| **REQ-21** CTRL bit 2 is CLEAR, self-clearing. | - | simulation | p5_async_fifo_bench.test_ctrl_bits_and_led (tag): pass; p5_async_fifo_bench.test_clear_semantics (tag): pass | pass | - |
| **REQ-22** CTRL bit 3 is INJECT, self-clearing. | - | simulation | p5_async_fifo_bench.test_ctrl_bits_and_led (tag): pass; p5_async_fifo_bench.test_inject (tag): pass | pass | - |
| **REQ-23** CLEAR written while RUN is 0 restarts all counters from 0. | - | simulation | p5_async_fifo_bench.test_clear_semantics (tag): pass; p5_async_fifo_bench.test_occ_max (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_clear_semantics (replan formal->simulation): pass | pass |  |
| **REQ-24** CLEAR written while RUN is 0 restarts both sequences from the seed. | - | simulation | p5_async_fifo_bench.test_clear_semantics (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_clear_semantics (replan formal->simulation): pass | pass |  |
| **REQ-25** CLEAR written while RUN is 0 empties the FIFO. | - | simulation | p5_async_fifo_bench.test_clear_semantics (tag): pass; p5_async_fifo_bench.test_reset_async (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-26** A CLEAR written while RUN is 1 is ignored. | - | simulation | p5_async_fifo_bench.test_clear_semantics (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_clear_semantics (replan formal->simulation): pass | pass |  |
| **REQ-27** A CLEAR written while RUN is 1 has no effect on counters, sequences or FIFO. | - | simulation | p5_async_fifo_bench.test_clear_semantics (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_clear_semantics (replan formal->simulation): pass | pass |  |
| **REQ-28** INJECT self-clears after the single flip. | - | simulation | p5_async_fifo_bench.test_inject (tag): pass | pass | - |
| **REQ-29** RUN 1 to 0 stops the writer before the reader stops. | - | simulation | p5_async_fifo_bench.test_run_fast_counts (tag): pass; p5_async_fifo_bench.test_run_stop_restart (tag): pass | pass | - |
| **REQ-30** After RUN 1 to 0 the reader keeps reading until the FIFO is empty. | - | simulation | p5_async_fifo_bench.test_slow_read_full_stall (tag): pass; p5_async_fifo_bench.test_run_stop_restart (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-31** The counters keep their values after RUN 1 to 0 until CLEAR. | - | simulation | p5_async_fifo_bench.test_clear_semantics (tag): pass; p5_async_fifo_bench.test_run_stop_restart (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-32** RUN 0 to 1 starts both sequences from the seed 0x7FFFFFFF. | - | simulation | p5_async_fifo_bench.test_run_stop_restart (tag): pass; p5_async_fifo_bench.test_reset_async (tag): pass | pass | - |
| **REQ-33** OCC_MAX is the maximum FIFO occupancy since CLEAR, measured on the writer side. | - | simulation | p5_async_fifo_bench.test_run_fast_counts (tag): pass; p5_async_fifo_bench.test_slow_read_full_stall (tag): pass; p5_async_fifo_bench.test_clear_semantics (tag): pass; p5_async_fifo_bench.test_occ_max (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-34** OCC_MAX is a conservative measure, never lower than the true occupancy. | - | simulation | p5_async_fifo_bench.test_occ_max (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_occ_max (replan formal->simulation): pass | pass |  |
| **REQ-35** OCC_MAX has no bound stated by the spec other than the FIFO depth of 512 words. | - | simulation | p5_async_fifo_bench.test_run_fast_counts (tag): pass; p5_async_fifo_bench.test_slow_read_full_stall (tag): pass; p5_async_fifo_bench.test_occ_max (tag): pass | pass | - |
| **REQ-36** WORDS_W, WORDS_R, DATA_ERRS, OVERFLOWS, UNDERFLOWS, STALL_W, OCC_MAX are read-only. | - | simulation | p5_async_fifo_bench.test_reset_defaults (tag): pass; p5_async_fifo_bench.test_register_bus (tag): pass; p5_async_fifo_bench.test_snapshot_semantics (tag): pass | pass | - |
| **REQ-37** Reads of 0x014 to 0x02C return the snapshot values. | - | simulation | p5_async_fifo_bench.test_run_fast_counts (tag): pass; p5_async_fifo_bench.test_snapshot_semantics (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-38** SNAPSHOT is write-only. | - | simulation | p5_async_fifo_bench.test_register_bus (tag): pass; p5_async_fifo_bench.test_snapshot_semantics (tag): pass | pass | - |
| **REQ-39** Any write to SNAPSHOT latches 0x014 to 0x02C. | - | simulation | p5_async_fifo_bench.test_snapshot_semantics (tag): pass | pass | - |
| **REQ-40** A 10 minute run with a snapshot every 10 seconds shows 0 data errors, 0 overflows, 0 underflows. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-41** In that run the WORDS_W increase between snapshots equals the 25 MHz clock rate less the STALL_W increase. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-42** The build has CDC constraints between clk_c3, clk_gt, the bus clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-43** The timing report shows the CDC constraints. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-44** data/jtag_bus.sv is instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-45** The design uses the register port h_we, h_re, h_addr[11:0], h_wdata[31:0], h_rdata[31:0] in the clock domain of clk. | - | simulation | p5_async_fifo_bench.test_register_bus (tag): pass | pass | - |
| **REQ-46** A write takes effect the clock after h_we. | - | simulation | p5_async_fifo_bench.test_register_bus (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_register_bus (replan formal->simulation): pass | pass |  |
| **REQ-47** h_rdata shows the addressed register within 2 clocks after h_re. | - | simulation | p5_async_fifo_bench.test_register_bus (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_register_bus (replan formal->simulation): pass | pass |  |
| **REQ-48** h_rdata holds the value until the next h_re. | - | simulation | p5_async_fifo_bench.test_register_bus (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_register_bus (replan formal->simulation): pass | pass |  |
| **REQ-49** Unmapped addresses read 0. | - | simulation | p5_async_fifo_bench.test_register_bus (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_register_bus (replan formal->simulation): pass | pass |  |
| **REQ-50** Unmapped addresses ignore writes. | - | simulation | p5_async_fifo_bench.test_register_bus (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_register_bus (replan formal->simulation): pass | pass |  |
| **REQ-51** Register 0x000 ID reads 0x20950001. | - | simulation | p5_async_fifo_bench.test_reset_defaults (tag): pass; p5_async_fifo_bench.test_register_bus (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-52** Register 0x004 BUILD reads the USR_ACCESSE2 word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-53** Register 0x008 SCRATCH reads back the 32 bits written. | - | simulation | p5_async_fifo_bench.test_register_bus (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_register_bus (replan formal->simulation): pass | pass |  |
| **REQ-54** Register 0x008 SCRATCH resets to 0. | - | simulation | p5_async_fifo_bench.test_reset_defaults (tag): pass; p5_async_fifo_bench.test_register_bus (tag): pass; p5_async_fifo_bench.test_reset_async (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_reset_defaults (replan formal->simulation): pass | pass |  |
| **REQ-55** The two user LEDs are the output port led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-56** The 25 MHz clock is taken from pin C3. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-57** sfp_tx_disable is 1 at all times. | - | simulation | p5_async_fifo_bench.test_reset_defaults (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-58** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-59** The top-level module is p5_async_fifo_top in rtl/p5_async_fifo_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-60** The register-port core is the module p5_async_fifo_core in rtl/p5_async_fifo_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-61** The core has an active-high rst input. | - | simulation | p5_async_fifo_bench.test_reset_defaults (tag): pass; p5_async_fifo_bench.test_reset_async (tag): pass | pass | - |
| **REQ-62** rst asserts asynchronously. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | simulation | p5_async_fifo_bench.test_reset_async (tag): pass | pass |  |
| **REQ-63** rst releases synchronously in each clock domain. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | simulation | p5_async_fifo_bench.test_reset_async (tag): pass | pass |  |

Artefacts: 12 (12 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T17:48:31Z: text changed none; evidence changed none; stale none; added none; removed none.
