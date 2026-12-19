# Traceability matrix: p6_glitchfree_mux_r7

Generated 2026-12-19T12:38:23Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `fb2dbe86eb38` (dirty tree); knowledge-bank pin `eaf6794`; 26 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Clock A is the 25 MHz C3 clock. | - | hardware | ila_captures (testplan proof): pending | pending | - |
|  |  | analysis | post_route:setup (testplan proof): fail | fail |  |
| **REQ-02** B_DIV is an integer from 1 to 8. | - | simulation | test_p6_clkmux_bench.test_reset_values (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-03** A BUFGCTRL-style glitch-free multiplexer drives the muxed domain from the clock chosen by SEL. | - | hardware | ila_captures (testplan proof): pending | pending | - |
|  |  | analysis | post_route:setup (testplan proof): fail | fail |  |
| **REQ-04** The muxed domain holds a binary counter with a Gray-coded twin compared on every clk_mux edge. | - | simulation | test_p6_clkmux_bench.test_snapshot (tag): pass; test_p6_clkmux_bench.test_random_switches (tag): pass | pass | - |
|  |  | formal | test_p6_clkmux_bench.test_snapshot (replan formal->simulation): pass | pass |  |
| **REQ-05** MUX_ERRS increments by 1 on each disagreement or on each count that is not the previous count plus 1. | - | simulation | test_p6_clkmux_bench.test_switch_basic (tag): pass; test_p6_clkmux_bench.test_snapshot (tag): pass; test_p6_clkmux_bench.test_random_switches (tag): pass | pass | - |
|  |  | formal | test_p6_clkmux_bench.test_random_switches (replan formal->simulation): pass | pass |  |
| **REQ-06** MUX_ERRS is 0 after 1000 random switches. | - | hardware | ila_captures (testplan proof): pending | pending | - |
|  |  | simulation | test_p6_clkmux_bench.test_switch_basic (tag): pass; test_p6_clkmux_bench.test_random_switches (tag): pass; test_p6_clkmux_bench.test_random_switch_count_exact (tag): pass | pass |  |
| **REQ-07** A START write counts clk_mux rising edges over GATE_LEN clk cycles. | - | simulation | test_p6_clkmux_bench.test_freq_gate (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-08** GATE_LEN resets to 25000000. | - | simulation | test_p6_clkmux_bench.test_reset_values (tag): pass | pass | - |
| **REQ-09** SWITCH_COUNT increments by 1 per completed change of active clock. | - | simulation | test_p6_clkmux_bench.test_switch_basic (tag): pass; test_p6_clkmux_bench.test_random_switches (tag): pass; test_p6_clkmux_bench.test_random_switch_count_exact (tag): pass; test_p6_clkmux_bench.test_switch_latency_vs_model (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** The register map is the table of offsets 0x000 to 0x038 in registers.map, each register 32 bits on 4-byte steps. | - | simulation | test_p6_clkmux_bench.test_reset_values (tag): pass; test_p6_clkmux_bench.test_scratch_and_rw (tag): pass; test_p6_clkmux_bench.test_ro_and_unmapped (tag): pass | pass | - |
| **REQ-11** SEL bit 0 selects clock A when 0 and clock B when 1, reset value 0. | - | simulation | test_p6_clkmux_bench.test_reset_values (tag): pass; test_p6_clkmux_bench.test_switch_basic (tag): pass | pass | - |
| **REQ-12** STATUS bit 0 is SWITCHING. | - | simulation | test_p6_clkmux_bench.test_switch_basic (tag): pass; test_p6_clkmux_bench.test_switch_latency_vs_model (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-13** B_DIV reads the divide applied to clock B. | - | simulation | test_p6_clkmux_bench.test_reset_values (tag): pass | pass | - |
| **REQ-14** GATE_LEN is read-write with 32 bits. | - | simulation | test_p6_clkmux_bench.test_scratch_and_rw (tag): pass | pass | - |
| **REQ-15** FREQ_CTRL bit 0 START clears itself after the gate opens. | - | simulation | test_p6_clkmux_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-16** FREQ_STATUS bit 0 is BUSY during the gate. | - | simulation | test_p6_clkmux_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-17** FREQ_COUNT holds the edges counted in the last gate. | - | simulation | test_p6_clkmux_bench.test_freq_gate (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-18** A write to SNAPSHOT latches the low 32 bits of the muxed counter into MUX_COUNT. | - | simulation | test_p6_clkmux_bench.test_snapshot (tag): pass | pass | - |
| **REQ-19** After 1000 random-order switches SWITCH_COUNT equals the number of real changes. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-20** Frequency is measured after every 100th switch. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-21** data/jtag_bus.sv is instantiated unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-22** The design uses the h_we, h_re, h_addr[11:0], h_wdata[31:0] and h_rdata[31:0] port in the clk domain. | - | simulation | test_p6_clkmux_bench.test_reset_values (tag): pass; test_p6_clkmux_bench.test_scratch_and_rw (tag): pass; test_p6_clkmux_bench.test_ro_and_unmapped (tag): pass | pass | - |
| **REQ-23** A write takes effect 1 clock after h_we. | - | simulation | test_p6_clkmux_bench.test_scratch_and_rw (tag): pass | pass | - |
|  |  | formal | test_p6_clkmux_bench.test_scratch_and_rw (replan formal->simulation): pass | pass |  |
| **REQ-24** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | test_p6_clkmux_bench.test_scratch_and_rw (tag): pass | pass | - |
|  |  | formal | test_p6_clkmux_bench.test_scratch_and_rw (replan formal->simulation): pass | pass |  |
| **REQ-25** Unmapped addresses read 0. | - | simulation | test_p6_clkmux_bench.test_ro_and_unmapped (tag): pass | pass | - |
|  |  | formal | test_p6_clkmux_bench.test_ro_and_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-26** ID at 0x000 reads 0x20960001. | - | simulation | test_p6_clkmux_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** BUILD at 0x004 reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-28** SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | test_p6_clkmux_bench.test_scratch_and_rw (tag): pass | pass | - |
| **REQ-29** led[1:0] are the two user LEDs of the top module. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-30** sfp_tx_disable, if driven, is 1 at all times. | - | simulation | test_p6_clkmux_bench.test_sfp_disable_const (tag): pass | pass | - |
|  |  | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass |  |
| **REQ-31** No GT transceiver channel is used. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-32** Clock B is the 156.25 MHz GT reference clock (MGTREFCLK0) divided by B_DIV. | - | hardware | ila_captures (testplan proof): pending | pending | - |
|  |  | analysis | post_route:setup (testplan proof): fail | fail |  |
| **REQ-33** STATUS bit 1 is ACTIVE_SEL, the clock actually driving the muxed domain. | - | simulation | test_p6_clkmux_bench.test_switch_basic (tag): pass; test_p6_clkmux_bench.test_switch_latency_vs_model (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-34** FREQ_STATUS bit 1 is DONE after the gate ends. | - | simulation | test_p6_clkmux_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-35** h_rdata holds the addressed register value after it appears. | - | simulation | test_p6_clkmux_bench.test_scratch_and_rw (tag): pass | pass | - |
|  |  | formal | test_p6_clkmux_bench.test_scratch_and_rw (replan formal->simulation): pass | pass |  |
| **REQ-36** Writes to unmapped addresses are ignored. | - | simulation | test_p6_clkmux_bench.test_ro_and_unmapped (tag): pass | pass | - |
|  |  | formal | test_p6_clkmux_bench.test_ro_and_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-37** SCRATCH resets to 0. | - | simulation | test_p6_clkmux_bench.test_reset_values (tag): pass | pass | - |
| **REQ-38** At most the GT reference clock buffer is used from the GT block. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |

Artefacts: 10 (10 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-01:analysis=fail, REQ-03:analysis=fail, REQ-32:analysis=fail (REQ-01:analysis: post_route:setup gate post_route:setup = None \| REQ-03:analysis: post_route:setup gate post_route:setup = None \| REQ-32:analysis: post_route:setup gate post_route:setup = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-19T12:38:22Z: text changed none; evidence changed none; stale none; added none; removed none.
