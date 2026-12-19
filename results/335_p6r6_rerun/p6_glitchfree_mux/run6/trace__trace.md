# Traceability matrix: p6_glitchfree_mux_r6

Generated 2026-12-19T06:11:12Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `aef60be2e56d` (dirty tree); knowledge-bank pin `eaf6794`; 29 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Clock A is the 25 MHz C3 clock. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-31** Clock B is the 156.25 MHz GT reference clock divided by a whole number B_DIV from 1 to 8. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-02** B_DIV reads the divide applied to clock B, a value from 1 to 8. | - | simulation | mux_bench.test_reset_defaults (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** A BUFGCTRL-style glitch-free multiplexer selects the clock of the muxed domain between clock A and clock B. | - | analysis | post_route:setup (testplan proof): fail | fail | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-04** SEL bit 0 selects clock A when 0 and clock B when 1. | - | simulation | mux_bench.test_reset_defaults (tag): pass; mux_bench.test_switching (tag): pass; mux_bench.test_switch_request_during_switch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-32** SEL resets to 0. | - | simulation | mux_bench.test_reset_defaults (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** STATUS bit 0 SWITCHING is 1 while a change is in progress. | - | simulation | mux_bench.test_switching (tag): pass; mux_bench.test_switch_request_during_switch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** STATUS bit 1 ACTIVE_SEL is the clock actually driving the muxed domain. | - | simulation | mux_bench.test_switching (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-06** The muxed domain holds a free-running counter and an independently Gray coded twin compared on every muxed clock. | - | simulation | mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | mux_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-07** MUX_ERRS increments on a twin disagreement or a count that is not the previous count plus one. | - | simulation | mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | mux_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-08** MUX_ERRS stays 0 through 1000 switches. | - | simulation | mux_bench.test_switching (tag): pass; mux_bench.test_switch_request_during_switch (tag): pass; mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** FREQ_CTRL bit 0 START starts a gate of GATE_LEN clk cycles. | - | simulation | mux_bench.test_freq_gate (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-34** FREQ_CTRL bit 0 START reads 0 the clock after it is written 1. | - | simulation | mux_bench.test_freq_gate (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-10** FREQ_COUNT holds the number of muxed-clock rising edges counted in the last gate. | - | simulation | mux_bench.test_freq_gate (tag): pass; mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** GATE_LEN is RW. | - | simulation | mux_bench.test_register_map_and_bus (tag): pass; mux_bench.test_freq_gate (tag): pass; mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-35** GATE_LEN resets to 25000000. | - | simulation | mux_bench.test_reset_defaults (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-12** FREQ_STATUS bit 0 BUSY is 1 during the gate. | - | simulation | mux_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-36** FREQ_STATUS bit 1 DONE is 1 after the gate ends until the next START. | - | simulation | mux_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-13** SWITCH_COUNT increments by 1 for each change of ACTIVE_SEL and by 0 for a write of the current selection. | - | simulation | mux_bench.test_switching (tag): pass; mux_bench.test_switch_request_during_switch (tag): pass; mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** SWITCH_COUNT equals the number of real changes after 1000 random switches. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-15** A write to SNAPSHOT latches the low 32 bits of the muxed counter into MUX_COUNT. | - | simulation | mux_bench.test_snapshot (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-16** The registers sit at the offsets 0x010 SEL, 0x014 STATUS, 0x018 B_DIV, 0x01C GATE_LEN, 0x020 FREQ_CTRL, 0x024 FREQ_STATUS, 0x028 FREQ_COUNT, 0x02C MUX_ERRS, 0x030 MUX_COUNT, 0x034 SWITCH_COUNT, 0x038 SNAPSHOT. | - | simulation | mux_bench.test_register_map_and_bus (tag): pass; mux_bench.test_unmapped_and_readonly (tag): pass | pass | - |
| **REQ-17** The frequency of the muxed clock is measured after every 100th switch of the 1000-switch script. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-18** The design uses data/jtag_bus.sv unchanged as the host register bus. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-19** The register port is h_we, h_re, h_addr[11:0], h_wdata[31:0] and h_rdata[31:0] in the clk domain. | - | simulation | mux_bench.test_reset_defaults (tag): pass; mux_bench.test_register_map_and_bus (tag): pass | pass | - |
| **REQ-20** All registers are 32 bits wide on 4-byte address steps. | - | simulation | mux_bench.test_register_map_and_bus (tag): pass; mux_bench.test_unmapped_and_readonly (tag): pass | pass | - |
| **REQ-21** A register write takes effect 1 clk after h_we. | - | simulation | mux_bench.test_register_map_and_bus (tag): pass | pass | - |
|  |  | formal | mux_bench.test_register_map_and_bus (replan formal->simulation): pass | pass |  |
| **REQ-22** h_rdata shows the addressed register within 2 clk after h_re. | - | simulation | mux_bench.test_register_map_and_bus (tag): pass | pass | - |
|  |  | formal | mux_bench.test_register_map_and_bus (replan formal->simulation): pass | pass |  |
| **REQ-37** h_rdata holds its value after it shows the addressed register. | - | simulation | mux_bench.test_register_map_and_bus (tag): pass | pass | - |
|  |  | formal | mux_bench.test_register_map_and_bus (replan formal->simulation): pass | pass |  |
| **REQ-23** An unmapped address reads 0. | - | simulation | mux_bench.test_unmapped_and_readonly (tag): pass; mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | mux_bench.test_unmapped_and_readonly (replan formal->simulation): pass | pass |  |
| **REQ-38** A write to an unmapped address changes no register. | - | simulation | mux_bench.test_unmapped_and_readonly (tag): pass | pass | - |
|  |  | formal | mux_bench.test_unmapped_and_readonly (replan formal->simulation): pass | pass |  |
| **REQ-24** ID at 0x000 reads 0x20960001. | - | simulation | mux_bench.test_reset_defaults (tag): pass; mux_bench.test_register_map_and_bus (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** BUILD at 0x004 reads the USR_ACCESS word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-26** SCRATCH at 0x008 reads back the 32-bit value written. | - | simulation | mux_bench.test_register_map_and_bus (tag): pass; mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-39** SCRATCH resets to 0. | - | simulation | mux_bench.test_reset_defaults (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** The two user LEDs are the output led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-28** sfp_tx_disable is 1 at all times. | - | simulation | mux_bench.test_reset_defaults (tag): pass; mux_bench.test_switching (tag): pass | pass | - |
|  |  | formal | mux_bench.test_switching (replan formal->simulation): pass | pass |  |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29** The design uses 0 GT transceiver channels, with at most the GT reference clock buffer. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-30** The register bus clock clk is the 25 MHz C3 pin clock. | - | analysis | post_route:setup (testplan proof): fail | fail | - |

Artefacts: 8 (8 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | FAIL | requirements without a passing verification of their stated method: REQ-01:analysis=fail, REQ-31:analysis=fail, REQ-03:analysis=fail, REQ-30:analysis=fail (REQ-01:analysis: post_route:setup gate post_route:setup = None \| REQ-31:analysis: post_route:setup gate post_route:setup = None \| REQ-03:analysis: post_route:setup gate post_route:setup = None \| REQ-30:analysis: post_route:setup gate post_route:setup = None). For each, add or fix a test or property that cites it (simulation: a test tagged with the id that passes on every seed; formal: a .sby job tagged with it whose tasks PASS; analysis/hardware: a testplan proof entry naming the flow gate or bring-up step) |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-19T06:11:12Z: text changed none; evidence changed none; stale none; added none; removed none.
