# Traceability matrix: p5_async_fifo_r1

Generated 2026-12-10T02:41:09Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `aca17e48284e` (dirty tree); knowledge-bank pin `eaf6794`; 31 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** ID register 0x000 reads 0x20950001. | - | simulation | p5_bench.test_reset_and_common_regs (tag): pass; p5_bench.test_bus_timing_and_hold (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** SCRATCH 0x008 reads back the last value written. | - | simulation | p5_bench.test_reset_and_common_regs (tag): pass; p5_bench.test_bus_timing_and_hold (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-03** BUILD 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-04** Reads of unmapped addresses return 0. | - | simulation | p5_bench.test_reset_and_common_regs (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-05** h_rdata shows the addressed register within 2 clocks after h_re. | - | simulation | p5_bench.test_bus_timing_and_hold (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_bench.test_bus_timing_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-06** The writer PRBS-31 uses x^31 + x^28 + 1, 32 new bits per word, seed 0x7FFFFFFF. | - | simulation | p5_bench.test_normal_run (tag): pass | pass | - |
| **REQ-07** While RUN is 1 and the FIFO is not full, the writer writes one word on every clk_25 clock. | - | simulation | p5_bench.test_normal_run (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-08** The FIFO holds 512 words of 32 bits. | - | simulation | p5_bench.test_slow_read_fill_and_stall (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-09** With correct data the reader checker reports DATA_ERRS equal to 0. | - | simulation | p5_bench.test_normal_run (tag): pass; p5_bench.test_slow_read_fill_and_stall (tag): pass; p5_bench.test_inject (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** OVERFLOWS stays 0 during a 10 minute run. | - | formal | p5_bench.test_slow_read_fill_and_stall (replan formal->simulation): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** UNDERFLOWS stays 0 during a 10 minute run. | - | formal | p5_bench.test_normal_run (replan formal->simulation): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** STALL_W counts each clk_25 clock the writer is held off by a full FIFO. | - | simulation | p5_bench.test_slow_read_fill_and_stall (tag): pass | pass | - |
| **REQ-13** OCC_MAX holds the highest FIFO fill seen in words. | - | simulation | p5_bench.test_slow_read_fill_and_stall (tag): pass | pass | - |
| **REQ-14** With SLOW_READ set the reader takes at most one word in 8 gt_refclk clocks. | - | simulation | p5_bench.test_slow_read_fill_and_stall (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-15** INJECT flips one bit of exactly one received word. | - | simulation | p5_bench.test_inject (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** INJECT self-clears after one use. | - | simulation | p5_bench.test_inject (tag): pass | pass | - |
| **REQ-17** CLEAR with RUN equal to 0 zeroes all counters. | - | simulation | p5_bench.test_clear (tag): pass | pass | - |
| **REQ-18** CLEAR written while RUN is 1 is ignored. | - | simulation | p5_bench.test_clear (tag): pass | pass | - |
| **REQ-19** A write to SNAPSHOT 0x030 latches all seven counters at one instant. | - | simulation | p5_bench.test_normal_run (tag): pass; p5_bench.test_snapshot_hold (tag): pass; p5_bench.test_slow_read_fill_and_stall (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_bench.test_snapshot_hold (replan formal->simulation): pass | pass |  |
| **REQ-20** Counters 0x014 to 0x02C hold their snapshot value until the next SNAPSHOT write. | - | simulation | p5_bench.test_snapshot_hold (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-21** All counters wrap at 32 bits. | - | simulation | p5_bench.test_counter_wrap (tag): pass | pass | - |
| **REQ-22** sfp_tx_disable is 1 at all times. | - | simulation | p5_bench.test_reset_and_common_regs (tag): pass; p5_bench.test_normal_run (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_bench.test_reset_and_common_regs (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-23** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-24** The build constrains the clk_25 to gt_refclk crossing as asynchronous. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-25** Timing closes with WNS at or above 0 ns on both clocks. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-26** WORDS_W advances at 25 Mwords/s plus or minus 1 percent during a normal run. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-27** The register block data/jtag_bus.sv is used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-28** SCRATCH resets to 0. | - | simulation | p5_bench.test_reset_and_common_regs (tag): pass | pass | - |
| **REQ-29** Writes to unmapped addresses change no register. | - | simulation | p5_bench.test_reset_and_common_regs (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_bench.test_reset_and_common_regs (replan formal->simulation): pass | pass |  |
| **REQ-30** h_rdata holds the read value until the next h_re. | - | simulation | p5_bench.test_bus_timing_and_hold (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_bench.test_bus_timing_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-31** DATA_ERRS increases by exactly 1 for one INJECT. | - | simulation | p5_bench.test_inject (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-32** CLEAR with RUN equal to 0 restarts both PRBS sequences at the seed. | - | simulation | p5_bench.test_clear (tag): pass | pass | - |
| **REQ-33** The timing report lists the CDC paths between clk_25 and gt_refclk. | - | analysis | post_route:setup (testplan proof): pass | pass | - |

Artefacts: 12 (12 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-10T02:39:31Z: text changed none; evidence changed none; stale none; added none; removed none.
