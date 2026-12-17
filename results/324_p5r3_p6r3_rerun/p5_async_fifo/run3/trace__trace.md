# Traceability matrix: p5_async_fifo_r3

Generated 2026-12-17T10:48:34Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: computed record; flow commit `92bebf226cc3`; knowledge-bank pin `eaf6794`; 22 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Register 0x000 reads 0x20950001 | - | simulation | p5_async_fifo_r3_bench.test_reset_values (tag): pass; p5_async_fifo_r3_bench.test_scratch_rw (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** Register 0x004 reads the USR_ACCESSE2 word of the bitstream | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** Register 0x008 reads back the value written to it | - | simulation | p5_async_fifo_r3_bench.test_scratch_rw (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** Register 0x008 reads 0 after start-up | - | simulation | p5_async_fifo_r3_bench.test_reset_values (tag): pass; p5_async_fifo_r3_bench.test_scratch_rw (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** Reading an unmapped address returns 0 | - | simulation | p5_async_fifo_r3_bench.test_unmapped_addresses (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** Writing an unmapped address changes no register | - | simulation | p5_async_fifo_r3_bench.test_scratch_rw (tag): pass; p5_async_fifo_r3_bench.test_unmapped_addresses (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** h_rdata shows the addressed register within 2 clocks of h_re | - | simulation | p5_async_fifo_r3_bench.test_read_latency_hold (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r3_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-08** h_rdata holds its value until the next h_re | - | simulation | p5_async_fifo_r3_bench.test_read_latency_hold (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r3_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-09** The writer produces PRBS-31 x^31 + x^28 + 1, 32 new bits per word, from seed 0x7FFFFFFF | - | simulation | p5_async_fifo_r3_bench.test_run_fast_reader (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-10** With RUN = 1 the writer writes one word on each writer clock in which the FIFO is not full | - | simulation | p5_async_fifo_r3_bench.test_run_fast_reader (tag): pass; p5_async_fifo_r3_bench.test_stop_resume (tag): pass; p5_async_fifo_r3_bench.test_slow_read_full (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** STALL_W increments by 1 on each writer clock in which RUN is 1 with the FIFO full | - | simulation | p5_async_fifo_r3_bench.test_slow_read_full (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-12** The reader checks every word read against its own PRBS-31 copy started from the same seed at RUN | - | simulation | p5_async_fifo_r3_bench.test_run_fast_reader (tag): pass; p5_async_fifo_r3_bench.test_stop_resume (tag): pass; p5_async_fifo_r3_bench.test_slow_read_full (tag): pass; p5_async_fifo_r3_bench.test_inject (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** With SLOW_READ = 1 the reader takes one word per 8 reader clocks | - | simulation | p5_async_fifo_r3_bench.test_slow_read_full (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-14** INJECT flips one bit of exactly one received word | - | simulation | p5_async_fifo_r3_bench.test_inject (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** An INJECT of one word increases DATA_ERRS by exactly 1 | - | simulation | p5_async_fifo_r3_bench.test_inject (tag): pass; p5_async_fifo_r3_bench.test_leds (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** INJECT reads back as 0 after being written | - | simulation | p5_async_fifo_r3_bench.test_inject (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-17** CLEAR reads back as 0 after being written | - | simulation | p5_async_fifo_r3_bench.test_clear (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-18** CLEAR written while RUN is 0 zeroes all counters | - | simulation | p5_async_fifo_r3_bench.test_clear (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-19** CLEAR written while RUN is 0 restarts both PRBS sequences from the seed | - | simulation | p5_async_fifo_r3_bench.test_clear (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-20** CLEAR written while RUN is 1 changes no counter | - | simulation | p5_async_fifo_r3_bench.test_clear (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-21** A write to 0x030 latches all seven counters at one instant | - | simulation | p5_async_fifo_r3_bench.test_random_traffic (tag): pass; p5_async_fifo_r3_bench.test_slow_read_full (testplan proof): pass | pass | - |
|  |  | formal | p5_async_fifo_r3_bench.test_slow_read_full (replan formal->simulation): pass | pass |  |
| **REQ-22** All counters wrap at 32 bits | - | simulation | p5_async_fifo_r3_bench.test_counter_wrap (tag): pass | pass | - |
| **REQ-23** OVERFLOWS stays 0 during a 10-minute run | - | formal | p5_async_fifo_r3_bench.test_slow_read_full (replan formal->simulation): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** UNDERFLOWS stays 0 during a 10-minute run | - | formal | p5_async_fifo_r3_bench.test_run_fast_reader (replan formal->simulation): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** DATA_ERRS stays 0 during a 10-minute run without INJECT | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-26** OCC_MAX never exceeds 512 | - | simulation | p5_async_fifo_r3_bench.test_run_fast_reader (tag): pass; p5_async_fifo_r3_bench.test_slow_read_full (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r3_bench.test_slow_read_full (replan formal->simulation): pass | pass |  |
| **REQ-27** WORDS_W advances at the 25 MHz writer clock rate when the FIFO never fills | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-28** sfp_tx_disable is 1 at all times | - | simulation | p5_async_fifo_r3_bench.test_reset_values (tag): pass; p5_async_fifo_r3_bench.test_run_fast_reader (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r3_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29** No GT transceiver channel is instantiated | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-30** The constraints declare clk_wr versus clk_rd as asynchronous clock groups | - | analysis | post_route:timing_methodology (testplan proof): fail | fail | - |
| **REQ-31** The CDC report shows no unsafe crossing | - | analysis | post_route:cdc (testplan proof): fail | fail | - |
| **REQ-32** Timing is met with WNS >= 0 on clk_wr | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-33** Timing is met with WNS >= 0 on clk_rd | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-34** data/jtag_bus.sv is used unchanged | - | analysis | post_synth:sources_unchanged (testplan proof): fail | fail | - |

Artefacts: 12 (12 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-29:analysis=fail, REQ-30:analysis=fail, REQ-31:analysis=fail, REQ-32:analysis=fail, REQ-33:analysis=fail, REQ-34:analysis=fail (REQ-29:analysis: post_synth:post_synth_resources_in_range gate post_synth:post_synth_resources_in_range = None \| REQ-30:analysis: post_route:timing_methodology gate post_route:timing_methodology = None \| REQ-31:analysis: post_route:cdc gate post_route:cdc = None \| REQ-32:analysis: post_route:setup gate post_route:setup = None \| REQ-33:analysis: post_route:setup gate post_route:setup = None \| REQ-34:analysis: post_synth:sources_unchanged gate post_synth:sources_unchanged = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-17T10:48:33Z: text changed none; evidence changed none; stale none; added none; removed none.
