# Traceability matrix: p5_async_fifo_r1

Generated 2026-12-21T02:31:06Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `d98f198d410f` (dirty tree); knowledge-bank pin `eaf6794`; 27 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The writer runs on the 25 MHz C3 clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-02** An asynchronous FIFO of 512 words of 32 bits joins the two domains. | - | simulation | p5_async_fifo_bench.test_run_vs_model (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-03** The writer writes one PRBS-31 word (x^31 + x^28 + 1, 32 new bits per word, seed 0x7FFFFFFF) on every writer clock while RUN is 1 and the FIFO is not full. | - | simulation | p5_async_fifo_bench.test_run_vs_model (tag): pass; p5_async_fifo_bench.test_led_toggle (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-04** The reader takes a word on every reader clock while the FIFO is not empty and compares it with its own PRBS-31 copy started from seed 0x7FFFFFFF when RUN begins. | - | simulation | p5_async_fifo_bench.test_run_vs_model (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-05** The design keeps counters WORDS_W, WORDS_R, DATA_ERRS, OVERFLOWS, UNDERFLOWS, STALL_W, OCC_MAX. | - | simulation | p5_async_fifo_bench.test_reset_and_id (tag): pass; p5_async_fifo_bench.test_run_vs_model (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** OVERFLOWS counts each write while the FIFO is full and stays 0 in normal operation. | - | simulation | p5_async_fifo_bench.test_run_vs_model (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_slow_read_fill (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-07** UNDERFLOWS counts each read while the FIFO is empty and stays 0 in normal operation. | - | simulation | p5_async_fifo_bench.test_run_vs_model (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_slow_read_fill (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** SLOW_READ=1 limits the reader to one read in every 8 reader clocks. | p5_async_fifo_core | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | C_ctrl_slow (pending) |
| **REQ-09** With SLOW_READ=1 the FIFO fills, STALL_W increments on each writer clock held off by a full FIFO. | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** INJECT flips one bit of one received word before the check exactly once, DATA_ERRS increases by 1. | p5_async_fifo_core | simulation | p5_async_fifo_bench.test_inject (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | C_ctrl_inject (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** A write to SNAPSHOT latches all seven counters at one instant. | p5_async_fifo_core | simulation | p5_async_fifo_bench.test_run_vs_model (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass; p5_async_fifo_bench.test_snapshot_any_write (tag): pass | pass | C_snapshot_write (pending) |
| **REQ-12** Every counter wraps at 32 bits. | - | simulation | p5_async_fifo_bench.test_counter_width (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_counter_width (replan formal->simulation): pass | pass |  |
| **REQ-13** CTRL at 0x010 holds RUN in bit 0, SLOW_READ in bit 1, CLEAR in bit 2, INJECT in bit 3. | p5_async_fifo_core | simulation | p5_async_fifo_bench.test_ctrl_bits (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | C_ctrl_run (pending) |
| **REQ-14** CLEAR written while RUN is 0 resets all seven counters to 0. | p5_async_fifo_core | simulation | p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | C_ctrl_clear (pending) |
| **REQ-56** CLEAR written while RUN is 0 reloads both PRBS-31 sequences with seed 0x7FFFFFFF. | - | simulation | p5_async_fifo_bench.test_clear (tag): pass | pass | - |
| **REQ-57** CLEAR written while RUN is 1 changes no counter. | - | simulation | p5_async_fifo_bench.test_clear (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-15** WORDS_W at 0x014 reads the snapshot of words written. | - | simulation | p5_async_fifo_bench.test_run_vs_model (tag): pass; p5_async_fifo_bench.test_snapshot_any_write (tag): pass | pass | - |
| **REQ-16** WORDS_R at 0x018 reads the snapshot of words read and checked. | - | simulation | p5_async_fifo_bench.test_run_vs_model (tag): pass | pass | - |
| **REQ-17** DATA_ERRS at 0x01C reads the snapshot of mismatching words. | - | simulation | p5_async_fifo_bench.test_run_vs_model (tag): pass; p5_async_fifo_bench.test_inject (testplan proof): pass | pass | - |
| **REQ-18** OVERFLOWS at 0x020 reads the snapshot of overflows. | - | simulation | p5_async_fifo_bench.test_unmapped_and_ro (tag): pass; p5_async_fifo_bench.test_run_vs_model (tag): pass | pass | - |
| **REQ-19** UNDERFLOWS at 0x024 reads the snapshot of underflows. | - | simulation | p5_async_fifo_bench.test_unmapped_and_ro (tag): pass; p5_async_fifo_bench.test_run_vs_model (tag): pass | pass | - |
| **REQ-20** STALL_W at 0x028 reads the snapshot of writer clocks held off by a full FIFO. | - | simulation | p5_async_fifo_bench.test_run_vs_model (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
| **REQ-21** OCC_MAX at 0x02C reads the snapshot of the highest FIFO fill in words. | - | simulation | p5_async_fifo_bench.test_run_vs_model (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
| **REQ-22** SNAPSHOT at 0x030 is write-only. | - | simulation | p5_async_fifo_bench.test_unmapped_and_ro (tag): pass; p5_async_fifo_bench.test_snapshot_any_write (tag): pass | pass | - |
| **REQ-23** A 10 minute run with a snapshot every 10 seconds shows 0 DATA_ERRS, 0 OVERFLOWS, 0 UNDERFLOWS. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-24** WORDS_W advances at 25 million words per second. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-25** The build applies and reports CDC constraints (asynchronous clock groups, datapath-only max delay on gray pointers) between the two clocks. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-26** data/jtag_bus.sv is instantiated unchanged. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-27** The register port uses h_we, h_re, h_addr[11:0], h_wdata[31:0], h_rdata[31:0] in the clock domain of clk. | - | simulation | p5_async_fifo_bench.test_bus_scratch_latency (tag): pass | pass | - |
| **REQ-28** All registers are 32 bits wide on 4-byte steps. | - | simulation | p5_async_fifo_bench.test_bus_scratch_latency (tag): pass | pass | - |
| **REQ-29** A write takes effect 1 clock after h_we. | - | simulation | p5_async_fifo_bench.test_bus_scratch_latency (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_bus_scratch_latency (replan formal->simulation): pass | pass |  |
| **REQ-30** h_rdata shows the addressed register within 2 clocks of h_re. | p5_async_fifo_core | simulation | p5_async_fifo_bench.test_bus_scratch_latency (tag): pass | pass | C_reg_read (pending) |
|  |  | formal | p5_async_fifo_bench.test_bus_scratch_latency (replan formal->simulation): pass | pass |  |
| **REQ-31** Unmapped addresses read 0. | - | simulation | p5_async_fifo_bench.test_reset_and_id (tag): pass; p5_async_fifo_bench.test_unmapped_and_ro (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-32** ID at 0x000 reads 0x20950001. | - | simulation | p5_async_fifo_bench.test_reset_and_id (tag): pass; p5_async_fifo_bench.test_bus_scratch_latency (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** BUILD at 0x004 reads the USR_ACCESS word from the USR_ACCESSE2 primitive. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-34** SCRATCH at 0x008 reads back the last value written. | p5_async_fifo_core | simulation | p5_async_fifo_bench.test_bus_scratch_latency (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | C_scratch_write (pending) |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-35** The two user LEDs are the output port led[1:0]. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-36** The 25 MHz clock input is on the C3 pin. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-37** sfp_tx_disable is driven to constant 1 at all times. | - | simulation | p5_async_fifo_bench.test_reset_and_id (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-38** The design uses 0 GT transceiver channels and at most the GT reference clock buffer. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-39** The reader runs on the 156.25 MHz MGTREFCLK0 clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-40** The XDC declares clk_25 asynchronous to gt_refclk with set_clock_groups. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-41** CLEAR clears itself after one clock. | - | simulation | p5_async_fifo_bench.test_ctrl_bits (tag): pass | pass | - |
| **REQ-42** INJECT clears itself after one clock. | - | simulation | p5_async_fifo_bench.test_ctrl_bits (tag): pass; p5_async_fifo_bench.test_inject (tag): pass | pass | - |
| **REQ-43** Any write to SNAPSHOT latches registers 0x014 to 0x02C. | - | simulation | p5_async_fifo_bench.test_run_vs_model (tag): pass; p5_async_fifo_bench.test_snapshot_any_write (tag): pass | pass | - |
| **REQ-44** WORDS_R advances at the same average rate as WORDS_W when SLOW_READ is 0. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-45** h_rdata holds the addressed register value after it is shown. | - | simulation | p5_async_fifo_bench.test_bus_scratch_latency (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_bus_scratch_latency (replan formal->simulation): pass | pass |  |
| **REQ-46** Writes to unmapped addresses change no register. | p5_async_fifo_core | simulation | p5_async_fifo_bench.test_unmapped_and_ro (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | C_unmapped_write (pending) |
| **REQ-47** SCRATCH resets to 0. | - | simulation | p5_async_fifo_bench.test_reset_and_id (tag): pass; p5_async_fifo_bench.test_reset_midrun (tag): pass | pass | - |
| **REQ-48** The reset is asynchronous-assert, synchronous-release in each clock domain. | - | simulation | p5_async_fifo_bench.test_reset_midrun (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pass | pass |  |
| **REQ-49** The core has an active-high port rst. | - | simulation | p5_async_fifo_bench.test_reset_and_id (tag): pass; p5_async_fifo_bench.test_reset_midrun (tag): pass | pass | - |
| **REQ-50** The top-level module is p5_async_fifo_top in rtl/p5_async_fifo_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-51** OCC_MAX is the occupancy as seen from the writer side. | - | simulation | p5_async_fifo_bench.test_run_vs_model (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
| **REQ-52** OCC_MAX never reads below the true highest fill (conservative measure). | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_slow_read_fill (replan formal->simulation): pass | pass |  |
| **REQ-53** A pending INJECT stays pending until the next received word arrives. | - | simulation | p5_async_fifo_bench.test_inject (tag): pass | pass | - |
| **REQ-54** INJECT flips bit 0 of the next received word before the check, once, DATA_ERRS counts 1. | - | simulation | p5_async_fifo_bench.test_inject (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-55** A second INJECT while one is pending is ignored. | - | simulation | p5_async_fifo_bench.test_inject (tag): pass | pass | - |

Artefacts: 21 (21 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-21T02:27:01Z: text changed none; evidence changed none; stale none; added none; removed none.
