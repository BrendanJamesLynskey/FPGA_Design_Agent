# Traceability matrix: p5_async_fifo_r4

Generated 2026-12-18T11:25:40Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `aabfe66d570e` (dirty tree); knowledge-bank pin `eaf6794`; 31 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Register 0x000 reads 0x20950001. | - | simulation | p5_async_fifo_bench.test_reset_id_scratch (tag): pass | pass | - |
|  |  | hardware | jtag_regs:id (testplan proof): pending | pending |  |
| **REQ-02** Register 0x004 reads the USR_ACCESSE2 value of the bitstream. | - | hardware | jtag_regs:build (testplan proof): pending | pending | - |
| **REQ-03** SCRATCH reads back the last written 32-bit value. | - | simulation | p5_async_fifo_bench.test_reset_id_scratch (tag): pass; p5_async_fifo_bench.test_random_regs_traffic (tag): pass | pass | - |
|  |  | hardware | jtag_regs:scratch (testplan proof): pending | pending |  |
| **REQ-04** SCRATCH reads 0 after reset. | - | simulation | p5_async_fifo_bench.test_reset_id_scratch (tag): pass | pass | - |
|  |  | hardware | jtag_regs:scratch_reset (testplan proof): pending | pending |  |
| **REQ-05** Unmapped addresses read 0. | - | simulation | p5_async_fifo_bench.test_unmapped (tag): pass; p5_async_fifo_bench.test_random_regs_traffic (tag): pass | pass | - |
| **REQ-06** Writes to unmapped addresses change no register. | - | simulation | p5_async_fifo_bench.test_unmapped (tag): pass; p5_async_fifo_bench.test_random_regs_traffic (tag): pass | pass | - |
| **REQ-07** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | p5_async_fifo_bench.test_reg_read_timing_hold (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_reg_read_timing_hold (replan formal->simulation): pass | pass |  |
| **REQ-08** h_rdata holds its value until the next h_re. | - | simulation | p5_async_fifo_bench.test_reg_read_timing_hold (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_reg_read_timing_hold (replan formal->simulation): pass | pass |  |
| **REQ-09** The writer emits PRBS-31 (x^31 + x^28 + 1) words of 32 bits per word from seed 0x7FFFFFFF. | - | simulation | p5_async_fifo_bench.test_run_basic (tag): pass | pass | - |
| **REQ-10** The writer writes one word per clk_w cycle when RUN is 1 with the FIFO not full. | - | simulation | p5_async_fifo_bench.test_run_basic (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_regs_traffic (tag): pass | pass | - |
| **REQ-11** The FIFO holds 512 words of 32 bits. | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-12** The reader compares each received word with its own PRBS-31 copy. | - | simulation | p5_async_fifo_bench.test_run_basic (tag): pass | pass | - |
| **REQ-13** Each mismatching word increments DATA_ERRS by 1. | - | simulation | p5_async_fifo_bench.test_inject (tag): pass; p5_async_fifo_bench.test_random_regs_traffic (tag): pass | pass | - |
| **REQ-14** With SLOW_READ 1 the reader takes at most one word every 8 clk_r cycles. | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
| **REQ-15** With SLOW_READ 1 the FIFO fills, so STALL_W increases. | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | hardware | soak:slow_read_stall (testplan proof): pending | pending |  |
| **REQ-16** INJECT flips one bit of exactly one received word, giving DATA_ERRS equal to 1. | - | simulation | p5_async_fifo_bench.test_inject (tag): pass | pass | - |
|  |  | hardware | soak:inject (testplan proof): pending | pending |  |
| **REQ-17** INJECT reads back 0 after being written. | - | simulation | p5_async_fifo_bench.test_inject (tag): pass | pass | - |
| **REQ-18** CLEAR reads back 0 after being written. | - | simulation | p5_async_fifo_bench.test_clear (tag): pass | pass | - |
| **REQ-19** CLEAR with RUN 0 resets all counters to 0. | - | simulation | p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_random_regs_traffic (tag): pass | pass | - |
| **REQ-20** CLEAR with RUN 0 restarts both PRBS sequences at the seed. | - | simulation | p5_async_fifo_bench.test_clear (tag): pass | pass | - |
| **REQ-21** CLEAR with RUN 1 has no effect. | - | simulation | p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_random_regs_traffic (tag): pass | pass | - |
| **REQ-22** A SNAPSHOT write latches all seven counters at one instant. | - | simulation | p5_async_fifo_bench.test_snapshot (tag): pass; p5_async_fifo_bench.test_random_regs_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_snapshot (replan formal->simulation): pass | pass |  |
| **REQ-23** Reads of 0x014 to 0x02C return the snapshot values, not live values. | - | simulation | p5_async_fifo_bench.test_snapshot (tag): pass; p5_async_fifo_bench.test_random_regs_traffic (tag): pass | pass | - |
| **REQ-24** All counters wrap at 32 bits. | - | simulation | p5_async_fifo_bench.test_counter_wrap (tag): pass; p5_async_fifo_bench.test_random_regs_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_counter_wrap (replan formal->simulation): pass | pass |  |
| **REQ-25** OVERFLOWS stays 0 in a 10 minute run. | - | hardware | soak:overflows (testplan proof): pending | pending | - |
|  |  | formal | soak:overflows (replan formal->hardware): fail | fail |  |
| **REQ-26** UNDERFLOWS stays 0 in a 10 minute run. | - | hardware | soak:underflows (testplan proof): pending | pending | - |
|  |  | formal | soak:underflows (replan formal->hardware): fail | fail |  |
| **REQ-27** DATA_ERRS stays 0 in a 10 minute run without INJECT. | - | hardware | soak:data_errs (testplan proof): pending | pending | - |
| **REQ-28** WORDS_W advances at 25 Mwords/s without SLOW_READ, within 1 percent. | - | hardware | soak:word_rate (testplan proof): pending | pending | - |
| **REQ-29** OCC_MAX never exceeds 512. | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_regs_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_slow_read_fill (replan formal->simulation): pass | pass |  |
| **REQ-30** sfp_tx_disable is 1 at all times. | - | simulation | p5_async_fifo_bench.test_run_basic (tag): pass; p5_async_fifo_bench.test_pins_led (tag): pass; p5_async_fifo_bench.test_random_regs_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_pins_led (replan formal->simulation): pass | pass |  |
|  |  | hardware | jtag_regs:sfp_tx_disable (testplan proof): pending | pending |  |
| **REQ-31** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-32** The constraints declare an asynchronous clock group pair between clk_w to clk_r. | - | analysis | post_route:clock_groups (testplan proof): fail | fail | - |
| **REQ-33** Every clock crossing has a set_max_delay -datapath_only or false-path constraint. | - | analysis | post_route:cdc_constrained (testplan proof): fail | fail | - |
| **REQ-34** The CDC check reports every crossing as constrained. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |
| **REQ-35** Timing closes with WNS at or above 0 ns on both clocks. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-36** data/jtag_bus.sv is used unchanged. | - | analysis | build:jtag_bus_unchanged (testplan proof): fail | fail | - |

Artefacts: 11 (11 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-25:formal=fail, REQ-26:formal=fail, REQ-32:analysis=fail, REQ-33:analysis=fail, REQ-34:analysis=fail, REQ-36:analysis=fail (REQ-25:formal: soak:overflows re-planned (SymbiYosys is not installed; the no-overflow claim is a soak property discharged on the board.) \| REQ-26:formal: soak:underflows re-planned (SymbiYosys is not installed; the no-underflow claim is a soak property discharged on the board.) \| REQ-32:analysis: post_route:clock_groups gate post_route:clock_groups = None \| REQ-33:analysis: post_route:cdc_constrained gate post_route:cdc_constrained = None \| REQ-34:analysis: post_route:cdc gate post_route:cdc = None \| REQ-36:analysis: build:jtag_bus_unchanged gate build:jtag_bus_unchanged = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-18T11:25:18Z: text changed none; evidence changed none; stale none; added none; removed none.
