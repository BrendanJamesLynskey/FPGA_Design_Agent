# Traceability matrix: p5_async_fifo_r2

Generated 2026-12-11T13:28:41Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `4f7696d5d028` (dirty tree); knowledge-bank pin `eaf6794`; 32 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** ID register at 0x000 reads 0x20950001. | - | simulation | p5_async_fifo_r2_bench.test_reset_and_ids (tag): pass; p5_async_fifo_r2_bench.test_unmapped_and_readonly (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** BUILD at 0x004 reads the USR_ACCESSE2 word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** SCRATCH at 0x008 reads back the written 32-bit value. | - | simulation | p5_async_fifo_r2_bench.test_scratch_rw (tag): pass; p5_async_fifo_r2_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** SCRATCH at 0x008 reads 0 after reset. | - | simulation | p5_async_fifo_r2_bench.test_reset_and_ids (tag): pass; p5_async_fifo_r2_bench.test_scratch_rw (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** Unmapped addresses read 0. | - | simulation | p5_async_fifo_r2_bench.test_reset_and_ids (tag): pass; p5_async_fifo_r2_bench.test_unmapped_and_readonly (tag): pass; p5_async_fifo_r2_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r2_bench.test_unmapped_and_readonly (replan formal->simulation): pass | pass |  |
| **REQ-32** Writes to unmapped addresses change no register. | - | simulation | p5_async_fifo_r2_bench.test_unmapped_and_readonly (tag): pass; p5_async_fifo_r2_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r2_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-05** h_rdata shows the addressed register within 2 clocks after h_re. | - | simulation | p5_async_fifo_r2_bench.test_read_latency_hold (tag): pass; p5_async_fifo_r2_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r2_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-33** h_rdata holds its value after it shows the addressed register until the next h_re. | - | simulation | p5_async_fifo_r2_bench.test_read_latency_hold (tag): pass; p5_async_fifo_r2_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r2_bench.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-06** The FIFO is 512 words of 32 bits between the 25 MHz writer clock and the 156.25 MHz reader clock. | - | simulation | p5_async_fifo_r2_bench.test_run_fast (tag): pass; p5_async_fifo_r2_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-07** The writer emits the PRBS-31 sequence x^31 + x^28 + 1 with 32 new bits per word from seed 0x7FFFFFFF. | - | simulation | p5_async_fifo_r2_bench.test_run_fast (tag): pass; p5_async_fifo_r2_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** The writer writes one word on every clk_wr clock while RUN is 1 and the FIFO is not full. | - | simulation | p5_async_fifo_r2_bench.test_run_fast (tag): pass; p5_async_fifo_r2_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** The reader reads a word on every clk_rd clock while the FIFO is not empty and RUN is 1. | - | simulation | p5_async_fifo_r2_bench.test_run_fast (tag): pass; p5_async_fifo_r2_bench.test_slow_read_fill (tag): pass; p5_async_fifo_r2_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-10** DATA_ERRS stays 0 over a 10 minute run without INJECT. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-11** OVERFLOWS stays 0 over a 10 minute run. | - | formal | p5_async_fifo_r2_bench.test_slow_read_fill (replan formal->simulation): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** UNDERFLOWS stays 0 over a 10 minute run. | - | formal | p5_async_fifo_r2_bench.test_slow_read_fill (replan formal->simulation): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** SLOW_READ = 1 limits the reader to one word per 8 clk_rd clocks. | - | simulation | p5_async_fifo_r2_bench.test_slow_read_fill (tag): pass; p5_async_fifo_r2_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-14** With SLOW_READ = 1 the FIFO fills so that STALL_W becomes non-zero. | - | simulation | p5_async_fifo_r2_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** INJECT flips one bit of exactly one received word. | - | simulation | p5_async_fifo_r2_bench.test_inject (tag): pass; p5_async_fifo_r2_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-34** DATA_ERRS rises by exactly 1 after one INJECT. | - | simulation | p5_async_fifo_r2_bench.test_inject (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** INJECT self-clears after one use. | - | simulation | p5_async_fifo_r2_bench.test_inject (tag): pass | pass | - |
| **REQ-17** CLEAR zeroes all seven counters when RUN is 0. | - | simulation | p5_async_fifo_r2_bench.test_clear_when_stopped (tag): pass; p5_async_fifo_r2_bench.test_clear_with_run_in_same_write (tag): pass; p5_async_fifo_r2_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-35** CLEAR restarts both sequences from the seed when RUN is 0. | - | simulation | p5_async_fifo_r2_bench.test_clear_when_stopped (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** CLEAR written while RUN is 1 is ignored. | - | simulation | p5_async_fifo_r2_bench.test_clear_ignored_while_run (tag): pass; p5_async_fifo_r2_bench.test_clear_with_run_in_same_write (tag): pass; p5_async_fifo_r2_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r2_bench.test_clear_ignored_while_run (replan formal->simulation): pass | pass |  |
| **REQ-19** CLEAR self-clears after one clock. | - | simulation | p5_async_fifo_r2_bench.test_clear_when_stopped (tag): pass; p5_async_fifo_r2_bench.test_clear_ignored_while_run (tag): pass | pass | - |
| **REQ-20** A SNAPSHOT write latches the seven counters at one instant. | - | simulation | p5_async_fifo_r2_bench.test_snapshot_instant_and_hold (tag): pass; p5_async_fifo_r2_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r2_bench.test_snapshot_instant_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-21** Counters 0x014 to 0x02C hold their value between SNAPSHOT writes. | - | simulation | p5_async_fifo_r2_bench.test_reset_and_ids (tag): pass; p5_async_fifo_r2_bench.test_clear_when_stopped (tag): pass; p5_async_fifo_r2_bench.test_snapshot_instant_and_hold (tag): pass | pass | - |
| **REQ-22** All counters are 32 bits wide. | - | simulation | p5_async_fifo_r2_bench.test_snapshot_instant_and_hold (tag): pass; p5_async_fifo_r2_bench.test_counter_width_wrap (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r2_bench.test_counter_width_wrap (replan formal->simulation): pass | pass |  |
| **REQ-36** All counters wrap at 2^32. | - | simulation | p5_async_fifo_r2_bench.test_counter_width_wrap (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r2_bench.test_counter_width_wrap (replan formal->simulation): pass | pass |  |
| **REQ-23** OCC_MAX holds the highest FIFO fill seen in words. | - | simulation | p5_async_fifo_r2_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r2_bench.test_slow_read_fill (replan formal->simulation): pass | pass |  |
| **REQ-37** OCC_MAX never exceeds 512. | - | simulation | p5_async_fifo_r2_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r2_bench.test_snapshot_instant_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-24** WORDS_W rises at 25000000 per second during a normal run. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-25** sfp_tx_disable is 1 at all times. | - | simulation | p5_async_fifo_r2_bench.test_reset_and_ids (tag): pass; p5_async_fifo_r2_bench.test_inject (tag): pass; p5_async_fifo_r2_bench.test_leds_pins (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** The design instantiates no GT transceiver channel. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-27** jtag_bus.sv is used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-28** The build constrains clk_wr, clk_rd, tck as asynchronous clock groups. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |
| **REQ-38** The build reports the CDC paths. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |
| **REQ-29** Timing closes with worst negative slack of 0 ns or more on every clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-30** Gray-coded FIFO pointers cross with two-flop synchronisers. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |
|  |  | formal | post_route:cdc (replan formal->analysis): fail | fail |  |
| **REQ-39** Gray-coded FIFO pointers carry a set_max_delay -datapath_only constraint. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |

Artefacts: 14 (14 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-28:analysis=fail, REQ-38:analysis=fail, REQ-30:analysis=fail, REQ-30:formal=fail, REQ-39:analysis=fail (REQ-28:analysis: post_route:cdc gate post_route:cdc = None \| REQ-38:analysis: post_route:cdc gate post_route:cdc = None \| REQ-30:analysis: post_route:cdc gate post_route:cdc = None \| REQ-30:formal: post_route:cdc re-planned (SymbiYosys is not installed; the CDC report shows the two-flop synchronisers.) \| REQ-39:analysis: post_route:cdc gate post_route:cdc = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-11T13:28:16Z: text changed none; evidence changed none; stale none; added none; removed none.
