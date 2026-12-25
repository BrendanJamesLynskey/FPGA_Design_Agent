# Traceability matrix: p6_glitchfree_mux_r2

Generated 2026-12-25T00:02:18Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `dd32368c173e` (dirty tree); knowledge-bank pin `eaf6794`; 25 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** B_DIV reads a whole number from 1 to 8. | - | simulation | p6_mux_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-02** Clock A is the 25 MHz C3 clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-03** A BUFGCTRL-style glitch-free multiplexer selects clock A or clock B for the muxed domain. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-04** STATUS bit 1 ACTIVE_SEL shows the clock that drives the muxed domain. | - | simulation | p6_mux_bench.test_sel_switch (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-05** A twin counter in Gray code is compared with the counter on every muxed clock. | - | simulation | p6_mux_bench.test_snapshot_counter (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-06** MUX_ERRS adds 1 for a disagreement or a count step other than +1. | - | simulation | p6_mux_bench.test_snapshot_counter (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-07** MUX_ERRS stays 0 through 1000 random switches. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-08** FREQ_COUNT holds the muxed-clock rising edges counted over GATE_LEN clk_c3 cycles. | - | simulation | p6_mux_bench.test_freq_gate (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-09** GATE_LEN resets to 25000000. | - | simulation | p6_mux_bench.test_reset_values (tag): pass | pass | - |
| **REQ-10** SWITCH_COUNT adds 1 per completed change of the active clock. | - | simulation | p6_mux_bench.test_sel_switch (tag): pass; p6_mux_bench.test_sel_queue_window (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-11** The register map matches the table from 0x010 to 0x038 in offset, name and access. | - | simulation | p6_mux_bench.test_reset_values (tag): pass | pass | - |
| **REQ-12** SEL bit 0 selects clock A when 0 and clock B when 1. | - | simulation | p6_mux_bench.test_sel_switch (tag): pass | pass | - |
| **REQ-13** STATUS bit 0 SWITCHING is 1 while a change is in progress. | - | simulation | p6_mux_bench.test_sel_switch (tag): pass; p6_mux_bench.test_sel_queue_window (tag): pass; p6_mux_bench.test_gate_holdoff (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-14** FREQ_CTRL bit 0 START clears itself after it starts a gate. | - | simulation | p6_mux_bench.test_freq_gate (tag): pass; p6_mux_bench.test_gate_start_ignored (tag): pass | pass | - |
| **REQ-15** FREQ_STATUS bit 0 BUSY is 1 during the gate. | - | simulation | p6_mux_bench.test_freq_gate (tag): pass; p6_mux_bench.test_gate_start_ignored (tag): pass | pass | - |
| **REQ-16** A write to SNAPSHOT latches the low 32 bits of the muxed-domain counter into MUX_COUNT. | - | simulation | p6_mux_bench.test_snapshot_counter (tag): pass | pass | - |
| **REQ-17** The frequency is measured after every 100th switch of the 1000-switch hardware run. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-18** data/jtag_bus.sv is used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-19** The design uses the h_we, h_re, h_addr[11:0], h_wdata[31:0] and h_rdata[31:0] port in the clk domain. | - | simulation | p6_mux_bench.test_reset_values (tag): pass; p6_mux_bench.test_bus_protocol (tag): pass | pass | - |
| **REQ-20** All registers are 32 bits wide on 4-byte steps. | - | simulation | p6_mux_bench.test_reset_values (tag): pass; p6_mux_bench.test_bus_protocol (tag): pass | pass | - |
| **REQ-21** A write takes effect 1 clock after h_we. | - | simulation | p6_mux_bench.test_bus_protocol (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-22** h_rdata shows the addressed register within 2 clocks of h_re. | - | simulation | p6_mux_bench.test_bus_protocol (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-23** An unmapped address reads 0. | - | simulation | p6_mux_bench.test_bus_protocol (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-24** ID at 0x000 reads 0x20960001. | - | simulation | p6_mux_bench.test_reset_values (tag): pass; p6_mux_bench.test_bus_protocol (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-25** BUILD at 0x004 reads the USR_ACCESS word of the bitstream. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-26** SCRATCH at 0x008 reads back the 32 bits written. | - | simulation | p6_mux_bench.test_bus_protocol (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-27** The two user LEDs are the ports led[1:0]. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-28** sfp_tx_disable is 1 at all times. | - | simulation | p6_mux_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29** The design uses no GT transceiver channel. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-30** The top-level module is p6_glitchfree_mux_top in rtl/p6_glitchfree_mux_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-31** The register-port core is the separate module p6_glitchfree_mux_core in rtl/p6_glitchfree_mux_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-32** B_DIV is 1. | - | simulation | p6_mux_bench.test_reset_values (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-33** Clock B is the GT reference clock undivided. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-34** A GATE_LEN below 1000 is stored as 1000. | - | simulation | p6_mux_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-35** A GATE_LEN of 0 gives a gate of 1000 clk_c3 cycles. | - | simulation | p6_mux_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-36** START written while BUSY is 1 is ignored. | - | simulation | p6_mux_bench.test_gate_start_ignored (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-37** A SEL change during a gate is held off until the gate ends. | - | simulation | p6_mux_bench.test_gate_holdoff (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_gate_holdoff (replan formal->simulation): pass | pass |  |
| **REQ-38** SWITCHING stays 0 until the gate ends after a SEL change made during a gate. | - | simulation | p6_mux_bench.test_gate_holdoff (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_gate_holdoff (replan formal->simulation): pass | pass |  |
| **REQ-39** FREQ_STATUS bit 1 DONE is 1 after the gate ends. | - | simulation | p6_mux_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-40** DONE stays set until the next START. | - | simulation | p6_mux_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-41** A new START clears DONE. | - | simulation | p6_mux_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-42** A SEL write while SWITCHING is 1 is queued. | - | simulation | p6_mux_bench.test_sel_queue_window (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_sel_queue_window (replan formal->simulation): pass | pass |  |
| **REQ-43** The last SEL value written during a switch is acted on when the current switch ends. | - | simulation | p6_mux_bench.test_sel_queue_window (tag): pass; p6_mux_bench.test_gate_holdoff (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_sel_queue_window (replan formal->simulation): pass | pass |  |
| **REQ-44** A switch is never aborted. | - | simulation | p6_mux_bench.test_sel_queue_window (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_sel_queue_window (replan formal->simulation): pass | pass |  |
| **REQ-45** A SEL write equal to the current selection leaves SWITCH_COUNT unchanged. | - | simulation | p6_mux_bench.test_sel_switch (tag): pass; p6_mux_bench.test_sel_queue_window (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_sel_switch (replan formal->simulation): pass | pass |  |
| **REQ-46** SWITCH_COUNT increments by 1 when a switch to the other value completes. | - | simulation | p6_mux_bench.test_sel_switch (tag): pass; p6_mux_bench.test_sel_queue_window (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-47** Unmapped addresses ignore writes. | - | simulation | p6_mux_bench.test_bus_protocol (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-48** h_rdata holds the read value after it shows the addressed register. | - | simulation | p6_mux_bench.test_bus_protocol (tag): pass; p6_mux_bench.test_random_traffic (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_random_traffic (replan formal->simulation): pass | pass |  |
| **REQ-49** SCRATCH resets to 0. | - | simulation | p6_mux_bench.test_reset_values (tag): pass | pass | - |
| **REQ-50** SEL resets to 0. | - | simulation | p6_mux_bench.test_reset_values (tag): pass; p6_mux_bench.test_sel_switch (tag): pass | pass | - |

Artefacts: 9 (9 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T23:59:11Z: text changed none; evidence changed none; stale none; added none; removed none.
