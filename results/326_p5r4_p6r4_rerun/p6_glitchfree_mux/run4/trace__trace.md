# Traceability matrix: p6_glitchfree_mux_r4

Generated 2026-12-18T12:47:42Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `aabfe66d570e` (dirty tree); knowledge-bank pin `eaf6794`; 33 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Register 0x000 reads 0x20960001. | - | simulation | bench_p6_glitchfree_mux_r4.test_reset_values (tag): pass; bench_p6_glitchfree_mux_r4.test_id_build_readonly (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** Register 0x004 reads the USR_ACCESSE2 word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** SCRATCH reads 0 after reset. | - | simulation | bench_p6_glitchfree_mux_r4.test_reset_values (tag): pass; bench_p6_glitchfree_mux_r4.test_scratch_gate_readback (tag): pass; bench_p6_glitchfree_mux_r4.test_reset_restores (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** SCRATCH reads back the last value written. | - | simulation | bench_p6_glitchfree_mux_r4.test_scratch_gate_readback (tag): pass; bench_p6_glitchfree_mux_r4.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** Unmapped addresses read 0. | - | simulation | bench_p6_glitchfree_mux_r4.test_unmapped_and_readonly (tag): pass; bench_p6_glitchfree_mux_r4.test_random_traffic (tag): pass | pass | - |
| **REQ-06** Writes to unmapped addresses change no register. | - | simulation | bench_p6_glitchfree_mux_r4.test_unmapped_and_readonly (tag): pass; bench_p6_glitchfree_mux_r4.test_random_traffic (tag): pass | pass | - |
| **REQ-07** h_rdata shows the addressed register within 2 clk cycles after h_re. | - | simulation | bench_p6_glitchfree_mux_r4.test_read_latency_and_hold (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux_r4.test_read_latency_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-08** h_rdata keeps its value until the next h_re. | - | simulation | bench_p6_glitchfree_mux_r4.test_scratch_gate_readback (tag): pass; bench_p6_glitchfree_mux_r4.test_read_latency_and_hold (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux_r4.test_read_latency_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-09** SEL reads 0 after reset. | - | simulation | bench_p6_glitchfree_mux_r4.test_reset_values (tag): pass; bench_p6_glitchfree_mux_r4.test_switch_basic (tag): pass; bench_p6_glitchfree_mux_r4.test_reset_restores (tag): pass | pass | - |
| **REQ-10** STATUS.ACTIVE_SEL reads 0 after reset. | - | simulation | bench_p6_glitchfree_mux_r4.test_reset_values (tag): pass; bench_p6_glitchfree_mux_r4.test_switch_basic (tag): pass; bench_p6_glitchfree_mux_r4.test_reset_restores (tag): pass | pass | - |
| **REQ-11** After SEL is written, ACTIVE_SEL equals SEL once SWITCHING returns to 0. | - | simulation | bench_p6_glitchfree_mux_r4.test_switch_basic (tag): pass; bench_p6_glitchfree_mux_r4.test_switch_write_inside_window (tag): pass; bench_p6_glitchfree_mux_r4.test_freq_gate_b (tag): pass; bench_p6_glitchfree_mux_r4.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** B_DIV reads a value from 1 to 8 equal to the divide applied to the GT reference clock. | - | simulation | bench_p6_glitchfree_mux_r4.test_reset_values (tag): pass; bench_p6_glitchfree_mux_r4.test_freq_gate_b (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** The muxed clock has no glitch or runt pulse during a switch. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-14** MUX_ERRS is 0 after 1,000 random switches. | - | simulation | bench_p6_glitchfree_mux_r4.test_random_switches_1000 (tag): pass; bench_p6_glitchfree_mux_r4.test_mux_errs_stay_zero_fast_switching (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** MUX_ERRS increases by 1 per clock when the twin disagrees with the counter. | - | simulation | bench_p6_glitchfree_mux_r4.test_mux_errs_stay_zero_fast_switching (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux_r4.test_mux_errs_stay_zero_fast_switching (replan formal->simulation): pass | pass |  |
| **REQ-16** MUX_ERRS increases by 1 when the counter is not previous plus one. | - | simulation | bench_p6_glitchfree_mux_r4.test_mux_errs_stay_zero_fast_switching (tag): pass | pass | - |
| **REQ-17** SWITCH_COUNT equals the number of completed changes of the active clock after 1,000 random SEL writes. | - | simulation | bench_p6_glitchfree_mux_r4.test_switch_basic (tag): pass; bench_p6_glitchfree_mux_r4.test_switch_write_inside_window (tag): pass; bench_p6_glitchfree_mux_r4.test_random_switches_1000 (tag): pass; bench_p6_glitchfree_mux_r4.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** Writing SEL to its current value does not change SWITCH_COUNT. | - | simulation | bench_p6_glitchfree_mux_r4.test_switch_basic (tag): pass; bench_p6_glitchfree_mux_r4.test_switch_write_inside_window (tag): pass; bench_p6_glitchfree_mux_r4.test_random_switches_1000 (tag): pass; bench_p6_glitchfree_mux_r4.test_random_traffic (tag): pass | pass | - |
| **REQ-19** GATE_LEN reads 25,000,000 after reset. | - | simulation | bench_p6_glitchfree_mux_r4.test_reset_values (tag): pass; bench_p6_glitchfree_mux_r4.test_reset_restores (tag): pass | pass | - |
| **REQ-20** GATE_LEN reads back the last value written. | - | simulation | bench_p6_glitchfree_mux_r4.test_scratch_gate_readback (tag): pass; bench_p6_glitchfree_mux_r4.test_random_traffic (tag): pass | pass | - |
| **REQ-21** Writing FREQ_CTRL.START=1 sets BUSY for exactly GATE_LEN clk cycles. | - | simulation | bench_p6_glitchfree_mux_r4.test_freq_gate_a (tag): pass; bench_p6_glitchfree_mux_r4.test_freq_gate_len_zero_is_one (tag): pass; bench_p6_glitchfree_mux_r4.test_random_traffic (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux_r4.test_freq_gate_a (replan formal->simulation): pass | pass |  |
| **REQ-22** DONE is set when BUSY clears at the end of the gate. | - | simulation | bench_p6_glitchfree_mux_r4.test_freq_gate_a (tag): pass; bench_p6_glitchfree_mux_r4.test_freq_gate_len_zero_is_one (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux_r4.test_freq_gate_a (replan formal->simulation): pass | pass |  |
| **REQ-23** FREQ_CTRL.START reads 0 the clock after it is written. | - | simulation | bench_p6_glitchfree_mux_r4.test_freq_gate_a (tag): pass | pass | - |
| **REQ-24** FREQ_COUNT equals the muxed-clock rising edges in the gate, within 1 edge. | - | simulation | bench_p6_glitchfree_mux_r4.test_freq_gate_a (tag): pass; bench_p6_glitchfree_mux_r4.test_freq_gate_b (tag): pass; bench_p6_glitchfree_mux_r4.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-25** A write to SNAPSHOT latches the low 32 bits of the muxed counter into MUX_COUNT. | - | simulation | bench_p6_glitchfree_mux_r4.test_snapshot (tag): pass | pass | - |
| **REQ-26** sfp_tx_disable is 1 at all times. | - | simulation | bench_p6_glitchfree_mux_r4.test_reset_values (tag): pass; bench_p6_glitchfree_mux_r4.test_sfp_tx_disable_always (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux_r4.test_sfp_tx_disable_always (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-28** Timing closes with no failing paths. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-29** Asynchronous clock groups are declared for clk, clock B and the muxed clock. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-30** jtag_bus.sv is instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 17 (17 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-13:analysis=fail, REQ-28:analysis=fail, REQ-29:analysis=fail (REQ-13:analysis: post_route:setup gate post_route:setup = None \| REQ-28:analysis: post_route:setup gate post_route:setup = None \| REQ-29:analysis: post_route:setup gate post_route:setup = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-18T12:33:07Z: text changed none; evidence changed none; stale none; added none; removed none.
