# Traceability matrix: p6_glitchfree_mux_r1

Generated 2026-12-24T14:16:25Z by `flow/traceability.py` (fpga-design-agent/trace/v1). DO-254-style evidence: a record of what was verified and how; not a claim of compliance with any standard.

Inputs: manifest record; flow commit `cb8275e74b51` (dirty tree); knowledge-bank pin `eaf6794`; 25 input files hashed.

| Requirement | Design elements | Method | Verification (how linked) | Result | Supporting properties |
|---|---|---|---|---|---|
| **REQ-01** Clock A is the 25 MHz C3 clock. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-36** Clock B is the 156.25 MHz MGTREFCLK0 clock divided by B_DIV, a whole number from 1 to 8. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-02** B_DIV (0x018) reads the divide applied to clock B, a value from 1 to 8. | - | simulation | p6_mux_bench.test_reset_values_smoke (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-37** B_DIV is fixed at build time to 1. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-53** B_DIV (0x018) reads 1. | - | simulation | p6_mux_bench.test_reset_values_smoke (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-03** A BUFGCTRL-style glitch-free mux selects the clock of the muxed domain from SEL bit 0 (0 = clock A, 1 = clock B). | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | ila_captures (testplan proof): pending | pending |  |
| **REQ-04** SEL (0x010) is RW, bit 0 only, and resets to 0. | - | simulation | p6_mux_bench.test_reset_values_smoke (tag): pass; p6_mux_bench.test_reset_active_high_midrun (tag): pass; p6_mux_bench.test_register_rw_ro_unmapped (tag): pass | pass | - |
| **REQ-05** STATUS bit 1 ACTIVE_SEL reads the clock actually driving the muxed domain. | - | simulation | p6_mux_bench.test_sel_switch_basic (tag): pass; p6_mux_bench.test_random_switching_1000 (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-06** STATUS bit 0 SWITCHING is 1 while a change is in progress, 0 otherwise. | - | simulation | p6_mux_bench.test_sel_switch_basic (tag): pass; p6_mux_bench.test_clock_b_stopped (tag): pass | pass | - |
| **REQ-38** A write of SEL while SWITCHING is 1 is queued, the last value written wins. | - | simulation | p6_mux_bench.test_sel_queue_in_switch (tag): pass; p6_mux_bench.test_random_switching_1000 (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_sel_queue_in_switch (replan formal->simulation): pass | pass |  |
| **REQ-39** The queued SEL value is acted on when the current switch ends. | - | simulation | p6_mux_bench.test_sel_queue_in_switch (tag): pass; p6_mux_bench.test_clock_b_stopped (tag): pass; p6_mux_bench.test_random_switching_1000 (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_sel_queue_in_switch (replan formal->simulation): pass | pass |  |
| **REQ-40** The switch in progress is never aborted by a SEL write. | - | simulation | p6_mux_bench.test_sel_queue_in_switch (tag): pass; p6_mux_bench.test_random_switching_1000 (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_sel_queue_in_switch (replan formal->simulation): pass | pass |  |
| **REQ-07** The muxed domain holds a free-running counter and a Gray-coded twin compared on every muxed clock. | - | simulation | p6_mux_bench.test_snapshot (tag): pass; p6_mux_bench.test_mux_errs_clean (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_mux_errs_clean (replan formal->simulation): pass | pass |  |
| **REQ-08** A twin disagreement adds 1 to the error count. | - | simulation | p6_mux_bench.test_mux_errs_clean (tag): pass; p6_mux_bench.test_error_counter_saturation_probe (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_mux_errs_clean (replan formal->simulation): pass | pass |  |
| **REQ-09** A counter value that is not exactly the previous value plus one adds 1 to the error count. | - | simulation | p6_mux_bench.test_mux_errs_clean (tag): pass; p6_mux_bench.test_error_counter_saturation_probe (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_mux_errs_clean (replan formal->simulation): pass | pass |  |
| **REQ-10** MUX_ERRS (0x02C) reads the error count. | - | simulation | p6_mux_bench.test_mux_errs_clean (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-41** MUX_ERRS stays 0 through 1,000 switches. | - | simulation | p6_mux_bench.test_mux_errs_clean (tag): pass; p6_mux_bench.test_random_switching_1000 (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-42** MUX_ERRS saturates at 0xFFFFFFFF. | - | simulation | p6_mux_bench.test_error_counter_saturation_probe (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_error_counter_saturation_probe (replan formal->simulation): pass | pass |  |
| **REQ-54** MUX_ERRS does not wrap to 0 after reaching 0xFFFFFFFF. | - | simulation | p6_mux_bench.test_error_counter_saturation_probe (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_error_counter_saturation_probe (replan formal->simulation): pass | pass |  |
| **REQ-11** The frequency gate is GATE_LEN clk (C3) cycles with a default of 25,000,000. | - | simulation | p6_mux_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-12** GATE_LEN (0x01C) is RW, 32 bits, reset 25,000,000. | - | simulation | p6_mux_bench.test_reset_values_smoke (tag): pass; p6_mux_bench.test_reset_active_high_midrun (tag): pass; p6_mux_bench.test_register_rw_ro_unmapped (tag): pass; p6_mux_bench.test_gate_len_zero (tag): pass; p6_mux_bench.test_random_bus_traffic (tag): pass | pass | - |
| **REQ-43** A GATE_LEN of 0 is stored as 1000. | - | simulation | p6_mux_bench.test_gate_len_zero (tag): pass | pass | - |
| **REQ-44** A gate with GATE_LEN 0 runs 1000 clk cycles with BUSY 1 during it. | - | simulation | p6_mux_bench.test_gate_len_zero (tag): pass | pass | - |
| **REQ-55** A gate with GATE_LEN 0 does not complete immediately. | - | simulation | p6_mux_bench.test_gate_len_zero (tag): pass | pass | - |
| **REQ-13** A write of 1 to FREQ_CTRL bit 0 START starts a gate. | - | simulation | p6_mux_bench.test_freq_gate (tag): pass; p6_mux_bench.test_freq_start_while_busy (tag): pass | pass | - |
| **REQ-45** FREQ_CTRL bit 0 START reads back 0 on the clock after the write. | - | simulation | p6_mux_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-46** A START written while BUSY is 1 is ignored. | - | simulation | p6_mux_bench.test_freq_start_while_busy (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_freq_start_while_busy (replan formal->simulation): pass | pass |  |
| **REQ-14** FREQ_STATUS bit 0 BUSY is 1 during a gate. | - | simulation | p6_mux_bench.test_freq_gate (tag): pass; p6_mux_bench.test_freq_start_while_busy (tag): pass | pass | - |
| **REQ-15** FREQ_STATUS bit 1 DONE is 1 once a gate has ended. | - | simulation | p6_mux_bench.test_freq_gate (tag): pass | pass | - |
| **REQ-16** FREQ_COUNT (0x028) holds the count of muxed-clock rising edges in the last gate. | - | simulation | p6_mux_bench.test_freq_gate (tag): pass; p6_mux_bench.test_random_switching_1000 (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-17** MUX_COUNT (0x030) holds the low 32 bits of the muxed-domain counter at the last SNAPSHOT write. | - | simulation | p6_mux_bench.test_snapshot (tag): pass | pass | - |
| **REQ-18** Any write to SNAPSHOT (0x038) latches MUX_COUNT. | - | simulation | p6_mux_bench.test_snapshot (tag): pass | pass | - |
| **REQ-19** SWITCH_COUNT (0x034) counts each completed change of ACTIVE_SEL since configuration. | - | simulation | p6_mux_bench.test_sel_switch_basic (tag): pass; p6_mux_bench.test_random_switching_1000 (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-20** After 1,000 random-order switches SWITCH_COUNT equals the number of real changes. | - | simulation | p6_mux_bench.test_random_switching_1000 (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-21** After 1,000 switches at random intervals ACTIVE_SEL reaches the requested value each time. | - | simulation | p6_mux_bench.test_random_switching_1000 (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-47** The frequency measured after every 100th switch matches the selected clock. | - | simulation | p6_mux_bench.test_random_switching_1000 (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-22** The registers are reached through data/jtag_bus.sv, used unchanged. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-23** The design uses the register port h_we, h_re, h_addr[11:0], h_wdata[31:0], h_rdata[31:0] in the clk domain. | - | simulation | p6_mux_bench.test_structure_ports (tag): pass; p6_mux_bench.test_register_rw_ro_unmapped (tag): pass; p6_mux_bench.test_bus_timing_hold (tag): pass | pass | - |
| **REQ-24** All registers are 32 bits on 4-byte steps. | - | simulation | p6_mux_bench.test_reset_values_smoke (tag): pass; p6_mux_bench.test_register_rw_ro_unmapped (tag): pass; p6_mux_bench.test_random_bus_traffic (tag): pass | pass | - |
| **REQ-25** A write takes effect 1 clock after h_we. | p6_glitchfree_mux_core | simulation | p6_mux_bench.test_bus_timing_hold (tag): pass; p6_mux_bench.test_random_bus_traffic (tag): pass | pass | C_we_seen (pending) |
|  |  | formal | p6_mux_bench.test_bus_timing_hold (replan formal->simulation): pass | pass |  |
| **REQ-26** After h_re, h_rdata shows the addressed register within 2 clocks. | p6_glitchfree_mux_core | simulation | p6_mux_bench.test_bus_timing_hold (tag): pass; p6_mux_bench.test_random_bus_traffic (tag): pass | pass | A_rdata_hold (pass), C_re_seen (pending) |
|  |  | formal | p6_mux_bench.test_bus_timing_hold (replan formal->simulation): pass | pass |  |
| **REQ-48** h_rdata holds the value shown after h_re until the next h_re. | p6_glitchfree_mux_core | simulation | p6_mux_bench.test_bus_timing_hold (tag): pass | pass | A_rdata_hold (pass) |
|  |  | formal | p6_mux_bench.test_bus_timing_hold (replan formal->simulation): pass | pass |  |
| **REQ-27** Unmapped addresses read 0. | p6_glitchfree_mux_core | simulation | p6_mux_bench.test_register_rw_ro_unmapped (tag): pass; p6_mux_bench.test_random_bus_traffic (tag): pass | pass | C_unmapped_re (pending) |
|  |  | formal | p6_mux_bench.test_register_rw_ro_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-49** Writes to unmapped addresses are ignored. | p6_glitchfree_mux_core | simulation | p6_mux_bench.test_register_rw_ro_unmapped (tag): pass; p6_mux_bench.test_random_bus_traffic (tag): pass | pass | C_unmapped_we (pending) |
|  |  | formal | p6_mux_bench.test_register_rw_ro_unmapped (replan formal->simulation): pass | pass |  |
| **REQ-28** ID (0x000) reads 0x20960001. | - | simulation | p6_mux_bench.test_reset_values_smoke (tag): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-29** BUILD (0x004) reads the USR_ACCESSE2 word. | - | hardware | uart_tests (testplan proof): pending | pending | - |
| **REQ-30** SCRATCH (0x008) reads back the 32-bit value written. | - | simulation | p6_mux_bench.test_reset_values_smoke (tag): pass; p6_mux_bench.test_register_rw_ro_unmapped (tag): pass; p6_mux_bench.test_random_bus_traffic (tag): pass | pass | - |
| **REQ-50** SCRATCH (0x008) resets to 0. | - | simulation | p6_mux_bench.test_reset_values_smoke (tag): pass; p6_mux_bench.test_reset_active_high_midrun (tag): pass | pass | - |
| **REQ-31** led[1:0] are the two user LED outputs of the top module. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
|  |  | hardware | uart_tests (testplan proof): pending | pending |  |
| **REQ-32** The 25 MHz clock input is the C3 pin. | - | analysis | post_route:setup (testplan proof): pass | pass | - |
| **REQ-33** sfp_tx_disable is driven to 1 at all times. | - | simulation | p6_mux_bench.test_reset_values_smoke (tag): pass | pass | - |
|  |  | formal | p6_mux_bench.test_reset_values_smoke (replan formal->simulation): pass | pass |  |
| **REQ-34** The design uses 0 GT transceiver channels, at most the GT reference clock buffer. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-35** The register map has the registers listed from 0x010 to 0x038 at the stated offsets. | - | simulation | p6_mux_bench.test_reset_values_smoke (tag): pass; p6_mux_bench.test_register_rw_ro_unmapped (tag): pass | pass | - |
| **REQ-51** The top-level module is p6_glitchfree_mux_top in rtl/p6_glitchfree_mux_top.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-56** The register-port core is p6_glitchfree_mux_core in rtl/p6_glitchfree_mux_core.sv. | - | analysis | post_synth:post_synth_resources_in_range (testplan proof): pass | pass | - |
| **REQ-52** The core's rst port is active high. | - | simulation | p6_mux_bench.test_reset_active_high_midrun (tag): pass | pass | - |

Artefacts: 21 (21 cite a requirement, 0 robustness, 0 structural, 0 untagged).

| Gate | Result | Detail |
|---|---|---|
| requirements_verified | PASS | none missing |
| artefacts_cite_requirements | PASS | none missing |
| coverage_holes_justified | PASS | not measured |
| waivers_complete | PASS | none missing |
| changed_requirements_reverified | PASS | none missing |

Change since baseline 2026-12-24T14:04:02Z: text changed none; evidence changed none; stale none; added none; removed none.
