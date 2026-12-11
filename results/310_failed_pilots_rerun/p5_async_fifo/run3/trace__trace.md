# Traceability matrix: p5_async_fifo_r3

Generated 2026-12-11T14:16:21Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `270a3dadaf6f` (dirty tree); knowledge-bank pin `eaf6794`; 30 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Register 0x000 reads 0x20950001. | - | simulation | bench_p5_async_fifo_r3.test_smoke_regs (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** Register 0x004 reads the USR_ACCESSE2 word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** Register 0x008 reads back the last value written. | - | simulation | bench_p5_async_fifo_r3.test_smoke_regs (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
| **REQ-04** Register 0x008 reads 0 after reset. | - | simulation | bench_p5_async_fifo_r3.test_smoke_regs (tag): pass | pass | - |
| **REQ-05** Unmapped addresses read 0. | - | simulation | bench_p5_async_fifo_r3.test_smoke_regs (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
| **REQ-06** Writes to unmapped addresses change no register. | - | simulation | bench_p5_async_fifo_r3.test_smoke_regs (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
| **REQ-07** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | bench_p5_async_fifo_r3.test_read_latency_hold (tag): pass | pass | - |
|  |  | formal | bench_p5_async_fifo_r3.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-08** h_rdata holds the read value until the next h_re. | - | simulation | bench_p5_async_fifo_r3.test_read_latency_hold (tag): pass | pass | - |
|  |  | formal | bench_p5_async_fifo_r3.test_read_latency_hold (replan formal->simulation): pass | pass |  |
| **REQ-09** The writer emits PRBS-31 (x^31 + x^28 + 1) words of 32 bits from seed 0x7FFFFFFF, matching the reference model. | - | simulation | bench_p5_async_fifo_r3.test_fast_run (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
| **REQ-10** While RUN is 1 and the FIFO is not full, the writer writes one word on every clk_25 cycle. | - | simulation | bench_p5_async_fifo_r3.test_fast_run (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
| **REQ-11** The FIFO holds 512 words of 32 bits. | - | simulation | bench_p5_async_fifo_r3.test_slow_read_fill (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-12** The reader checks each word against its own PRBS-31 copy started from seed 0x7FFFFFFF. | - | simulation | bench_p5_async_fifo_r3.test_fast_run (tag): pass; bench_p5_async_fifo_r3.test_slow_read_fill (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
| **REQ-13** With SLOW_READ 1 the reader takes at most one word per 8 gt_refclk cycles. | - | simulation | bench_p5_async_fifo_r3.test_slow_read_fill (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-14** With SLOW_READ 1 the FIFO fills so STALL_W is greater than 0. | - | simulation | bench_p5_async_fifo_r3.test_slow_read_fill (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** INJECT flips one bit of exactly one received word, so DATA_ERRS increases by exactly 1. | - | simulation | bench_p5_async_fifo_r3.test_inject (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** CTRL INJECT bit reads 0 the clock after being written. | - | simulation | bench_p5_async_fifo_r3.test_inject (tag): pass | pass | - |
| **REQ-17** CTRL CLEAR bit reads 0 the clock after being written. | - | simulation | bench_p5_async_fifo_r3.test_clear (tag): pass | pass | - |
| **REQ-18** CLEAR while RUN is 0 zeroes all seven counters. | - | simulation | bench_p5_async_fifo_r3.test_clear (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
| **REQ-19** CLEAR while RUN is 0 restarts both sequences from the seed. | - | simulation | bench_p5_async_fifo_r3.test_clear (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
| **REQ-20** CLEAR while RUN is 1 has no effect. | - | simulation | bench_p5_async_fifo_r3.test_clear (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
| **REQ-21** A write to 0x030 latches all seven counters in one instant. | - | simulation | bench_p5_async_fifo_r3.test_snapshot (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** Reads of 0x014 to 0x02C return the latched values. | - | simulation | bench_p5_async_fifo_r3.test_fast_run (tag): pass; bench_p5_async_fifo_r3.test_snapshot (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-23** Counters wrap at 32 bits. | - | simulation | bench_p5_async_fifo_r3.test_counter_range (tag): pass | pass | - |
| **REQ-24** OVERFLOWS stays 0 in a 10 minute run. | - | hardware | uart_tests (testplan proof): pending | pending | - |
|  |  | formal | bench_p5_async_fifo_r3.test_slow_read_fill (replan formal->simulation): pass | pass |  |
| **REQ-25** UNDERFLOWS stays 0 in a 10 minute run. | - | hardware | uart_tests (testplan proof): pending | pending | - |
|  |  | formal | bench_p5_async_fifo_r3.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-26** DATA_ERRS stays 0 in a 10 minute run without INJECT. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-27** OCC_MAX never exceeds 512. | - | simulation | bench_p5_async_fifo_r3.test_fast_run (tag): pass; bench_p5_async_fifo_r3.test_slow_read_fill (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p5_async_fifo_r3.test_slow_read_fill (replan formal->simulation): pass | pass |  |
| **REQ-28** WORDS_W increases at the 25 MHz clock rate while RUN is 1 and the FIFO is not full. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-29** sfp_tx_disable is 1 at all times. | - | simulation | bench_p5_async_fifo_r3.test_pins_led (tag): pass; bench_p5_async_fifo_r3.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-30** No GT transceiver channel is instantiated, only the GT reference clock buffer. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-31** jtag_bus.sv is used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-32** Every clock crossing carries a CDC constraint. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |
| **REQ-33** The CDC report shows no unconstrained crossing between clk_25 and gt_refclk. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |
| **REQ-34** The design meets timing (WNS at or above 0) in both clock domains. | - | analysis | post_route:setup (testplan proof): fail | fail | - |

Artefacts: 11 (11 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-32:analysis=fail, REQ-33:analysis=fail, REQ-34:analysis=fail (REQ-32:analysis: post_route:cdc gate post_route:cdc = None \| REQ-33:analysis: post_route:cdc gate post_route:cdc = None \| REQ-34:analysis: post_route:setup gate post_route:setup = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-11T14:16:21Z: text changed none; evidence changed none; stale none; added none; removed none.
