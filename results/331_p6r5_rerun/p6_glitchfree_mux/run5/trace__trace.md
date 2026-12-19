# Traceability matrix: p6_glitchfree_mux_r5

Generated 2026-12-19T01:59:54Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `9eab72ef052a` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Register ID at 0x000 reads 0x20960001. | - | simulation | p6_bench.test_reset_values (tag): pass; p6_bench.test_scratch_unmapped_ro (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** Register BUILD at 0x004 reads the USR_ACCESSE2 word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** Register SCRATCH at 0x008 reads back the last value written. | - | simulation | p6_bench.test_scratch_unmapped_ro (tag): pass; p6_bench.test_random_regs (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** Register SCRATCH resets to 0. | - | simulation | p6_bench.test_reset_values (tag): pass; p6_bench.test_scratch_unmapped_ro (tag): pass | pass | - |
| **REQ-04** An unmapped address reads 0. | - | simulation | p6_bench.test_scratch_unmapped_ro (tag): pass; p6_bench.test_random_regs (tag): pass | pass | - |
|  |  | formal | p6_bench.test_random_regs (replan formal->simulation): pass | pass |  |
| **REQ-28** A write to an unmapped address changes no register. | - | simulation | p6_bench.test_scratch_unmapped_ro (tag): pass; p6_bench.test_random_regs (tag): pass | pass | - |
|  |  | formal | p6_bench.test_random_regs (replan formal->simulation): pass | pass |  |
| **REQ-05** h_rdata shows the addressed register within 2 clk of h_re. | - | simulation | p6_bench.test_read_timing_hold (tag): pass; p6_bench.test_random_regs (tag): pass | pass | - |
|  |  | formal | p6_bench.test_read_timing_hold (replan formal->simulation): pass | pass |  |
| **REQ-29** h_rdata holds its value after it shows the addressed register until the next h_re. | - | simulation | p6_bench.test_read_timing_hold (tag): pass; p6_bench.test_random_regs (tag): pass | pass | - |
|  |  | formal | p6_bench.test_read_timing_hold (replan formal->simulation): pass | pass |  |
| **REQ-06** SEL resets to 0 and selects clock A. | - | simulation | p6_bench.test_reset_values (tag): pass; p6_bench.test_switch_basic (tag): pass | pass | - |
| **REQ-07** After SEL is written, ACTIVE_SEL equals SEL within a bounded wait. | - | simulation | p6_bench.test_switch_basic (tag): pass; p6_bench.test_switch_during_switching (tag): pass; p6_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-30** After SEL is written, SWITCHING is 0 once ACTIVE_SEL equals SEL. | - | simulation | p6_bench.test_switch_basic (tag): pass; p6_bench.test_switch_during_switching (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** SWITCHING is 1 from the SEL change until ACTIVE_SEL equals SEL. | - | simulation | p6_bench.test_switch_basic (tag): pass; p6_bench.test_random_switches (tag): pass | pass | - |
| **REQ-09** B_DIV reads a value from 1 to 8 equal to the divide in the build. | - | simulation | p6_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** MUX_ERRS stays 0 across 1,000 random switches. | - | simulation | p6_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** A binary counter and its Gray twin disagreeing on any muxed clock edge adds 1 to MUX_ERRS. | - | simulation | p6_bench.test_random_switches (tag): pass | pass | - |
|  |  | formal | p6_bench.test_random_switches (replan formal->simulation): pass | pass |  |
| **REQ-12** A counter step other than +1 adds 1 to MUX_ERRS. | - | simulation | p6_bench.test_random_switches (tag): pass | pass | - |
|  |  | formal | p6_bench.test_random_switches (replan formal->simulation): pass | pass |  |
| **REQ-13** SWITCH_COUNT equals the number of real ACTIVE_SEL changes. | - | simulation | p6_bench.test_switch_basic (tag): pass; p6_bench.test_switch_during_switching (tag): pass; p6_bench.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** A write of the current SEL value does not change SWITCH_COUNT. | - | simulation | p6_bench.test_switch_basic (tag): pass; p6_bench.test_random_switches (tag): pass | pass | - |
| **REQ-15** GATE_LEN resets to 25,000,000. | - | simulation | p6_bench.test_reset_values (tag): pass; p6_bench.test_random_regs (tag): pass | pass | - |
| **REQ-16** FREQ_CTRL.START sets BUSY. | - | simulation | p6_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-31** FREQ_CTRL.START clears DONE. | - | simulation | p6_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-32** FREQ_CTRL.START reads 0 one clk after it is written. | - | simulation | p6_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-17** A gate lasts exactly GATE_LEN clk cycles. | - | simulation | p6_bench.test_freq_gate (tag): pass | pass | - |
|  |  | formal | p6_bench.test_freq_gate (replan formal->simulation): pass | pass |  |
| **REQ-18** At gate end FREQ_COUNT holds the muxed-clock edge count within 1 edge of the ideal count. | - | simulation | p6_bench.test_freq_gate (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** At gate end BUSY is 0. | - | simulation | p6_bench.test_freq_gate (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-35** At gate end DONE is 1. | - | simulation | p6_bench.test_freq_gate (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** With clock A selected and the default gate, FREQ_COUNT is 25,000,000 plus or minus 1. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-20** With clock B selected and the default gate, FREQ_COUNT is 156,250,000 divided by B_DIV, plus or minus 1. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-21** A write to SNAPSHOT latches the low 32 bits of the muxed counter into MUX_COUNT. | - | simulation | p6_bench.test_snapshot (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** sfp_tx_disable is 1 at all times. | - | simulation | p6_bench.test_reset_values (tag): pass | pass | - |
|  |  | formal | p6_bench.test_reset_values (replan formal->simulation): pass | pass |  |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-23** The design instantiates no GT transceiver channel. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-24** data/jtag_bus.sv is used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-25** The clk domain meets timing with worst negative slack of at least 0 ns. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-26** Every crossing from clk to the muxed clock uses a synchroniser. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |
| **REQ-34** Every crossing from the muxed clock to clk uses a synchroniser or a handshake. | - | analysis | post_route:cdc (testplan proof): fail | fail | - |

Artefacts: 9 (9 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-26:analysis=fail, REQ-34:analysis=fail (REQ-26:analysis: post_route:cdc gate post_route:cdc = None \| REQ-34:analysis: post_route:cdc gate post_route:cdc = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-19T01:59:54Z: text changed none; evidence changed none; stale none; added none; removed none.
