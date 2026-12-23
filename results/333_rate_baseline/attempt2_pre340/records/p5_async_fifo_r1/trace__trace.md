# Traceability matrix: p5_async_fifo_r1

Generated 2026-12-19T17:29:17Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `31de5f2cac1a` (dirty tree); knowledge-bank pin `eaf6794`; 32 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The writer logic runs on the 25 MHz C3 clock. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-02** The reader logic runs on the 156.25 MHz clock from MGTREFCLK0 of the SFP+ cage. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-03** The two clock domains are crossed only through the FIFO, the synchronisers and the snapshot handshake, each with a CDC constraint shown in the build report. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |
| **REQ-04** The asynchronous FIFO holds 512 words of 32 bits. | - | simulation | p5_bench.test_run_fast (tag): pass; p5_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-05** While RUN is 1 and the FIFO is not full the writer writes one PRBS-31 word on every writer clock. | - | simulation | p5_bench.test_run_fast (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** The PRBS-31 polynomial is x^31 + x^28 + 1 with 32 new bits per word, seed 0x7FFFFFFF. | - | simulation | p5_bench.test_run_fast (tag): pass | pass | - |
| **REQ-07** While RUN is 1 the reader takes a word whenever the FIFO is not empty. | - | simulation | p5_bench.test_run_fast (tag): pass; p5_bench.test_slow_read_fill (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-08** The reader checks each word against its own PRBS-31 copy started from seed 0x7FFFFFFF when RUN begins. | - | simulation | p5_bench.test_run_fast (tag): pass; p5_bench.test_clear (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** WORDS_W counts words written. | - | simulation | p5_bench.test_run_fast (tag): pass; p5_bench.test_counter_wrap (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-10** WORDS_R counts words read and checked. | - | simulation | p5_bench.test_run_fast (tag): pass; p5_bench.test_counter_wrap (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-11** DATA_ERRS counts words that did not match. | - | simulation | p5_bench.test_run_fast (tag): pass; p5_bench.test_inject (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-12** OVERFLOWS counts writes while the FIFO is full and stays 0. | - | simulation | p5_bench.test_run_fast (tag): pass; p5_bench.test_slow_read_fill (tag): pass; p5_bench.test_snapshot (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** UNDERFLOWS counts reads while the FIFO is empty and stays 0. | - | simulation | p5_bench.test_run_fast (tag): pass; p5_bench.test_slow_read_fill (tag): pass; p5_bench.test_snapshot (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** STALL_W counts writer clocks held off by a full FIFO. | - | simulation | p5_bench.test_run_fast (tag): pass; p5_bench.test_slow_read_fill (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-15** OCC_MAX holds the highest FIFO fill seen, in words. | - | simulation | p5_bench.test_run_fast (tag): pass; p5_bench.test_slow_read_fill (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-16** With SLOW_READ 1 the reader takes one word in every 8 reader clocks. | - | simulation | p5_bench.test_slow_read_fill (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-17** With SLOW_READ 1 the FIFO fills and STALL_W increases. | - | simulation | p5_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** INJECT flips one bit of exactly one received word before the check, giving DATA_ERRS +1. | - | simulation | p5_bench.test_inject (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** A write to SNAPSHOT latches all seven counters at one instant. | - | simulation | p5_bench.test_snapshot (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-20** All counters wrap at 32 bits. | - | simulation | p5_bench.test_snapshot (tag): pass; p5_bench.test_counter_wrap (tag): pass | pass | - |
|  |  | formal | p5_bench.test_counter_wrap (replan formal->simulation): pass | pass |  |
| **REQ-21** Registers 0x010 to 0x030 follow the map of the request: CTRL RW, 0x014 to 0x02C RO, SNAPSHOT WO. | - | simulation | p5_bench.test_smoke_reset_values (tag): pass; p5_bench.test_unmapped_and_ro_writes (tag): pass; p5_bench.test_ctrl_bits (tag): pass; p5_bench.test_snapshot (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-22** CTRL bit 0 is RUN. | - | simulation | p5_bench.test_ctrl_bits (tag): pass; p5_bench.test_reset_event (tag): pass; p5_bench.test_sfp_and_led (tag): pass | pass | - |
| **REQ-41** CTRL bit 1 is SLOW_READ. | - | simulation | p5_bench.test_ctrl_bits (tag): pass | pass | - |
| **REQ-42** CTRL bit 2 is CLEAR. | - | simulation | p5_bench.test_ctrl_bits (tag): pass; p5_bench.test_clear (tag): pass | pass | - |
| **REQ-43** CTRL bit 3 is INJECT. | - | simulation | p5_bench.test_ctrl_bits (tag): pass; p5_bench.test_inject (tag): pass | pass | - |
| **REQ-23** CLEAR self-clears and restarts the counters and both sequences, only while RUN is 0. | - | simulation | p5_bench.test_ctrl_bits (tag): pass; p5_bench.test_clear (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-24** INJECT self-clears after one flipped word. | - | simulation | p5_bench.test_inject (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-25** A 10-minute run with a snapshot every 10 seconds ends with DATA_ERRS, OVERFLOWS and UNDERFLOWS all 0. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-26** In the 10-minute run WORDS_W advances at 25 million words per second when SLOW_READ is 0. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-27** The CDC constraints are in the build constraints. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |
| **REQ-44** report_cdc shows no unsafe crossing. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |
| **REQ-28** data/jtag_bus.sv is used unchanged, as the register bus of the design. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-29** The register port is h_we, h_re, h_addr[11:0], h_wdata[31:0] and h_rdata[31:0] in the clock domain of clk. | - | simulation | p5_bench.test_smoke_reset_values (tag): pass; p5_bench.test_bus_timing (tag): pass | pass | - |
| **REQ-30** All registers are 32 bits wide on 4-byte steps. | - | simulation | p5_bench.test_smoke_reset_values (tag): pass; p5_bench.test_unmapped_and_ro_writes (tag): pass | pass | - |
| **REQ-31** A write takes effect 1 clock after h_we. | - | simulation | p5_bench.test_bus_timing (tag): pass | pass | - |
|  |  | formal | p5_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-32** After h_re, h_rdata shows the addressed register within 2 clocks. | - | simulation | p5_bench.test_bus_timing (tag): pass | pass | - |
|  |  | formal | p5_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-45** After h_re, h_rdata holds the addressed register value until the next h_re. | - | simulation | p5_bench.test_bus_timing (tag): pass | pass | - |
|  |  | formal | p5_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-33** Unmapped addresses read 0. | - | simulation | p5_bench.test_unmapped_and_ro_writes (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-34** Writes to unmapped addresses change nothing. | - | simulation | p5_bench.test_unmapped_and_ro_writes (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-35** Register 0x000 ID reads 0x20950001. | - | simulation | p5_bench.test_smoke_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-36** Register 0x004 BUILD reads the USR_ACCESS word from the USR_ACCESSE2 primitive. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-37** Register 0x008 SCRATCH reads back the 32 bits written. | - | simulation | p5_bench.test_smoke_reset_values (tag): pass; p5_bench.test_reset_event (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-46** Register 0x008 SCRATCH resets to 0. | - | simulation | p5_bench.test_smoke_reset_values (tag): pass; p5_bench.test_reset_event (tag): pass | pass | - |
| **REQ-38** led[1:0] are the two user LED outputs of the design. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-39** sfp_tx_disable is 1 at all times. | - | simulation | p5_bench.test_smoke_reset_values (tag): pass; p5_bench.test_run_fast (tag): pass; p5_bench.test_reset_event (tag): pass; p5_bench.test_sfp_and_led (tag): pass | pass | - |
|  |  | formal | p5_bench.test_sfp_and_led (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-40** The design uses 0 GT transceiver channels and at most the GT reference clock buffer. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-47** The top-level module is named p5_async_fifo_top in rtl/p5_async_fifo_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-48** CLEAR written while RUN is 1 is ignored. | - | simulation | p5_bench.test_clear (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-49** A second INJECT while one is pending is ignored. | - | simulation | p5_bench.test_inject (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-50** INJECT written while RUN is 0 is ignored. | - | simulation | p5_bench.test_inject (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-51** CLEAR clears a pending INJECT. | - | simulation | p5_bench.test_clear (tag): pass | pass | - |
| **REQ-52** rst clears a pending INJECT. | - | simulation | p5_bench.test_reset_event (tag): pass | pass | - |
| **REQ-53** A pending INJECT flips one bit of the next word received while RUN is 1. | - | simulation | p5_bench.test_inject (tag): pass; p5_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-54** rst is an active-high input of the register-port core, asserted asynchronously in each clock domain. | - | simulation | p5_bench.test_reset_event (tag): pass | pass | - |
|  |  | analysis | post_route:cdc (testplan proof): fail | fail |  |
| **REQ-55** rst is released synchronously in each clock domain through a 2-flop synchroniser. | - | simulation | p5_bench.test_reset_event (tag): pass | pass | - |
|  |  | analysis | post_route:cdc (testplan proof): fail | fail |  |

Artefacts: 13 (13 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-01:analysis=fail, REQ-02:analysis=fail, REQ-03:analysis=fail, REQ-27:analysis=fail, REQ-44:analysis=fail, REQ-54:analysis=fail, REQ-55:analysis=fail (REQ-01:analysis: post_route:setup gate post_route:setup = None \| REQ-02:analysis: post_route:setup gate post_route:setup = None \| REQ-03:analysis: post_route:cdc gate post_route:cdc = None \| REQ-27:analysis: post_route:cdc gate post_route:cdc = None \| REQ-44:analysis: post_route:cdc gate post_route:cdc = None \| REQ-54:analysis: post_route:cdc gate post_route:cdc = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-19T17:29:17Z: text changed none; evidence changed none; stale none; added none; removed none.
