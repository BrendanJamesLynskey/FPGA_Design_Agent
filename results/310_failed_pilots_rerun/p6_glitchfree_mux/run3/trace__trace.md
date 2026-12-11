# Traceability matrix: p6_glitchfree_mux_r3

Generated 2026-12-11T19:21:50Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `77c331e24bd9` (dirty tree); knowledge-bank pin `eaf6794`; 26 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Register ID at 0x000 reads 0x20960001. | - | simulation | p6_bench.test_reset_values (tag): pass; p6_bench.test_unmapped_and_ro (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** Register BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** SCRATCH at 0x008 reads back the last value written. | - | simulation | p6_bench.test_scratch_rw (tag): pass; p6_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** SCRATCH resets to 0. | - | simulation | p6_bench.test_reset_values (tag): pass; p6_bench.test_scratch_rw (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** Unmapped addresses read 0. | - | simulation | p6_bench.test_unmapped_and_ro (tag): pass | pass | - |
| **REQ-06** Writes to unmapped addresses change no register. | - | simulation | p6_bench.test_unmapped_and_ro (tag): pass | pass | - |
| **REQ-07** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | p6_bench.test_read_timing_and_hold (tag): pass | pass | - |
|  |  | formal | p6_bench.test_read_timing_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-08** h_rdata holds the value shown until the next h_re. | - | simulation | p6_bench.test_read_timing_and_hold (tag): pass | pass | - |
|  |  | formal | p6_bench.test_read_timing_and_hold (replan formal->simulation): pass | pass |  |
| **REQ-09** SEL resets to 0 (clock A). | - | simulation | p6_bench.test_reset_values (tag): pass; p6_bench.test_switch_basic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** ACTIVE_SEL equals 0 after reset. | - | simulation | p6_bench.test_reset_values (tag): pass; p6_bench.test_switch_basic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** After a write of SEL, ACTIVE_SEL becomes equal to SEL. | - | simulation | p6_bench.test_switch_basic (tag): pass; p6_bench.test_switch_reversal_window (tag): pass; p6_bench.test_freq_gate_clock_b (tag): pass; p6_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** After ACTIVE_SEL equals SEL, SWITCHING reads 0. | - | simulation | p6_bench.test_reset_values (tag): pass; p6_bench.test_switch_basic (tag): pass; p6_bench.test_switch_reversal_window (tag): pass; p6_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** The clock mux is a glitch-free BUFGCTRL primitive with clock A as one input plus clock B as the other input. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-14** B_DIV reads a whole number from 1 to 8. | - | simulation | p6_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-15** B_DIV equals the divide applied to the GT reference clock. | - | hardware | uart_tests (testplan proof): pending | pending | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-16** The muxed-domain Gray twin is compared with the binary counter on every mux_clk edge. | - | simulation | p6_bench.test_snapshot (tag): pass; p6_bench.test_random_switches (tag): pass | pass | - |
|  |  | formal | p6_bench.test_snapshot (replan formal->simulation): pass | pass |  |
| **REQ-17** A count that is not exactly the previous count plus one adds 1 to MUX_ERRS. | - | simulation | p6_bench.test_switch_reversal_window (tag): pass; p6_bench.test_snapshot (tag): pass; p6_bench.test_random_switches (tag): pass | pass | - |
|  |  | formal | p6_bench.test_switch_reversal_window (replan formal->simulation): pass | pass |  |
| **REQ-18** MUX_ERRS reads 0 after 1,000 random switches. | - | simulation | p6_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** FREQ_COUNT equals the number of mux_clk rising edges during GATE_LEN clk cycles, with 25,000,000 as default GATE_LEN. | - | simulation | p6_bench.test_reset_values (tag): pass; p6_bench.test_freq_gate_clock_a (tag): pass; p6_bench.test_freq_gate_clock_b (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-20** FREQ_STATUS BUSY is 1 from START until the gate ends. | - | simulation | p6_bench.test_freq_gate_clock_a (tag): pass; p6_bench.test_freq_gate_clock_b (tag): pass | pass | - |
| **REQ-21** At the gate end FREQ_STATUS DONE is 1 with BUSY 0. | - | simulation | p6_bench.test_freq_gate_clock_a (tag): pass; p6_bench.test_freq_gate_clock_b (tag): pass | pass | - |
| **REQ-22** FREQ_CTRL START clears itself after one clock. | - | simulation | p6_bench.test_freq_gate_clock_a (tag): pass | pass | - |
| **REQ-23** SWITCH_COUNT increments by 1 for each change of ACTIVE_SEL. | - | simulation | p6_bench.test_switch_basic (tag): pass; p6_bench.test_switch_reversal_window (tag): pass; p6_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** SWITCH_COUNT increments by 0 for a write of the already active value. | - | simulation | p6_bench.test_switch_basic (tag): pass; p6_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** A write to SNAPSHOT latches the counter low 32 bits into MUX_COUNT, which then holds that value. | - | simulation | p6_bench.test_snapshot (tag): pass | pass | - |
| **REQ-26** sfp_tx_disable is 1 at all times. | - | simulation | p6_bench.test_reset_values (tag): pass; p6_bench.test_sfp_tx_disable_constant (tag): pass | pass | - |
|  |  | formal | p6_bench.test_sfp_tx_disable_constant (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** The design uses no GT transceiver channel, only the reference clock buffer. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-28** data/jtag_bus.sv is used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-29** Timing closes with zero failing endpoints on clk. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-30** Timing closes with zero failing endpoints on both mux_clk sources, with clock crossings constrained. | - | analysis | post_route:setup (testplan proof): fail | fail | - |

Artefacts: 11 (11 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Waiver | Item | Problem |
|---|---|---|
| runs/20261211-181646-5fc9/p6_glitchfree_mux_r3/rtl/clkmux_top.sv:28 | STD-CLK-01 | no owner, no date (YYYY-MM-DD) |

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-29:analysis=fail, REQ-30:analysis=fail (REQ-29:analysis: post_route:setup gate post_route:setup = None \| REQ-30:analysis: post_route:setup gate post_route:setup = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | FAIL | waivers or justifications without owner, reason or date: runs/20261211-181646-5fc9/p6_glitchfree_mux_r3/rtl/clkmux_top.sv:28 STD-CLK-01: no owner, no date (YYYY-MM-DD). Each needs `owner`, a `reason` of at least a sentence and a `date` (YYYY-MM-DD) |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-11T19:21:50Z: text changed none; evidence changed none; stale none; added none; removed none.
