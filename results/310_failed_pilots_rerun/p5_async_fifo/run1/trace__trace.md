# Traceability matrix: p5_async_fifo_r1

Generated 2026-12-11T10:15:26Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `232a7c8c308b` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Register 0x000 reads 0x20950001. | - | simulation | p5_async_fifo_bench.test_reset_and_common_regs (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | reg_read:id (testplan proof): pending | pending |  |
| **REQ-02** Register 0x004 reads the USR_ACCESSE2 word. | - | hardware | reg_read:build (testplan proof): pending | pending | - |
| **REQ-03** Register 0x008 reads back the last written 32-bit value. | - | simulation | p5_async_fifo_bench.test_reset_and_common_regs (tag): pass; p5_async_fifo_bench.test_bus_timing_and_hold (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | reg_rw:scratch (testplan proof): pending | pending |  |
| **REQ-30** Register 0x008 reads 0 after reset. | - | simulation | p5_async_fifo_bench.test_reset_and_common_regs (tag): pass | pass | - |
| **REQ-04** Unmapped addresses read 0. | - | simulation | p5_async_fifo_bench.test_reset_and_common_regs (tag): pass; p5_async_fifo_bench.test_unmapped_addresses (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-31** A write to an unmapped address changes no register. | - | simulation | p5_async_fifo_bench.test_unmapped_addresses (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-05** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | p5_async_fifo_bench.test_bus_timing_and_hold (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_bus_timing_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-32** h_rdata holds its value until the next h_re. | - | simulation | p5_async_fifo_bench.test_bus_timing_and_hold (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_bus_timing_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-06** A write takes effect 1 clock after h_we. | - | simulation | p5_async_fifo_bench.test_bus_timing_and_hold (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** The FIFO holds 512 words of 32 bits. | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-08** The writer sequence is PRBS-31 x^31 + x^28 + 1 with 32 new bits per word. | - | simulation | p5_async_fifo_bench.test_normal_run (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-34** The writer sequence starts from seed 0x7FFFFFFF. | - | simulation | p5_async_fifo_bench.test_normal_run (tag): pass | pass | - |
| **REQ-09** While RUN is 1 and the FIFO is not full, one word is written on every clk_w edge. | - | simulation | p5_async_fifo_bench.test_normal_run (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-10** While RUN is 1 and the FIFO is full, STALL_W increments by 1 per clk_w edge. | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** The reader pops a word on every clk_r edge where the FIFO is not empty while SLOW_READ is 0. | - | simulation | p5_async_fifo_bench.test_normal_run (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-12** With SLOW_READ set the reader pops at most 1 word per 8 clk_r edges. | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-13** The reader sequence restarts at seed 0x7FFFFFFF when CLEAR is written. | - | simulation | p5_async_fifo_bench.test_normal_run (tag): pass; p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-14** A word that differs from the reader's expected word adds 1 to DATA_ERRS. | - | simulation | p5_async_fifo_bench.test_normal_run (tag): pass; p5_async_fifo_bench.test_inject (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-15** INJECT flips one bit of exactly one received word. | - | simulation | p5_async_fifo_bench.test_inject (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | soak:inject (testplan proof): pending | pending |  |
| **REQ-35** INJECT reads 0 after it has been written. | - | simulation | p5_async_fifo_bench.test_inject (tag): pass | pass | - |
| **REQ-16** OVERFLOWS stays 0 across a 10 minute run. | - | formal | p5_async_fifo_bench.test_slow_read_fill (replan formal->simulation): pass | pass | - |
|  |  | hardware | soak:run10min (testplan proof): pending | pending |  |
| **REQ-17** UNDERFLOWS stays 0 across a 10 minute run. | - | formal | p5_async_fifo_bench.test_normal_run (replan formal->simulation): pass | pass | - |
|  |  | hardware | soak:run10min (testplan proof): pending | pending |  |
| **REQ-18** DATA_ERRS stays 0 across a 10 minute run with INJECT unused. | - | hardware | soak:run10min (testplan proof): pending | pending | - |
| **REQ-19** CLEAR written while RUN is 0 sets all counters to 0. | - | simulation | p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-36** CLEAR reads 0 after it has been written. | - | simulation | p5_async_fifo_bench.test_clear (tag): pass | pass | - |
| **REQ-20** CLEAR written while RUN is 1 is ignored. | - | simulation | p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-21** A write to 0x030 latches all seven counters at one instant. | - | simulation | p5_async_fifo_bench.test_normal_run (tag): pass; p5_async_fifo_bench.test_snapshot_instant (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | soak:snapshot (testplan proof): pending | pending |  |
| **REQ-22** Counters wrap at 32 bits. | - | simulation | p5_async_fifo_bench.test_counter_wrap (tag): pass | pass | - |
| **REQ-23** OCC_MAX is at most 512. | - | simulation | p5_async_fifo_bench.test_normal_run (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | soak:slow_fill (testplan proof): pending | pending |  |
| **REQ-37** OCC_MAX reaches at least 500 with SLOW_READ set. | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | hardware | soak:slow_fill (testplan proof): pending | pending |  |
| **REQ-24** Successive WORDS_W snapshots 10 s apart differ by 250000000 words within 1 percent when STALL_W is 0. | - | hardware | soak:rate (testplan proof): pending | pending | - |
| **REQ-25** sfp_tx_disable is 1 at all times. | - | simulation | p5_async_fifo_bench.test_pins_and_leds (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_pins_and_leds (replan formal->simulation): pass | pass |  |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-26** No GT transceiver channel is used, only the reference clock buffer. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-27** data/jtag_bus.sv is used unchanged. | - | analysis | pre_synth:lint (testplan proof): fail | fail | - |
| **REQ-28** The constraints declare the clock pair clk_w, clk_r asynchronous. | - | analysis | post_route:methodology (testplan proof): fail | fail | - |
| **REQ-33** Every FIFO pointer crossing carries a max-delay constraint reported by the CDC report. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |
| **REQ-29** Worst setup slack is at least 0 ns on both clocks. | - | analysis | post_route:setup (testplan proof): pass | pass | - |

Artefacts: 13 (13 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-27:analysis=fail, REQ-28:analysis=fail, REQ-33:analysis=fail (REQ-27:analysis: pre_synth:lint gate pre_synth:lint = None \| REQ-28:analysis: post_route:methodology gate post_route:methodology = None \| REQ-33:analysis: post_route:cdc gate post_route:cdc = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-11T10:13:21Z: text changed none; evidence changed none; stale none; added none; removed none.
