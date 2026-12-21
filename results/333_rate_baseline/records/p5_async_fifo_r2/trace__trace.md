# Traceability matrix: p5_async_fifo_r2

Generated 2026-12-21T09:54:47Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `c8db96538205` (dirty tree); knowledge-bank pin `eaf6794`; 27 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The writer logic runs on the 25 MHz C3 clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-02** The reader logic runs on the 156.25 MHz MGTREFCLK0 clock through a GT reference clock buffer. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-03** The writer clock domain is asynchronous to the reader clock domain. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-35** The FIFO is 512 words deep. | - | simulation | p5_async_fifo_bench.test_fast_reader_run (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-36** The FIFO is 32 bits wide. | - | simulation | p5_async_fifo_bench.test_fast_reader_run (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-04** While RUN is 1 and the FIFO is not full, the writer writes one PRBS-31 word (x^31 + x^28 + 1) on every writer clock. | - | simulation | p5_async_fifo_bench.test_fast_reader_run (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-05** Each PRBS-31 word takes 32 new bits of the sequence. | - | simulation | p5_async_fifo_bench.test_fast_reader_run (tag): pass | pass | - |
| **REQ-37** The PRBS-31 sequence starts from the seed 0x7FFFFFFF. | - | simulation | p5_async_fifo_bench.test_fast_reader_run (tag): pass; p5_async_fifo_bench.test_async_reset (testplan proof): pass | pass | - |
| **REQ-06** The reader pops a word on each reader clock in which the FIFO is not empty and compares it with its own PRBS-31 copy started from seed 0x7FFFFFFF when RUN begins. | - | simulation | p5_async_fifo_bench.test_fast_reader_run (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** WORDS_W counts words written, WORDS_R counts words read and checked, DATA_ERRS counts mismatched words. | - | simulation | p5_async_fifo_bench.test_fast_reader_run (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_inject (tag): pass; p5_async_fifo_bench.test_snapshot_atomic (tag): pass; p5_async_fifo_bench.test_counter_wrap (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** OVERFLOWS counts writes while full and stays 0 in every run. | - | simulation | p5_async_fifo_bench.test_fast_reader_run (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_slow_read_fill (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests:soak_10min (testplan proof): pending | pending |  |
| **REQ-09** UNDERFLOWS counts reads while empty and stays 0 in every run. | - | simulation | p5_async_fifo_bench.test_fast_reader_run (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_fast_reader_run (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests:soak_10min (testplan proof): pending | pending |  |
| **REQ-10** STALL_W counts writer clocks held off by a full FIFO. | - | simulation | p5_async_fifo_bench.test_fast_reader_run (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_snapshot_atomic (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** OCC_MAX holds the highest FIFO fill seen, in words, and never exceeds 512. | - | simulation | p5_async_fifo_bench.test_fast_reader_run (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_slow_read_fill (replan formal->simulation): pass | pass |  |
| **REQ-12** With SLOW_READ=1 the reader takes one word in eight reader clocks, so the FIFO fills and STALL_W increases. | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests:slow_read (testplan proof): pending | pending |  |
| **REQ-13** INJECT flips one bit of exactly one received word before the check, so DATA_ERRS increases by exactly 1. | - | simulation | p5_async_fifo_bench.test_inject (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests:inject (testplan proof): pending | pending |  |
| **REQ-14** A write to SNAPSHOT latches all seven counters on the same clock. | - | simulation | p5_async_fifo_bench.test_snapshot_atomic (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_snapshot_atomic (replan formal->simulation): pass | pass |  |
| **REQ-15** All counters wrap at 32 bits. | - | simulation | p5_async_fifo_bench.test_snapshot_atomic (tag): pass; p5_async_fifo_bench.test_counter_wrap (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_counter_wrap (replan formal->simulation): pass | pass |  |
| **REQ-16** The registers from 0x010 follow the register map of this spec with 32-bit width at the given offsets. | - | simulation | p5_async_fifo_bench.test_reset_and_identity (tag): pass; p5_async_fifo_bench.test_unmapped_and_ro_writes (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass; p5_async_fifo_bench.test_fast_reader_run (testplan proof): pass | pass | - |
| **REQ-17** CTRL bit 0 is RUN, bit 1 is SLOW_READ, bit 2 is CLEAR, bit 3 is INJECT. | - | simulation | p5_async_fifo_bench.test_fast_reader_run (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_inject (tag): pass; p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-18** CLEAR self-clears after it is written. | - | simulation | p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-53** CLEAR written while RUN is 0 restarts all counters to 0 with both sequences at the seed. | - | simulation | p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-19** CLEAR written while RUN is 1 has no effect on counters or sequences. | - | simulation | p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-20** INJECT self-clears after causing one flipped word. | - | simulation | p5_async_fifo_bench.test_inject (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-21** WORDS_W advances at 25 million per second over a 10 minute run when the FIFO is never full. | - | hardware | uart_tests:soak_10min (testplan proof): pending | pending | - |
| **REQ-38** WORDS_R advances at the same rate as WORDS_W over a 10 minute run when the FIFO is never full. | - | hardware | uart_tests:soak_10min (testplan proof): pending | pending | - |
| **REQ-22** DATA_ERRS, OVERFLOWS, UNDERFLOWS read 0 after a 10 minute run with a snapshot every 10 seconds. | - | hardware | uart_tests:soak_10min (testplan proof): pending | pending | - |
| **REQ-23** The build applies asynchronous clock groups between clk_25, gt_refclk, tck. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-39** The build applies datapath-only max delay on every crossing. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-40** The CDC report is shown with no unsafe crossing. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-24** The design reaches the PC through data/jtag_bus.sv, used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-25** The register port has h_we, h_re, h_addr[11:0], h_wdata[31:0], h_rdata[31:0] in the domain of clk, with rst held for a few clocks at start. | - | simulation | p5_async_fifo_bench.test_reset_and_identity (tag): pass; p5_async_fifo_bench.test_register_timing (tag): pass | pass | - |
| **REQ-26** A register write takes effect the clock after h_we. | - | simulation | p5_async_fifo_bench.test_register_timing (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_register_timing (replan formal->simulation): pass | pass |  |
| **REQ-27** After h_re, h_rdata shows the addressed register within 2 clocks. | - | simulation | p5_async_fifo_bench.test_register_timing (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_register_timing (replan formal->simulation): pass | pass |  |
| **REQ-41** After h_re, h_rdata holds the value until the next h_re. | - | simulation | p5_async_fifo_bench.test_register_timing (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_register_timing (replan formal->simulation): pass | pass |  |
| **REQ-28** Unmapped addresses read 0. | - | simulation | p5_async_fifo_bench.test_unmapped_and_ro_writes (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-42** Writes to unmapped addresses are ignored. | - | simulation | p5_async_fifo_bench.test_unmapped_and_ro_writes (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-29** ID at 0x000 reads 0x20950001. | - | simulation | p5_async_fifo_bench.test_reset_and_identity (tag): pass | pass | - |
|  |  | hardware | uart_tests:id_build (testplan proof): pending | pending |  |
| **REQ-30** BUILD at 0x004 reads the USR_ACCESS word from the USR_ACCESSE2 primitive. | - | hardware | uart_tests:id_build (testplan proof): pending | pending | - |
| **REQ-31** SCRATCH at 0x008 reads back the value written. | - | simulation | p5_async_fifo_bench.test_register_timing (tag): pass; p5_async_fifo_bench.test_unmapped_and_ro_writes (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-43** SCRATCH resets to 0. | - | simulation | p5_async_fifo_bench.test_reset_and_identity (tag): pass; p5_async_fifo_bench.test_register_timing (tag): pass; p5_async_fifo_bench.test_async_reset (tag): pass | pass | - |
| **REQ-32** The two user LEDs are the output led[1:0]. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-33** sfp_tx_disable, if driven, is 1 at all times. | - | simulation | p5_async_fifo_bench.test_reset_and_identity (tag): pass; p5_async_fifo_bench.test_fast_reader_run (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-34** The design uses no GT transceiver channel, only the GT reference clock buffer. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-44** Reset asserts asynchronously in each clock domain. | - | simulation | p5_async_fifo_bench.test_async_reset (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_async_reset (replan formal->simulation): pass | pass |  |
| **REQ-45** Reset releases synchronously in each clock domain. | - | simulation | p5_async_fifo_bench.test_async_reset (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-46** On reset RUN is 0, SLOW_READ is 0, all counters are 0. | - | simulation | p5_async_fifo_bench.test_reset_and_identity (tag): pass; p5_async_fifo_bench.test_async_reset (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_async_reset (replan formal->simulation): pass | pass |  |
| **REQ-47** On reset both PRBS sequences are at the seed 0x7FFFFFFF. | - | simulation | p5_async_fifo_bench.test_reset_and_identity (tag): pass; p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_async_reset (tag): pass | pass | - |
| **REQ-48** On reset the FIFO is empty. | - | simulation | p5_async_fifo_bench.test_reset_and_identity (tag): pass; p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_async_reset (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_async_reset (replan formal->simulation): pass | pass |  |
| **REQ-49** The design has no reset generated from a 16-cycle power-up counter. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-50** The core rst port is active high. | - | simulation | p5_async_fifo_bench.test_reset_and_identity (tag): pass; p5_async_fifo_bench.test_async_reset (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-51** The top module is named p5_async_fifo_top in rtl/p5_async_fifo_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-52** OCC_MAX is the maximum occupancy seen from the writer side, a conservative measure. | - | simulation | p5_async_fifo_bench.test_fast_reader_run (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |

Artefacts: 11 (11 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T09:53:53Z: text changed none; evidence changed none; stale none; added none; removed none.
