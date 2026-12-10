# Traceability matrix: p6_glitchfree_mux_r1

Generated 2026-12-10T03:41:48Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: computed record; flow commit `3a8a506d0c80`; knowledge-bank pin `eaf6794`; 19 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Register 0x000 reads 0x20960001. | - | simulation | bench_p6_glitchfree_mux_r1.test_reset_values (tag): pass; bench_p6_glitchfree_mux_r1.test_ro_writes_ignored (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** Register 0x004 reads the USR_ACCESS word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** SCRATCH reads back the last value written. | - | simulation | bench_p6_glitchfree_mux_r1.test_scratch_readback (tag): pass; bench_p6_glitchfree_mux_r1.test_write_latency (tag): pass; bench_p6_glitchfree_mux_r1.test_random_register_traffic (tag): pass | pass | - |
| **REQ-04** SCRATCH resets to 0. | - | simulation | bench_p6_glitchfree_mux_r1.test_reset_values (tag): pass; bench_p6_glitchfree_mux_r1.test_scratch_reset (tag): pass | pass | - |
| **REQ-05** Unmapped addresses read 0. | - | simulation | bench_p6_glitchfree_mux_r1.test_unmapped_access (tag): pass; bench_p6_glitchfree_mux_r1.test_random_register_traffic (tag): pass | pass | - |
| **REQ-06** Writes to unmapped addresses leave every register unchanged. | - | simulation | bench_p6_glitchfree_mux_r1.test_unmapped_access (tag): pass; bench_p6_glitchfree_mux_r1.test_ro_writes_ignored (tag): pass; bench_p6_glitchfree_mux_r1.test_random_register_traffic (tag): pass | pass | - |
| **REQ-07** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | bench_p6_glitchfree_mux_r1.test_read_latency_hold (tag): pass; bench_p6_glitchfree_mux_r1.test_random_register_traffic (tag): pass | pass | - |
| **REQ-08** h_rdata holds its value after it shows the addressed register until the next h_re. | - | simulation | bench_p6_glitchfree_mux_r1.test_read_latency_hold (tag): pass; bench_p6_glitchfree_mux_r1.test_random_register_traffic (tag): pass | pass | - |
| **REQ-09** SEL resets to 0 (clock A). | - | simulation | bench_p6_glitchfree_mux_r1.test_reset_values (tag): pass; bench_p6_glitchfree_mux_r1.test_scratch_reset (tag): pass; bench_p6_glitchfree_mux_r1.test_switch_basic (tag): pass; bench_p6_glitchfree_mux_r1.test_random_register_traffic (tag): pass | pass | - |
| **REQ-10** After a SEL write, ACTIVE_SEL equals SEL within a bounded time. | - | simulation | bench_p6_glitchfree_mux_r1.test_switch_basic (tag): pass; bench_p6_glitchfree_mux_r1.test_switch_midflight (tag): pass; bench_p6_glitchfree_mux_r1.test_random_switches_1000 (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-11** After a SEL write, SWITCHING reads 0 within a bounded time. | - | simulation | bench_p6_glitchfree_mux_r1.test_switch_basic (tag): pass; bench_p6_glitchfree_mux_r1.test_switch_midflight (tag): pass; bench_p6_glitchfree_mux_r1.test_random_switches_1000 (tag): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-12** The mux output has no pulse narrower than the shorter half-period of either source clock during any switch. | - | simulation | bench_p6_glitchfree_mux_r1.test_runt_pulse_monitor (tag): pass | pass | - |
|  |  | analysis | post_route:setup (testplan proof): fail | fail |  |
| **REQ-13** B_DIV reads an integer in 1 to 8 equal to the divide applied to the GT reference clock. | - | simulation | bench_p6_glitchfree_mux_r1.test_reset_values (tag): pass; bench_p6_glitchfree_mux_r1.test_b_div_and_freq_count (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** MUX_ERRS stays 0 through 1,000 random switches. | - | simulation | bench_p6_glitchfree_mux_r1.test_random_switches_1000 (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** MUX_ERRS increases when the twin code is deliberately corrupted. | - | simulation | bench_p6_glitchfree_mux_r1.test_fault_twin_code (tag): pass | pass | - |
| **REQ-16** MUX_ERRS increases when the increment is deliberately corrupted. | - | simulation | bench_p6_glitchfree_mux_r1.test_fault_increment (tag): pass | pass | - |
| **REQ-17** SWITCH_COUNT equals the number of real changes of ACTIVE_SEL since configuration. | - | simulation | bench_p6_glitchfree_mux_r1.test_switch_basic (tag): pass; bench_p6_glitchfree_mux_r1.test_switch_midflight (tag): pass; bench_p6_glitchfree_mux_r1.test_random_switches_1000 (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** Writing SEL with its current value leaves SWITCH_COUNT unchanged. | - | simulation | bench_p6_glitchfree_mux_r1.test_switch_basic (tag): pass; bench_p6_glitchfree_mux_r1.test_random_switches_1000 (tag): pass; bench_p6_glitchfree_mux_r1.test_random_register_traffic (tag): pass | pass | - |
| **REQ-19** GATE_LEN resets to 25,000,000. | - | simulation | bench_p6_glitchfree_mux_r1.test_reset_values (tag): pass; bench_p6_glitchfree_mux_r1.test_random_register_traffic (tag): pass | pass | - |
| **REQ-20** A START write sets BUSY. | - | simulation | bench_p6_glitchfree_mux_r1.test_freq_meter_control (tag): pass | pass | - |
| **REQ-21** A START write clears DONE. | - | simulation | bench_p6_glitchfree_mux_r1.test_freq_meter_control (tag): pass | pass | - |
| **REQ-22** After GATE_LEN clk cycles from START, DONE is 1. | - | simulation | bench_p6_glitchfree_mux_r1.test_freq_meter_control (tag): pass; bench_p6_glitchfree_mux_r1.test_random_register_traffic (tag): pass | pass | - |
| **REQ-23** After GATE_LEN clk cycles from START, BUSY is 0. | - | simulation | bench_p6_glitchfree_mux_r1.test_freq_meter_control (tag): pass; bench_p6_glitchfree_mux_r1.test_random_register_traffic (tag): pass | pass | - |
| **REQ-24** FREQ_COUNT equals the muxed-clock edges in the gate, within 1 edge plus the synchroniser uncertainty. | - | simulation | bench_p6_glitchfree_mux_r1.test_b_div_and_freq_count (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** A SNAPSHOT write latches the low 32 bits of the muxed-domain counter into MUX_COUNT. | - | simulation | bench_p6_glitchfree_mux_r1.test_snapshot (tag): pass | pass | - |
| **REQ-26** sfp_tx_disable is 1 at all times. | - | simulation | bench_p6_glitchfree_mux_r1.test_sfp_tx_disable_constant (tag): pass | pass | - |
|  |  | formal | bench_p6_glitchfree_mux_r1.test_sfp_tx_disable_constant (replan formal->simulation): pass | pass |  |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail |  |
| **REQ-27** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-28** Timing closes with no unconstrained crossing between clk and mux_clk other than declared asynchronous groups. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-29** data/jtag_bus.sv is used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |

Artefacts: 20 (19 cite a requirement, 0 robustness, 1 structural, 0 untagged).

| Waiver | Item | Problem |
|---|---|---|
| runs/20261210-025506-010a/p6_glitchfree_mux_r1/rtl/clkmux_core.sv:67 | STD-CLK-01 | no owner, no date (YYYY-MM-DD) |
| runs/20261210-025506-010a/p6_glitchfree_mux_r1/rtl/clkmux_core.sv:81 | STD-CLK-01 | no owner, no date (YYYY-MM-DD) |

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-12:analysis=fail, REQ-26:analysis=fail, REQ-27:analysis=fail, REQ-28:analysis=fail, REQ-29:analysis=fail (REQ-12:analysis: post_route:setup gate post_route:setup = None \| REQ-26:analysis: post_synth:post_synth_resources_in_range gate post_synth:post_synth_resources_in_range = None \| REQ-27:analysis: post_synth:post_synth_resources_in_range gate post_synth:post_synth_resources_in_range = None \| REQ-28:analysis: post_route:setup gate post_route:setup = None \| REQ-29:analysis: post_synth:post_synth_resources_in_range gate post_synth:post_synth_resources_in_range = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | FAIL | waivers or justifications without owner, reason or date: runs/20261210-025506-010a/p6_glitchfree_mux_r1/rtl/clkmux_core.sv:67 STD-CLK-01: no owner, no date (YYYY-MM-DD), runs/20261210-025506-010a/p6_glitchfree_mux_r1/rtl/clkmux_core.sv:81 STD-CLK-01: no owner, no date (YYYY-MM-DD). Each needs `owner`, a `reason` of at least a sentence and a `date` (YYYY-MM-DD) |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-10T03:41:48Z: text changed none; evidence changed none; stale none; added none; removed none.
