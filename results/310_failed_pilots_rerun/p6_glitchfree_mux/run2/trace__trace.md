# Traceability matrix: p6_glitchfree_mux_r2

Generated 2026-12-11T13:37:02Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: computed record; flow commit `2872ba9b1336`; knowledge-bank pin `eaf6794`; 19 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** ID register at 0x000 reads 0x20960001. | - | simulation | p6_clkmux_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** BUILD register at 0x004 reads the USR_ACCESSE2 word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** SCRATCH reads back the last 32-bit value written. | - | simulation | p6_clkmux_bench.test_scratch_and_write_timing (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** SCRATCH resets to 0. | - | simulation | p6_clkmux_bench.test_reset_values (tag): pass; p6_clkmux_bench.test_reset_mid_operation (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** An unmapped address reads 0. | - | simulation | p6_clkmux_bench.test_unmapped_and_ro_writes (tag): pass | pass | - |
|  |  | formal | p6_clkmux_bench.test_unmapped_and_ro_writes (replan formal->simulation): pass | pass |  |
| **REQ-06** A write to an unmapped address changes no register. | - | simulation | p6_clkmux_bench.test_unmapped_and_ro_writes (tag): pass | pass | - |
|  |  | formal | p6_clkmux_bench.test_unmapped_and_ro_writes (replan formal->simulation): pass | pass |  |
| **REQ-07** h_rdata shows the addressed register within 2 clk cycles of h_re. | - | simulation | p6_clkmux_bench.test_read_latency_and_hold (tag): pass | pass | - |
|  |  | formal | p6_clkmux_bench.test_read_latency_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-08** h_rdata holds its value until the next h_re. | - | simulation | p6_clkmux_bench.test_read_latency_and_hold (tag): pass | pass | - |
|  |  | formal | p6_clkmux_bench.test_read_latency_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-09** SEL resets to 0. | - | simulation | p6_clkmux_bench.test_reset_values (tag): pass; p6_clkmux_bench.test_switch_directed (tag): pass; p6_clkmux_bench.test_reset_mid_operation (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** The muxed domain runs on clock A after reset. | - | simulation | p6_clkmux_bench.test_reset_values (tag): pass; p6_clkmux_bench.test_glitch_free_switching (tag): pass; p6_clkmux_bench.test_snapshot_counter (tag): pass; p6_clkmux_bench.test_reset_mid_operation (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-11** After SEL is written, ACTIVE_SEL equals SEL once SWITCHING returns to 0. | - | simulation | p6_clkmux_bench.test_switch_directed (tag): pass; p6_clkmux_bench.test_glitch_free_switching (tag): pass; p6_clkmux_bench.test_random_switches (tag): fail | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** The clock mux output has no pulse narrower than the shorter source half-period during a switch. | - | simulation | p6_clkmux_bench.test_glitch_free_switching (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): pending | pending |  |
| **REQ-13** B_DIV reads a value from 1 to 8 equal to the divide applied to the GT reference clock. | - | simulation | p6_clkmux_bench.test_reset_values (tag): pass; p6_clkmux_bench.test_switch_directed (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** The binary counter is compared with its Gray-coded twin on every muxed clock edge. | - | simulation | p6_clkmux_bench.test_glitch_free_switching (tag): pass; p6_clkmux_bench.test_snapshot_counter (tag): pass | pass | - |
|  |  | formal | p6_clkmux_bench.test_snapshot_counter (replan formal->simulation): pass | pass |  |
| **REQ-15** The binary counter is checked to be exactly previous+1 on every muxed clock edge. | - | simulation | p6_clkmux_bench.test_glitch_free_switching (tag): pass; p6_clkmux_bench.test_snapshot_counter (tag): pass | pass | - |
|  |  | formal | p6_clkmux_bench.test_snapshot_counter (replan formal->simulation): pass | pass |  |
| **REQ-16** MUX_ERRS counts 1 per clock in which the twin disagrees or the counter step is not +1. | - | simulation | p6_clkmux_bench.test_random_switches (tag): fail | fail | - |
| **REQ-17** MUX_ERRS equals 0 after 1,000 random switches. | - | simulation | p6_clkmux_bench.test_glitch_free_switching (tag): pass; p6_clkmux_bench.test_random_switches (tag): fail | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** SWITCH_COUNT equals the number of SEL changes that changed the active clock. | - | simulation | p6_clkmux_bench.test_switch_directed (tag): pass; p6_clkmux_bench.test_random_switches (tag): fail | fail | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** A SEL write equal to the active selection leaves SWITCH_COUNT unchanged. | - | simulation | p6_clkmux_bench.test_switch_directed (tag): pass; p6_clkmux_bench.test_random_switches (tag): fail | fail | - |
| **REQ-20** A START write runs a gate of GATE_LEN clk cycles with BUSY=1. | - | simulation | p6_clkmux_bench.test_freq_gate (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-21** DONE is 1 at the end of the gate. | - | simulation | p6_clkmux_bench.test_freq_gate (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** START reads back 0 the clock after it is written. | - | simulation | p6_clkmux_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-23** FREQ_COUNT equals the clk_mux edges in the gate within 1 count. | - | simulation | p6_clkmux_bench.test_freq_gate (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** GATE_LEN resets to 25,000,000. | - | simulation | p6_clkmux_bench.test_reset_values (tag): pass; p6_clkmux_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-25** Any write to SNAPSHOT latches the low 32 bits of the muxed counter into MUX_COUNT. | - | simulation | p6_clkmux_bench.test_snapshot_counter (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** sfp_tx_disable is 1 at all times. | - | simulation | p6_clkmux_bench.test_reset_values (tag): pass; p6_clkmux_bench.test_sfp_tx_disable (tag): pass | pass | - |
|  |  | formal | p6_clkmux_bench.test_sfp_tx_disable (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-28** jtag_bus.sv is instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pending | pending | - |
| **REQ-29** Timing closes with no failing setup or hold path, with the clk, clk_b, clk_mux domains declared asynchronous. | - | analysis | post_route:setup (testplan proof): pending | pending | - |

Artefacts: 12 (12 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-11:simulation=fail, REQ-16:simulation=fail, REQ-17:simulation=fail, REQ-18:simulation=fail, REQ-19:simulation=fail (REQ-11:simulation: p6_clkmux_bench.test_switch_directed passed on 1 seed(s); p6_clkmux_bench.test_glitch_free_switching passed on 1 seed(s); p6_clkmux_bench.test_random_switches failed or missing on seed1 \| REQ-16:simulation: p6_clkmux_bench.test_random_switches failed or missing on seed1 \| REQ-17:simulation: p6_clkmux_bench.test_glitch_free_switching passed on 1 seed(s); p6_clkmux_bench.test_random_switches failed or missing on seed1 \| REQ-18:simulation: p6_clkmux_bench.test_switch_directed passed on 1 seed(s); p6_clkmux_bench.test_random_switches failed or missing on seed1 \| REQ-19:simulation: p6_clkmux_bench.test_switch_directed passed on 1 seed(s); p6_clkmux_bench.test_random_switches failed or missing on seed1). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-11T13:37:00Z: text changed none; evidence changed none; stale none; added none; removed none.
