# Traceability matrix: p5_async_fifo_r3

Generated 2026-12-23T01:42:22Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `115227d0d08b` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** The writer logic runs on the 25 MHz C3 clock. | - | analysis | post_route:setup (testplan proof): pending | pending | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-32** The reader logic runs on the 156.25 MHz MGTREFCLK0 clock with no clock relation to the writer clock assumed. | - | analysis | post_route:setup (testplan proof): pending | pending | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-02** An asynchronous FIFO of 512 words of 32 bits joins the writer clock domain to the reader clock domain. | - | simulation | p5_async_fifo_bench.test_soak_fast (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-03** The writer produces PRBS-31 (x^31 + x^28 + 1) with 32 new bits per word from seed 0x7FFFFFFF. | - | simulation | p5_async_fifo_bench.test_soak_fast (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-04** While RUN is 1 and the FIFO is not full the writer writes one word on every writer clock. | - | simulation | p5_async_fifo_bench.test_soak_fast (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-05** While RUN is 1 the reader pops a word whenever the FIFO is not empty and compares it to its own PRBS-31 copy started from seed 0x7FFFFFFF. | - | simulation | p5_async_fifo_bench.test_soak_fast (tag): pass; p5_async_fifo_bench.test_inject (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-06** WORDS_W counts words written. | - | simulation | p5_async_fifo_bench.test_soak_fast (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-33** WORDS_R counts words read and checked. | - | simulation | p5_async_fifo_bench.test_soak_fast (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-34** DATA_ERRS counts mismatched words. | - | simulation | p5_async_fifo_bench.test_soak_fast (tag): pass; p5_async_fifo_bench.test_inject (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-07** OVERFLOWS counts writes while full. | - | simulation | p5_async_fifo_bench.test_soak_fast (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_slow_read_fill (replan formal->simulation): pass | pass |  |
| **REQ-35** UNDERFLOWS counts reads while empty. | - | simulation | p5_async_fifo_bench.test_soak_fast (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-36** OVERFLOWS stays 0 in normal operation. | - | formal | uart_tests (replan formal->hardware): pending | pending | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-37** UNDERFLOWS stays 0 in normal operation. | - | formal | uart_tests (replan formal->hardware): pending | pending | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** STALL_W counts writer clocks held off by a full FIFO. | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-09** OCC_MAX holds the highest FIFO fill seen in words, at most 512. | - | simulation | p5_async_fifo_bench.test_soak_fast (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_clear_and_stop (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-38** OCC_MAX is measured from the writer side as write pointer minus synchronised read pointer, a conservative value. | - | simulation | p5_async_fifo_bench.test_soak_fast (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
| **REQ-39** OCC_MAX covers all time since the last CLEAR. | - | simulation | p5_async_fifo_bench.test_clear_and_stop (tag): pass | pass | - |
| **REQ-10** With SLOW_READ set the reader takes at most one word in every 8 reader clocks. | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-40** With SLOW_READ set the FIFO fills to 512 words, so STALL_W grows. | - | simulation | p5_async_fifo_bench.test_slow_read_fill (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** INJECT flips bit 0 of the next received word before the check, once. | - | simulation | p5_async_fifo_bench.test_inject (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-41** INJECT reads back 0 after it is written. | - | simulation | p5_async_fifo_bench.test_register_access (tag): pass; p5_async_fifo_bench.test_inject (tag): pass | pass | - |
| **REQ-42** One INJECT raises DATA_ERRS by 1. | - | simulation | p5_async_fifo_bench.test_inject (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** A write to SNAPSHOT latches all seven counters into 0x014 to 0x02C. | - | simulation | p5_async_fifo_bench.test_soak_fast (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-43** The latched set is consistent to within one word. | - | simulation | p5_async_fifo_bench.test_soak_fast (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-44** WORDS_W and WORDS_R in one snapshot differ by at most 512. | - | simulation | p5_async_fifo_bench.test_soak_fast (tag): pass; p5_async_fifo_bench.test_slow_read_fill (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_slow_read_fill (replan formal->simulation): pass | pass |  |
| **REQ-13** Every counter wraps at 32 bits. | - | simulation | p5_async_fifo_bench.test_soak_fast (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_soak_fast (replan formal->simulation): pass | pass |  |
| **REQ-14** The register map has CTRL at 0x010, the registers 0x014 to 0x02C, SNAPSHOT at 0x030, all 32 bits on 4-byte steps. | - | simulation | p5_async_fifo_bench.test_register_access (tag): pass | pass | - |
| **REQ-15** CTRL bit 0 is RUN, which reads back what was written. | - | simulation | p5_async_fifo_bench.test_register_access (tag): pass; p5_async_fifo_bench.test_clear_and_stop (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-45** CTRL bit 1 is SLOW_READ, which reads back what was written. | - | simulation | p5_async_fifo_bench.test_register_access (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-16** CLEAR written while RUN is 0 zeroes all counters, restarts both PRBS sequences from the seed, empties the FIFO. | - | simulation | p5_async_fifo_bench.test_clear_and_stop (tag): pass; p5_async_fifo_bench.test_reset_behaviour (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-46** CLEAR reads back 0 after it is written. | - | simulation | p5_async_fifo_bench.test_register_access (tag): pass; p5_async_fifo_bench.test_clear_and_stop (tag): pass | pass | - |
| **REQ-17** CLEAR written while RUN is 1 has no effect. | - | simulation | p5_async_fifo_bench.test_clear_and_stop (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-18** A 10 minute run with a snapshot every 10 s shows DATA_ERRS equal to 0. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-47** A 10 minute run with a snapshot every 10 s shows OVERFLOWS equal to 0 and UNDERFLOWS equal to 0. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-19** Between snapshots the WORDS_W count rises by 25000000 per second when the FIFO is never full. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-20** The build XDC declares the two clocks as asynchronous groups. | - | analysis | post_route:setup (testplan proof): pending | pending | - |
| **REQ-48** The build XDC constrains every CDC path. | - | analysis | post_route:setup (testplan proof): pending | pending | - |
| **REQ-49** The CDC report is delivered with the build. | - | analysis | post_route:setup (testplan proof): pending | pending | - |
| **REQ-21** data/jtag_bus.sv is used unchanged as the register bus. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-22** The register port is h_we, h_re, h_addr[11:0], h_wdata[31:0], h_rdata[31:0] in the clk domain. | - | simulation | p5_async_fifo_bench.test_reset_smoke (tag): pass; p5_async_fifo_bench.test_register_access (tag): pass; p5_async_fifo_bench.test_bus_timing (tag): pass; p5_async_fifo_bench.test_build_register (tag): pass; p5_async_fifo_bench.test_core_interface (tag): pass | pass | - |
| **REQ-23** A write takes effect 1 clk after h_we. | p5_async_fifo_core | simulation | p5_async_fifo_bench.test_bus_timing (tag): pass | pass | C_write_pulse (pending), C_read_after_write (pending) |
|  |  | formal | p5_async_fifo_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-24** After h_re, h_rdata shows the addressed register within 2 clk. | p5_async_fifo_core | simulation | p5_async_fifo_bench.test_bus_timing (tag): pass; p5_async_fifo_bench.test_build_register (tag): pass | pass | A_rdata_hold (pass), C_read_pulse (pending) |
|  |  | formal | p5_async_fifo_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-50** After h_re, h_rdata holds the value until the next h_re. | p5_async_fifo_core | simulation | p5_async_fifo_bench.test_bus_timing (tag): pass | pass | A_rdata_hold (pass), C_rdata_nonzero_held (pending) |
|  |  | formal | p5_async_fifo_bench.test_bus_timing (replan formal->simulation): pass | pass |  |
| **REQ-25** Unmapped addresses read 0. | - | simulation | p5_async_fifo_bench.test_register_access (tag): pass; p5_async_fifo_bench.test_build_register (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-51** Writes to unmapped addresses change no register. | - | simulation | p5_async_fifo_bench.test_register_access (tag): pass | pass | - |
| **REQ-26** Register 0x000 ID reads 0x20950001. | - | simulation | p5_async_fifo_bench.test_reset_smoke (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** Register 0x004 BUILD reads the USR_ACCESSE2 word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-28** Register 0x008 SCRATCH is RW 32 bits, reads back the written value. | - | simulation | p5_async_fifo_bench.test_register_access (tag): pass; p5_async_fifo_bench.test_bus_timing (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
| **REQ-52** Register 0x008 SCRATCH resets to 0. | - | simulation | p5_async_fifo_bench.test_reset_smoke (tag): pass; p5_async_fifo_bench.test_reset_behaviour (tag): pass | pass | - |
| **REQ-29** led[1:0] drive the two user LEDs of the board. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-30** sfp_tx_disable is driven to constant 1 at all times. | - | simulation | p5_async_fifo_bench.test_reset_smoke (tag): pass; p5_async_fifo_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-31** The design uses 0 GT transceiver channels, at most the GT reference clock buffer. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-53** Reset asserts asynchronously in each clock domain. | - | simulation | p5_async_fifo_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pending | pending |  |
| **REQ-54** Reset releases synchronously in each clock domain. | p5_async_fifo_core | simulation | p5_async_fifo_bench.test_reset_behaviour (tag): pass | pass | C_reset_released (pending) |
|  |  | analysis | post_route:setup (testplan proof): pending | pending |  |
| **REQ-55** After reset RUN is 0, SLOW_READ is 0, all counters are 0, both PRBS sequences are at seed 0x7FFFFFFF, the FIFO is empty. | - | simulation | p5_async_fifo_bench.test_reset_smoke (tag): pass; p5_async_fifo_bench.test_clear_and_stop (tag): pass; p5_async_fifo_bench.test_reset_behaviour (tag): pass | pass | - |
|  |  | formal | p5_async_fifo_bench.test_reset_behaviour (replan formal->simulation): pass | pass |  |
| **REQ-56** The register-port core p5_async_fifo_core has an active-high input rst. | - | simulation | p5_async_fifo_bench.test_reset_smoke (tag): pass; p5_async_fifo_bench.test_reset_behaviour (tag): pass; p5_async_fifo_bench.test_core_interface (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-57** The top-level module is p5_async_fifo_top in rtl/p5_async_fifo_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-58** The register-port core is module p5_async_fifo_core in rtl/p5_async_fifo_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 17 (17 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-36:formal=pending, REQ-37:formal=pending (REQ-36:formal: uart_tests re-planned (No formal tool is installed; the 10 minute soak on the board reads OVERFLOWS 0.) \| REQ-37:formal: uart_tests re-planned (No formal tool is installed; the 10 minute soak on the board reads UNDERFLOWS 0.)). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-23T01:42:21Z: text changed none; evidence changed none; stale none; added none; removed none.
