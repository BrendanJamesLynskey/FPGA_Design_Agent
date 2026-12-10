# Traceability matrix: p5_async_fifo_r3

Generated 2026-12-10T13:41:21Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `2d10a9e31a79` (dirty tree); knowledge-bank pin `eaf6794`; 26 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Register 0x000 reads 0x20950001. | - | simulation | p5_async_fifo_r3_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** Register 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** Register 0x008 reads back the last value written. | - | simulation | p5_async_fifo_r3_bench.test_scratch_rw (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** Register 0x008 reads 0 after reset. | - | simulation | p5_async_fifo_r3_bench.test_reset_values (tag): pass; p5_async_fifo_r3_bench.test_scratch_rw (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** A read of an address not in the map returns 0. | - | simulation | p5_async_fifo_r3_bench.test_reset_values (tag): pass; p5_async_fifo_r3_bench.test_unmapped_and_ro (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** A write to an address not in the map changes no register. | - | simulation | p5_async_fifo_r3_bench.test_scratch_rw (tag): pass; p5_async_fifo_r3_bench.test_unmapped_and_ro (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | p5_async_fifo_r3_bench.test_read_timing_and_hold (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r3_bench.test_read_timing_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-08** h_rdata holds its value after it shows the addressed register until the next h_re. | - | simulation | p5_async_fifo_r3_bench.test_read_timing_and_hold (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r3_bench.test_read_timing_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-09** The writer generates PRBS-31 x^31 + x^28 + 1 with seed 0x7FFFFFFF, 32 new bits per word. | - | simulation | p5_async_fifo_r3_bench.test_run_fast (tag): pass | pass | - |
| **REQ-10** While RUN is 1 and the FIFO is not full the writer writes one word on every clk25 clock. | - | simulation | p5_async_fifo_r3_bench.test_run_fast (tag): pass; p5_async_fifo_r3_bench.test_slow_read_fill (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** The FIFO holds 512 words of 32 bits. | - | simulation | p5_async_fifo_r3_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail |  |
| **REQ-12** The reader checks each word against its own PRBS-31 copy started from the seed 0x7FFFFFFF when RUN begins. | - | simulation | p5_async_fifo_r3_bench.test_run_fast (tag): pass; p5_async_fifo_r3_bench.test_inject (tag): pass; p5_async_fifo_r3_bench.test_clear_run0 (tag): pass | pass | - |
| **REQ-13** With SLOW_READ = 1 the reader takes at most one word per 8 gt_refclk clocks. | - | simulation | p5_async_fifo_r3_bench.test_slow_read_fill (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-14** With SLOW_READ = 1 the FIFO fills and STALL_W increments. | - | simulation | p5_async_fifo_r3_bench.test_slow_read_fill (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** Writing CTRL.INJECT = 1 makes DATA_ERRS rise by exactly 1. | - | simulation | p5_async_fifo_r3_bench.test_inject (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** CTRL.INJECT reads 0 once the flipped word has been taken. | - | simulation | p5_async_fifo_r3_bench.test_inject (tag): pass | pass | - |
| **REQ-17** CTRL.CLEAR with RUN = 0 resets all counters to 0. | - | simulation | p5_async_fifo_r3_bench.test_clear_run0 (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-18** CTRL.CLEAR with RUN = 0 resets both PRBS sequences to the seed 0x7FFFFFFF. | - | simulation | p5_async_fifo_r3_bench.test_clear_run0 (tag): pass | pass | - |
| **REQ-19** CTRL.CLEAR written with RUN = 1 changes no counter. | - | simulation | p5_async_fifo_r3_bench.test_clear_ignored_while_run (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-20** CTRL.CLEAR reads 0 within 4 clk25 clocks after it is written. | - | simulation | p5_async_fifo_r3_bench.test_clear_run0 (tag): pass; p5_async_fifo_r3_bench.test_clear_ignored_while_run (tag): pass | pass | - |
| **REQ-21** A write to 0x030 latches the counters at 0x014 to 0x02C at one instant. | - | simulation | p5_async_fifo_r3_bench.test_snapshot_hold (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r3_bench.test_snapshot_hold (replan formal->simulation): pass | pass |  |
| **REQ-22** Counters wrap at 32 bits. | - | simulation | p5_async_fifo_r3_bench.test_counter_wrap (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r3_bench.test_counter_wrap (replan formal->simulation): pass | pass |  |
| **REQ-23** OVERFLOWS stays 0 in a 10 minute run. | - | formal | p5_async_fifo_r3_bench.test_slow_read_fill (replan formal->simulation): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** UNDERFLOWS stays 0 in a 10 minute run. | - | formal | p5_async_fifo_r3_bench.test_run_fast (replan formal->simulation): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** DATA_ERRS stays 0 in a 10 minute run without INJECT. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-26** WORDS_W advances at 25 million words per second with SLOW_READ = 0 and no stall. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-27** OCC_MAX never exceeds 512. | - | simulation | p5_async_fifo_r3_bench.test_run_fast (tag): pass; p5_async_fifo_r3_bench.test_slow_read_fill (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r3_bench.test_slow_read_fill (replan formal->simulation): pass | pass |  |
| **REQ-28** sfp_tx_disable is 1 at all times. | - | simulation | p5_async_fifo_r3_bench.test_reset_values (tag): pass; p5_async_fifo_r3_bench.test_sfp_tx_disable_constant (tag): pass; p5_async_fifo_r3_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_r3_bench.test_sfp_tx_disable_constant (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-30** The build constrains clk25 and gt_refclk as asynchronous clock groups. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |
| **REQ-31** The CDC report shows 0 unsafe crossings. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |
| **REQ-32** Timing is met on both clocks (WNS >= 0). | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-33** jtag_bus.sv is used unchanged. | - | analysis | post_synth:jtag_bus_unchanged (testplan proof): fail | fail | - |

Artefacts: 13 (13 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Waiver | Item | Problem |
|---|---|---|
| lint/waivers.yaml | HDL-RST-01 | complete |

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-11:analysis=fail, REQ-29:analysis=fail, REQ-30:analysis=fail, REQ-31:analysis=fail, REQ-32:analysis=fail, REQ-33:analysis=fail (REQ-11:analysis: post_synth:post_synth_resources_in_range gate post_synth:post_synth_resources_in_range = False \| REQ-29:analysis: post_synth:post_synth_resources_in_range gate post_synth:post_synth_resources_in_range = False \| REQ-30:analysis: post_route:cdc gate post_route:cdc = None \| REQ-31:analysis: post_route:cdc gate post_route:cdc = None \| REQ-32:analysis: post_route:setup gate post_route:setup = None \| REQ-33:analysis: post_synth:jtag_bus_unchanged gate post_synth:jtag_bus_unchanged = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-10T13:41:21Z: text changed none; evidence changed none; stale none; added none; removed none.
