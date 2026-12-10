# Traceability matrix: p6_glitchfree_mux_r3

Generated 2026-12-10T15:21:41Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `0d94826dee66` (dirty tree); knowledge-bank pin `eaf6794`; 26 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** ID register at 0x000 reads 0x20960001. | - | simulation | tb_p6_glitchfree_mux_r3.test_reset_values (tag): pass; tb_p6_glitchfree_mux_r3.test_random_bus_model (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** BUILD register at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-03** SCRATCH at 0x008 reads back the last written 32-bit value. | - | simulation | tb_p6_glitchfree_mux_r3.test_scratch (tag): pass; tb_p6_glitchfree_mux_r3.test_random_bus_model (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-04** SCRATCH resets to 0. | - | simulation | tb_p6_glitchfree_mux_r3.test_reset_values (tag): pass; tb_p6_glitchfree_mux_r3.test_reset_midrun (tag): pass | pass | - |
| **REQ-05** Unmapped addresses read 0. | - | simulation | tb_p6_glitchfree_mux_r3.test_unmapped (tag): pass; tb_p6_glitchfree_mux_r3.test_random_bus_model (tag): pass | pass | - |
| **REQ-06** Writes to unmapped addresses leave every register unchanged. | - | simulation | tb_p6_glitchfree_mux_r3.test_unmapped (tag): pass; tb_p6_glitchfree_mux_r3.test_random_bus_model (tag): pass | pass | - |
| **REQ-07** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | tb_p6_glitchfree_mux_r3.test_read_latency_hold (tag): pass | pass | - |
| **REQ-08** h_rdata holds its value after it shows the addressed register until the next h_re. | - | simulation | tb_p6_glitchfree_mux_r3.test_read_latency_hold (tag): pass | pass | - |
| **REQ-09** SEL reset value is 0 (clock A). | - | simulation | tb_p6_glitchfree_mux_r3.test_reset_values (tag): pass; tb_p6_glitchfree_mux_r3.test_reset_midrun (tag): pass | pass | - |
| **REQ-10** After SEL is written, ACTIVE_SEL equals SEL once SWITCHING returns to 0. | - | simulation | tb_p6_glitchfree_mux_r3.test_switching (tag): pass; tb_p6_glitchfree_mux_r3.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** SWITCHING is 1 from a SEL change until ACTIVE_SEL equals SEL. | - | simulation | tb_p6_glitchfree_mux_r3.test_switching (tag): pass; tb_p6_glitchfree_mux_r3.test_random_switches (tag): pass | pass | - |
| **REQ-12** B_DIV reads a value from 1 to 8. | - | simulation | tb_p6_glitchfree_mux_r3.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** B_DIV equals the divide applied to the GT reference clock. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-14** Clock B frequency is 156.25 MHz divided by B_DIV. | - | hardware | ila_captures (testplan proof): pending | pending | - |
| **REQ-15** MUX_ERRS stays 0 across 1,000 random switches. | - | hardware | uart_tests (testplan proof): pending | pending | - |
|  |  | simulation | tb_p6_glitchfree_mux_r3.test_freq_gate_b (tag): pass; tb_p6_glitchfree_mux_r3.test_random_switches (tag): pass | pass |  |
| **REQ-16** The muxed domain adds 1 to MUX_ERRS on each clock where the binary counter and the Gray counter disagree. | - | simulation | tb_p6_glitchfree_mux_r3.test_random_switches (testplan proof): pass | pass | - |
|  |  | formal | tb_p6_glitchfree_mux_r3.test_random_switches (replan formal->simulation): pass | pass |  |
| **REQ-17** The muxed domain adds 1 to MUX_ERRS on each clock where the counter is not previous plus one. | - | simulation | tb_p6_glitchfree_mux_r3.test_random_switches (testplan proof): pass | pass | - |
|  |  | formal | tb_p6_glitchfree_mux_r3.test_random_switches (replan formal->simulation): pass | pass |  |
| **REQ-18** SWITCH_COUNT equals the number of real changes of the active clock since configuration. | - | simulation | tb_p6_glitchfree_mux_r3.test_switching (tag): pass; tb_p6_glitchfree_mux_r3.test_switch_count_same_sel (tag): pass; tb_p6_glitchfree_mux_r3.test_random_switches (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-19** A write of the current SEL value does not increment SWITCH_COUNT. | - | simulation | tb_p6_glitchfree_mux_r3.test_switching (tag): pass; tb_p6_glitchfree_mux_r3.test_switch_count_same_sel (tag): pass; tb_p6_glitchfree_mux_r3.test_random_switches (tag): pass | pass | - |
| **REQ-20** A START write in FREQ_CTRL sets BUSY to 1 for a gate of GATE_LEN clk cycles. | - | simulation | tb_p6_glitchfree_mux_r3.test_freq_gate_a (tag): pass; tb_p6_glitchfree_mux_r3.test_freq_gate_b (tag): pass; tb_p6_glitchfree_mux_r3.test_freq_start_rules (tag): pass | pass | - |
| **REQ-21** At gate end DONE is 1. | - | simulation | tb_p6_glitchfree_mux_r3.test_freq_gate_a (tag): pass; tb_p6_glitchfree_mux_r3.test_freq_gate_b (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** At gate end BUSY is 0. | - | simulation | tb_p6_glitchfree_mux_r3.test_freq_gate_a (tag): pass; tb_p6_glitchfree_mux_r3.test_freq_start_rules (tag): pass | pass | - |
| **REQ-23** At gate end FREQ_COUNT holds the mux_clk rising edges counted in the gate. | - | simulation | tb_p6_glitchfree_mux_r3.test_freq_gate_a (tag): pass; tb_p6_glitchfree_mux_r3.test_freq_gate_b (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-24** GATE_LEN resets to 25,000,000. | - | simulation | tb_p6_glitchfree_mux_r3.test_reset_values (tag): pass; tb_p6_glitchfree_mux_r3.test_reset_midrun (tag): pass; tb_p6_glitchfree_mux_r3.test_random_bus_model (tag): pass | pass | - |
| **REQ-25** Writing SNAPSHOT latches the low 32 bits of the muxed counter into MUX_COUNT. | - | simulation | tb_p6_glitchfree_mux_r3.test_snapshot (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-26** sfp_tx_disable is 1 at all times. | - | simulation | tb_p6_glitchfree_mux_r3.test_pins (tag): pass | pass | - |
|  |  | formal | tb_p6_glitchfree_mux_r3.test_pins (replan formal->simulation): pass | pass |  |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-27** The design uses 0 GT transceiver channels. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-28** The clock mux is one BUFGCTRL primitive. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-29** Both BUFGCTRL clock inputs are driven by global clock buffers. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-30** Timing closes with no failing setup path. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
| **REQ-31** Timing closes with no failing hold path. | - | analysis | post_route:hold (testplan proof): fail | fail | - |
| **REQ-32** Every mux_clk clock crossing is constrained. | - | analysis | post_route:methodology (testplan proof): fail | fail | - |
| **REQ-33** jtag_bus.sv is used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 14 (14 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Waiver | Item | Problem |
|---|---|---|
| lint/waivers.yaml | HDL-RST-01 | complete |
| runs/20261210-134358-e968/p6_glitchfree_mux_r3/rtl/p6_clkmux_core.sv:52 | STD-CLK-01 | no owner, no date (YYYY-MM-DD) |
| runs/20261210-134358-e968/p6_glitchfree_mux_r3/rtl/p6_clkmux_top.sv:43 | STD-CLK-01 | no owner, no date (YYYY-MM-DD) |

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-30:analysis=fail, REQ-31:analysis=fail, REQ-32:analysis=fail (REQ-30:analysis: post_route:setup gate post_route:setup = None \| REQ-31:analysis: post_route:hold gate post_route:hold = None \| REQ-32:analysis: post_route:methodology gate post_route:methodology = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | FAIL | waivers or justifications without owner, reason or date: runs/20261210-134358-e968/p6_glitchfree_mux_r3/rtl/p6_clkmux_core.sv:52 STD-CLK-01: no owner, no date (YYYY-MM-DD), runs/20261210-134358-e968/p6_glitchfree_mux_r3/rtl/p6_clkmux_top.sv:43 STD-CLK-01: no owner, no date (YYYY-MM-DD). Each needs `owner`, a `reason` of at least a sentence and a `date` (YYYY-MM-DD) |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-10T15:21:40Z: text changed none; evidence changed none; stale none; added none; removed none.
