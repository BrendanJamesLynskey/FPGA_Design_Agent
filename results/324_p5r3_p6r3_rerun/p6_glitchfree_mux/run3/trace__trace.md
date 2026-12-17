# Traceability matrix: p6_glitchfree_mux_r3

Generated 2026-12-17T11:22:25Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: computed record; flow commit `7dae0f2da6c7`; knowledge-bank pin `eaf6794`; 18 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Register ID at 0x000 reads 0x20960001. | - | simulation | p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass; p6_glitchfree_mux_r3_bench.test_ro_and_unmapped (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** Register BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** SCRATCH at 0x008 reads back the last 32-bit value written. | - | simulation | p6_glitchfree_mux_r3_bench.test_scratch_readback (tag): pass; p6_glitchfree_mux_r3_bench.test_ro_and_unmapped (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** SCRATCH at 0x008 resets to 0. | - | simulation | p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** Reads of unmapped addresses return 0. | - | simulation | p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass; p6_glitchfree_mux_r3_bench.test_ro_and_unmapped (tag): pass | pass | - |
| **REQ-06** Writes to unmapped addresses change no register. | - | simulation | p6_glitchfree_mux_r3_bench.test_ro_and_unmapped (tag): pass | pass | - |
| **REQ-07** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | p6_glitchfree_mux_r3_bench.test_read_latency_and_hold (tag): pass | pass | - |
|  |  | formal | p6_glitchfree_mux_r3_bench.test_read_latency_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-08** h_rdata holds the addressed register value until the next h_re. | - | simulation | p6_glitchfree_mux_r3_bench.test_read_latency_and_hold (tag): pass | pass | - |
|  |  | formal | p6_glitchfree_mux_r3_bench.test_read_latency_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-09** SEL resets to 0. | - | simulation | p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass; p6_glitchfree_mux_r3_bench.test_sel_switch_directed (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** SEL=0 selects clock A. | - | simulation | p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass; p6_glitchfree_mux_r3_bench.test_sel_switch_directed (tag): pass; p6_glitchfree_mux_r3_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** SEL=1 selects clock B. | - | simulation | p6_glitchfree_mux_r3_bench.test_sel_switch_directed (tag): pass; p6_glitchfree_mux_r3_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** ACTIVE_SEL equals the requested SEL after every switch completes. | - | simulation | p6_glitchfree_mux_r3_bench.test_sel_switch_directed (tag): pass; p6_glitchfree_mux_r3_bench.test_random_switches (tag): pass; p6_glitchfree_mux_r3_bench.test_random_bus_mix (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** SWITCHING is 1 exactly while SEL differs from ACTIVE_SEL. | - | simulation | p6_glitchfree_mux_r3_bench.test_sel_switch_directed (tag): pass; p6_glitchfree_mux_r3_bench.test_random_switches (tag): pass | pass | - |
| **REQ-14** B_DIV reads an integer from 1 to 8 equal to the divide applied to clock B. | - | simulation | p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** The clock mux is a BUFGCTRL. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-16** clk_mux has no glitch or runt pulse during a switch. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-17** MUX_ERRS is 0 after 1,000 random switches. | - | hardware | uart_tests (testplan proof): pending | pending | - |
|  |  | simulation | p6_glitchfree_mux_r3_bench.test_random_switches (tag): pass; p6_glitchfree_mux_r3_bench.test_random_bus_mix (tag): pass | pass |  |
| **REQ-18** Any mismatch between the binary counter and its decoded twin adds 1 to MUX_ERRS. | - | simulation | p6_glitchfree_mux_r3_bench.test_random_switches (tag): pass | pass | - |
|  |  | formal | p6_glitchfree_mux_r3_bench.test_random_switches (replan formal->simulation): pass | pass |  |
| **REQ-19** Any count that is not the previous count plus 1 adds 1 to MUX_ERRS. | - | simulation | p6_glitchfree_mux_r3_bench.test_random_switches (tag): pass | pass | - |
|  |  | formal | p6_glitchfree_mux_r3_bench.test_random_switches (replan formal->simulation): pass | pass |  |
| **REQ-20** SWITCH_COUNT equals the number of real ACTIVE_SEL changes after 1,000 random writes of SEL. | - | simulation | p6_glitchfree_mux_r3_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-21** A write to SEL with its current value does not change SWITCH_COUNT. | - | simulation | p6_glitchfree_mux_r3_bench.test_sel_switch_directed (tag): pass; p6_glitchfree_mux_r3_bench.test_random_switches (tag): pass | pass | - |
| **REQ-22** GATE_LEN resets to 25,000,000. | - | simulation | p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass; p6_glitchfree_mux_r3_bench.test_freq_default_gate_clock_a (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-23** GATE_LEN reads back the last value written. | - | simulation | p6_glitchfree_mux_r3_bench.test_gate_len_and_start_rules (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** A START write sets BUSY for exactly GATE_LEN clk_c3 cycles. | - | simulation | p6_glitchfree_mux_r3_bench.test_freq_default_gate_clock_a (tag): pass; p6_glitchfree_mux_r3_bench.test_gate_len_and_start_rules (tag): pass | pass | - |
| **REQ-25** DONE is set when the gate ends. | - | simulation | p6_glitchfree_mux_r3_bench.test_freq_default_gate_clock_a (tag): pass; p6_glitchfree_mux_r3_bench.test_gate_len_and_start_rules (tag): pass | pass | - |
| **REQ-26** FREQ_COUNT equals 25,000,000 plus or minus 1 on clock A with the default gate. | - | simulation | p6_glitchfree_mux_r3_bench.test_freq_default_gate_clock_a (tag): pass; p6_glitchfree_mux_r3_bench.test_gate_len_and_start_rules (tag): pass; p6_glitchfree_mux_r3_bench.test_random_bus_mix (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** FREQ_COUNT on clock B with the default gate equals 156,250,000 / B_DIV plus or minus 1. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-28** A SNAPSHOT write latches the counter low 32 bits into MUX_COUNT. | - | simulation | p6_glitchfree_mux_r3_bench.test_snapshot (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29** sfp_tx_disable is 1 at all times. | - | simulation | p6_glitchfree_mux_r3_bench.test_reset_values (tag): pass; p6_glitchfree_mux_r3_bench.test_sfp_tx_disable_always_one (tag): pass | pass | - |
|  |  | formal | p6_glitchfree_mux_r3_bench.test_sfp_tx_disable_always_one (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-30** The design instantiates no GT transceiver channel. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-31** data/jtag_bus.sv is used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): fail | fail | - |
| **REQ-32** Timing closes on clk_c3 with no failing path after implementation. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-33** Timing closes on clk_mux with no failing path after implementation. | - | analysis | post_route:setup (testplan proof): fail | fail | - |

Artefacts: 11 (11 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-15:analysis=fail, REQ-16:analysis=fail, REQ-30:analysis=fail, REQ-31:analysis=fail, REQ-32:analysis=fail, REQ-33:analysis=fail (REQ-15:analysis: post_synth:post_synth_resources_in_range gate post_synth:post_synth_resources_in_range = None \| REQ-16:analysis: post_route:setup gate post_route:setup = None \| REQ-30:analysis: post_synth:post_synth_resources_in_range gate post_synth:post_synth_resources_in_range = None \| REQ-31:analysis: post_synth:post_synth_resources_in_range gate post_synth:post_synth_resources_in_range = None \| REQ-32:analysis: post_route:setup gate post_route:setup = None \| REQ-33:analysis: post_route:setup gate post_route:setup = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-17T11:22:25Z: text changed none; evidence changed none; stale none; added none; removed none.
