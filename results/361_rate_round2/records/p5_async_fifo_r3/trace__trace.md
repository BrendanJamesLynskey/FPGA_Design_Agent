# Traceability matrix: p5_async_fifo_r3

Generated 2026-12-25T07:50:41Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `dd32368c173e` (dirty tree); knowledge-bank pin `eaf6794`; 32 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The writer runs on the 25 MHz clk_25 (C3 pin). | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-02** The reader runs on the 156.25 MHz gt_refclk (MGTREFCLK0). | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-03** The build constraints declare clk_25 asynchronous to gt_refclk. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-04** An asynchronous FIFO of 512 words of 32 bits sits between the writer and the reader. | - | simulation | bench_p5_async_fifo.test_fast_run_counts (tag): pass; bench_p5_async_fifo.test_slow_read_fill_stall (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-05** The writer emits 32-bit words of PRBS-31 (x^31 + x^28 + 1, 32 new bits per word) from seed 0x7FFFFFFF, one word per clk_25 clock while RUN is 1 with the FIFO not full. | - | simulation | bench_p5_async_fifo.test_fast_run_counts (tag): pass; bench_p5_async_fifo.test_slow_read_fill_stall (tag): pass; bench_p5_async_fifo.test_prbs_probe (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
| **REQ-06** The reader pops a word on each gt_refclk clock where the FIFO is not empty while RUN is 1. | - | simulation | bench_p5_async_fifo.test_fast_run_counts (tag): pass; bench_p5_async_fifo.test_slow_read_fill_stall (tag): pass; bench_p5_async_fifo.test_run_restart_and_drain (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-54** The reader compares each popped word with its own PRBS-31 copy started from seed 0x7FFFFFFF. | - | simulation | bench_p5_async_fifo.test_fast_run_counts (tag): pass; bench_p5_async_fifo.test_inject (tag): pass; bench_p5_async_fifo.test_prbs_probe (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-07** WORDS_W, WORDS_R, DATA_ERRS, OVERFLOWS, UNDERFLOWS, STALL_W and OCC_MAX are 32-bit counters that wrap at 2^32 with no flag. | - | simulation | bench_p5_async_fifo.test_fast_run_counts (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
| **REQ-08** OVERFLOWS counts each write while the FIFO is full. | - | simulation | bench_p5_async_fifo.test_fast_run_counts (tag): pass; bench_p5_async_fifo.test_slow_read_fill_stall (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p5_async_fifo.test_slow_read_fill_stall (replan formal->simulation): pass | pass |  |
| **REQ-09** OVERFLOWS reads 0 in every snapshot of a correct run. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-10** UNDERFLOWS counts each read while the FIFO is empty. | - | simulation | bench_p5_async_fifo.test_fast_run_counts (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p5_async_fifo.test_fast_run_counts (replan formal->simulation): pass | pass |  |
| **REQ-11** UNDERFLOWS reads 0 in every snapshot of a correct run. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-12** STALL_W adds 1 for each clk_25 clock with RUN 1 and the FIFO full. | - | simulation | bench_p5_async_fifo.test_slow_read_fill_stall (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
| **REQ-13** With SLOW_READ set the reader pops at most one word every 8 gt_refclk clocks. | - | simulation | bench_p5_async_fifo.test_slow_read_fill_stall (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-14** With SLOW_READ set the FIFO fills until the writer is held off, so STALL_W increases. | - | simulation | bench_p5_async_fifo.test_slow_read_fill_stall (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** INJECT flips bit 0 of exactly one received word before the check. | - | simulation | bench_p5_async_fifo.test_inject (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** An INJECT flip adds exactly 1 to DATA_ERRS. | - | simulation | bench_p5_async_fifo.test_inject (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** INJECT clears itself after one flipped word. | - | simulation | bench_p5_async_fifo.test_inject (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
| **REQ-18** A write of any value to SNAPSHOT latches WORDS_W to OCC_MAX at one instant. | - | simulation | bench_p5_async_fifo.test_snapshot (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** Reads of 0x014 to 0x02C return the latched set until the next SNAPSHOT write. | - | simulation | bench_p5_async_fifo.test_counter_regs_write_ignored (tag): pass; bench_p5_async_fifo.test_snapshot (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-20** CTRL at 0x010 is RW with bit 0 RUN, bit 1 SLOW_READ, bit 2 CLEAR, bit 3 INJECT. | - | simulation | bench_p5_async_fifo.test_register_file (tag): pass | pass | - |
| **REQ-21** CTRL resets to 0. | - | simulation | bench_p5_async_fifo.test_smoke_reset_values (tag): pass; bench_p5_async_fifo.test_reset_mid_run (tag): pass | pass | - |
| **REQ-22** CLEAR written while RUN is 0 zeroes all counters. | - | simulation | bench_p5_async_fifo.test_clear_semantics (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
| **REQ-23** CLEAR written while RUN is 0 restarts both PRBS sequences from the seed. | - | simulation | bench_p5_async_fifo.test_clear_semantics (tag): pass | pass | - |
| **REQ-24** CLEAR reads back as 0 after it is written. | - | simulation | bench_p5_async_fifo.test_register_file (tag): pass; bench_p5_async_fifo.test_clear_semantics (tag): pass | pass | - |
| **REQ-25** CLEAR written while RUN is 1 is ignored. | - | simulation | bench_p5_async_fifo.test_clear_semantics (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
| **REQ-26** Each RUN 0 to 1 transition restarts both sequences from the seed. | - | simulation | bench_p5_async_fifo.test_run_restart_and_drain (tag): pass; bench_p5_async_fifo.test_prbs_probe (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
| **REQ-27** When RUN is cleared the writer stops first. | - | simulation | bench_p5_async_fifo.test_run_restart_and_drain (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
| **REQ-28** After RUN is cleared the reader keeps reading until the FIFO is empty. | - | simulation | bench_p5_async_fifo.test_run_restart_and_drain (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
| **REQ-29** OCC_MAX is measured on the writer side as the maximum FIFO occupancy seen from the writer side since CLEAR. | - | simulation | bench_p5_async_fifo.test_slow_read_fill_stall (tag): pass; bench_p5_async_fifo.test_clear_semantics (tag): pass | pass | - |
| **REQ-30** A write to WORDS_W, WORDS_R, DATA_ERRS, OVERFLOWS, UNDERFLOWS, STALL_W or OCC_MAX changes nothing. | - | simulation | bench_p5_async_fifo.test_counter_regs_write_ignored (tag): pass | pass | - |
| **REQ-31** Over a 10 minute run with a snapshot every 10 seconds, DATA_ERRS reads 0 in every snapshot. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-32** Over a 10 minute run with SLOW_READ 0, the WORDS_W increase between snapshots equals 25 million per second within the FIFO depth of 512 words. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-33** The build applies asynchronous clock-group or max-delay constraints on every clock crossing. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-34** The build delivers the CDC report. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-35** The core has an active-high rst port. | - | simulation | bench_p5_async_fifo.test_smoke_reset_values (tag): pass; bench_p5_async_fifo.test_reset_mid_run (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-36** A reset asserts asynchronously in each clock domain. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-37** A reset releases synchronously in each clock domain. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | formal | bench_p5_async_fifo.test_reset_mid_run (replan formal->simulation): pass | pass |  |
| **REQ-52** RUN, SLOW_READ, all counters, both PRBS sequences and the FIFO state use asynchronous assert and synchronous release of rst in each clock domain. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-53** Reset clears RUN and SLOW_READ to 0, zeroes all counters, sets both sequences to seed 0x7FFFFFFF and empties the FIFO. | - | simulation | bench_p5_async_fifo.test_smoke_reset_values (tag): pass; bench_p5_async_fifo.test_reset_mid_run (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
| **REQ-38** The design uses data/jtag_bus.sv unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-39** The register port is in the clock domain of the clk input of jtag_bus. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-40** A write takes effect 1 clock after h_we. | - | simulation | bench_p5_async_fifo.test_register_timing (tag): pass; bench_p5_async_fifo.test_reset_mid_run (tag): pass | pass | - |
|  |  | formal | bench_p5_async_fifo.test_register_timing (replan formal->simulation): pass | pass |  |
| **REQ-41** h_rdata shows the addressed register within 2 clocks after h_re. | - | simulation | bench_p5_async_fifo.test_register_timing (tag): pass | pass | - |
|  |  | formal | bench_p5_async_fifo.test_register_timing (replan formal->simulation): pass | pass |  |
| **REQ-42** h_rdata holds the addressed value after it is shown. | - | simulation | bench_p5_async_fifo.test_register_timing (tag): pass | pass | - |
|  |  | formal | bench_p5_async_fifo.test_register_timing (replan formal->simulation): pass | pass |  |
| **REQ-43** An unmapped address reads 0. | - | simulation | bench_p5_async_fifo.test_register_file (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p5_async_fifo.test_register_file (replan formal->simulation): pass | pass |  |
| **REQ-44** A write to an unmapped address changes nothing. | - | simulation | bench_p5_async_fifo.test_register_file (tag): pass | pass | - |
|  |  | formal | bench_p5_async_fifo.test_register_file (replan formal->simulation): pass | pass |  |
| **REQ-45** Register ID at 0x000 reads 0x20950001. | - | simulation | bench_p5_async_fifo.test_smoke_reset_values (tag): pass; bench_p5_async_fifo.test_register_file (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-46** Register BUILD at 0x004 reads the USR_ACCESSE2 word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-47** Register SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | bench_p5_async_fifo.test_register_file (tag): pass; bench_p5_async_fifo.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-48** Register SCRATCH resets to 0. | - | simulation | bench_p5_async_fifo.test_smoke_reset_values (tag): pass; bench_p5_async_fifo.test_register_file (tag): pass; bench_p5_async_fifo.test_reset_mid_run (tag): pass | pass | - |
| **REQ-49** The two user LEDs are led[1:0] on the board pins. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-50** sfp_tx_disable is driven to 1 at all times. | - | simulation | bench_p5_async_fifo.test_smoke_reset_values (tag): pass; bench_p5_async_fifo.test_pins_leds (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-51** No GT transceiver channel is used. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 15 (15 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-25T07:49:04Z: text changed none; evidence changed none; stale none; added none; removed none.
