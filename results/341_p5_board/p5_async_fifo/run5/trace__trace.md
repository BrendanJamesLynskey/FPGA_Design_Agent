# Traceability matrix: p5_async_fifo_r5

Generated 2026-12-19T18:32:12Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `be24785b74b9` (dirty tree); knowledge-bank pin `eaf6794`; 27 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The writer runs on the 25 MHz C3 clock clk_25 | - | analysis | post_route:setup (testplan proof): fail | fail | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-02** The reader runs on the 156.25 MHz SFP+ MGTREFCLK0 clock through the GT reference clock buffer | - | analysis | post_route:setup (testplan proof): fail | fail | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-03** An asynchronous FIFO of 512 words of 32 bits joins the writer clock to the reader clock | - | simulation | p5_async_fifo_bench.test_fast_stream (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-04** The writer emits the PRBS-31 sequence x^31 + x^28 + 1 with 32 new bits per word from seed 0x7FFFFFFF | - | simulation | p5_async_fifo_bench.test_fast_stream (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-05** While RUN is 1 with the FIFO not full the writer writes one word on every writer clock | - | simulation | p5_async_fifo_bench.test_fast_stream (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** The reader takes a word whenever the FIFO is not empty | - | simulation | p5_async_fifo_bench.test_fast_stream (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** The reader compares each word with its own PRBS-31 copy started from seed 0x7FFFFFFF when RUN begins | - | simulation | p5_async_fifo_bench.test_fast_stream (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass; p5_async_fifo_bench.test_clear (testplan proof): pass | pass | - |
| **REQ-08** WORDS_W counts words written | - | simulation | p5_async_fifo_bench.test_fast_stream (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-09** WORDS_R counts words read with a check | - | simulation | p5_async_fifo_bench.test_fast_stream (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-10** DATA_ERRS counts mismatched words | - | simulation | p5_async_fifo_bench.test_fast_stream (tag): pass; p5_async_fifo_bench.test_inject (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** OVERFLOWS counts writes while the FIFO is full | - | simulation | p5_async_fifo_bench.test_fast_stream (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_slow_read_fill (replan formal->simulation): pass | pass |  |
| **REQ-12** UNDERFLOWS counts reads while the FIFO is empty | - | simulation | p5_async_fifo_bench.test_fast_stream (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_slow_read_fill (replan formal->simulation): pass | pass |  |
| **REQ-13** OVERFLOWS stays 0 in normal operation | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-14** UNDERFLOWS stays 0 in normal operation | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-15** STALL_W counts each writer clock in which the FIFO is full | - | simulation | p5_async_fifo_bench.test_fast_stream (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-16** OCC_MAX holds the highest FIFO fill seen in words | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_snapshot_atomic (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-17** With SLOW_READ set the reader takes at most one word in 8 reader clocks | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** With SLOW_READ set the FIFO fills to 512 words, then STALL_W grows | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** Setting INJECT flips one bit of exactly one received word before the check so DATA_ERRS rises by 1 | - | simulation | p5_async_fifo_bench.test_inject (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-20** INJECT self-clears after the flipped word | - | simulation | p5_async_fifo_bench.test_inject (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-21** A write to SNAPSHOT latches all seven counters at one instant | - | simulation | p5_async_fifo_bench.test_snapshot_atomic (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_snapshot_atomic (replan formal->simulation): pass | pass |  |
| **REQ-22** Reads of 0x014 to 0x02C return the latched values | - | simulation | p5_async_fifo_bench.test_snapshot_atomic (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_snapshot_atomic (replan formal->simulation): pass | pass |  |
| **REQ-23** All counters are 32 bits wide | - | simulation | p5_async_fifo_bench.test_counter_width (tag): pass | pass | - |
| **REQ-24** All counters wrap modulo 2^32 | - | simulation | p5_async_fifo_bench.test_counter_width (tag): pass | pass | - |
| **REQ-25** CTRL at 0x010 holds RUN in bit 0, SLOW_READ in bit 1, CLEAR in bit 2, INJECT in bit 3 | - | simulation | p5_async_fifo_bench.test_ctrl_register_bits (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-26** CLEAR written while RUN is 0 zeroes all counters | - | simulation | p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-27** CLEAR written while RUN is 0 restarts both sequences from the seed | - | simulation | p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-28** CLEAR reads back 0 after it is written | - | simulation | p5_async_fifo_bench.test_ctrl_register_bits (tag): pass; p5_async_fifo_bench.test_clear (tag): pass | pass | - |
| **REQ-29** CLEAR written while RUN is 1 has no effect | - | simulation | p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-30** After a 10 minute run with a snapshot every 10 seconds DATA_ERRS equals 0 | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-31** After a 10 minute run with a snapshot every 10 seconds WORDS_W advances at 25 million words per second | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-32** The build declares clk_w and clk_r as asynchronous clock groups | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-33** The build applies max-delay datapath-only to the gray pointer crossings | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-34** The CDC report is delivered | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-35** data/jtag_bus.sv is used unchanged | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-36** The register port of jtag_bus is driven with clk = clk_25 | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-37** All registers are 32 bits on 4-byte address steps | - | simulation | p5_async_fifo_bench.test_reset_and_common_registers (tag): pass; p5_async_fifo_bench.test_unmapped_and_ro_writes (tag): pass | pass | - |
| **REQ-38** A register write takes effect 1 clock after h_we | - | simulation | p5_async_fifo_bench.test_register_bus_timing (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_register_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-39** h_rdata shows the addressed register within 2 clocks after h_re | - | simulation | p5_async_fifo_bench.test_reset_and_common_registers (tag): pass; p5_async_fifo_bench.test_register_bus_timing (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_register_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-40** h_rdata holds the value until the next h_re | - | simulation | p5_async_fifo_bench.test_reset_and_common_registers (tag): pass; p5_async_fifo_bench.test_register_bus_timing (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_register_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-41** Unmapped addresses read 0 | - | simulation | p5_async_fifo_bench.test_unmapped_and_ro_writes (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_unmapped_and_ro_writes (replan formal->simulation): pass | pass |  |
| **REQ-42** Writes to unmapped addresses are ignored | - | simulation | p5_async_fifo_bench.test_unmapped_and_ro_writes (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_unmapped_and_ro_writes (replan formal->simulation): pass | pass |  |
| **REQ-43** ID at 0x000 reads 0x20950001 | - | simulation | p5_async_fifo_bench.test_reset_and_common_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-44** BUILD at 0x004 reads the USR_ACCESSE2 word | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-45** SCRATCH at 0x008 reads back the written 32-bit value | - | simulation | p5_async_fifo_bench.test_reset_and_common_registers (tag): pass; p5_async_fifo_bench.test_register_bus_timing (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-46** SCRATCH resets to 0 | - | simulation | p5_async_fifo_bench.test_reset_and_common_registers (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-47** The two user LEDs are driven on led[1:0] | - | simulation | p5_async_fifo_bench.test_reset_and_common_registers (tag): pass; p5_async_fifo_bench.test_ctrl_register_bits (tag): pass; p5_async_fifo_bench.test_inject (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-48** sfp_tx_disable is driven to 1 at all times | - | simulation | p5_async_fifo_bench.test_reset_and_common_registers (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_reset_and_common_registers (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-49** The design uses no GT transceiver channel | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-50** The only GT primitive in the design is the GT reference clock buffer | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 11 (11 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-01:analysis=fail, REQ-02:analysis=fail, REQ-32:analysis=fail, REQ-33:analysis=fail, REQ-34:analysis=fail, REQ-36:analysis=fail (REQ-01:analysis: post_route:setup gate post_route:setup = None \| REQ-02:analysis: post_route:setup gate post_route:setup = None \| REQ-32:analysis: post_route:setup gate post_route:setup = None \| REQ-33:analysis: post_route:setup gate post_route:setup = None \| REQ-34:analysis: post_route:setup gate post_route:setup = None \| REQ-36:analysis: post_route:setup gate post_route:setup = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-19T18:32:12Z: text changed none; evidence changed none; stale none; added none; removed none.
