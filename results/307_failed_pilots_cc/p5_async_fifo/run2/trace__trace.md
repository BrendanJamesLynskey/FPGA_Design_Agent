# Traceability matrix: p5_async_fifo_r2

Generated 2026-12-10T07:48:04Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `978700a77b7a` (dirty tree); knowledge-bank pin `eaf6794`; 28 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Register 0x000 reads 0x20950001. | - | simulation | p5_fifo_bench.test_reset_and_ids (tag): pass | pass | - |
|  |  | hardware | jtag_tests:id (testplan proof): pending | pending |  |
| **REQ-02** Register 0x004 reads the USR_ACCESSE2 word of the bitstream. | - | hardware | jtag_tests:build (testplan proof): pending | pending | - |
| **REQ-03** Register 0x008 reads back the written 32-bit value. | - | simulation | p5_fifo_bench.test_scratch_rw (tag): pass; p5_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | jtag_tests:scratch (testplan proof): pending | pending |  |
| **REQ-04** Register 0x008 resets to 0. | - | simulation | p5_fifo_bench.test_reset_and_ids (tag): pass; p5_fifo_bench.test_scratch_rw (tag): pass | pass | - |
|  |  | hardware | jtag_tests:scratch_reset (testplan proof): pending | pending |  |
| **REQ-05** Unmapped addresses read 0. | - | simulation | p5_fifo_bench.test_unmapped_and_ro_writes (tag): pass; p5_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** Writes to unmapped addresses leave every register unchanged. | - | simulation | p5_fifo_bench.test_unmapped_and_ro_writes (tag): pass | pass | - |
| **REQ-07** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | p5_fifo_bench.test_bus_read_window (tag): pass; p5_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_fifo_bench.test_bus_read_window (replan formal->simulation): pass | pass |  |
| **REQ-08** h_rdata holds its value after it shows the addressed register. | - | simulation | p5_fifo_bench.test_bus_read_window (tag): pass | pass | - |
|  |  | formal | p5_fifo_bench.test_bus_read_window (replan formal->simulation): pass | pass |  |
| **REQ-09** The FIFO has 512 words of 32 bits between clk_w at 25 MHz and clk_r at 156.25 MHz. | - | simulation | p5_fifo_bench.test_run_fast_counts (tag): pass; p5_fifo_bench.test_slow_read_fill_stall (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-10** The writer emits PRBS-31 (x^31 + x^28 + 1, 32 bits per word) from seed 0x7FFFFFFF. | - | simulation | p5_fifo_bench.test_reset_and_ids (tag): pass; p5_fifo_bench.test_run_fast_counts (tag): pass | pass | - |
| **REQ-11** The writer writes one word on every clk_w clock while RUN is 1 and the FIFO is not full. | - | simulation | p5_fifo_bench.test_run_fast_counts (tag): pass; p5_fifo_bench.test_stop_resume (tag): pass | pass | - |
| **REQ-12** The reader pops a word on every clk_r clock while RUN is 1 and the FIFO is not empty. | - | simulation | p5_fifo_bench.test_run_fast_counts (tag): pass; p5_fifo_bench.test_slow_read_fill_stall (tag): pass; p5_fifo_bench.test_stop_resume (tag): pass | pass | - |
| **REQ-13** The reader checks each word against its own PRBS-31 copy with the same seed, restarted at RUN start after CLEAR. | - | simulation | p5_fifo_bench.test_reset_and_ids (tag): pass; p5_fifo_bench.test_run_fast_counts (tag): pass; p5_fifo_bench.test_stop_resume (tag): pass; p5_fifo_bench.test_clear (tag): pass | pass | - |
| **REQ-14** DATA_ERRS counts words that mismatch. | - | simulation | p5_fifo_bench.test_run_fast_counts (tag): pass; p5_fifo_bench.test_inject (tag): pass; p5_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-15** OVERFLOWS counts writes while full. | - | simulation | p5_fifo_bench.test_run_fast_counts (tag): pass; p5_fifo_bench.test_slow_read_fill_stall (tag): pass; p5_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_fifo_bench.test_slow_read_fill_stall (replan formal->simulation): pass | pass |  |
| **REQ-16** OVERFLOWS stays 0 during the soak. | - | formal | p5_fifo_bench.test_slow_read_fill_stall (replan formal->simulation): pass | pass | - |
|  |  | hardware | jtag_tests:soak_overflows (testplan proof): pending | pending |  |
| **REQ-17** UNDERFLOWS counts reads while empty. | - | simulation | p5_fifo_bench.test_run_fast_counts (tag): pass; p5_fifo_bench.test_slow_read_fill_stall (tag): pass; p5_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_fifo_bench.test_slow_read_fill_stall (replan formal->simulation): pass | pass |  |
| **REQ-18** UNDERFLOWS stays 0 during the soak. | - | formal | p5_fifo_bench.test_run_fast_counts (replan formal->simulation): pass | pass | - |
|  |  | hardware | jtag_tests:soak_underflows (testplan proof): pending | pending |  |
| **REQ-19** STALL_W counts clk_w clocks held off by a full FIFO. | - | simulation | p5_fifo_bench.test_run_fast_counts (tag): pass; p5_fifo_bench.test_slow_read_fill_stall (tag): pass | pass | - |
| **REQ-20** OCC_MAX holds the highest fill seen, between 0 and 512. | - | simulation | p5_fifo_bench.test_run_fast_counts (tag): pass; p5_fifo_bench.test_slow_read_fill_stall (tag): pass; p5_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-21** With SLOW_READ set the reader pops at most one word every 8 clk_r clocks. | - | simulation | p5_fifo_bench.test_slow_read_fill_stall (tag): pass | pass | - |
| **REQ-22** With SLOW_READ set the FIFO reaches full. | - | simulation | p5_fifo_bench.test_slow_read_fill_stall (tag): pass | pass | - |
|  |  | hardware | jtag_tests:slow_read_full (testplan proof): pending | pending |  |
| **REQ-23** With SLOW_READ set STALL_W increases. | - | simulation | p5_fifo_bench.test_slow_read_fill_stall (tag): pass | pass | - |
|  |  | hardware | jtag_tests:slow_read_stall (testplan proof): pending | pending |  |
| **REQ-24** INJECT flips one bit of exactly one received word before the check. | - | simulation | p5_fifo_bench.test_inject (tag): pass; p5_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-25** One INJECT gives DATA_ERRS equal to 1. | - | simulation | p5_fifo_bench.test_inject (tag): pass | pass | - |
|  |  | hardware | jtag_tests:inject (testplan proof): pending | pending |  |
| **REQ-26** After the flipped word is checked, CTRL bit 3 (INJECT) reads 0 and a second flip needs a new write of 1 to bit 3. | - | simulation | p5_fifo_bench.test_inject (tag): pass | pass | - |
|  |  | hardware | jtag_tests:inject_selfclear (testplan proof): pending | pending |  |
| **REQ-27** CLEAR written while RUN is 0 zeroes all counters. | - | simulation | p5_fifo_bench.test_clear (tag): pass | pass | - |
| **REQ-28** CLEAR written while RUN is 0 restarts both sequences from the seed. | - | simulation | p5_fifo_bench.test_clear (tag): pass | pass | - |
| **REQ-29** CLEAR is ignored while RUN is 1. | - | simulation | p5_fifo_bench.test_clear (tag): pass; p5_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-30** CTRL bit 2 (CLEAR) reads back as 0 after the write. | - | simulation | p5_fifo_bench.test_inject (tag): pass; p5_fifo_bench.test_clear (tag): pass | pass | - |
| **REQ-31** CTRL bit 3 (INJECT) reads back as 0 after the write. | - | simulation | p5_fifo_bench.test_inject (tag): pass | pass | - |
| **REQ-32** A write to 0x030 latches all seven counters at one instant. | - | simulation | p5_fifo_bench.test_snapshot (tag): pass; p5_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_fifo_bench.test_snapshot (replan formal->simulation): pass | pass |  |
| **REQ-33** Reads of 0x014 to 0x02C return the latched values. | - | simulation | p5_fifo_bench.test_snapshot (tag): pass; p5_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_fifo_bench.test_snapshot (replan formal->simulation): pass | pass |  |
| **REQ-34** All counters are 32 bits wide. | - | simulation | p5_fifo_bench.test_run_fast_counts (tag): pass; p5_fifo_bench.test_counter_wrap (tag): pass | pass | - |
| **REQ-35** All counters wrap from 0xFFFFFFFF to 0. | - | simulation | p5_fifo_bench.test_counter_wrap (tag): pass | pass | - |
| **REQ-36** sfp_tx_disable is 1 at all times. | - | simulation | p5_fifo_bench.test_reset_and_ids (tag): pass; p5_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_fifo_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
|  |  | hardware | jtag_tests:sfp_tx_disable (testplan proof): pending | pending |  |
| **REQ-37** No GT transceiver channel is used. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-38** jtag_bus.sv is instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-39** Every clk_w to clk_r crossing carries a CDC constraint (async clock groups, max delay on Gray pointers). | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-40** The timing report shows every CDC constraint met. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-41** The 10-minute soak with a snapshot every 10 seconds shows DATA_ERRS equal to 0. | - | hardware | jtag_tests:soak_data_errs (testplan proof): pending | pending | - |
| **REQ-42** The 10-minute soak with a snapshot every 10 seconds shows OVERFLOWS equal to 0. | - | hardware | jtag_tests:soak_overflows (testplan proof): pending | pending | - |
| **REQ-43** The 10-minute soak with a snapshot every 10 seconds shows UNDERFLOWS equal to 0. | - | hardware | jtag_tests:soak_underflows (testplan proof): pending | pending | - |
| **REQ-44** WORDS_W advances at 25 million words per second when not stalled. | - | hardware | jtag_tests:soak_rate (testplan proof): pending | pending | - |
| **REQ-45** Timing closes with WNS at or above 0 ns on both clocks. | - | analysis | post_route:setup (testplan proof): pass | pass | - |

Artefacts: 15 (15 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-10T07:40:34Z: text changed none; evidence changed none; stale none; added none; removed none.
